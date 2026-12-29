"""Busy or unknown observations cannot authorize activation."""

import pytest

from batocera_gow.host.remote_payload.deployment.activity import (
    ActivityError,
    require_idle,
)


@pytest.mark.parametrize(
    ("sessions", "lobbies", "containers"),
    [
        ([{"paused": True}], [], []),
        ([], [{"id": "open"}], []),
        ({"error": True}, [], []),
        ([], {"success": False}, []),
        (
            [],
            [],
            [
                {
                    "Name": "/Steam_12345678-1234-1234-1234-123456789abc",
                    "State": {"Running": True},
                }
            ],
        ),
        ([], [], [{"Name": "/Batocera_123456789", "State": {"Paused": True}}]),
    ],
)
def test_idle_refuses_busy_or_unknown_observations(
    sessions: object, lobbies: object, containers: list[object]
) -> None:
    """Unknown API state and either app runner identity cannot be treated as idle."""
    with pytest.raises(ActivityError):
        require_idle(sessions, lobbies, containers)
    require_idle({"sessions": []}, {"lobbies": []}, [])
