"""Test regression reducer."""

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.reports.projection import sanitize
from batocera_gow.host.native.reports.regression import aggregate_regression
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.selection import LEGACY_SELECTION
from tests.integration.local.native.emulators.matrix_fixtures import (
    LEGACY_CASES,
    passing_matrix_rows,
)
from tests.integration.local.native.observations.legacy_transport_fixtures import (
    legacy_receiver_row,
)


def test_legacy_regression_refuses_receiver_summaries_without_transport() -> None:
    """Five passing summaries cannot replace independent eight-phase receipts."""
    result = aggregate_regression(
        cases=passing_matrix_rows(),
        receivers=[{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["full_regression_gate"] is False
    assert "Eight independent native input diagnostics incomplete" in sequence(
        result["aggregation_errors"]
    )


def test_required_media_skip_never_satisfies_complete_regression() -> None:
    """An eligible subset cannot qualify a required emulator that never ran."""
    rows = passing_matrix_rows()
    rows[4].update(
        status="skipped-no-media", reason="Skipped: no compatible mounted media"
    )
    result = aggregate_regression(
        cases=rows,
        receivers=[{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["full_regression_gate"] is False
    assert result["status"] == "failed"
    assert record(result["counts"])["skipped-no-media"] == 1
    assert "megadrive-genesisplusgx" not in sequence(result["emulator_exit_cases"])


@pytest.mark.parametrize(
    "missing", ["frontend", "receivers", *(case.identifier for case in LEGACY_CASES)]
)
def test_regression_cannot_pass_a_missing_required_case(missing: str) -> None:
    """A missing Vulkan result cannot be supplied by OpenGL or another backend."""
    result = aggregate_regression(
        [row for row in passing_matrix_rows() if row["name"] != missing],
        [{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["status"] == "failed"
    assert record(result["counts"])["not-run"] == 1
    assert result["full_regression_gate"] is False


@pytest.mark.parametrize(
    "outcome", ["failed", "blocked", "interrupted", "not-run", "unknown"]
)
def test_regression_preserves_nonpassing_backend_dispositions(outcome: str) -> None:
    """Nominal passing neighbors do not hide an independently failed variant."""
    rows = passing_matrix_rows()
    next(row for row in rows if row["name"] == "psx-duckstation-vulkan")["status"] = (
        outcome
    )
    result = aggregate_regression(
        rows,
        [{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["status"] == "failed"
    duck = next(
        record(row)
        for row in sequence(result["regression_matrix"])
        if any(
            record(variant)["name"] == "psx-duckstation-vulkan"
            for variant in sequence(record(row)["variants"])
        )
    )
    assert duck["status"] != "passed"
    assert (
        next(
            record(variant)
            for variant in sequence(duck["variants"])
            if record(variant)["name"] == "psx-duckstation-vulkan"
        )["status"]
        == outcome
    )


@pytest.mark.parametrize(
    "failure",
    ["duplicate", "receiver", "evidence", "cleanup", "interruption", "false-skip"],
)
def test_regression_run_level_and_assertion_failures_veto_success(failure: str) -> None:
    """Behavior counts cannot override independent report, isolation or cleanup loss."""
    rows = passing_matrix_rows()
    receivers: list[dict[str, object]] = [
        {"name": name, "status": "passed"} for name in RECEIVER_CASES
    ]
    if failure == "duplicate":
        rows.append(dict(rows[-1]))
    if failure == "receiver":
        receivers.pop()
    if failure == "false-skip":
        rows[-1]["status"] = "skipped-no-media"
        rows[-1]["reason"] = "Eligible input failed to launch"
    result = aggregate_regression(
        rows,
        receivers,
        evidence_complete=failure != "evidence",
        cleanup_complete=failure != "cleanup",
        interrupted=failure == "interruption",
    )
    assert result["status"] == "failed"
    assert result["full_regression_gate"] is False


def test_regression_mixed_pass_and_actual_absence_counts_remain_separate() -> None:
    """Five executed backend passes do not turn absent Mega Drive into an exit."""
    rows = passing_matrix_rows()
    absent = next(row for row in rows if row["name"] == "megadrive-genesisplusgx")
    absent.update(
        status="skipped-no-media", reason="Skipped: no compatible mounted media"
    )
    result = aggregate_regression(
        rows,
        [{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["status"] == "failed"
    assert result["full_regression_gate"] is False
    assert record(result["backend_counts"])["passed"] == 7
    assert record(result["backend_counts"])["skipped-no-media"] == 1
    assert len(sequence(result["emulator_exit_cases"])) == 8
    assert "megadrive-genesisplusgx" not in sequence(result["emulator_exit_cases"])


@pytest.mark.parametrize("projected", [False, True])
@pytest.mark.parametrize(
    "missing", [None, "mrboom-mrboom", "xbox360-xenia-canary", "psx-duckstation-vulkan"]
)
def test_legacy_full_aggregate_requires_nine_exits_and_private_eight_diagnostics(
    missing: str | None,
    *,
    projected: bool,
) -> None:
    """Every selected emulator variant and the independently joined receivers matter."""
    rows = [
        {**row, "visual_acceptance": "accepted"}
        for row in passing_matrix_rows()
        if row["name"] != missing
    ]
    rows[1] = legacy_receiver_row()
    if projected:
        rows[1] = record(sanitize(rows[1]))
    result = aggregate_regression(
        cases=rows,
        receivers=[{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
        selection=LEGACY_SELECTION,
    )
    assert result["full_regression_gate"] is (missing is None)
    assert len(sequence(result["regression_matrix"])) == 8
    assert len(sequence(result["emulator_exit_cases"])) == (9 if missing is None else 8)
