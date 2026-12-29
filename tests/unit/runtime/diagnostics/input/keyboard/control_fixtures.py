"""Own real ordinary-user keyboard-control peers, files and descriptor cleanup."""

import json
import os
import select
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.keyboard.control import KeyboardControl
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt


class PhaseResources:
    """A real file/FD lifetime, deliberately not a simulated kernel keyboard."""

    def __init__(self, path: Path) -> None:
        """Keep test resource facts independent of the production source owner."""
        self.path = path
        self.descriptor: int | None = None
        self.identity: tuple[int, int] | None = None
        self.performed: list[str] = []
        self.admitted: list[dict[str, object]] = []
        self.aborts = 0
        self.fail_phase: str | None = None
        self.fail_cleanup = False

    def admit(self, process: OwnedProcess) -> None:
        """Record the actual SO_PEERCRED-selected process, not a supplied PID."""
        self.admitted.append(process_receipt(process))

    def perform(self, phase: str) -> dict[str, object]:
        """Acquire a real descriptor on idle and expose completed operations."""
        self.performed.append(phase)
        if phase == "idle":
            self.descriptor = os.open(
                self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
            )
            info = os.fstat(self.descriptor)
            self.identity = info.st_dev, info.st_ino
        if self.descriptor is not None:
            os.write(self.descriptor, (phase + "\n").encode())
        if phase == self.fail_phase:
            message = "Observed fixture operation failure"
            raise RuntimeError(message)
        return {
            "schema": 1,
            "phase": {"idle": "live", "withdraw": "withdrawn"}.get(phase, phase),
        }

    def abort(self) -> None:
        """Release the real FD and preserve a foreign replacement file."""
        self.aborts += 1
        if self.descriptor is not None:
            os.close(self.descriptor)
            self.descriptor = None
        if self.path.exists():
            info = self.path.lstat()
            if (info.st_dev, info.st_ino) == self.identity:
                self.path.unlink()
        if self.fail_cleanup:
            message = "Observed cleanup proof failure"
            raise RuntimeError(message)


@contextmanager
def phase_control(
    tmp_path: Path, *, guard: Callable[[], None] | None = None, wrong_uid: bool = False
) -> Iterator[tuple[KeyboardControl, PhaseResources]]:
    """Own a real Unix endpoint without device, privilege or stock dependencies."""
    resources = PhaseResources(tmp_path / "leased-file")
    control = KeyboardControl(
        path=tmp_path / "keyboard.sock",
        uid=os.getuid() + int(wrong_uid),
        gid=os.getgid(),
        admit=resources.admit,
        guard=(lambda: None) if guard is None else guard,
        perform=resources.perform,
        abort=resources.abort,
    )
    try:
        yield control, resources
    finally:
        control.close()


@contextmanager
def phase_peer(path: Path, *, raw: bool = False) -> Iterator[subprocess.Popen[str]]:
    """Launch maintained executable client code with ordinary real credentials."""
    with subprocess.Popen(  # noqa: S603 - maintained fixture executable with one owned socket path and fixed mode.
        [
            sys.executable,
            str(Path(__file__).with_name("executable_fixtures") / "client.py"),
            str(path),
            "raw" if raw else "client",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            assert process.stdout is not None
            assert select.select([process.stdout], [], [], 5)[0], (
                "Unix client did not connect"
            )
            assert process.stdout.readline() == "ready\n"
            yield process
        finally:
            if process.stdin is not None:
                process.stdin.close()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)


def submit_phase(
    control: KeyboardControl, process: subprocess.Popen[str], value: object
) -> None:
    """Queue a real peer request before the supervisor checks cancellation."""
    assert process.stdin is not None
    process.stdin.write(json.dumps(value) + "\n")
    process.stdin.flush()
    assert control.connection is not None
    assert select.select([control.connection], [], [], 5)[0], (
        "Peer did not submit request"
    )


def exchange_phase(
    control: KeyboardControl, process: subprocess.Popen[str], phase: str
) -> dict[str, object]:
    """Exercise the public client and server, including their actual wire reply."""
    submit_phase(control, process, phase)
    control.tick()
    assert process.stdout is not None
    assert select.select([process.stdout], [], [], 5)[0], (
        "Root reply did not reach client"
    )
    value: object = json.loads(process.stdout.readline())
    assert isinstance(value, dict)
    return {str(key): item for key, item in value.items()}
