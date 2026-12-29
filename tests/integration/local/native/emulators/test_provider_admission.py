"""Test provider admission."""

import errno
import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import record, sequence, text
from tests.integration.local.native.emulators.matrix_fixtures import (
    MatrixWorld,
    matrix_config,
)
from tests.integration.local.native.emulators.provider_fixtures import (
    missing_provider_fixture,
)
from tests.integration.local.native.validation.coordination_fixtures import execute


@pytest.mark.parametrize("damage", ["none", "untyped", "incomplete"])
def test_duckstation_unavailable_provider_blocks_before_owned_actions(
    tmp_path: Path, damage: str
) -> None:
    """Only a typed missing prerequisite blocks, and a later case still runs."""

    class ProviderWorld(MatrixWorld):
        """Alter only the original provider reply at the outer transport boundary."""

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            """Model malformed data without altering the reservation or sibling."""
            result = super().request(value, timeout)
            if value["action"] != "provider-preflight":
                return result
            if damage == "untyped":
                result["failure"] = {"class": "PermissionError", "errno": errno.EACCES}
            elif damage == "incomplete":
                return {"status": "available"}
            return result

    world = ProviderWorld(absent=True)
    configuration = matrix_config(("duckstation/opengl", "xemu/stock"))
    coordinator, report = execute(tmp_path, world, native_config=configuration)
    duck, sibling = (record(row) for row in sequence(report["cases"]))
    assert (duck["case_id"], sibling["case_id"]) == ("duckstation/opengl", "xemu/stock")
    assert duck["status"] == ("blocked" if damage == "none" else "failed")
    assert report["status"] == ("incomplete" if damage == "none" else "failed")
    assert duck["report"] is None
    assert duck["child_action_attempted"] is False
    assert duck["cleanup"] == {"status": "passed", "allocation": "not-started"}
    assert report["cleanup_complete"] is True
    assert sibling["status"] == "blocked"
    assert record(sibling["report"])["status"] == "skipped-no-media"
    assert world.allocations == world.removals == ["xbox-xemu"]
    assert world.requests.index(
        next(item for item in world.requests if item["action"] == "provider-preflight")
    ) < world.requests.index(
        next(item for item in world.requests if item["action"] == "allocate")
    )
    if damage == "none":
        failure = record(duck["original_failure"])
        assert failure["message"] == (
            "Required renderer-provider host view is unavailable: render-device-missing"
        )
        evidence = (
            coordinator.artifacts.path
            / text(duck["artifact_directory"])
            / "psx-duckstation-provider-prerequisites.json"
        )
        assert json.loads(evidence.read_bytes()) == missing_provider_fixture()
