"""Preserve complete backend selection and real exec or broker settlement."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import batocera_gow.runtime.input.legacy as input_legacy
import batocera_gow.runtime.input.packets as input_packets
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.session import startup
from tests.integration.local.runtime.input.broker_fixtures import BrokerProcesses, Clock

from .executables import EXECUTABLE_FIXTURES as FIXTURES


@pytest.mark.parametrize("debug", ["0", "1"])
def test_native_selection_execs_without_legacy_input_and_preserves_child_io(
    tmp_path: Path, debug: str
) -> None:
    """Native hands off one PID, not an extra worker or altered input stream."""
    process = subprocess.run(  # noqa: S603 - fixed executable observer, no shell.
        [sys.executable, str(FIXTURES / "selected_startup.py"), str(tmp_path)],
        stdin=subprocess.DEVNULL,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path), "GOW_DEBUG": debug},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert process.returncode == 37, process.stderr
    before = json.loads(process.stdout)
    application = json.loads((tmp_path / "application.json").read_text())
    descendant = json.loads((tmp_path / "descendant.json").read_text())
    assert application["pid"] == before["before_exec_pid"]
    assert application["descendant_status"] == 0
    for observation in (application, descendant):
        assert observation["read"] == ""
        assert observation["debug"] == debug
        assert observation["stat"][-1] == observation["null_rdev"]
        assert "stat_errno" not in observation


@pytest.mark.skipif(not hasattr(os, "pidfd_open"), reason="Linux pidfds are required")
def test_legacy_selection_runs_owned_broker_and_reaps_both_children(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Legacy owns its worker/application without needing native compositor facts."""
    status = tmp_path / "status.json"
    inert = tmp_path / "uinput"
    inert.write_bytes(b"modeled external device boundary")
    monkeypatch.setattr(input_packets, "STATUS", status)
    monkeypatch.setattr(
        input_legacy,
        "Path",
        lambda value: inert if str(value) == "/dev/uinput" else Path(value),
    )
    processes = BrokerProcesses()
    clock = Clock()
    monkeypatch.setattr(input_legacy, "start_process", processes)
    monkeypatch.setattr(
        input_legacy,
        "time",
        SimpleNamespace(monotonic=clock.monotonic, sleep=clock.sleep),
    )
    handlers = {
        number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)
    }
    try:
        with pytest.raises(RuntimeError, match="input transport readiness timed out"):
            startup.launch(
                ["fixture-legacy-application"],
                (os.getuid(), os.getgid()),
                profile_selection("batocera-v43.1-generic"),
            )
        record = json.loads(status.read_text())
        assert record["ready"] is False
        assert record["sources"] == []
        assert record["error"] == "input transport readiness timed out"
        assert len(processes.children) == 2
        assert all(process.poll() is not None for process in processes.children)
        assert not status.with_suffix(".partial").exists()
        assert all(signal.getsignal(number) == old for number, old in handlers.items())
    finally:
        for process in processes.children:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=3)


def test_packaged_startup_refuses_non_pid_one_before_any_integration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An ordinary host process cannot allocate either runtime through this CLI."""
    monkeypatch.setenv("GOW_DEBUG", "0")
    assert os.getpid() != 1
    with pytest.raises(RuntimeError, match="root PID 1"):
        startup.main()


@pytest.mark.parametrize("debug", ["0", "1"])
def test_debug_refusal_is_observation_only(debug: str) -> None:
    """The same real startup guard refuses with actionable stderr in both modes."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "batocera_gow.runtime.session.startup",
            "--",
            "/not-launched",
        ],
        env={**os.environ, "GOW_DEBUG": debug},
        capture_output=True,
        text=True,
        timeout=3,
        check=False,
    )
    assert result.returncode == 1
    assert "runtime startup must be root PID 1 in a private container" in result.stderr
    lines = [line for line in result.stderr.splitlines() if line.startswith("{")]
    assert bool(lines) is (debug == "1")
    if lines:
        event = json.loads(lines[-1])
        assert event["operation"] == "identity"
        assert event["outcome"] == "refused"
        assert event["facts"] == {"error": "RuntimeError", "reason": "operation"}


def test_invalid_debug_refuses_before_startup_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Policy errors remain actionable without echoing their private input."""
    monkeypatch.setenv("GOW_DEBUG", "PRIVATE-POLICY")
    with pytest.raises(ValueError, match="GOW_DEBUG must be exactly 0 or 1") as failure:
        startup.main()
    assert "PRIVATE" not in str(failure.value)
