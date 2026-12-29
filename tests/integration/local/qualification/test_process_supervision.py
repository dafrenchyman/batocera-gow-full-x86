"""Preserve real owned command I/O, signals and detached descendant cleanup."""

import json
import os
import select
import shutil
import signal
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from batocera_gow.host.qualification.commands import SystemProcesses
from tests.integration.local.qualification.build_fixtures import EXECUTABLE_FIXTURES


@pytest.mark.parametrize("completion", ["normal", "timeout", "interruption"])
@pytest.mark.parametrize("child_signal", ["default", "ignored"])
def test_fast_intermediate_exit_cannot_leak_detached_descendants(
    tmp_path: Path, completion: str, child_signal: str
) -> None:
    """Use a separate subreaper guardian so even a regressed owner cannot orphan."""
    marker = tmp_path / "started.json"
    target = tmp_path / "target.py"
    shutil.copyfile(EXECUTABLE_FIXTURES / "detached_target.py", target)
    target.chmod(0o600)
    guardian = tmp_path / "guardian.py"
    shutil.copyfile(EXECUTABLE_FIXTURES / "guardian.py", guardian)
    guardian.chmod(0o600)
    output = tmp_path / "guardian.json"
    errors = tmp_path / "guardian-errors"
    pid = os.posix_spawn(
        sys.executable,
        [
            sys.executable,
            str(guardian),
            str(target),
            str(marker),
            completion,
            child_signal,
            str(EXECUTABLE_FIXTURES / "guard_idle.py"),
        ],
        os.environ,
        setsid=True,
        file_actions=[
            (os.POSIX_SPAWN_OPEN, 1, str(output), os.O_WRONLY | os.O_CREAT, 0o600),
            (os.POSIX_SPAWN_OPEN, 2, str(errors), os.O_WRONLY | os.O_CREAT, 0o600),
        ],
    )
    _, status = os.waitpid(pid, 0)
    assert os.waitstatus_to_exitcode(status) == 0, errors.read_text(encoding="utf-8")
    observed = json.loads(output.read_bytes())
    assert observed["outcome"] == (
        "returned-23" if completion == "normal" else completion
    )
    assert observed["owned_processes_absent"] is True
    assert observed["unrelated_guard_survived"] is True
    assert observed["guardian_children_remaining"] == []


@pytest.mark.parametrize("exit_code", [37, -signal.SIGTERM])
def test_owned_supervision_preserves_command_io_settings_and_exit(
    tmp_path: Path, exit_code: int
) -> None:
    """The private status channel must not consume stdin or mix with target output."""
    environment = dict(os.environ, EXPECTED_DIRECTORY=str(tmp_path))
    result = SystemProcesses().run(
        [sys.executable, str(EXECUTABLE_FIXTURES / "command_io.py"), str(exit_code)],
        cwd=tmp_path,
        environment=environment,
        timeout=3,
        data="private stdin\n",
    )
    assert result.returncode == exit_code
    assert result.stdout == "out\ufffd\n"
    assert result.stderr == "err\ufffd\n"


def test_owned_supervision_delivers_large_input_after_blocked_reader(
    tmp_path: Path,
) -> None:
    """A first communication timeout must not strand the remaining stdin bytes."""
    payload = "start:" + "á" * (1024 * 1024) + ":end"
    data = json.dumps({"payload": payload, "sequence": [0, 17, 31]}, ensure_ascii=False)
    endpoint = tmp_path / "reader-gate"
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(endpoint))
        listener.listen(1)
        listener.settimeout(5)
        with ThreadPoolExecutor(max_workers=1) as executor:
            result = executor.submit(
                SystemProcesses().run,
                command=[
                    sys.executable,
                    str(EXECUTABLE_FIXTURES / "blocked_reader.py"),
                    str(endpoint),
                ],
                cwd=tmp_path,
                environment=os.environ,
                timeout=3,
                data=data,
            )
            connection, _address = listener.accept()
            with connection:
                ready = json.loads(connection.recv(4096))
                capacity = ready["pipe_capacity"]
                if capacity is not None:
                    assert len(data.encode()) > capacity
                # Readable stdin proves delivery has begun. Keep its reader
                # gated across the owner's first 100 ms communication interval.
                assert not select.select([connection], [], [], 0.25)[0]
                assert not result.done()
                connection.sendall(b"read-input")
            completed = result.result(timeout=8)
    assert completed.returncode == 0
    assert completed.stderr == ""
    assert json.loads(completed.stdout) == {
        "characters": 1024 * 1024 + 10,
        "prefix": "start:",
        "suffix": ":end",
        "sequence": [0, 17, 31],
    }
    with pytest.raises(ProcessLookupError):
        os.kill(ready["pid"], 0)


def test_owned_command_restores_exec_signal_defaults(tmp_path: Path) -> None:
    """An external shell must not inherit Python's ignored broken-pipe signal."""
    shell = shutil.which("sh")
    assert shell is not None
    result = SystemProcesses().run(
        [shell, "-c", "kill -PIPE $$; exit 37"],
        cwd=tmp_path,
        environment=os.environ,
        timeout=3,
    )
    assert result.returncode == -signal.SIGPIPE


def test_unstartable_owned_command_has_fixed_private_error(tmp_path: Path) -> None:
    """Failure to exec cannot echo private argv and still preserves OS error type."""
    with pytest.raises(FileNotFoundError, match="Owned local command could not start"):
        SystemProcesses().run(
            [str(tmp_path / "private-missing-command")],
            cwd=tmp_path,
            environment=os.environ,
            timeout=3,
        )
