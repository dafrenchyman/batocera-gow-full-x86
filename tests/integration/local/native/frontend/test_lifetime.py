"""Test lifetime."""

from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from tests.integration.local.native.frontend.lifetime_fixtures import (
    frontend_lifetime_run,
)


def test_late_owned_frontend_joins_current_independent_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Frontend success must not depend on being born before the startup gate."""
    observed = frontend_lifetime_run(
        root=tmp_path, monkeypatch=monkeypatch, fault="none"
    )
    report = record(observed["report"])
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    isolation = record(row["isolation"])
    initial = record(record(isolation["initial"])["packaged_integrity"])
    current = record(isolation["packaged_integrity"])
    assert initial["inventory"] == current["inventory"]
    assert (
        record(record(current["inventory"])["/opt/gow-full-x86/runtime.py"])["uid"] == 0
    )
    assert 71 not in sequence(
        record(record(isolation["initial"])["packaged_integrity"])[
            "approved_process_ids"
        ]
    )
    assert 71 in sequence(
        record(isolation["packaged_integrity"])["approved_process_ids"]
    )
    assert record(row["cleanup"])["status"] == "passed"
    assert observed["children_reaped"] is True
    assert observed["descriptors_restored"] is True


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "replaced",
        "early-missing",
        "early-replaced",
        "foreign",
        "credentials",
        "initial-credentials",
        "late-isolation",
    ],
)
def test_current_frontend_refusal_cannot_borrow_an_earlier_valid_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """A vanished/replaced/foreign app or lost confinement never becomes success."""
    observed = frontend_lifetime_run(
        root=tmp_path, monkeypatch=monkeypatch, fault=fault
    )
    report = record(observed["report"])
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["status"] == "failed"
    assert "Incomplete packaged integrity/input observations" not in sequence(
        row["errors"]
    )
    assert record(row["cleanup"])["status"] == "passed"
    assert observed["children_reaped"] is True
    assert observed["descriptors_restored"] is True
    if fault == "initial-credentials":
        assert observed["lifetime"] == {}
    else:
        lifetime = record(observed["lifetime"])
        producer = record(row["report"])
        assert (71 in sequence(lifetime["initial_approved"])) is fault.startswith(
            "early-"
        )
        if not fault.startswith("early-"):
            assert lifetime["created_after_initial_inspection"] is True
        assert producer["frontend"] == producer["returned_frontend"]
        assert record(producer["frontend"])["pid"] == 71
        assert record(producer["frontend"])["start"] == 7100
    if fault.removeprefix("early-") in ("missing", "replaced"):
        isolation = record(row["isolation"])
        initial = record(record(isolation["initial"])["packaged_integrity"])
        current = record(isolation["packaged_integrity"])
        assert initial["inventory"] == current["inventory"]
        assert (71 in sequence(initial["approved_process_ids"])) is fault.startswith(
            "early-"
        )
        assert 71 not in sequence(current["approved_process_ids"])
        if fault.endswith("replaced"):
            assert 72 in sequence(current["approved_process_ids"])
