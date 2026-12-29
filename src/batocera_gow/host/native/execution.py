"""Sequence the manifest union through the single borrowed serial owner."""

import json
import uuid
from dataclasses import replace

from batocera_gow.common.records import NativeError, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.case_results import (
    admit_launcher_stage,
    reduce_session_case,
)
from batocera_gow.host.native.case_setup import make_case, selection_for
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.discovery import admit_session_pulse, execute_preflight
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.case_reduction import reduce_case
from batocera_gow.host.native.reports.live import (
    assemble_report,
    case_rows,
    publish_report,
)
from batocera_gow.host.native.reports.regression import outcome_counts
from batocera_gow.host.native.reports.session_summary import aggregate_status
from batocera_gow.host.native.request_evidence import publish_artifact
from batocera_gow.host.native.resource_context import retention_pass
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native.scenario import execute_case
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import emulator_case
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.integration_cases import (
    MANIFEST_VERSION,
    CaseDefinition,
    resolve_selectors,
)


def run_definitions(initial: NativeConfig) -> tuple[CaseDefinition, ...]:
    """Admit the selected recipes and execution owner before any run effects."""
    if initial.retained_review or not initial.selectors:
        message = "This configuration cannot authorize session execution"
        raise NativeError(message)
    if initial.execution_mode == "development" and (
        not initial.development_snapshot or not initial.development_mounts
    ):
        message = "Development execution requires a prepared coherent snapshot"
        raise NativeError(message)
    definitions = resolve_selectors(initial.selectors)
    if not initial.session_required and any(
        definition.applicable(initial.image_selection)
        and definition.adapter != "device-free-system"
        for definition in definitions
    ):
        message = "This configuration cannot authorize session execution"
        raise NativeError(message)
    return definitions


def run_serial(coordinator: CoordinationState) -> dict[str, object]:
    """Execute the manifest union serially with common admission and cleanup."""
    initial = coordinator.config
    definitions = run_definitions(initial=initial)
    if not isinstance(coordinator.artifacts, Artifacts):
        message = "Execution requires the private artifact owner"
        raise NativeError(message)
    coordinator.context = RunContext(
        coordinator.artifacts,
        {
            "run_id": coordinator.run_id,
            "image": initial.image,
            "build_id": initial.build_id,
            "selection": initial.image_selection.record(),
            "selectors": list(initial.selectors),
            "inventory": [case.record(initial.image_selection) for case in definitions],
            "target": initial.target,
            "target_kind": initial.target_kind,
            "target_identity": dict(initial.target_identity)
            if initial.target_identity is not None
            else None,
            "local_namespace": initial.local_namespace,
            "host_root": initial.host_root,
            "artifact_directory": str(coordinator.artifacts.path),
            "configuration": initial.context_record(),
            "mode": initial.execution_mode,
            "retention_snapshot": coordinator.retention_snapshot,
        },
    )
    retention_pass(coordinator=coordinator)
    rows: list[dict[str, object]] = []
    errors: list[dict[str, object]] = []
    for definition in definitions:
        if not definition.applicable(initial.image_selection):
            rows.append(
                {
                    "case_id": definition.id,
                    "name": definition.id,
                    "status": "inapplicable",
                }
            )
            continue
        if coordinator.interrupted or any(
            case.cleanup.get("status") != "passed" for case in coordinator.cases
        ):
            rows.append(
                {
                    "case_id": definition.id,
                    "name": definition.id,
                    "status": "not-run",
                }
            )
            continue
        if definition.adapter == "device-free-system":
            from batocera_gow.host.qualification.system import run_system_definition  # noqa: PLC0415 - the adapter borrows this coordinator without an import cycle.

            rows.append(run_system_definition(coordinator, definition, initial))
            retention_pass(coordinator=coordinator)
            continue
        if definition.adapter != "session":
            message = "Selected recipe requires the maintained explicit host adapter"
            raise NativeError(message)
        rows.append(
            run_session_definition(
                coordinator=coordinator, definition=definition, initial=initial
            )
        )
        retention_pass(coordinator=coordinator)
    coordinator.config = initial
    status = aggregate_status(rows)
    cleanup = all(case.cleanup.get("status") == "passed" for case in coordinator.cases)
    summary_names = list(
        dict.fromkeys(
            definition.legacy_name
            for definition in definitions
            if definition.adapter == "session"
        )
    )
    selected_case = (
        emulator_case(definitions[0].legacy_name)
        if len(definitions) == 1 and definitions[0].probe == "emulator"
        else None
    )
    summary: dict[str, object] = (
        assemble_report(
            coordinator=coordinator,
            names=summary_names,
            errors=[],
            selected_case=selected_case,
        )
        if summary_names
        else {"full_frontend_receiver_gate": False}
    )
    if len(definitions) == 1:
        recipe = definitions[0]
        summary.update(
            frontend_scope=recipe.frontend_scope,
            diagnostic_only=recipe.frontend_scope == "display",
            requested_mode={
                "width": recipe.width,
                "height": recipe.height,
                "refresh": recipe.refresh,
            },
            mrboom_display=recipe.display or initial.mrboom_display,
        )
        if recipe.frontend_scope == "display":
            summary["full_frontend_receiver_gate"] = False
    report: dict[str, object] = {
        **summary,
        "schema": 3,
        "manifest_version": MANIFEST_VERSION,
        "run_id": coordinator.run_id,
        "selectors": list(initial.selectors),
        "image": initial.image,
        "build_id": initial.build_id,
        **initial.image_selection.record(),
        "status": status,
        "cases": rows,
        "errors": errors,
        "cleanup_complete": cleanup,
        "evidence_complete": all(row.get("diagnostics") != "failed" for row in rows),
        "counts": outcome_counts(rows),
        "acceptance_complete": status == "passed",
        "full_regression_gate": status == "passed"
        and "all" in initial.selectors
        and initial.execution_mode == "packaged",
        "debug": initial.debug,
        "mode": initial.execution_mode,
        "development_snapshot": initial.development_snapshot,
        "packaged_acceptance": initial.execution_mode == "packaged"
        and status == "passed",
        "interruption": coordinator.interrupted,
    }
    try:
        publish_report(coordinator=coordinator, report=report, names=summary_names)
        coordinator.context.settled(
            text(report.get("status")),
            cleanup_complete=cleanup,
            keep_foreground=True,
        )
    except (NativeError, OSError, ValueError, TypeError) as error:
        report.update(
            status="failed",
            evidence_complete=False,
            acceptance_complete=False,
            full_regression_gate=False,
            publication_failure=failure_record("publish-report", error),
        )
    return report


def execute_session_case(
    coordinator: CoordinationState,
    case: NativeCase,
    definition: CaseDefinition,
    owned: Artifacts,
) -> None:
    """Retain requested inputs and original preflight failure semantics."""
    name = definition.legacy_name
    try:
        requested = selection_for(coordinator=coordinator, identifier=definition.id)
        if requested is not None:
            owned.put(
                name + "-requested-selection.json",
                json.dumps(requested, sort_keys=True).encode() + b"\n",
            )
        if definition.probe == "emulator":
            origin = coordinator.config.replay_origins.get(
                definition.id,
                {
                    "original_requested": requested,
                    "original_observed": None,
                    "comparison": (
                        "explicit-request-unobserved"
                        if requested is not None
                        else "additional-content"
                    ),
                },
            )
            owned.put(
                name + "-replay-origin.json",
                json.dumps(origin, sort_keys=True).encode() + b"\n",
            )
        execute_preflight(coordinator=coordinator)
        execute_case(coordinator=coordinator, case=case)
    except (
        NativeError,
        MediaError,
        OSError,
        ValueError,
        InterruptedError,
    ) as error:
        case.errors.append(str(error))
        case.original_failure = case.original_failure or failure_record(
            coordinator.phase, error
        )
        if not case.create_dispatched and case.pin is None:
            case.cleanup = {"status": "passed", "allocation": "not-started"}
        if isinstance(error, InterruptedError) or coordinator.phase == "preflight":
            coordinator.interrupted = str(error)
    if case.report is not None and case.report.get("status") == "passed":
        case.reached_stages.append("rendered")


def run_session_definition(
    coordinator: CoordinationState, definition: CaseDefinition, initial: NativeConfig
) -> dict[str, object]:
    """Give every independent recipe its own publisher and disposable state."""
    parent = coordinator.artifacts
    if not isinstance(parent, Artifacts):
        message = "Session execution requires an owned artifact publisher"
        raise NativeError(message)
    coordinator.active_definition = definition
    coordinator.config = replace(
        initial,
        selectors=(definition.id,),
        negative_control=definition.control,
        receiver_case=definition.id.removeprefix("receivers/")
        if definition.probe == "receivers"
        else None,
        frontend_scope=definition.frontend_scope,
        mrboom_display=definition.display or initial.mrboom_display,
        requested_mode=ProducerMode(
            width=definition.width,
            height=definition.height,
            refresh=definition.refresh,
        ),
    )
    if (
        coordinator.context is not None
        and "configuration" not in coordinator.context.state
    ):
        coordinator.context.state["configuration"] = initial.context_record()
        coordinator.context.commit()
    try:
        with Artifacts(
            parent.path, uuid.uuid4().hex, parent=parent, case_id=definition.id
        ) as owned:
            coordinator.artifacts = owned
            declaration = definition.record(initial.image_selection)
            owned.put(
                "case-context.json",
                json.dumps(
                    {
                        "case_id": definition.id,
                        "contract_version": definition.contract_version,
                        "declaration": declaration,
                        "image": initial.image,
                        "build_id": initial.build_id,
                        "debug": initial.debug,
                        "mode": initial.execution_mode,
                        "development_snapshot": initial.development_snapshot,
                        "selection": initial.image_selection.record(),
                    },
                    sort_keys=True,
                ).encode()
                + b"\n",
            )
            name = definition.legacy_name
            try:
                case = make_case(coordinator=coordinator, name=name)
            except (NativeError, MediaError, OSError, ValueError) as error:
                blocked = {
                    "case_id": definition.id,
                    "name": definition.id,
                    "image": initial.image,
                    "build_id": initial.build_id,
                    "selection": initial.image_selection.record(),
                    "debug": initial.debug,
                    "contract_version": definition.contract_version,
                    "declaration": declaration,
                    "status": "blocked" if isinstance(error, MediaError) else "failed",
                    "original_failure": failure_record("case-prerequisites", error),
                    "cleanup": {"status": "passed", "allocation": "not-started"},
                    "artifact_directory": owned.path.relative_to(
                        parent.path
                    ).as_posix(),
                    "reached_stages": ["preparation"],
                    "evidence": {"files": {"case-context.json": "case-context.json"}},
                }
                return reduce_case(
                    definition,
                    blocked,
                    selection=initial.image_selection,
                    directory=owned.path,
                )
            case.canonical_id = definition.id
            case.evidence_directory = owned.path
            case.reached_stages.append("preparation")
            coordinator.cases.append(case)
            execute_session_case(
                coordinator=coordinator, case=case, definition=definition, owned=owned
            )
            admit_session_pulse(coordinator=coordinator, case=case)
            admit_launcher_stage(case=case, owned=owned)
            observations = {
                "schema": 1,
                "case_id": definition.id,
                "resource_case_id": case.case_id,
                "token": case.token,
                "configuration": coordinator.config.context_record(),
                "payload": case.payload,
                "runner": case.runner,
                "pin": case.pin,
                "pulse_inspection": case.pulse_inspection,
                "pulse_absence": case.pulse_absence,
                "pulse_exits": case.pulse_exits,
                "container_id": case.container_id,
                "lobby_id": case.lobby_id,
                "isolation": case.isolation,
                "transport_binding": case.transport_binding,
                "transport_observation": case.transport_observation,
                "transport_consumers": case.transport_consumers,
                "transport_expected": case.transport_expected,
                "transport_checks": case.transport_checks,
                "keyboard_observation": case.keyboard_observation,
                "keyboard_binding": case.keyboard_binding,
                "stock_game_stop_receipt": case.stock_game_stop_receipt,
            }
            publish_artifact(
                coordinator=coordinator,
                name="case-observations.json",
                data=json.dumps(observations, sort_keys=True).encode() + b"\n",
            )
            row = case_rows(coordinator=coordinator, names=[name])[0]
            row.update(
                case_id=definition.id,
                name=definition.id,
                legacy_name=name,
                image=initial.image,
                build_id=initial.build_id,
                selection=initial.image_selection.record(),
                debug=initial.debug,
                contract_version=definition.contract_version,
                declaration=declaration,
                reached_stages=case.reached_stages,
                original_failure=case.original_failure,
                diagnostic_failures=case.diagnostic_failures,
                child_action_attempted=case.create_dispatched,
                artifact_directory=owned.path.relative_to(parent.path).as_posix(),
                behavior=(
                    "blocked"
                    if case.blocked_reason
                    or (
                        case.report is not None
                        and case.report.get("status") == "skipped-no-media"
                    )
                    else "passed"
                    if case.behavior_passed
                    else row["status"]
                ),
            )
            return reduce_session_case(
                coordinator=coordinator,
                case=case,
                definition=definition,
                owned=owned,
                row=row,
            )
    finally:
        coordinator.artifacts = parent
        coordinator.config = initial
