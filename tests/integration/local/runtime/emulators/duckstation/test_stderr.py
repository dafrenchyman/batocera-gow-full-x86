"""Preserve inherited stderr backpressure and real privilege-drop exec behavior."""

import errno
import fcntl
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from .wrapper_fixtures import EXECUTABLE_FIXTURES


def _fill_stderr_socket(sender: socket.socket) -> bytes:
    """Fill the small kernel send buffer before the wrapper is started."""
    block = b"F" * 512
    for queued in range(64):
        try:
            assert sender.send(block, socket.MSG_DONTWAIT) == len(block)
        except BlockingIOError:
            assert queued > 0
            return block * queued
    pytest.fail("Unix stream stderr did not reach backpressure")


@pytest.mark.parametrize("debug", ["0", "1"])
@pytest.mark.parametrize("full", [False, True], ids=["available", "full"])
@pytest.mark.parametrize("transport", ["pipe", "unix-stream"])
def test_unread_stderr_preserves_exec(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    debug: str,
    transport: str,
    *,
    full: bool,
) -> None:
    """Inherited pipe and uvloop-style stderr keep the same stock exec behavior."""
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=Vulkan\n", encoding="utf-8")
    child = tmp_path / "stock-consumer"
    shutil.copyfile(EXECUTABLE_FIXTURES / "stock_consumer.py", child)
    child.chmod(0o755)
    filler = b""
    if transport == "pipe":
        read_fd, write_fd = os.pipe()
    else:
        sender, receiver = socket.socketpair()
        with sender, receiver:
            sender.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1)
            if full:
                filler = _fill_stderr_socket(sender)
            read_fd, write_fd = receiver.detach(), sender.detach()
    with (
        os.fdopen(read_fd, "rb") as reader,
        os.fdopen(write_fd, "wb", buffering=0) as inherited,
    ):
        before_flags = fcntl.fcntl(inherited, fcntl.F_GETFL)
        assert not before_flags & os.O_NONBLOCK
        if full and transport == "pipe":
            filler = b"F" * fcntl.fcntl(inherited, fcntl.F_GETPIPE_SZ)
            assert inherited.write(filler) == len(filler)
        result = subprocess.run(  # noqa: S603 - maintained wrapper and exec consumer.
            [
                sys.executable,
                str(EXECUTABLE_FIXTURES / "duckstation_launch.py"),
                str(settings),
                str(child),
                str(tmp_path / "discovery"),
                "success",
            ],
            env={**os.environ, "GOW_DEBUG": debug},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=inherited,
            text=True,
            timeout=3,
            check=False,
        )
        assert result.returncode == 0
        observed = json.loads(result.stdout)
        assert observed["debug"] == debug
        assert observed["stderr_flags"] == before_flags
        assert fcntl.fcntl(inherited, fcntl.F_GETFL) == before_flags
        inherited.close()
        output = reader.read()
    if full:
        assert output == filler
    else:
        lines = output.splitlines(keepends=True)
        assert len(lines) <= 32
        assert len(output) <= 8192
        assert all(len(line) <= 512 and line.endswith(b"\n") for line in lines)
        operations = [json.loads(line)["operation"] for line in lines]
        assert operations == (
            ["settings", "correction", "exec"] if debug == "1" else []
        )
    assert b"private disc" not in output


@pytest.mark.parametrize("debug", ["0", "1"])
@pytest.mark.parametrize("full", [False, True], ids=["available-pipe", "full-pipe"])
@pytest.mark.parametrize("route", ["direct", "stock"])
def test_root_owned_stderr_survives_actual_privilege_drop(
    debug: str, route: str, *, full: bool
) -> None:
    """The app emits despite denied reopening and stock's close_fds boundary."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("authorized local root subprocess requires sudo")
    result = subprocess.run(  # noqa: S603 - authorized maintained isolated root fixture.
        [
            sudo,
            "-n",
            sys.executable,
            str(EXECUTABLE_FIXTURES / "restricted_debug_pipe.py"),
            "root",
            debug,
            "full" if full else "available",
            route,
        ],
        capture_output=True,
        text=True,
        timeout=8,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout)
    assert observed["returncode"] == 0, observed
    before, consumer = map(json.loads, observed["stdout"].splitlines())
    assert before["uid"] == before["gid"] == 1000
    assert before["groups"] == []
    assert before["uids"] == before["gids"] == [1000, 1000, 1000]
    assert before["capabilities"] == {"CapPrm": 0, "CapEff": 0, "CapAmb": 0}
    assert before["reopen_errno"] == errno.EACCES
    assert before["capability_present"] is (route == "direct")
    assert observed["pipe_uid"] == 0
    assert observed["pipe_mode"] == 0o600
    assert observed["unchanged_identity"]
    assert not observed["before_flags"] & os.O_NONBLOCK
    assert (
        observed["after_flags"]
        == before["stderr_flags"]
        == consumer["stderr_flags"]
        == observed["before_flags"]
    )
    assert consumer["uid"] == consumer["gid"] == 1000
    assert consumer["groups"] == []
    assert consumer["descriptors"] == before["descriptors"]
    assert consumer["debug"] == debug
    assert consumer["argv"] == ["-batch", "-nogui", "--", "private disc.chd"]
    output = observed["stderr"]
    if full:
        assert observed["full_bytes"] > 0
        assert output == "F" * observed["full_bytes"]
    else:
        lines = output.splitlines(keepends=True)
        assert bool(lines) is (debug == "1")
        assert len(lines) <= 32
        assert len(output.encode()) <= 8192
        assert all(len(line.encode()) <= 512 and line.endswith("\n") for line in lines)
        if lines:
            events = list(map(json.loads, lines))
            assert events[0]["operation"] == "settings"
            assert events[-1]["operation"] == "exec"
            assert all(event["component"] == "duckstation" for event in events)
    assert "private disc" not in output
