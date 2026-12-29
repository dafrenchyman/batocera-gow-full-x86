"""Test saved evidence."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.saved import validate_saved_run
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize(
    "damage",
    ["required-evidence", "process-settlement", "missing-origin", "typed-probe"],
)
def test_saved_native_case_rejects_changed_retained_evidence(
    tmp_path: Path, damage: str
) -> None:
    """Reopen complete typed transport proof, then refuse damaged original evidence."""
    world = World(FakeClock())
    coordinator, report = execute(tmp_path, world, selectors=("transport/lifecycle",))
    path = coordinator.artifacts.path / "report.json"
    assert report["status"] == "passed"
    assert validate_saved_run(path) == report
    row = record(sequence(report["cases"])[0])
    assert row["case_id"] == "transport/lifecycle"
    assert row["behavior"] == row["diagnostics"] == "passed"
    assert record(row["process_settlement"])["settled"] is True
    directory = path.parent / str(row["artifact_directory"])
    evidence = record(record(row["evidence"])["files"])
    if damage == "required-evidence":
        (directory / str(evidence["selected.log"])).unlink()
    elif damage == "process-settlement":
        saved = json.loads(path.read_bytes())
        saved["cases"][0]["process_settlement"]["stderr_eof"] = False
        path.write_bytes(json.dumps(saved).encode())
    elif damage == "missing-origin":
        saved = json.loads(path.read_bytes())
        saved["cases"][0]["artifact_directory"] = "missing-original-case"
        path.write_bytes(json.dumps(saved).encode())
    else:
        probe_path = directory / str(evidence["transport-probe.json"])
        probe = json.loads(probe_path.read_bytes())
        probe["stock_integrity"]["unchanged"] = False
        probe_path.write_bytes(json.dumps(probe).encode())
    with pytest.raises(NativeError, match="Retained required integration evidence"):
        validate_saved_run(path)
