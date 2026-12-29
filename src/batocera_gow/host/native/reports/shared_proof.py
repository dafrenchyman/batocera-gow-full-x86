"""Admit original shared-run ownership and preservation without executing effects."""

import json
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.pulse_preservation import service_preservation
from batocera_gow.host.native.reports.retired import admitted_shared_proof
from batocera_gow.host.native.reports.saved_context import (
    compatible_context,
    saved_context,
)
from batocera_gow.host.native.reports.saved_contracts import (
    SavedReader,
    is_session_report,
    same_facts,
)
from batocera_gow.host.native.reports.saved_origins import read_bound_case_report
from batocera_gow.runtime.integration_cases import get_case


def validate_shared_parent(
    *,
    path: Path,
    report: dict[str, object],
    context: dict[str, object],
    validation: SavedReader,
    parents: frozenset[Path],
) -> None:
    """Follow the shared-parent DFS and verify its whole-case ownership bindings."""
    parent = context.get("shared_run_report")
    if parent is None:
        return
    parent_path = Path(text(parent))
    if not parent_path.is_absolute() or ".." in parent_path.parts:
        message = "Shared parent must identify its explicit original report"
        raise NativeError(message)
    validation.shared(parent_path, parents=parents)
    parent_report = validation.read(parent_path)
    if (
        parent_report.get("image") != report.get("image")
        or parent_report.get("build_id") != report.get("build_id")
        or not same_facts(
            compatible_context(
                saved_context(parent_path), session=is_session_report(parent_report)
            ),
            compatible_context(context, session=is_session_report(report)),
        )
    ):
        message = "Saved shared-run image/build/target context differs"
        raise NativeError(message)
    bindings = record(parent_report.get("report_evidence"))
    expected_original = report
    if (
        report.get("review_origin") is not None
        or report.get("original_report_path") == "original-report.json"
    ):
        expected_original = record(
            json.loads(read_private_artifact(path.parent / "original-report.json"))
        )
    identifiers = [
        text(record(row).get("case_id")) for row in sequence(report.get("cases"))
    ]
    for identifier in identifiers:
        _, retained = read_bound_case_report(
            root=parent_path.parent,
            binding=record(bindings.get(identifier)),
            case_id=identifier,
            read_current=validation.read,
        )
        if not (
            same_facts(retained, expected_original) or same_facts(retained, report)
        ):
            message = "Saved shared-run binding does not own this complete case"
            raise NativeError(message)
    if not identifiers:
        message = "Saved shared-run binding has no original case"
        raise NativeError(message)


def _case_local_failures(
    report: Mapping[str, object], context: Mapping[str, object]
) -> list[object]:
    """Recognize failed case evidence without substituting for shared proof."""
    failures: list[object] = []
    for value in sequence(report.get("cases")):
        row = record(value)
        failures.append(row.get("original_failure"))
        cleanup = row.get("cleanup")
        if (
            row.get("status") == "failed"
            and isinstance(cleanup, dict)
            and cleanup.get("status") == "passed"
        ):
            # A failed read-only collection after the scenario does not
            # invalidate independently proven shared-resource cleanup.
            failures.extend(
                value
                for value in sequence(row.get("diagnostic_failures", []))
                if _cleanup_collection_failure(record(value), row, context)
            )
    return failures


def _cleanup_collection_failure(
    failure: dict[str, object],
    row: dict[str, object],
    context: Mapping[str, object],
) -> bool:
    """Join late collection to the case's original read-only operation."""
    operands = failure.get("operands")
    if failure.get("operation") != "collect" or not isinstance(operands, dict):
        return False
    stage = text(row.get("legacy_name")) + ":cleanup"
    return any(
        operation.get("operation") == "collect"
        and operation.get("case_id") == row.get("case_id")
        and operation.get("stage") == stage
        and same_facts(operation.get("started"), operands.get("started"))
        and same_facts(operation.get("deadline"), operands.get("deadline"))
        for value in sequence(context.get("operations"))
        if (operation := record(value)).get("status") == "entered"
    )


def shared_proof(
    path: Path,
    report: dict[str, object],
    *,
    validation: SavedReader,
    parents: frozenset[Path],
) -> list[dict[str, object]]:
    """Recompute original health; annotations never create missing operands."""
    context = saved_context(path)
    retired = admitted_shared_proof(path=path, report=report, context=context)
    if retired is not None:
        return retired
    validate_shared_parent(
        path=path,
        report=report,
        context=context,
        validation=validation,
        parents=parents,
    )
    if any(
        report.get(key)
        for key in (
            "session_error",
            "interruption",
            "publication_failure",
            "publication_error",
            "errors",
        )
    ):
        message = "Saved shared-run failure is unresolved"
        raise NativeError(message)
    if report.get("preservation_assessments"):
        message = "Saved assessment annotations are not original preservation proof"
        raise NativeError(message)
    case_failures = validation.session_failures.get(path)
    if case_failures is None:
        case_failures = _case_local_failures(report, context)
    failures = [
        context.get("original_failure"),
        *sequence(context.get("secondary_failures", [])),
    ]
    if any(
        failure is not None and failure not in case_failures for failure in failures
    ):
        message = "Saved shared ownership or prerequisite failure is unresolved"
        raise NativeError(message)
    if is_session_report(report):
        if record(report.get("preparation")).get("status") != "passed":
            message = "Saved shared image preparation is unresolved"
            raise NativeError(message)
        return []
    definitions = [
        get_case(text(record(row).get("case_id")))
        for row in sequence(report.get("cases"))
        if record(row).get("status") in ("passed", "visual review pending")
    ]
    if not any(definition.adapter == "session" for definition in definitions):
        return []
    return service_preservation(path, report)
