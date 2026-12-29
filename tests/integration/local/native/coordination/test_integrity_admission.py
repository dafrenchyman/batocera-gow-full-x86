"""Complete stock integrity before native input admission."""

from pathlib import Path

from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


def test_incomplete_integrity_observation_cannot_open_input(tmp_path: Path) -> None:
    """A bare success boolean is not evidence of packaged app isolation."""

    class IncompleteWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return {"verified": True}
            return super().request(value, timeout)

    world = IncompleteWorld(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    assert "input" not in world.effects
    assert "remove_state" in world.effects
