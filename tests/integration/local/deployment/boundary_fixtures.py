"""Modeled process and checked-target boundaries with real build evidence."""

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.deployment.evidence import DeliverySelection
from batocera_gow.host.deployment.operation import Remote
from batocera_gow.host.remote_payload.contracts import UI_REVISION
from batocera_gow.host.remote_payload.json_data import Json
from batocera_gow.runtime.emulators.media.roots import ContentRoots

IMAGE_ID = "sha256:" + "b" * 64


class ProcessBoundary:
    """Capture private stdin and model only the external process response."""

    def __init__(self, stdout: str, returncode: int = 0) -> None:
        """Select an external response without starting SSH or Docker."""
        self.stdout: str = stdout
        self.returncode: int = returncode
        self.calls: list[tuple[tuple[str, ...], str | None]] = []

    def __call__(
        self, args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Record argv separately from private input and return modeled output."""
        del check
        self.calls.append((tuple(args), stdin))
        return subprocess.CompletedProcess(
            args, self.returncode, self.stdout, "private-stderr-value"
        )


class TargetBoundary:
    """Model a checked target's read and write operations, not host decisions."""

    response: dict[str, Json]

    def __init__(self, response: dict[str, Json]) -> None:
        """Retain target observations and capture later diagnostic publication."""
        self.response = response
        self.requests: list[dict[str, Json]] = []

    def __call__(self, request: dict[str, Json]) -> dict[str, Json]:
        """Answer read requests and accept only the expected diagnostic write."""
        self.requests.append(request)
        if request["action"] in ("inspect", "logs", "prepare"):
            return self.response
        assert request["action"] == "write-diagnostics"
        return {"saved": True}


@pytest.fixture
def local_remote(tmp_path: Path) -> tuple[Remote, TargetBoundary, Path]:
    """Create real worktree build evidence with replaceable system boundaries."""
    (tmp_path / ".git").mkdir()
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    build_id = "a" * 32
    manifest: dict[str, Json] = {
        "schema": 2,
        "status": "success",
        "source_kind": "worktree",
        "build_id": build_id,
        "adapter_revision": "worktree",
        "local_image": "batocera-gow-full-experiment:batocera-v43.1-generic-build-"
        + build_id,
        "image_id": IMAGE_ID,
        "release": "43.1",
        "cpu_variant": "generic",
        "display_backend": "xwayland-openbox",
        "inventory_verified": True,
    }
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    target = TargetBoundary({"ui_revision": UI_REVISION, "prepared": True})
    instance = Remote(
        transport=target,
        paths=ProjectPaths(tmp_path),
        runner=ProcessBoundary("123\n"),
        content_roots=ContentRoots("/fixture/roms", "/fixture/bios"),
        selection=DeliverySelection(local=True),
    )
    return instance, target, output
