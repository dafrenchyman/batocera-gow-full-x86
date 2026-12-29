"""Model external parent driver identities and retain actual child receipts."""

import base64
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from batocera_gow.common.records import record
from batocera_gow.host.native_request import exchange
from batocera_gow.host.qualification.parent import native, recovery

from .resources import FIXTURES

FIXTURE = FIXTURES / "parent_remote_process.py"


IMAGE = "sha256:" + "a" * 64

OWNER = "1" * 32


def configure_driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> dict[str, object]:
    """Replace only native host admission with a real local Docker-protocol child."""
    executable = tmp_path / "docker"
    shutil.copyfile(FIXTURE, executable)
    executable.chmod(0o700)
    monkeypatch.setenv(
        "PATH",
        str(Path(sys.executable).parent)
        + os.pathsep
        + str(tmp_path)
        + os.pathsep
        + os.environ.get("PATH", ""),
    )
    monkeypatch.setenv("PARENT_REMOTE_FIXTURE_ROOT", str(tmp_path))
    monkeypatch.setenv("PARENT_REMOTE_FIXTURE_MODE", mode)
    monkeypatch.setattr(native, "driver_docker", lambda: str(executable))
    monkeypatch.setattr(native, "native_arguments", lambda _docker, _request: [])
    return {
        "owner": OWNER,
        "image": IMAGE,
        "build_id": "f" * 32,
        "required_cases": 1,
        "selected_cases": ["test_parent_pointer[wayland]"],
        "debug": "0",
        "render_node": "/dev/dri/renderD128",
        "files": {
            "src/driver.py": base64.b64encode(b"# maintained fixture input\n").decode()
        },
    }


def operations(tmp_path: Path) -> list[list[str]]:
    """Read actual external invocations after they changed modeled Docker state."""
    return [
        json.loads(line)
        for line in (tmp_path / "operations.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]


def retained_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    mode: str = "collision",
) -> dict[str, object]:
    """Let the original helper really exit before a fresh saved-state operation."""
    request = configure_driver(tmp_path, monkeypatch, mode)
    observed = exchange(
        command=[sys.executable, str(FIXTURE), "retained", str(tmp_path / "docker")],
        payload=json.dumps(request).encode(),
        timeout=5,
    )
    envelope = record(json.loads(observed.stdout))
    assert envelope["ok"] is False
    failure = record(envelope["private_failure"])
    pin = record(failure["root_pin"])
    return {
        "owner": OWNER,
        "image": IMAGE,
        "build_id": "f" * 32,
        "required_cases": 1,
        "root_pin": pin,
        "retained_remote_root": failure["retained_remote_root"],
    }


class ParentRecoveryTransport:
    """Drive the actual saved-root consumer over the external Docker fixture."""

    target_kind: str = "ssh"
    target: str = "fixture"
    target_identity: dict[str, str] | None = None

    # The transport interface requires timeout; real recovery owns its deadline.
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:  # noqa: ARG002
        """Use actual saved-root recovery without changing its original deadline."""
        return recovery.recover(value)
