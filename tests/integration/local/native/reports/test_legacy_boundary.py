"""Reject legacy/component outcomes as current retained native acceptance."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.reports.saved import validate_saved_run
from tests.integration.local.native.reports.producer_fixtures import produced
from tests.integration.local.qualification.build_fixtures import checkout_tree
from tests.integration.local.qualification.review_fixtures import (
    qualification_session_path,
    review_resume_tree,
)


def test_legacy_schema_cannot_promote_current_retained_case(
    tmp_path: Path,
) -> None:
    """Even complete actual case bytes cannot upgrade a legacy report schema."""
    path, _world = produced(tmp_path, ("transport/lifecycle",))
    report = json.loads(path.read_bytes())
    assert report["status"] == "passed"
    report["schema"] = 1
    path.write_bytes(json.dumps(report).encode())
    before = {
        file: file.read_bytes() for file in path.parent.rglob("*") if file.is_file()
    }
    with pytest.raises(NativeError, match="Unsupported"):
        validate_saved_run(path, require_all=True)
    assert all(file.read_bytes() == data for file, data in before.items())


def test_component_review_outcome_is_not_current_retained_native_proof(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Schema0 orchestration outcomes cannot replace current native artifacts."""
    _, original, _, _, _ = review_resume_tree(
        checkout_tree(tmp_path),
        tmp_path,
        monkeypatch,
    )
    path = qualification_session_path(original)
    component = json.loads(path.read_bytes())
    assert component["schema"] == 0
    assert component["fixture_only"] is True
    with pytest.raises(NativeError, match="Unsupported"):
        validate_saved_run(path, require_all=True)
