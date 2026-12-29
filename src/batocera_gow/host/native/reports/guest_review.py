"""Reduce explicit native guest capture judgments without acquiring evidence."""

from collections.abc import Mapping, Sequence

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.reports.matrix_contracts import (
    CURRENT_NATIVE_REPORT_SCHEMA,
    MRBOOM_CAPTURES,
    XEMU_CAPTURES,
    XEMU_CASE,
    XENIA_CAPTURES,
    XENIA_CASE,
    visual_cases,
)
from batocera_gow.host.native.reports.regression import (
    aggregate_regression,
    sequence_rows,
)
from batocera_gow.host.native.reports.review_judgments import (
    validate_xemu_judgments,
    validate_xenia_judgments,
)
from batocera_gow.host.native.reports.session_summary import aggregate_status
from batocera_gow.host.native.validation.audio_contracts import AudioObservationError
from batocera_gow.host.native.validation.pulse_discovery import require_service_health
from batocera_gow.runtime.selection import ImageSelection


def review_mrboom_report(
    report: Mapping[str, object],
    *,
    reviewer: str,
    accepted: Sequence[str],
    artifacts: Mapping[str, str],
) -> dict[str, object]:
    """Accept explicitly reviewed title/menu/title images, preserving raw outcome.

    The caller independently checks retained private files. Producer pass flags
    never supply the human content judgments.
    """
    return _review_native_report(
        report=report,
        name="mrboom-mrboom",
        reviewer=reviewer,
        judgments={
            "mrboom-title.png": "MrBoom title",
            "mrboom-menu-open-1.png": "RetroArch Quick Menu",
            "mrboom-menu-open-2.png": "RetroArch Quick Menu",
            "mrboom-menu-closed.png": "MrBoom title returned",
        }
        if len(accepted) == len(MRBOOM_CAPTURES)
        and set(accepted) == set(MRBOOM_CAPTURES)
        else {},
        captures_required=MRBOOM_CAPTURES,
        artifacts=artifacts,
    )


def review_xenia_report(
    report: Mapping[str, object],
    *,
    reviewer: str,
    judgments: Mapping[str, object],
    artifacts: Mapping[str, str],
) -> dict[str, object]:
    """Require an independent description of both selected guest input responses.

    Each fresh/cold judgment names the observed before/after state and response,
    with literal true render and controller-response decisions. These are review
    inputs, never conclusions supplied by Windows discovery or raster changes.
    The artifact caller must first revalidate the complete native machine proof.
    """
    health = record(report.get("service_health", {}))
    try:
        require_service_health(health)
    except AudioObservationError as error:
        message = (
            "Xenia review requires healthy host services with original audio proof"
        )
        raise NativeError(message) from error
    validate_xenia_judgments(judgments)
    return _review_native_report(
        report=report,
        name=XENIA_CASE,
        reviewer=reviewer,
        judgments=dict(judgments),
        captures_required=XENIA_CAPTURES,
        artifacts=artifacts,
    )


def review_xemu_report(
    report: Mapping[str, object],
    *,
    reviewer: str,
    judgments: Mapping[str, object],
    artifacts: Mapping[str, str],
) -> dict[str, object]:
    """Require an independent selected-guest description, never BIOS animation."""
    if ImageSelection.from_record(report).display_backend != "stock-labwc":
        message = "Xemu selected-guest review requires selected44 native evidence"
        raise NativeError(message)
    validate_xemu_judgments(judgments)
    return _review_native_report(
        report=report,
        name=XEMU_CASE,
        reviewer=reviewer,
        judgments=dict(judgments),
        captures_required=XEMU_CAPTURES,
        artifacts=artifacts,
    )


def _review_native_report(  # noqa: PLR0913 - explicit case, judgment and retained-artifact authorities.
    *,
    report: Mapping[str, object],
    name: str,
    reviewer: str,
    judgments: dict[str, object],
    captures_required: Sequence[str],
    artifacts: Mapping[str, str],
) -> dict[str, object]:
    """Apply only visual judgments; preserve every native and host failure."""
    rows = [record(row) for row in sequence(report.get("cases"))]
    matches = [row for row in rows if row.get("legacy_name", row.get("name")) == name]
    current = report.get("schema") == CURRENT_NATIVE_REPORT_SCHEMA
    if current or report.get("service_health") is not None:
        try:
            require_service_health(report.get("service_health"))
        except AudioObservationError as error:
            message = "Native review requires original logical audio health proof"
            raise NativeError(message) from error
    machine_passed = (
        (
            len(matches) == 1
            and matches[0].get("behavior") == "passed"
            and matches[0].get("diagnostics") == "passed"
            and record(matches[0].get("cleanup")).get("status") == "passed"
        )
        if current
        else report.get("status") == "passed"
    )
    selection = ImageSelection.from_record(report)
    if not current and "all" in sequence(report.get("selectors", [])):
        pending = aggregate_regression(
            cases=[
                {**row, "visual_acceptance": "accepted"}
                if row.get("legacy_name", row.get("name")) in visual_cases(selection)
                else row
                for row in rows
            ],
            receivers=sequence_rows(report.get("receiver_checks")),
            evidence_complete=report.get("evidence_complete") is True,
            cleanup_complete=report.get("cleanup_complete") is True,
            interrupted=bool(report.get("interruption")),
            selection=selection,
            parent_input=(
                record(report.get("parent_input"))
                if selection.display_backend == "stock-labwc"
                else None
            ),
            image=text(report.get("image")),
            build_id=text(report.get("build_id")),
        )
        machine_passed = pending.get("full_regression_gate") is True
    if (
        len(matches) != 1
        or not machine_passed
        or (not current and report.get("evidence_complete") is not True)
        or report.get("cleanup_complete") is not True
        or report.get("errors")
        or report.get("interruption")
        or report.get("publication_error")
        or report.get("diagnostic_only") is True
        or report.get("experimental_overlay")
        or report.get("qualification_eligible") is False
        or not reviewer.strip()
        or not judgments
    ):
        msg = "Native review requires successful machine evidence and all judgments"
        raise NativeError(msg)
    row = matches[0]
    captures = record(row.get("captures"))
    cleanup = record(row.get("cleanup"))
    if (
        row.get("status") != "passed"
        or row.get("errors")
        or cleanup.get("status") != "passed"
        or any(
            cleanup.get(key) is not True
            for key in ("lobby_absent", "container_absent", "state_removed")
        )
        or record(row.get("evidence")).get("assertions_validated") is not True
        or not captures
        or any(
            artifact != path or artifacts.get(artifact) != path
            for artifact, path in captures.items()
        )
        or any(name + "-" + capture not in captures for capture in captures_required)
    ):
        msg = "Reviewed artifacts differ or machine/cleanup outcome failed"
        raise NativeError(msg)
    visual: dict[str, object] = {
        "status": "accepted",
        "case": name,
        "reviewer": text(reviewer),
        "captures": {
            capture: captures[name + "-" + capture] for capture in captures_required
        },
        "judgments": judgments,
    }
    reviewed = dict(report)
    reviewed["visual_acceptance"] = visual
    reviewed["cases"] = [
        {
            **item,
            "visual_acceptance": "accepted",
            "visual_review": visual,
            **({"status": "passed"} if current else {}),
        }
        if item.get("legacy_name", item.get("name")) == name
        else item
        for item in rows
    ]
    if current:
        reviewed["status"] = aggregate_status(sequence_rows(reviewed["cases"]))
        reviewed["acceptance_complete"] = reviewed["status"] == "passed"
        reviewed["full_regression_gate"] = False
    elif "all" in sequence(report.get("selectors", [])):
        reviewed.update(
            aggregate_regression(
                cases=sequence_rows(reviewed["cases"]),
                receivers=sequence_rows(report.get("receiver_checks")),
                evidence_complete=True,
                cleanup_complete=True,
                selection=selection,
                parent_input=(
                    record(report.get("parent_input"))
                    if selection.display_backend == "stock-labwc"
                    else None
                ),
                image=text(report.get("image")),
                build_id=text(report.get("build_id")),
            )
        )
    else:
        reviewed["acceptance_complete"] = all(
            item.get("legacy_name", item.get("name")) not in visual_cases(selection)
            or item.get("visual_acceptance") == "accepted"
            for item in sequence_rows(reviewed["cases"])
        )
    return reviewed
