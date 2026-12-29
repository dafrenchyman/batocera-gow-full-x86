"""Delivered helper allocation and private operating-system failure facts."""

import json
import os
import subprocess
import sys
from importlib.resources import files
from pathlib import Path

import pytest

from batocera_gow.common.files import identity
from batocera_gow.common.records import NativeError, record
from batocera_gow.host.remote_payload.native.state import OwnedState
from tests.integration.local.native.coordination.startup_fixtures import (
    DeliveredStartupWorld,
)


def test_delivered_helper_allocates_real_state_without_host_imports(
    tmp_path: Path,
) -> None:
    """Run the exact SSH payload under isolated Python in a foreign cwd."""
    helper = files("batocera_gow.host").joinpath("remote_payload/native/request.py")
    uid, gid = os.getuid() or 1000, os.getgid() or 1000
    request: dict[str, object] = {
        "action": "allocate",
        "wolf_container": "unused",
        "api_socket": "/unused",
        "timeout": 2,
        "uid": uid,
        "gid": gid,
        "host_root": str(tmp_path),
        "root_pin": identity(tmp_path.stat()),
        "case_id": "d" * 32,
        "token": "synthetic-owner",
    }
    # The isolated interpreter executes checked package bytes with JSON stdin.
    completed = subprocess.run(  # noqa: S603
        [sys.executable, "-I", "-B", "-c", helper.read_text(encoding="utf-8")],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        cwd=tmp_path,
        timeout=5,
        check=False,
    )
    assert completed.returncode == 0
    response = record(json.loads(completed.stdout))
    assert response["ok"] is True
    home = tmp_path / "test-runs" / ("d" * 32)
    assert home.is_dir()
    pin = record(record(response["result"])["pin"])
    OwnedState(tmp_path, "d" * 32, "synthetic-owner", uid, gid).remove(pin)
    assert not home.exists()


def test_delivered_os_failure_keeps_errno_without_private_exception_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual missing-state failure crosses SSH only as a fixed category and errno."""
    world = DeliveredStartupWorld(tmp_path, monkeypatch, "unknown")
    missing = tmp_path / "synthetic-private-operation-path"
    request: dict[str, object] = {
        "action": "revoke",
        "wolf_container": "unused",
        "api_socket": "/unused",
        "timeout": 2,
        "uid": os.getuid() or 1000,
        "gid": os.getgid() or 1000,
        "host_root": str(missing),
        "case_id": "d" * 32,
        "token": "synthetic-owner",
        "pin": {},
    }
    with pytest.raises(NativeError, match=r"os/unclassified errno=2") as failure:
        world.transport.request(request, 5)
    assert "synthetic-private-operation-path" not in str(failure.value)
    assert not missing.exists()
