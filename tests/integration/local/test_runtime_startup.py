"""Exercise complete integration dispatch and owned real-process cleanup."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from batocera_gow.runtime import input_transport, legacy_input, startup
from batocera_gow.runtime.selection import profile_selection

from .test_input_worker_behavior import BrokerProcesses, Clock

FIXTURES = Path(__file__).with_name("runtime_executable_fixtures")


def test_native_selection_execs_without_legacy_input_and_preserves_child_io(
    tmp_path: Path,
) -> None:
    """Native hands off one PID, not an extra worker or altered input stream."""
    process = subprocess.run(  # noqa: S603 - fixed executable observer, no shell.
        [sys.executable, str(FIXTURES / "selected_startup.py"), str(tmp_path)],
        stdin=subprocess.DEVNULL,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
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
    monkeypatch.setattr(input_transport, "STATUS", status)
    monkeypatch.setattr(
        legacy_input,
        "Path",
        lambda value: inert if str(value) == "/dev/uinput" else Path(value),
    )
    processes = BrokerProcesses()
    clock = Clock()
    monkeypatch.setattr(legacy_input, "start_process", processes)
    monkeypatch.setattr(
        legacy_input,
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


def test_packaged_startup_refuses_non_pid_one_before_any_integration() -> None:
    """An ordinary host process cannot allocate either runtime through this CLI."""
    assert os.getpid() != 1
    with pytest.raises(RuntimeError, match="root PID 1"):
        startup.main()
