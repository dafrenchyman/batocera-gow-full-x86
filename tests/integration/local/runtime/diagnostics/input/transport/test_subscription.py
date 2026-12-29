"""Require the owned legacy daemon subscription and settle partial children."""

import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
    legacy_source,
    probe,
)


class DaemonProbe(probe.Probe):
    """Read an owned child's identity at the external supervisor status boundary."""

    def status(self) -> dict[str, object]:
        """Expose shortcut identity only while the allocated child is alive."""
        process = self.evmapy
        return {
            "sources": []
            if process is None or process.poll() is not None
            else [
                {
                    "name": "evmapy",
                    "source_pid": process.pid,
                    "sysname": "input42",
                    "node": "/fixture/event42",
                    "role": "shortcut",
                },
            ],
        }


@pytest.mark.parametrize("subscription", ["owned", "foreign", "multiple", "early-exit"])
def test_daemon_startup_requires_unique_owned_subscription_and_reaps_partial_child(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    subscription: str,
) -> None:
    """Require a unique owned controller subscription on a real local socket."""
    runtime = tmp_path / "evmapy"
    runtime.mkdir()
    work = tmp_path / "scratch"
    work.mkdir()
    owner = DaemonProbe()
    owner.work = work
    owner.work_identity = evidence.file_identity(work)
    owner.pad_node = "/fixture/event7"
    monkeypatch.setattr(legacy_source, "EVMAPY", runtime)
    monkeypatch.delenv("GOW_NATIVE_LEASE", raising=False)
    monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    children: list[subprocess.Popen[bytes]] = []
    original_popen = subprocess.Popen
    program = Path(__file__).parent / "executable_fixtures/evmapy_subscription.py"

    def start(
        command: list[str], *, stdout: int, stderr: int
    ) -> subprocess.Popen[bytes]:
        assert command == ["/usr/bin/evmapy"]
        child = original_popen(
            [sys.executable, str(program), str(runtime), subscription],
            stdout=stdout,
            stderr=stderr,
        )
        children.append(child)
        return child

    monkeypatch.setattr(subprocess, "Popen", start)
    try:
        if subscription == "owned":
            owner.start_evmapy()
            assert owner.shortcut_sysname == "input42"
            assert owner.source_records == [
                {
                    "role": "shortcut",
                    "name": "evmapy",
                    "sysname": "input42",
                    "node": "/fixture/event42",
                    "source_pid": children[0].pid,
                }
            ]
            assert children[0].poll() is None
            owner.stop_evmapy(graceful=True)
            assert owner.process_records == [
                {
                    "pid": children[0].pid,
                    "returncode": 0,
                    "forced_kill": False,
                }
            ]
        else:
            with pytest.raises(
                evidence.ProbeError,
                match=r"exited before readiness|subscribed outside",
            ):
                owner.start_evmapy()
            assert owner.source_records == []
    finally:
        try:
            owner.close()
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=3)
    assert len(children) == 1
    assert children[0].poll() is not None
    assert list(runtime.iterdir()) == []
    assert not work.exists()
