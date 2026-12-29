"""Real retained-state pins and bounded refusal transport fixtures."""

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Literal

import batocera_gow.host.remote_payload.native.state as native_state
from batocera_gow.common.records import record
from batocera_gow.host.native.transport.delivered import DeliveredTransport
from batocera_gow.host.remote_payload.native.state import OwnedState

InventoryMode = Literal[
    "inventory-changed",
    "inventory-stable",
    "inventory-mounts-reordered",
    "inventory-mount-field",
    "inventory-mount-duplicate",
    "inventory-mount-added",
    "inventory-mount-removed",
    "inventory-mount-malformed",
    "inventory-mounts-malformed",
    "inventory-mounts-missing",
    "inventory-host-mounts-reordered",
    "inventory-rows-reordered",
]


class RetentionTransport(DeliveredTransport):
    """Invoke the maintained inspector/refusal producer without SSH or Docker."""

    target_kind = "ssh"
    target = "test-target"
    target_identity: dict[str, str] | None = None

    def __init__(
        self,
        visibility: Path,
        *,
        mode: Literal[
            "ordinary",
            "disappear",
            "empty-view",
        ]
        | InventoryMode = "ordinary",
    ) -> None:
        """Select bounded scanner inputs and one explicit view fault."""
        super().__init__()
        self.visibility = visibility
        self.mode = mode

    def observation_command(self) -> list[str]:
        """Use a real bounded child with independently observed exit and EOFs."""
        return [
            sys.executable,
            "-m",
            "tests.integration.local.native.retention.executable_fixtures.native_retention_refusal",
            str(self.visibility),
            self.mode,
        ]


def cleanup_request(
    root: Path, *, settled: bool
) -> tuple[dict[str, object], OwnedState]:
    """Obtain actual original allocation pins, preserving its historical envelope."""
    root.mkdir(mode=0o700)
    state = OwnedState(
        root=root,
        run_id="0123456789abcdef-0001-system",
        token="a" * 64,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    pin = state.allocate()
    original: dict[str, object] = {
        "action": "retention_inspect",
        "timeout": 3,
        "host_root": str(root),
        "local_root": str(root),
        "root_pin": pin["root"],
        "pin": pin,
        "case_id": state.run_id,
        "run_id": state.run_id,
        "token": state.token,
        "uid": state.uid,
        "gid": state.gid,
        "image": "sha256:" + "b" * 64,
        "build_id": "c" * 32,
        "target_kind": "ssh",
        "target": "fixture",
        "target_identity": native_state.retention_target_identity(),
        "retention_resources": {
            "containers": [],
            "lobbies": [],
            "development_snapshot": None,
            "shared_container": None,
        },
    }
    original = record(json.loads(json.dumps(original)))
    request: dict[str, object] = {
        **original,
        "action": "image_retire_settled" if settled else "image_remove_state",
        "retention_original": original,
        "target_identity": None,
    }
    if settled:
        request.update(
            staging_settlement={
                **request,
                "schema": 1,
                "status": "failed",
                "cleanup_complete": True,
                "ended_utc": 1,
            },
            staging_intent={
                "schema": 1,
                "operation": "d" * 32,
                "directory": str(root / "private-cleanup"),
                "original_run": str(root / "private-original"),
            },
        )
    else:
        shutil.rmtree(state.path)
    return request, state
