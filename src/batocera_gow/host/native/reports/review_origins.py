"""Bind visual review to immutable contexts, captures and judgments."""

import json
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.review_admission import validate_retained_review
from batocera_gow.host.native.reports.saved_context import saved_context
from batocera_gow.host.native.reports.saved_contracts import (
    SavedReader,
    complete_inventory,
    is_session_report,
    same_facts,
)
from batocera_gow.host.native.reports.session_summary import aggregate_status
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import ImageSelection

_MAX_REVIEW_CAPTURES = 128


def _reviewed_rows(
    original: Mapping[str, object],
    row: dict[str, object],
    review: dict[str, object],
) -> list[dict[str, object]]:
    """Change only the selected pending row's visual acceptance fields."""
    original_rows = [record(value) for value in sequence(original.get("cases"))]
    matches = [
        value for value in original_rows if value.get("case_id") == row.get("case_id")
    ]
    if len(matches) != 1 or matches[0].get("status") != "visual review pending":
        message = "Review cannot repair an original failed automated case"
        raise NativeError(message)
    expected_row = {
        **matches[0],
        "visual_acceptance": "accepted",
        "visual_review": review,
        "status": "passed",
    }
    if not same_facts(row, expected_row):
        message = "Review changed nonvisual original lifecycle facts"
        raise NativeError(message)
    return [expected_row if value is matches[0] else value for value in original_rows]


def validate_canonical_review(
    *,
    path: Path,
    report: dict[str, object],
    accepted: list[dict[str, object]],
    selection: ImageSelection,
    validation: SavedReader,
) -> None:
    """Require exact copied source bytes, context, captures and review attestation."""
    binding = record(report.get("review_origin"))
    source_path = Path(text(binding.get("source_report")))
    if (
        len(accepted) != 1
        or not source_path.is_absolute()
        or ".." in source_path.parts
        or binding
        != {
            "case_id": accepted[0].get("case_id"),
            "report": "original-report.json",
            "review": "visual-review.json",
            "source_report": str(source_path),
        }
    ):
        message = "Canonical review origin is invalid"
        raise NativeError(message)
    original_path = path.parent / "original-report.json"
    source = validation.read(source_path)
    original = validation.read(original_path)
    if (
        not same_facts(source, original)
        or read_private_artifact(source_path) != read_private_artifact(original_path)
        or not same_facts(saved_context(source_path), saved_context(original_path))
    ):
        message = "Canonical review changed its immutable source origin"
        raise NativeError(message)
    compare_review_captures(
        reviewed_path=path, original_path=source_path, report=report
    )
    if original.get("review_origin") is not None:
        message = "A review cannot replace another reviewed lifecycle"
        raise NativeError(message)
    review = record(
        json.loads(read_private_artifact(path.parent / "visual-review.json"))
    )
    row = accepted[0]
    if not same_facts(review, row.get("visual_review")) or any(
        review.get(key) != report.get(key) for key in ("run_id", "image", "build_id")
    ):
        message = "Canonical review differs from its immutable review record"
        raise NativeError(message)
    expected_rows = _reviewed_rows(original=original, row=row, review=review)
    status = aggregate_status(expected_rows)
    complete = complete_inventory(expected_rows, selection)
    expected = {
        **original,
        "cases": expected_rows,
        "status": status,
        "acceptance_complete": status == "passed",
        "packaged_acceptance": status == "passed",
        "full_regression_gate": status == "passed" and complete,
        "review_origin": binding,
    }
    if not same_facts(report, expected):
        message = "Reviewed report changed nonvisual original fields"
        raise NativeError(message)


def validate_review_origin(
    path: Path,
    report: dict[str, object],
    *,
    selection: ImageSelection,
    configuration: dict[str, object],
    validation: SavedReader,
) -> None:
    """A reviewed row must derive only from its immutable pending original."""
    accepted = [
        record(row)
        for row in sequence(report.get("cases"))
        if record(row).get("visual_acceptance") == "accepted"
        and get_case(text(record(row).get("case_id"))).review(selection)
    ]
    if not accepted or is_session_report(report):
        return
    if path.name == "original-report.json":
        message = "An original pending report cannot already contain accepted review"
        raise NativeError(message)
    if report.get("review_origin") is None:
        if report.get("original_report_path") != "original-report.json":
            message = "Accepted visual review has no immutable original origin"
            raise NativeError(message)

        if (
            validate_retained_review(
                report_path=path.parent / "original-report.json",
                reviewed_path=path,
                stock_inventory=record(configuration.get("inventory")),
                project_root=Path(text(configuration.get("project_root"))),
                read_current=validation.read,
            )
            != report
        ):
            message = "Native reviewed origin differs"
            raise NativeError(message)
        return
    validate_canonical_review(
        path=path,
        report=report,
        accepted=accepted,
        selection=selection,
        validation=validation,
    )


def compare_review_captures(
    *, reviewed_path: Path, original_path: Path, report: Mapping[str, object]
) -> None:
    """Compare every full bounded reviewed capture against immutable originals."""
    selection = ImageSelection.from_record(report)
    count = 0
    for value in sequence(report.get("cases")):
        row = record(value)
        definition = get_case(text(row.get("case_id")))
        if not definition.review(selection):
            continue
        relative = row.get("artifact_directory")
        reviewed_directory = retained_artifact_path(reviewed_path.parent, relative)
        original_directory = retained_artifact_path(original_path.parent, relative)
        files = record(record(row.get("evidence")).get("files"))
        reached = sequence(row.get("reached_stages"))
        for requirement in definition.evidence(selection):
            if (
                not requirement.name.endswith(".png")
                or requirement.stage not in reached
            ):
                continue
            count += 1
            if count > _MAX_REVIEW_CAPTURES:
                message = "Reviewed capture inventory exceeds its finite bound"
                raise NativeError(message)
            reference = files.get(requirement.name)
            if read_private_artifact(
                retained_artifact_path(reviewed_directory, reference)
            ) != read_private_artifact(
                retained_artifact_path(original_directory, reference)
            ):
                message = "Reviewed capture bytes differ from immutable originals"
                raise NativeError(message)
    if not count:
        message = "Reviewed case has no complete retained capture"
        raise NativeError(message)
