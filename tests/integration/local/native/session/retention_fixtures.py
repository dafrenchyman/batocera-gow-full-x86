"""Retained workflow history and real target-inspection boundaries."""

import uuid
from pathlib import Path
from typing import override

from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.context import RunContext
from tests.integration.local.native.retention.refusal_fixtures import (
    RetentionTransport,
    cleanup_request,
)
from tests.integration.local.native.session.session_fixtures import SessionWorld
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)


class WorkflowRetentionTransport(FixtureTransport):
    """Use the real retention inspector alongside the modeled session boundary."""

    def __init__(self, *, world: SessionWorld, visibility: Path) -> None:
        """Run the real helper with a bounded owned proc/Docker view."""
        super().__init__(world)
        self.retention = RetentionTransport(visibility)

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Send only the original-resource observation to the real helper."""
        if value["action"] == "retention_inspect":
            return self.retention.request(value, timeout)
        return super().request(value, timeout)


def settled_retention_history(history: Path, root: Path) -> tuple[Path, float]:
    """Create settled original state for read-only retention refusal cases."""
    request, state = cleanup_request(root, settled=False)
    assert not state.path.exists()
    original = {**record(request["retention_original"]), "target": "test-target"}
    with Artifacts(history, uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "mode": "development",
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "owned_requests": {},
                "host_root": str(root),
            },
        )
        context.state["retention_originals"] = [original]
        artifacts.put("failure.log", b"owned private failure")
        context.settled("failed", cleanup_complete=True)
        ended = context.state["ended_utc"]
        assert isinstance(ended, float)
        return artifacts.path, ended
