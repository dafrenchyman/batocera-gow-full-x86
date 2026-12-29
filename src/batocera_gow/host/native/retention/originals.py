"""Admit original complete selections before carrying forward retirement proof."""

from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.reports.retirement_records import retention_member_path
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.reports.saved_origins import (
    bound_case_row,
    read_bound_case_report,
)
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import ImageSelection


def _original_report_path(
    directory: Path, *, context: Mapping[str, object], report_path: Path | None
) -> Path | None:
    if report_path is None and context.get("status") == "passed":
        reports = [
            directory / name
            for name in ("report.json", "session-report.json")
            if (directory / name).exists()
        ]
        if len(reports) != 1:
            message = "Successful diagnostic owner has no exact original report"
            raise NativeError(message)
        report_path = reports[0]
    if report_path is None:
        return None
    if report_path.parent.absolute() != directory:
        message = "Retirement report must belong to its registered owner"
        raise NativeError(message)
    return report_path


def admit_original_report(
    directory: Path,
    *,
    context: Mapping[str, object],
    report_path: Path | None = None,
) -> tuple[
    Path | None,
    dict[str, object] | None,
    list[dict[str, object]],
    list[dict[str, object]],
]:
    """Use current read-only saved admission for the complete original selection."""
    report_path = _original_report_path(
        directory, context=context, report_path=report_path
    )
    # A development pass has no packaged approval to carry forward. Its
    # originals can still expire under the same age and non-use guards.
    if context.get("mode") == "development":
        return report_path, None, [], []
    if report_path is None:
        return None, None, [], []

    report = validate_saved_run(report_path)
    assessments: list[dict[str, object]] = []
    if report.get("status") == "passed":
        composed = compose_saved_runs(
            (report_path,),
            require=tuple(text(item) for item in sequence(context.get("selectors"))),
        )
        if composed.get("acceptance_complete") is not True:
            message = "Successful diagnostic original selection is incomplete"
            raise NativeError(message)
        assessments = [
            record(value)
            for value in sequence(composed.get("preservation_assessments"))
        ]
    cases: list[dict[str, object]] = []
    if reviewed_original(report):
        selection = ImageSelection.from_record(report)
        for item in sequence(report.get("cases")):
            row = record(item)
            if row.get("status") == "inapplicable":
                continue
            origin = directory
            bindings = report.get("report_evidence")
            if isinstance(bindings, dict):
                identifier = text(row.get("case_id"))
                origin_path, original = read_bound_case_report(
                    root=directory,
                    binding=record(bindings.get(identifier)),
                    case_id=identifier,
                    read_current=validate_saved_run,
                )
                row = bound_case_row(original, identifier)
                origin = origin_path.parent
            cases.append(
                {
                    "directory": str(
                        origin
                        if get_case(text(row.get("case_id"))).adapter == "parent-input"
                        else retention_member_path(
                            origin, row.get("artifact_directory")
                        )
                    ),
                    "row": row,
                    "definition": get_case(text(row.get("case_id"))).record(selection),
                }
            )
    return report_path, report, assessments, cases


def reviewed_original(report: Mapping[str, object] | None) -> bool:
    """Return whether admitted original proof carries complete passed acceptance."""
    return (
        report is not None
        and report.get("status") == "passed"
        and report.get("acceptance_complete") is True
    )
