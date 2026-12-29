"""Canonical case execution and paired selected-media evidence."""

import json
import uuid
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.preparation.contracts import SessionState
from batocera_gow.host.native.preparation.publication import record_case_publication
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.runtime.integration_cases import CaseDefinition, get_case


def run_coordinator_case(
    session: SessionState,
    definition: CaseDefinition,
) -> dict[str, object]:
    """Run one canonical case while retaining cleanup and selected-media barriers."""
    name = definition.id
    private_selection = session.config.case_selections.get(
        definition.id,
        session.config.selection,
    )
    if (
        definition.legacy_name in ("psx-duckstation", "psx-duckstation-vulkan")
        and private_selection is None
    ):
        private_selection = next(
            (
                selected
                for identifier, selected in session.config.case_selections.items()
                if get_case(identifier).legacy_name
                in ("psx-duckstation", "psx-duckstation-vulkan")
            ),
            next(iter(session.psx_selections.values()), None),
        )
    device_free = definition.adapter == "device-free-system"
    config = replace(
        session.config,
        selectors=(name,),
        selection=None if device_free else private_selection,
        case_selections={} if device_free else session.config.case_selections,
        qualified_inputs={} if device_free else session.config.qualified_inputs,
        replay_origins={} if device_free else session.config.replay_origins,
        session_required=not device_free,
    )
    run_id = uuid.uuid4().hex
    session.context.entered(
        "case",
        stage="preparation",
        case_id=name,
        facts={"artifact_directory": run_id},
    )
    directories = sequence(session.context.state.get("case_directories", []))
    directories.append(run_id)
    session.context.state["case_directories"] = directories
    session.context.commit()
    report: dict[str, object]
    with Artifacts(
        session.artifacts.path,
        run_id,
        parent=session.artifacts,
        case_id=name,
    ) as owned:
        session.running = True
        try:
            coordinator = session.coordinator(
                config=config,
                artifacts=owned,
                run_id=run_id,
            )
            coordinator.invocation_deadline = session.invocation_deadline
            coordinator.retention_snapshot = (
                record(session.context.state["retention_snapshot"])
                if isinstance(session.context.state.get("retention_snapshot"), dict)
                else None
            )
            report = coordinator.run()
            if report.get("cleanup_complete") is not True:
                session.retain_reservation = True
                session.blocked = "Native cleanup or isolation barrier unresolved"
            elif report.get("interruption"):
                session.blocked = "Native control interrupted after cleanup"
            record_case_publication(session, owned=owned, name=name, report=report)
            try:
                retain_psx_selection(
                    session,
                    identifier=definition.id,
                    report=report,
                    directory=owned.path,
                )
            except (NativeError, OSError, ValueError) as error:
                session.blocked = (
                    "Selected media evidence is inconsistent or unavailable"
                )
                try:
                    session.context.failed("retain-selected-media", error)
                except (NativeError, OSError, ValueError) as secondary:
                    error.add_note(
                        "Selection failure checkpoint also failed: " + str(secondary),
                    )
                report = {
                    **report,
                    "status": "failed",
                    "acceptance_complete": False,
                    "full_regression_gate": False,
                    "evidence_complete": False,
                    "selection_failure": failure_record(
                        "retain-selected-media",
                        error,
                    ),
                }
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            session.blocked = "Native case settlement is unknown"
            session.context.failed("case", error)
            report = {
                "status": "failed",
                "cleanup_complete": False,
                "evidence_complete": False,
                "cases": [
                    {
                        "case_id": name,
                        "name": name,
                        "status": "failed",
                        "behavior": "failed",
                        "diagnostics": "failed",
                        "cleanup": {"status": "incomplete"},
                        "original_failure": failure_record("case", error),
                        "artifact_directory": run_id,
                    }
                ],
            }
        finally:
            session.running = False
    session.context.completed("case")
    return report


def require_prepared_cases(
    session: SessionState, definitions: Sequence[CaseDefinition]
) -> None:
    """Refuse applicable cases outside the prepared scope and service route."""
    for definition in definitions:
        if not definition.applicable(session.config.image_selection):
            continue
        if not session.session_required and definition.adapter != "device-free-system":
            message = "Device-free preparation requires an explicit system adapter"
            raise NativeError(message)
        if definition.id not in session.applicable:
            message = (
                "Integration case was not selected for preparation: " + definition.id
            )
            raise NativeError(message)


def retain_psx_selection(
    session: SessionState, identifier: str, report: dict[str, object], directory: Path
) -> None:
    """Bind independently executed renderers to the same private disc record."""
    definition = get_case(identifier)
    name = definition.legacy_name
    if name not in ("psx-duckstation", "psx-duckstation-vulkan"):
        return
    rows = [record(row) for row in sequence(report.get("cases"))]
    matches = [
        row for row in rows if row.get("case_id", row.get("name")) == definition.id
    ]
    if len(matches) != 1:
        msg = "Paired selected-media origin is ambiguous"
        raise NativeError(msg)
    row = matches[0]
    relative = Path(text(row.get("artifact_directory")))
    if not relative.parts or relative.is_absolute() or ".." in relative.parts:
        msg = "Selected-media evidence escapes its owned case"
        raise NativeError(msg)
    path = directory / relative / (name + "-selection.json")
    if not path.exists() and not path.is_symlink():
        # The first case may have failed before even preparing a selection.
        # This absence is not evidence of observed media consumption.
        return
    context = record(
        json.loads(read_private_artifact(directory / relative / "case-context.json"))
    )
    if (
        context.get("case_id") != definition.id
        or context.get("image") != session.config.image
        or row.get("legacy_name", name) != name
    ):
        msg = "Paired selected-media case context differs"
        raise NativeError(msg)
    selected = read_reproduction_record(path)
    if selected.get("schema") != 1 or selected.get("system") != "psx":
        msg = "Paired selected-media schema or system differs"
        raise NativeError(msg)
    session.psx_selections[definition.id] = selected
    check_psx_selections(session)
    if session.blocked:
        raise NativeError(session.blocked)


def check_psx_selections(session: SessionState) -> None:
    """Refuse aggregate acceptance if renderer observations name different media."""
    selections = list(session.psx_selections.values())
    if selections and any(value != selections[0] for value in selections[1:]):
        session.blocked = "DuckStation renderers used different selected media"
