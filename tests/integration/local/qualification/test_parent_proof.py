"""Qualification requires original successful exact-build parent process proof."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.reports.regression import (
    aggregate_regression,
    parent_input_complete,
)
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.host.qualification.parent_evidence import retained_parent_input
from tests.integration.local.qualification.build_fixtures import REVIEW_SELECTION
from tests.integration.local.qualification.parent_fixtures import completed_parent_gate


@pytest.mark.parametrize("fault", ["fail", "skip", "wrong-image", "wrong-build"])
def test_actual_parent_failure_cannot_be_promoted_by_an_aggregate_annotation(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    fault: str,
) -> None:
    """Ignore an aggregate annotation when actual parent process proof failed."""
    snapshot, _, _ = checkout
    parent, parent_path = completed_parent_gate(
        tmp_path / "failed-parent",
        image=snapshot.image,
        build_id=snapshot.build_id,
        fault=fault,
    )
    assert parent["status"] == "failed"
    before = parent_path.read_bytes()
    parent["full_regression_gate"] = True
    assert (
        parent_input_complete(parent, image=snapshot.image, build_id=snapshot.build_id)
        is False
    )
    assert parent_path.read_bytes() == before


@pytest.mark.parametrize("damage", ["missing", "candidate", "cleanup", "xml"])
def test_parent_report_reopens_original_process_and_candidate_proof(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    damage: str,
) -> None:
    """Reopen candidate, cleanup and XML proof before accepting a raw parent result."""
    snapshot, _, _ = checkout
    _, path = completed_parent_gate(
        tmp_path / "parent", image=snapshot.image, build_id=snapshot.build_id
    )
    admitted = retained_parent_input(
        path, image=snapshot.image, build_id=snapshot.build_id
    )
    assert admitted["status"] == "passed"
    if damage == "missing":
        path.unlink()
    elif damage == "xml":
        (path.parent / "parent-input.xml").write_text("<testsuites/>", encoding="utf-8")
    else:
        name = "candidate.json" if damage == "candidate" else "consumer-cleanup.json"
        artifact = next((path.parent / "cases").rglob(name))
        value = json.loads(artifact.read_bytes())
        value.update(
            {"source_overlay": True} if damage == "candidate" else {"absent": False}
        )
        artifact.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(NativeError):
        retained_parent_input(path, image=snapshot.image, build_id=snapshot.build_id)


@pytest.mark.parametrize(
    "fault", ["none", "missing", "fail", "skip", "wrong-image", "wrong-build"]
)
def test_native_matrix_requires_actual_exact_normal_parent_outcomes(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    fault: str,
) -> None:
    """Require actual successful normal parent outcomes for this exact build."""
    snapshot, _, _ = checkout
    parent, _ = completed_parent_gate(
        tmp_path / "matrix-parent",
        image=snapshot.image,
        build_id=snapshot.build_id,
        fault="none" if fault == "missing" else fault,
    )
    offered = None if fault == "missing" else parent
    assert parent_input_complete(
        offered, image=snapshot.image, build_id=snapshot.build_id
    ) is (fault == "none")
    result = aggregate_regression(
        cases=[],
        receivers=[],
        evidence_complete=True,
        cleanup_complete=True,
        selection=REVIEW_SELECTION,
        parent_input=offered,
        image=snapshot.image,
        build_id=snapshot.build_id,
    )
    assert result["parent_input_gate"] is (fault == "none")
    assert result["full_regression_gate"] is False
