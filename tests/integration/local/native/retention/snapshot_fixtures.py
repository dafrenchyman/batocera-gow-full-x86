"""Observe original resource snapshot fixtures."""

import base64
import json
from pathlib import Path

import pytest

from batocera_gow.host.development.remote import SnapshotUpload
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations


@pytest.fixture
def frozen_snapshot(
    original: tuple[dict[str, object], OwnedState],
) -> tuple[dict[str, object], SnapshotUpload]:
    """Allocate, upload and freeze through the maintained original producers."""
    request, state = original
    request["pin"] = state.allocate()
    snapshot_id = "e" * 32
    upload = SnapshotUpload(state.path, snapshot_id)
    upload.begin()
    payloads = {
        ".development-snapshot.json": json.dumps(
            {"mode": "development", "snapshot": snapshot_id, "mounts": ["batocera_gow"]}
        ).encode(),
        "batocera_gow/__init__.py": b"",
    }
    upload.put(
        [
            {"name": name, "content": base64.b64encode(data).decode("ascii")}
            for name, data in payloads.items()
        ]
    )
    response = Operations(
        {
            **request,
            "action": "image_development_freeze",
            "snapshot_id": snapshot_id,
            "files": list(payloads),
        }
    ).dispatch()
    request.update(
        action="image_development_retire",
        snapshot_id=snapshot_id,
        retention_snapshot=response["retention_snapshot"],
    )
    return request, upload


def snapshot_container(source: Path) -> dict[str, object]:
    """Describe one unrelated stopped container bind without effects."""
    return {
        "Id": "d" * 64,
        "Name": "/unrelated",
        "Config": {"Labels": {}},
        "Mounts": [{"Type": "bind", "Source": str(source), "Destination": "/data"}],
        "HostConfig": {"Binds": [str(source) + ":/data:ro"]},
    }
