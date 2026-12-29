"""Admit only unchanged approvals from completed original retirement receipts."""

from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.retirement_records import (
    read_retirement_receipt,
    retention_equivalent,
)
from batocera_gow.runtime.integration_cases import CaseDefinition
from batocera_gow.runtime.selection import ImageSelection

_MAX_CASE_ORIGIN_DEPTH = 16
_REPORT_SCHEMA = 3
_CONTEXT_SCHEMA = 2


class DiagnosticEvidenceExpiredError(NativeError):
    """Intentional expiry is not lost evidence, pending review or approval."""


def admit_retired_report(
    path: Path, report: Mapping[str, object], context: Mapping[str, object]
) -> dict[str, object] | None:
    """Admit only an already established, unchanged, reviewed exact-image result.

    None means no receipt exists. Expired, partial, unknown and contradictory
    receipts raise NativeError rather than masquerading as unavailable captures.
    """
    value = read_retirement_receipt(path.parent)
    if value is None:
        return None
    if value.get("reason") != "reviewed-success":
        message = "Diagnostic evidence explicitly expired without completed review"
        raise DiagnosticEvidenceExpiredError(message)
    if (
        value.get("report_name") != path.name
        or not retention_equivalent(value.get("report"), dict(report))
        or not retention_equivalent(value.get("context"), dict(context))
        or report.get("schema") != _REPORT_SCHEMA
        or type(report.get("schema")) is not int
        or context.get("schema") != _CONTEXT_SCHEMA
        or type(context.get("schema")) is not int
        or report.get("status") != "passed"
        or context.get("status") != "passed"
        or report.get("acceptance_complete") is not True
        or report.get("cleanup_complete") is not True
        or context.get("cleanup_complete") is not True
        or report.get("image") != context.get("image")
        or report.get("build_id") != context.get("build_id")
        or report.get("mode") != "packaged"
        or context.get("mode") != "packaged"
    ):
        message = "Retired diagnostic prior approval differs from exact report/context"
        raise NativeError(message)
    return record(value.get("report"))


def admitted_shared_proof(
    path: Path,
    report: Mapping[str, object],
    context: Mapping[str, object],
) -> list[dict[str, object]] | None:
    """Return previously validated health assessments for the exact prior run."""
    if admit_retired_report(path, report, context) is None:
        return None
    value = read_retirement_receipt(path.parent)
    if value is None:
        message = "Diagnostic retirement changed during admission"
        raise NativeError(message)
    return [record(item) for item in sequence(value.get("preservation_assessments"))]


def admit_retired_case(
    directory: Path,
    row: Mapping[str, object],
    *,
    definition: CaseDefinition,
    selection: ImageSelection,
) -> dict[str, object] | None:
    """Retain a whole approved case, never construct a new accepted lifecycle."""
    current = directory.absolute()
    for _depth in range(_MAX_CASE_ORIGIN_DEPTH):
        value = read_retirement_receipt(current)
        if value is not None:
            if value.get("reason") != "reviewed-success":
                message = (
                    "Diagnostic evidence explicitly expired without completed review"
                )
                raise DiagnosticEvidenceExpiredError(message)
            for offered in sequence(value.get("cases")):
                candidate = record(offered)
                if candidate.get("directory") != str(directory.absolute()):
                    continue
                if (
                    not retention_equivalent(candidate.get("row"), dict(row))
                    or not retention_equivalent(
                        candidate.get("definition"), definition.record(selection)
                    )
                    or row.get("status") != "passed"
                    or row.get("behavior") != "passed"
                    or row.get("diagnostics") != "passed"
                    or (
                        definition.review(selection)
                        and row.get("visual_acceptance") != "accepted"
                    )
                ):
                    message = "Retired diagnostic case cannot establish a new approval"
                    raise NativeError(message)
                return record(candidate.get("row"))
            message = "Retired diagnostic receipt has no complete original case"
            raise NativeError(message)
        if current.parent == current:
            break
        current = current.parent
    return None


def refuse_new_review(directory: Path) -> None:
    """Refuse any new review after intentional retirement or expiry."""
    for current in (directory.absolute(), *directory.absolute().parents):
        if read_retirement_receipt(current) is not None:
            message = "Retired captures cannot support a new content review"
            raise NativeError(message)
