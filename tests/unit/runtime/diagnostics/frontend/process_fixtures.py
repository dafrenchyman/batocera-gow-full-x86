"""Own the real confined frontend process and its parent."""

import os
import select
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.frontend.identity import confined_process
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.processes import process_identity


def owned_root_command(*command: str) -> list[str]:
    """Run an owned fixture command with the required root credentials."""
    if os.geteuid() == 0:
        return list(command)
    executable = shutil.which("sudo")
    assert executable is not None
    return [executable, "-n", *command]


@dataclass
class OwnedFrontend:
    """Retain the real frontend and its independently controlled live parent."""

    pid: int
    parent: subprocess.Popen[bytes]

    def finish_preparing(self) -> None:
        """Have the original frontend publish the prepared fixture frame."""
        assert self.parent.stdin is not None
        assert self.parent.stdout is not None
        self.parent.stdin.write(b"m")
        self.parent.stdin.flush()
        assert select.select([self.parent.stdout], [], [], 5)[0]
        assert self.parent.stdout.readline() == b"menu\n"

    def reparent(self) -> None:
        """Exit the actual parent, then observe the frontend's changed ancestry."""
        original = process_identity(self.pid)
        assert self.parent.stdin is not None
        self.parent.stdin.write(b"r")
        self.parent.stdin.flush()
        assert self.parent.wait(timeout=5) == 0
        assert process_identity(self.pid) != original


def close_owned_frontend(
    parent: subprocess.Popen[bytes], pid: int | None, descriptor: int | None
) -> None:
    """Stop only the pinned fixture and reap its parent, including after adoption."""
    try:
        if pid is not None:
            with suppress(ProcessLookupError):
                os.kill(pid, 15)
        if parent.poll() is None:
            assert parent.stdin is not None
            parent.stdin.write(b"s")
            parent.stdin.flush()
        parent.wait(timeout=5)
        if descriptor is not None:
            assert select.select([descriptor], [], [], 5)[0]
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if parent.stdin is not None:
            parent.stdin.close()
        if parent.stdout is not None:
            parent.stdout.close()


@pytest.fixture
def owned_frontend(tmp_path: Path) -> Iterator[OwnedFrontend]:
    """Own a capability-free frontend beneath an inaccessible sudo monitor."""
    if os.getuid() == 0:
        pytest.skip("the normal observer is an unprivileged application")
    executable = tmp_path / "emulationstation"
    shutil.copyfile(Path(sys.executable).resolve(), executable)
    executable.chmod(0o755)
    setpriv = shutil.which("setpriv")
    assert setpriv is not None
    child = subprocess.Popen(  # noqa: S603 - root only drops to this caller for an owned stdlib fixture.
        owned_root_command(
            setpriv,
            "--reuid",
            str(os.getuid()),
            "--regid",
            str(os.getgid()),
            "--groups",
            ",".join(map(str, os.getgroups())),
            "--inh-caps=-all",
            "--ambient-caps=-all",
            "--bounding-set=-all",
            "--no-new-privs",
            "--",
            "env",
            "PYTHONHOME=" + sys.base_prefix,
            "PYTHONPATH=" + os.pathsep.join(sys.path),
            str(Path(sys.executable).resolve()),
            "-S",
            str(Path(__file__).with_name("executable_fixtures") / "frontend_parent.py"),
            str(executable),
        ),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    app_pid: int | None = None
    app_handle: int | None = None
    try:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 5)[0]
        assert child.stdout.readline() == b"ready\n"
        for proc in Path("/proc").iterdir():
            try:
                if proc.name.isdecimal() and (proc / "exe").resolve() == executable:
                    app_pid = int(proc.name)
                    break
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
        assert app_pid is not None
        app_handle = os.pidfd_open(app_pid)
        with pytest.raises(PermissionError):
            Path(f"/proc/{child.pid}/exe").resolve(strict=True)
        with pytest.raises(DiagnosticError, match="identity differs"):
            confined_process(
                app_pid, uid=os.getuid() + 1, gid=os.getgid(), ancestor=os.getpid()
            )
        with pytest.raises(DiagnosticError, match=r"outside.*ancestry"):
            confined_process(
                app_pid, uid=os.getuid(), gid=os.getgid(), ancestor=app_pid
            )
        assert (
            confined_process(
                app_pid, uid=os.getuid(), gid=os.getgid(), ancestor=os.getpid()
            )["capability_free"]
            is True
        )
        yield OwnedFrontend(pid=app_pid, parent=child)
    finally:
        close_owned_frontend(parent=child, pid=app_pid, descriptor=app_handle)
