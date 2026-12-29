"""Bounded helper launch refusal and owned-child settlement."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.ssh_config import SSHConfig
from tests.integration.local.native.coordination.tools import install_fixture_tools


def test_ssh_process_timeout_reaps_only_owned_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise a real hung transport process, never a native-success fixture."""
    pidfile = tmp_path / "ssh.pid"
    install_fixture_tools(
        tmp_path,
        monkeypatch,
        {
            "ssh": Path(__file__).parents[1]
            / "transport/executable_fixtures/hung_ssh.py"
        },
    )
    monkeypatch.setenv("NATIVE_TEST_PID", str(pidfile))
    unrelated = subprocess.Popen(  # noqa: S603 - Owned local sleeper in the selected interpreter.
        [sys.executable, str(Path(__file__).parents[2] / "processes/sleep_child.py")]
    )
    try:
        transport = SSHTransport(SSHConfig("fixture-only"), "unused")
        with pytest.raises(NativeError):
            transport.request({"action": "snapshot"}, 1)
        assert unrelated.poll() is None
        pid = int(pidfile.read_text(encoding="utf-8"))
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    finally:
        unrelated.terminate()
        unrelated.wait(timeout=3)


def test_unavailable_ssh_binary_is_a_bounded_transport_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Missing transport cannot be mistaken for empty native discovery."""
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(NativeError):
        SSHTransport(SSHConfig("fixture-only"), "unused").request(
            {"action": "snapshot"}, 1
        )
