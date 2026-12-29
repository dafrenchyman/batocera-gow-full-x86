"""Cleanup fixtures."""

import subprocess
import sys
from collections.abc import (
    Iterator,
)
from pathlib import Path

import pytest

from batocera_gow.runtime.display.x11 import (
    Desktop,
)


class DisplayHandle(Desktop):
    """Represent an owned external display handle, not X11 implementation behavior."""

    # This handle fixture must not open the base's real X11 connection.
    def __init__(self, *, fail_close: bool) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Track close attempts and optionally raise an external display error."""
        self.closed: bool = False
        self.fail_close: bool = fail_close

    def close(self) -> None:
        """Release the owned handle before exposing the configured I/O error."""
        self.closed = True
        if self.fail_close:
            message = "private display failure detail"
            raise OSError(message)


class PadHandle:
    """Record destruction of a device transferred to the probe."""

    def __init__(self, *, fail_close: bool) -> None:
        """Track only this handle's external write and close operations."""
        self.fd: int = -1
        self.closed: bool = False
        self.fail_close: bool = fail_close
        self.events: list[tuple[int, int, int]] = []

    def write(self, event_type: int, code: int, value: int) -> None:
        """Retain submitted kernel event fields without interpreting mappings."""
        self.events.append((event_type, code, value))

    def syn(self) -> None:
        """Retain the synchronization boundary as a device event."""
        self.events.append((0, 0, 0))

    def close(self) -> None:
        """Retire the owned handle or report a configured device-close error."""
        self.closed = True
        if self.fail_close:
            message = "private uinput failure detail"
            raise OSError(message)


@pytest.fixture
def local_children() -> Iterator[list[subprocess.Popen[bytes]]]:
    """Reap every disposable child even when a probe operation fails."""
    children: list[subprocess.Popen[bytes]] = []
    try:
        yield children
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=3)
            if child.stdout is not None:
                child.stdout.close()


def start_child(children: list[subprocess.Popen[bytes]]) -> subprocess.Popen[bytes]:
    """Start a local private-output producer and transfer it to fixture ownership.

    Args:
        children: Fixture-owned processes guaranteed to be reaped after the test.

    Returns:
        A live process with an owned binary stdout pipe.
    """
    child = subprocess.Popen(  # noqa: S603 - Fixed local program and current interpreter.
        [
            sys.executable,
            "-I",
            str(
                Path(__file__).parent / "executable_fixtures/private_output_sleeper.py"
            ),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    children.append(child)
    return child
