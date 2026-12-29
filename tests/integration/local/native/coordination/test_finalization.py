"""Original case failure despite malformed late evidence and teardown."""

import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.saved import validate_saved_run
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


def test_saved_case_retains_primary_failure_before_late_collection(
    tmp_path: Path,
) -> None:
    """A case-local collection failure does not erase the primary diagnostic."""

    class LateCollectionWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            if request.get("observe_incomplete") is True:
                self.clock.sleep(30)
            return super().evidence(request)

    world = LateCollectionWorld(FakeClock())
    world.invalid_compression = True
    coordinator, report = execute(tmp_path, world, selectors=("frontend/full",))
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert record(row["cleanup"])["status"] == "passed"
    path = coordinator.artifacts.path / "report.json"
    context = json.loads(path.with_name("run-context.json").read_bytes())
    assert record(row["original_failure"])["message"] == (
        "Capture PNG has invalid compressed data"
    )
    assert context["original_failure"] == row["original_failure"]
    assert context["secondary_failures"][0]["operation"] == "collect"
    assert context["secondary_failures"][0] in sequence(row["diagnostic_failures"])
    assert validate_saved_run(path) == report

    # A claimed local failure cannot excuse an unmatched original operation.
    operation = next(
        value
        for value in context["operations"]
        if value["status"] == "entered" and value["operation"] == "collect"
    )
    operation["case_id"] = "transport/lifecycle"
    path.with_name("run-context.json").write_text(json.dumps(context), encoding="utf-8")
    with pytest.raises(NativeError, match="shared ownership or prerequisite"):
        validate_saved_run(path)


def test_crc_valid_invalid_compression_cannot_suppress_teardown_or_final_report(
    tmp_path: Path,
) -> None:
    """Decoder failure during both collection phases preserves independent cleanup."""
    world = World(FakeClock())
    world.invalid_compression = True
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    errors = sequence(row["errors"])
    assert "Capture PNG has invalid compressed data" in errors
    assert "Evidence collection: Capture PNG has invalid compressed data" in errors
    assert record(row["cleanup"])["status"] == "passed"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert world.effects.index("remove_container") < world.effects.index("remove_state")
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["status"] == "failed"
    assert saved["cases"][0]["cleanup"]["state_removed"] is True
