"""Supply owned child processes at the legacy stock boundary."""

import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

from batocera_gow.runtime.session import process as session_process

from .executables import EXECUTABLE_FIXTURES


class SessionProcesses:
    """Supply real local children for display, bus, daemon and frontend roles."""

    def __init__(self, directory: Path, configuration: Path) -> None:
        """Borrow the private session directory used for readiness effects."""
        self.directory: Path = directory
        self.children: list[subprocess.Popen[bytes]] = []
        self.environments: list[dict[str, str]] = []
        self.configuration: Path = configuration
        self.timing_at_frontend: bytes | None = None

    def __call__(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Allocate processes whose readiness is visible through files and procfs."""
        assert env is not None
        self.environments.append(dict(env))
        if command[0] == "dbus-daemon":
            program = EXECUTABLE_FIXTURES / "session_bus.py"
            arguments = [str(self.directory / "bus")]
        elif command[0] == "fixture-frontend":
            self.timing_at_frontend = self.configuration.read_bytes()
            program = EXECUTABLE_FIXTURES / "session_frontend.py"
            arguments = [str(self.directory / "frontend.json")]
        else:
            program = EXECUTABLE_FIXTURES / "session_daemon.py"
            arguments = []
        child = session_process.launch_process(
            [sys.executable, str(program), *arguments],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )
        self.children.append(child)
        return child


def stock_environment_fixture(
    *, env: Mapping[str, str], runtime: Path, role: str
) -> tuple[dict[str, str], dict[str, str]]:
    """Stand in for unavailable stock NVIDIA discovery during allocation tests."""
    assert runtime == Path(env["GOW_CHILD_RUNTIME"])
    assert role == "legacy-x11"
    return dict(env), dict(env)


def stock_audio_fixture() -> None:
    """Skip only the external stock ALSA plugin prerequisite for setup failures."""
