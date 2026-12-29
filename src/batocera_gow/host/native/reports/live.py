"""Assemble native outcome, coverage and qualification publication."""

import json
from dataclasses import asdict

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.admission import admit_report
from batocera_gow.host.native.reports.coverage import advertised_coverage
from batocera_gow.host.native.reports.limits import LIMITS
from batocera_gow.host.native.reports.matrix_contracts import NO_MEDIA, visual_cases
from batocera_gow.host.native.reports.projection import private_probe_evidence, sanitize
from batocera_gow.host.native.reports.qualification_identity import case_identity
from batocera_gow.host.native.reports.regression import (
    aggregate_regression,
    outcome_counts,
)
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native.validation.qualification import qualification_observations
from batocera_gow.host.qualification.signatures import (
    NativeObservations,
    Qualification,
    evaluate_qualification,
)
from batocera_gow.runtime.diagnostics.input.transport.contracts import TRANSPORT_CASES
from batocera_gow.runtime.emulators.media.catalog import EmulatorCase
from batocera_gow.runtime.integration_cases import RECEIVER_CASES, get_case

FRONTEND_RECEIVER_CASES = ("frontend", "receivers")


def transport_dispositions(case: NativeCase | None) -> list[dict[str, object]]:
    """Separate absent phases from reported but independently unqualified facts."""
    if case is not None and case.transport_checks:
        return case.transport_checks
    reported: dict[str, dict[str, object]] = {}
    proofs: dict[str, object] = {}
    if case is not None:
        proofs["consumer"] = case.transport_consumers
        if case.transport_observation is not None:
            proofs["root"] = case.transport_observation.get("receipt")
    for plane, value in proofs.items():
        if not isinstance(value, dict):
            continue
        rows = record(value).get("cases")
        if not isinstance(rows, list):
            continue
        for item in rows:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                row = record(item)
                reported.setdefault(text(row["name"]), {})[plane] = row.get("status")
    return [
        {
            "name": name,
            "status": "failed" if name in reported else "not-run",
            "consumer_reported": reported.get(name, {}).get("consumer"),
            "root_reported": reported.get(name, {}).get("root"),
            "reason": "Independent root/consumer reduction incomplete"
            if name in reported
            else "No phase receipt",
        }
        for name in TRANSPORT_CASES
    ]


def case_rows(
    coordinator: CoordinationState, names: list[str]
) -> list[dict[str, object]]:
    """Keep behavior, capture, cleanup and ownership dispositions separate."""
    rows: list[dict[str, object]] = []
    for name in names:
        case = next((c for c in reversed(coordinator.cases) if c.name == name), None)
        if case is None:
            rows.append(
                {
                    "name": name,
                    "status": "not-run",
                    "reason": coordinator.interrupted
                    or "Prerequisite or previous cleanup barrier failed",
                }
            )
        else:
            rows.append(
                {
                    "name": name,
                    "status": "interrupted"
                    if case.interruption
                    else "failed"
                    if case.errors or case.report is None
                    else "skipped-no-media"
                    if case.report is not None
                    and case.report.get("status") == "skipped-no-media"
                    else "passed",
                    "reason": NO_MEDIA
                    if case.report is not None
                    and case.report.get("status") == "skipped-no-media"
                    else case.interruption
                    or "; ".join(case.errors)
                    or "Validated requested assertions",
                    "errors": case.errors,
                    "startup_observations": case.startup_observations,
                    "startup_observations_truncated": (
                        case.startup_observations_truncated
                    ),
                    "isolation": case.isolation,
                    "captures": case.captures,
                    "visual_acceptance": (
                        "unreviewed"
                        if name in visual_cases(coordinator.config.image_selection)
                        else "not-required"
                    ),
                    "evidence": {
                        "transfer_status": "retained" if case.captures else "missing",
                        "assertions_validated": not case.errors
                        and case.report is not None,
                        "files": case.captures,
                    },
                    "cleanup": case.cleanup,
                    "report": (
                        private_probe_evidence(case.report)
                        if case.report is not None
                        and case.name not in ("frontend", "receivers")
                        else case.report
                    ),
                    "native_transport": {
                        "binding": sanitize(case.transport_binding),
                        "root": sanitize(case.transport_observation),
                        "consumers": sanitize(case.transport_consumers),
                        "expected": sanitize(case.transport_expected),
                        "checks": case.transport_checks,
                    }
                    if name == "receivers"
                    else None,
                }
            )
            rows[-1]["ownership"] = case_ownership(case=case)
    return rows


def case_ownership(case: NativeCase) -> dict[str, object]:
    """Describe observed allocation and independent startup ownership."""
    return {
        "case_id": case.case_id,
        "state_identity": case.pin,
        "create_dispatched": case.create_dispatched,
        "startup_resolved": case.startup_resolved,
        "lobby_id": case.lobby_id,
        "container_id": case.container_id,
    }


def assemble_report(
    coordinator: CoordinationState,
    names: list[str],
    errors: list[str],
    selected_case: EmulatorCase | None,
) -> dict[str, object]:
    """Assemble maintained gates without inflating skips or smoke subsets."""
    rows = case_rows(coordinator=coordinator, names=names)
    passed = (
        not errors
        and not coordinator.interrupted
        and len(coordinator.cases) == len(names)
        and all(
            not c.errors
            and c.report is not None
            and c.cleanup.get("status") == "passed"
            for c in coordinator.cases
        )
    )
    report: dict[str, object] = {
        "schema": 1,
        "run_id": coordinator.run_id,
        "selectors": list(coordinator.config.selectors),
        "status": "passed" if passed else "failed",
        "diagnostic_only": coordinator.config.frontend_scope == "display",
        "image": coordinator.config.image,
        "source": coordinator.config.source,
        "stock_sha256": coordinator.config.stock_sha256,
        "render_node": coordinator.config.render_node,
        "video_caps": coordinator.config.video_caps,
        "requested_mode": {
            "width": coordinator.config.requested_mode.width,
            "height": coordinator.config.requested_mode.height,
            "refresh": coordinator.config.requested_mode.refresh,
        },
        "mrboom_display": coordinator.config.mrboom_display,
        **coordinator.config.image_selection.record(),
        "build_id": coordinator.config.build_id,
        "frontend_scope": coordinator.config.frontend_scope,
        "frontend_keyboard": (
            "not-run"
            if coordinator.config.frontend_scope == "display"
            else "required-for-stock-labwc-frontend"
        ),
        "service_health": coordinator.service_health,
        "service_health_observations": list(coordinator.service_health_observations),
        "budgets_seconds": coordinator.config.budgets.as_dict(),
        "phase": coordinator.phase,
        "timings": coordinator.timings,
        "errors": errors,
        "interruption": coordinator.interrupted,
        "cases": rows,
        "required_receiver_checks": list(RECEIVER_CASES),
        "required_native_transport_checks": list(TRANSPORT_CASES),
        "limits": LIMITS,
        "emulator_exit_coverage": (
            selected_case.label + " native Guide+Start observed exit"
            if selected_case is not None
            and passed
            and any(row.get("status") == "passed" for row in rows)
            else "No emulator exit coverage"
        ),
        "preflight": {
            k: v for k, v in coordinator.preflight.items() if k != "snapshot"
        },
    }
    report["full_frontend_receiver_gate"] = (
        all(
            row.get("status") == "passed"
            for row in rows
            if row["name"] in ("frontend", "receivers")
        )
        and sum(row["name"] in FRONTEND_RECEIVER_CASES for row in rows)
        == len(FRONTEND_RECEIVER_CASES)
        and not errors
        and not coordinator.interrupted
    )
    report["counts"] = outcome_counts(rows)
    receiver = next(
        (case for case in coordinator.cases if case.name == "receivers"), None
    )
    observed_rows = (
        [record(v) for v in sequence(receiver.report.get("cases"))]
        if receiver is not None
        and receiver.report is not None
        and isinstance(receiver.report.get("cases"), list)
        else []
    )
    report["receiver_checks"] = [
        next(
            (row for row in observed_rows if row.get("name") == name),
            {"name": name, "status": "not-run"},
        )
        for name in RECEIVER_CASES
    ]
    report["native_transport_checks"] = transport_dispositions(case=receiver)
    evidence_complete = not errors and all(
        not case.errors and case.report is not None for case in coordinator.cases
    )
    cleanup_complete = all(
        case.cleanup.get("status") == "passed" for case in coordinator.cases
    ) and (
        coordinator.parent_input is None
        or coordinator.parent_input.get("cleanup_complete") is True
    )
    report["full_frontend_receiver_gate"] = bool(
        report["full_frontend_receiver_gate"] and evidence_complete and cleanup_complete
    )
    report["evidence_complete"] = evidence_complete
    report["cleanup_complete"] = cleanup_complete
    report["catalog_id"] = coordinator.config.catalog.catalog_id
    report["layout"] = "src/batocera_gow"
    if coordinator.parent_input is not None:
        report["parent_input"] = coordinator.parent_input
        report["parent_input_evidence"] = coordinator.parent_input_evidence
    report["full_regression_gate"] = False
    if "all" in coordinator.config.selectors:
        report.update(
            aggregate_regression(
                rows,
                [record(value) for value in sequence(report["receiver_checks"])],
                evidence_complete=evidence_complete,
                cleanup_complete=cleanup_complete,
                interrupted=coordinator.interrupted is not None,
                selection=coordinator.config.image_selection,
                parent_input=coordinator.parent_input,
                image=coordinator.config.image,
                build_id=coordinator.config.build_id,
            )
        )
    visual_selected = any(
        case.name in visual_cases(coordinator.config.image_selection)
        for case in coordinator.cases
    )
    report["visual_acceptance"] = "unreviewed" if visual_selected else "not-required"
    report["acceptance_complete"] = (
        passed and evidence_complete and cleanup_complete and not visual_selected
    )
    if visual_selected:
        report["full_regression_gate"] = False
    if coordinator.config.frontend_scope == "display":
        report["full_frontend_receiver_gate"] = False
        report["full_regression_gate"] = False
    if len(names) > 1:
        exit_cases = [
            case.name
            for case in coordinator.cases
            if case.name not in ("frontend", "receivers")
            and not case.errors
            and case.report is not None
            and case.report.get("status") == "passed"
            and case.cleanup.get("status") == "passed"
        ]
        report["emulator_exit_cases"] = exit_cases
        report["emulator_exit_coverage"] = (
            "Native Guide+Start observed exit: " + ", ".join(exit_cases)
            if exit_cases
            else "No emulator exit coverage"
        )
    report["assertions"] = {
        "frontend": {
            "expected": "Normal frontend visible and final native transport ready",
            "observed": next(
                (row["status"] for row in rows if row["name"] == "frontend"),
                "not-run",
            ),
        },
        "receivers": {
            "expected": list(RECEIVER_CASES),
            "observed": report["receiver_checks"],
        },
        "native_transport": {
            "expected": report["required_native_transport_checks"],
            "observed": report["native_transport_checks"],
        },
        "emulator": {
            "expected": "stock-native-observed-exit-v3",
            "requires": [
                "stock launch and rendered output",
                "same live pinned emulator",
                "native Guide+Start press/release",
                "pinned emulator ended",
                "stock launcher code zero",
                "applicable native-device consumption",
                "stock integrity",
                "retained authenticated evidence",
                "owned cleanup",
            ],
            "observed": [
                {
                    "case": row["name"],
                    "status": row["status"],
                    "reason": row.get("reason"),
                }
                for row in rows
                if row["name"] not in ("frontend", "receivers")
            ],
        },
    }
    return report


def case_qualifications(
    coordinator: CoordinationState, report: dict[str, object]
) -> dict[str, tuple[Qualification, NativeObservations]]:
    """Revalidate complete native success before publishing reusable proof."""
    qualifications: dict[str, tuple[Qualification, NativeObservations]] = {}
    if report.get("cleanup_complete") is True and not coordinator.interrupted:
        for case in coordinator.cases:
            rows = [
                record(value)
                for value in sequence(report.get("cases"))
                if record(value).get("case_id") == case.canonical_id
            ]
            if len(rows) != 1 or rows[0].get("status") != "passed":
                continue
            definition = get_case(text(case.canonical_id))
            if (
                definition.adapter != "session"
                or definition.control != "none"
                or "@" in definition.id
            ):
                continue
            if sum(other.name == case.name for other in coordinator.cases) != 1:
                continue
            if (
                case.name in ("frontend", "receivers")
                or case.name in visual_cases(coordinator.config.image_selection)
                or record(case.report).get("status") != "passed"
            ):
                continue
            admit_report(
                case=case,
                settings=coordinator.config,
                directory=coordinator.artifacts.path,
            )
            observations = qualification_observations(case)
            identity = case_identity(
                case.name,
                record(case.report),
                coordinator.config.image,
                selection=coordinator.config.image_selection,
                build_id=coordinator.config.build_id,
            )
            qualified = evaluate_qualification(
                identity,
                Qualification("unqualified", None),
                observations,
                use_authorized=True,
                distributed=False,
                distribution_cleared=False,
            )
            if qualified.status != "qualified":
                msg = "Validated native case could not qualify"
                raise NativeError(msg)
            qualifications[case.name] = (qualified, observations)
    return qualifications


def publish_report(
    coordinator: CoordinationState, report: dict[str, object], names: list[str]
) -> None:
    """Publish image-bound proof; downgrade every gate if publication fails."""
    try:
        qualifications = case_qualifications(coordinator=coordinator, report=report)
        if len(names) > 1:
            report["coverage"] = advertised_coverage(
                tuple(qualifications),
                tuple(name for name in names if name not in ("frontend", "receivers")),
                project_root=coordinator.config.project_root,
                selection=coordinator.config.image_selection,
            )
        report_bytes = json.dumps(report, indent=2, sort_keys=True).encode() + b"\n"
        for name, (qualified, observations) in qualifications.items():
            coordinator.artifacts.put(
                name + "-qualification.json",
                json.dumps(
                    {
                        "schema": 1,
                        "report": "report.json",
                        "qualification": asdict(qualified),
                        "observations": asdict(observations),
                        "limits": list(LIMITS),
                    },
                    indent=2,
                    sort_keys=True,
                ).encode()
                + b"\n",
            )
        coordinator.artifacts.put("report.json", report_bytes)
    except (NativeError, OSError, ValueError, TypeError) as error:
        report["status"] = "failed"
        report["full_regression_gate"] = False
        report["full_frontend_receiver_gate"] = False
        report["evidence_complete"] = False
        report["publication_error"] = str(error)
        report["publication_failure"] = failure_record("publish-report", error)
        if len(names) > 1:
            report["coverage"] = advertised_coverage(
                (),
                tuple(name for name in names if name not in ("frontend", "receivers")),
                project_root=coordinator.config.project_root,
                selection=coordinator.config.image_selection,
            )
        raise
