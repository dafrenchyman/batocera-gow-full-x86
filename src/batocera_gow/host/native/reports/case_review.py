"""Publish complete canonical case reviews against immutable original evidence."""

import json
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.case_reduction import reduce_case
from batocera_gow.host.native.reports.retired import refuse_new_review
from batocera_gow.host.native.reports.review_copy import case_directories, copy_case
from batocera_gow.host.native.reports.review_judgments import validate_case_judgments
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.native.reports.saved_contracts import is_session_report
from batocera_gow.host.native.reports.saved_origins import saved_report_path
from batocera_gow.host.native.reports.session_summary import aggregate_status
from batocera_gow.host.native.retention.protection import protect_evidence
from batocera_gow.host.native.retention.review import review_artifacts
from batocera_gow.runtime.integration_cases import get_case, resolve_selectors
from batocera_gow.runtime.selection import ImageSelection

MAX_REVIEWER_LENGTH = 512


def _origin(root: Path, value: object) -> Path:
    return retained_artifact_path(root, value)


def review_saved_case(
    *,
    report_path: Path,
    case_id: str,
    reviewer: str,
    judgments: dict[str, object],
) -> Path:
    """Review only currently available original captures under an exclusive lock."""
    report_path = saved_report_path(report_path)
    with protect_evidence((report_path,), exclusive=True):
        return _review_saved_case(
            report_path=report_path,
            case_id=case_id,
            reviewer=reviewer,
            judgments=judgments,
        )


def _review_saved_case(
    *,
    report_path: Path,
    case_id: str,
    reviewer: str,
    judgments: dict[str, object],
) -> Path:
    """Record independent content judgments against one current whole case.

    Reads only retained evidence. Publication creates a private child review;
    original reports and captures are never rewritten. Every declared reached
    capture needs its own explicit content attestation, not a PNG/pass annotation.
    """
    report_path = saved_report_path(report_path)
    refuse_new_review(report_path.parent)
    original_bytes = read_private_artifact(report_path)
    original = validate_saved_run(report_path)
    selection = ImageSelection.from_record(original)
    definition = get_case(case_id)
    if original.get("review_origin") or is_session_report(original):
        message = "Review requires an explicit original complete case report"
        raise NativeError(message)
    rows = [record(value) for value in sequence(original.get("cases"))]
    matching = [row for row in rows if row.get("case_id") == case_id]
    if len(matching) != 1 or not definition.review(selection):
        message = "Selected original case has no required content review"
        raise NativeError(message)
    row = matching[0]
    if (
        row.get("status") != "visual review pending"
        or row.get("behavior") != "passed"
        or row.get("diagnostics") != "passed"
    ):
        message = "Visual review cannot repair failed or incomplete automated evidence"
        raise NativeError(message)
    if not reviewer.strip() or len(reviewer) > MAX_REVIEWER_LENGTH:
        message = "An explicit bounded reviewer identity is required"
        raise NativeError(message)
    reached = sequence(row.get("reached_stages"))
    required = {
        requirement.name
        for requirement in definition.evidence(selection)
        if requirement.name.endswith(".png") and requirement.stage in reached
    }
    validate_case_judgments(
        definition=definition,
        selection=selection,
        judgments=judgments,
        captures=required,
    )
    files = record(record(row.get("evidence")).get("files"))
    review = {
        "schema": 2,
        "status": "accepted",
        "case": case_id,
        "run_id": original.get("run_id"),
        "image": original["image"],
        "build_id": original["build_id"],
        "reviewer": reviewer,
        "captures": {name: files[name] for name in sorted(required)},
        "judgments": judgments,
    }
    reviewed_row = {**row, "visual_acceptance": "accepted", "visual_review": review}
    reviewed_row = reduce_case(
        definition=definition,
        row=reviewed_row,
        selection=selection,
        directory=_origin(report_path.parent, row.get("artifact_directory")),
    )
    if reviewed_row.get("status") != "passed":
        message = "Retained case review failed original evidence admission"
        raise NativeError(message)
    reviewed_rows = [
        reviewed_row if value.get("case_id") == case_id else value for value in rows
    ]
    status = aggregate_status(reviewed_rows)
    required_all = {
        case.id for case in resolve_selectors(("all",)) if case.applicable(selection)
    }
    complete = {
        text(value.get("case_id"))
        for value in reviewed_rows
        if value.get("status") == "passed"
    }
    reviewed = {
        **original,
        "cases": reviewed_rows,
        "status": status,
        "acceptance_complete": status == "passed",
        "packaged_acceptance": status == "passed",
        "full_regression_gate": status == "passed" and complete == required_all,
        "review_origin": {
            "case_id": case_id,
            "report": "original-report.json",
            "review": "visual-review.json",
            "source_report": str(report_path.absolute()),
        },
    }
    with review_artifacts(report_path, case_id) as (artifacts, context):
        copy_case(
            source=report_path.parent,
            artifacts=artifacts,
            prefix="",
            reviewed=True,
            directories=case_directories(original, parent_input=False),
        )
        original_context = read_private_artifact(
            report_path.parent / "run-context.json"
        )
        artifacts.put("original-report.json", original_bytes)
        artifacts.put("original-run-context.json", original_context)
        artifacts.put(
            "visual-review.json", json.dumps(review, sort_keys=True).encode() + b"\n"
        )
        artifacts.put(
            "report.json", json.dumps(reviewed, sort_keys=True).encode() + b"\n"
        )
        context.settled(status, cleanup_complete=True, keep_foreground=True)
        path = artifacts.path / "report.json"
        validate_saved_run(path)
        return path
