"""Session evidence bindings, summaries and independent failure publication."""

import json
from collections.abc import Mapping, Sequence

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.emergency import retain_emergency_failure
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import retention_file_pin
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.preparation.contracts import SessionState
from batocera_gow.host.native.reports.regression import outcome_counts
from batocera_gow.runtime.integration_cases import RECEIVER_CASES


def session_context(session: SessionState) -> RunContext:
    """Publish the initial session inventory before any preparation effect."""
    return RunContext(
        session.artifacts,
        {
            "run_id": session.artifacts.path.name,
            "case_directories": [],
            "image": session.config.image,
            "build_id": session.config.build_id,
            "selection": session.config.image_selection.record(),
            "selectors": list(session.config.selectors),
            "inventory": [
                case.record(session.config.image_selection)
                for case in session.definitions
            ],
            "target": session.config.target,
            "target_kind": session.config.target_kind,
            "target_identity": (
                dict(session.config.target_identity)
                if session.config.target_identity is not None
                else None
            ),
            "local_namespace": session.config.local_namespace,
            "artifact_directory": str(session.artifacts.path),
            "host_root": session.config.host_root,
            "configuration": session.config.context_record(),
            "mode": session.config.execution_mode,
        },
    )


def finish_after_error(session: SessionState, original: BaseException) -> None:
    """Keep the primary failure when final publication or cleanup also fails."""
    try:
        session.context.failed("foreground", original)
    except (NativeError, OSError, ValueError, TypeError) as secondary:
        original.add_note(
            "Foreground failure publication also failed: " + str(secondary),
        )
        try:
            retained = retain_emergency_failure(
                primary_failure=failure_record("foreground", original),
                publication_failure=failure_record("publication", secondary),
                original_run=session.artifacts.path,
                last_context=session.context.state,
                preparation=session.preparation,
            )
            session.emergency_contexts.append(retained)
            original.add_note("Independent private failure record: " + str(retained))
        except (NativeError, OSError, ValueError, TypeError) as error:
            original.add_note(
                "Independent private failure publication also failed: " + str(error),
            )
    try:
        session.finish()
    # The caller re-raises the primary after both failures have been retained.
    except BaseException as secondary:  # noqa: BLE001
        session.preparation["finalization_failure"] = failure_record(
            "finalize",
            secondary,
        )
        original.add_note("Native finalization also failed: " + str(secondary))
        try:
            retained = retain_emergency_failure(
                primary_failure=failure_record("foreground", original),
                publication_failure=failure_record("publication", secondary),
                original_run=session.artifacts.path,
                last_context=session.context.state,
                preparation=session.preparation,
            )
            session.emergency_contexts.append(retained)
            original.add_note("Independent private failure record: " + str(retained))
        except (NativeError, OSError, ValueError, TypeError) as error:
            original.add_note(
                "Independent private failure publication also failed: " + str(error),
            )


def record_case_publication(
    session: SessionState, *, owned: Artifacts, name: str, report: Mapping[str, object]
) -> None:
    """Bind the original case report or retain its publication refusal independently."""
    path = (owned.path / "report.json").relative_to(session.artifacts.path).as_posix()
    if report.get("publication_failure") is None:
        session.report_evidence[name] = session.artifacts.published_binding(path)
        return
    row = record(sequence(report["cases"])[0])
    publication = record(report["publication_failure"])
    primary = row.get("original_failure")
    try:
        owned.put(
            "case-publication-failure.json",
            json.dumps(
                {"original_failure": primary, "publication_failure": publication},
                sort_keys=True,
            ).encode()
            + b"\n",
        )
    except (NativeError, OSError, ValueError, TypeError) as secondary:
        retained = retain_emergency_failure(
            primary_failure=record(primary)
            if isinstance(primary, dict)
            else publication,
            publication_failure=failure_record("publish-case-failure", secondary),
            original_run=owned.path,
            last_context={
                "case_id": name,
                "original_publication_failure": publication,
            },
            preparation={},
        )
        session.emergency_contexts.append(retained)


def summaries(
    session: SessionState, rows: Sequence[dict[str, object]]
) -> dict[str, object]:
    """Retain machine-proof summaries without promoting pending visual review."""
    selected = {str(row.get("case_id")) for row in rows}
    reports = [
        report
        for identifier, report in session.reports.items()
        if identifier in selected
    ]
    receiver_rows = [
        record(value)
        for report in reports
        for value in sequence(report.get("receiver_checks", []))
    ]
    receiver_checks = [
        {
            "name": name,
            "status": "passed"
            if any(
                row.get("name") == name and row.get("status") == "passed"
                for row in receiver_rows
            )
            else "not-run",
        }
        for name in RECEIVER_CASES
    ]
    transport = session.reports.get("transport/lifecycle", {})
    transport_checks = (
        [
            {
                "name": record(value).get("name"),
                "status": record(value).get("status"),
            }
            for value in sequence(transport.get("native_transport_checks", []))
        ]
        if "transport/lifecycle" in selected
        else []
    )
    frontend = any(
        row.get("case_id") == "frontend/full"
        and row.get("behavior") == "passed"
        and row.get("diagnostics") == "passed"
        and record(row.get("cleanup")).get("status") == "passed"
        for row in rows
    )
    return {
        "counts": outcome_counts(rows),
        "receiver_checks": receiver_checks,
        "native_transport_checks": transport_checks,
        "full_frontend_receiver_gate": frontend
        and all(row["status"] == "passed" for row in receiver_checks)
        and bool(transport_checks)
        and all(row.get("status") == "passed" for row in transport_checks),
    }


def bound_reports_intact(session: SessionState) -> bool:
    """Admit all original case report pins before aggregate publication."""
    for identifier, value in session.report_evidence.items():
        try:
            binding = record(value)
            current = retention_file_pin(
                session.artifacts.path, text(binding.get("path")), exact_change=True
            )
        except (NativeError, OSError, ValueError) as error:
            failure = error
        else:
            if current == binding.get("pin"):
                continue
            failure = NativeError("Original session case report changed")
        session.preparation["case_origin_failure"] = failure_record(
            "admit-session-case-report", failure, {"case_id": identifier}
        )
        return False
    return True


def retain_finalization_failure(session: SessionState, original: BaseException) -> None:
    """Keep a publication refusal even when the normal context cannot be written."""
    operation = "publish-session-report"
    publication_failure: dict[str, object] | None
    try:
        session.context.failed(operation, original)
    except (NativeError, OSError, ValueError, TypeError) as secondary:
        original.add_note("Session failure checkpoint also failed: " + str(secondary))
        publication_failure = failure_record("publish-failure-checkpoint", secondary)
    else:
        publication_failure = None
    try:
        retained = retain_emergency_failure(
            primary_failure=failure_record(operation, original),
            publication_failure=publication_failure,
            original_run=session.artifacts.path,
            last_context=session.context.state,
            preparation=session.preparation,
        )
        session.emergency_contexts.append(retained)
        original.add_note("Independent private failure record: " + str(retained))
    except (NativeError, OSError, ValueError, TypeError) as secondary:
        original.add_note(
            "Independent private failure publication also failed: " + str(secondary)
        )
