"""Honor stock frontend restart flags while restoring borrowed resources."""

import os
import signal
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

import pytest

from batocera_gow.runtime.session import legacy_frontend as runtime
from batocera_gow.runtime.session import process as session_process

from .executables import EXECUTABLE_FIXTURES, fixture_executable


class FrontendProcesses:
    """Replace stock executables with owned Python processes and literal results."""

    def __init__(self, directory: Path, stop_flag: str) -> None:
        """Select which stock flag the first frontend process creates."""
        self.directory: Path = directory
        self.stop_flag: str = stop_flag
        self.calls: list[tuple[list[str], dict[str, str]]] = []

    def __call__(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Record selected frontend inputs and run an independently specified child."""
        assert env is not None
        self.calls.append((list(command), dict(env)))
        flag = self.stop_flag if len(self.calls) == 1 else ""
        return session_process.launch_process(
            [
                sys.executable,
                str(EXECUTABLE_FIXTURES / "frontend_flag.py"),
                flag,
                str(self.directory),
            ],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )


@pytest.mark.parametrize(
    "flag", ["restart.please", "reboot.please", "shutdown.please", ""]
)
def test_frontend_flags_control_restarts_and_restore_caller_resources(
    flag: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Honor stock restart/quit decisions without changing the caller's cwd or env."""
    userdata = tmp_path / "userdata"
    userdata.mkdir()
    executable = tmp_path / "batocera-settings-get"
    fixture_executable(executable)
    monkeypatch.setenv("PATH", str(tmp_path))
    original_chdir = os.chdir

    def enter_userdata(path: str | Path) -> None:
        original_chdir(userdata if str(path) == "/userdata" else path)

    monkeypatch.setattr(os, "chdir", enter_userdata)
    cwd = Path.cwd()
    handlers = {
        number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)
    }
    process_factory = FrontendProcesses(tmp_path, flag)
    frontend = runtime.Frontend(process_factory, time.monotonic, time.sleep)
    env = dict(os.environ, LANG="caller-language")
    result = frontend.run(env, tmp_path, ["fixture-frontend", "--windowed"])
    assert result == (0 if flag in {"reboot.please", "shutdown.please"} else 7)
    assert len(process_factory.calls) == (2 if flag == "restart.please" else 1)
    assert process_factory.calls[0][0] == ["fixture-frontend", "--windowed"]
    if flag == "restart.please":
        assert process_factory.calls[1][0] == [
            "fixture-frontend",
            "--windowed",
            "--no-startup-game",
        ]
    assert all(
        environment["LANG"] == "fr_FR.UTF-8" for _, environment in process_factory.calls
    )
    assert env["LANG"] == "caller-language"
    assert Path.cwd() == cwd
    assert all(
        signal.getsignal(number) == handler for number, handler in handlers.items()
    )
    assert not any((tmp_path / name).exists() for name in runtime.Frontend.FLAGS)
    assert frontend.children == []
