"""Observe original resource startup."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.native import target
from batocera_gow.host.remote_payload.native.observations.startup import (
    startup_processes,
)
from tests.integration.local.native.observations.protocol_fixtures import (
    CONTAINER,
    ProcessTranscript,
    allow_owned,
)

IMAGE_ID = "sha256:" + "b" * 64


@pytest.mark.parametrize("log_case", ["complete", "partial", "oversized"])
def test_native_incomplete_evidence_observes_only_fixed_bounded_startup_findings(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    monkeypatch: pytest.MonkeyPatch,
    log_case: str,
) -> None:
    """Bound, reap and close real local child pipes without retaining raw logs."""
    request, home, boundary = native_run
    container = allow_owned(boundary, home)
    container["State"] = {
        "Running": False,
        "Paused": False,
        "Restarting": False,
        "Dead": False,
        "OOMKilled": False,
        "ExitCode": 1,
        "Pid": 0,
    }
    boundary.docker("inspect", CONTAINER, output=[container])
    original_popen = subprocess.Popen
    children: list[subprocess.Popen[bytes]] = []

    def start_local_pipe(
        args: list[str],
        *,
        stdin: int,
        stdout: int,
        stderr: int,
    ) -> subprocess.Popen[bytes]:
        """Supply harmless local bytes through a real pipe instead of Docker."""
        assert args[0] == "docker"
        assert args[1] in {"logs", "top"}
        program = Path(__file__).parent / "executable_fixtures/startup_pipe.py"
        child = original_popen(
            [sys.executable, str(program), args[1], log_case],
            stdin=stdin,
            stdout=stdout,
            stderr=stderr,
        )
        children.append(child)
        return child

    monkeypatch.setattr(subprocess, "Popen", start_local_pipe)
    request.update(action="collect", files=["startup.json"])
    result = target.Operations(request).dispatch()
    observation = native_records.record(result["startup_observation"])
    assert result["files"] == {}
    assert result["unavailable"] == []
    assert observation["container"] == "present"
    assert observation["logs"] == {
        "status": "truncated" if log_case == "oversized" else "complete",
        "failure_codes": ["runtime-dbus-timeout"] if log_case == "complete" else [],
    }
    assert observation["processes"] == {
        "status": "complete",
        "roles": [
            {"role": "emulationstation", "pid": 21, "parent_pid": 1, "uid": 1000}
        ],
    }
    assert "private-" not in json.dumps(result)
    assert len(children) == 2
    assert all(
        child.poll() is not None and child.stdout is not None and child.stdout.closed
        for child in children
    )
    assert list((home / ".native-evidence").iterdir()) == []


def test_stock44_startup_roles_exclude_private_arguments() -> None:
    """Actual44 executable/script shapes retain roles without exposing argv."""
    observed = startup_processes(
        b"PID PPID UID COMMAND\n"
        b"10 1 1000 /usr/bin/python3.14 /opt/gow-full-x86/runtime.py "
        b"native-client private\n"
        b"11 1 1000 /usr/bin/python3.14 /opt/gow-full-x86/stock_hotkeys.py private\n"
        b"13 1 1000 /usr/bin/python3.14 /opt/gow-full-x86/native_frontend.py private\n"
        b"14 1 1000 /usr/bin/labwc private\n"
        b"15 1 0 /sbin/udevd --resolve-names=never\n",
        "complete",
    )

    assert observed["status"] == "complete"
    roles = observed["roles"]
    assert isinstance(roles, list)
    assert [role["role"] for role in roles] == [
        "runtime-native-client",
        "stock-hotkeys",
        "frontend-observer",
        "window-manager",
        "stock-udev",
    ]
    assert "private" not in json.dumps(observed)


def test_startup_process_observation_selects_roles_without_arguments() -> None:
    """Recognized roles retain numeric identities but discard private process args."""
    observed = startup_processes(
        b"PID PPID UID COMMAND\n"
        b"10 1 1000 python3 /opt/gow-full-x86/runtime.py frontend private-title\n"
        b"11 10 1000 retroarch /private/roms/game.zip\n"
        b"12 1 1000 arbitrary-process bearer-private\n",
        "complete",
    )
    assert observed == {
        "status": "complete",
        "roles": [
            {"role": "runtime-frontend", "pid": 10, "parent_pid": 1, "uid": 1000},
            {"role": "retroarch", "pid": 11, "parent_pid": 10, "uid": 1000},
        ],
    }
    assert "private" not in json.dumps(observed)
    assert startup_processes(b"PID PPID UID COMMAND\ninvalid row\n", "complete") == {
        "status": "unavailable",
        "roles": [],
    }
