"""Observe original resource snapshot."""

import json
import subprocess
from pathlib import Path

import pytest

from batocera_gow.host.remote_payload.json_data import Json
from batocera_gow.host.remote_payload.native import target
from tests.integration.local.native.observations.protocol_fixtures import (
    CONTAINER,
    EMPTY_RUNNER,
    IMAGE,
    WOLF_ID,
    WOLF_STARTED,
    ProcessTranscript,
    allow_snapshot,
    native_container,
    native_request,
)
from tests.integration.local.native.validation.audio.fixtures import audio_health


def test_native_snapshot_minimizes_private_api_and_container_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    healthy_wolf: dict[str, Json],
) -> None:
    """Discovery exposes counts and ownership, not sessions, PINs or environment."""
    boundary = ProcessTranscript()
    container = native_container(tmp_path / "home")
    container["Config"] = {
        "Env": ["PASSWORD=private-data"],
        "Labels": {"unrelated": "private-data"},
    }
    allow_snapshot(
        boundary=boundary,
        containers=[container],
        lobbies=[
            {
                "id": "lobby-7",
                "name": "foreign-lobby",
                "started_by_profile_id": "profile-9",
                "pin_required": True,
                "connected_sessions": [{"private": "private-data"}],
                "runner": {},
                "pin": "private-data",
            }
        ],
        wolf=healthy_wolf,
    )
    boundary.api["sessions"] = {
        "success": True,
        "sessions": [{"private": "private-data"}, {}],
    }
    monkeypatch.setattr(subprocess, "run", boundary)
    result = target.Operations(native_request(tmp_path, "snapshot")).dispatch()
    assert result == {
        "health": {
            "wolf_id": WOLF_ID,
            "wolf_started": WOLF_STARTED,
            "wolf_running": True,
            "pulse_socket": True,
            "pulse_audio": audio_health("unix:/socket-root/session/pulse-socket"),
        },
        "session_count": 2,
        "lobbies": [
            {
                "id": "lobby-7",
                "name": "foreign-lobby",
                "profile": "profile-9",
                "pin_required": True,
                "connected": 1,
                "runner": EMPTY_RUNNER,
            }
        ],
        "containers": [
            {
                "id": CONTAINER,
                "name": "/fixture-owned",
                "image": IMAGE,
                "running": False,
                "paused": False,
                "status": "exited",
                "owner": None,
                "home": [str(tmp_path / "home")],
                "native": True,
            },
            {
                "id": WOLF_ID,
                "name": "/fixture-wolf",
                "image": "installed-wolf-image",
                "running": True,
                "paused": False,
                "status": "running",
                "owner": None,
                "home": [],
                "native": False,
            },
        ],
    }
    assert "private-data" not in json.dumps(result)
    assert list(tmp_path.iterdir()) == []
