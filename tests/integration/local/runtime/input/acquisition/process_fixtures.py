"""Exercise owned input acquisition with real descriptors and confined metadata.

Kernel ioctl, pidfd_getfd, device creation and classifier execution are explicit
external boundaries. These tests do not qualify uinput or stock/native consumers.
"""

import errno
import os
import signal
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager

import pytest


@contextmanager
def bounded_child(command: list[str]) -> Iterator[subprocess.Popen[bytes]]:
    """Own one local child and terminate only its pinned pidfd during cleanup."""
    with subprocess.Popen(  # noqa: S603 - fixed local Python fixture argv.
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as child:
        descriptor = os.pidfd_open(child.pid)
        try:
            yield child
        finally:
            try:
                if child.poll() is None:
                    try:
                        child.communicate(input=b"x", timeout=5)
                    except subprocess.TimeoutExpired:
                        signal.pidfd_send_signal(descriptor, signal.SIGTERM)
                        child.wait(timeout=5)
            finally:
                os.close(descriptor)


@contextmanager
def pidfd_close_failure(
    descriptor: int, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Raise after a real descriptor close to exercise remaining cleanup callbacks."""
    original_close = os.close

    def close(number: int) -> None:
        original_close(number)
        if number == descriptor:
            raise OSError(errno.EIO, "pidfd close failed")

    with monkeypatch.context() as boundary:
        boundary.setattr(os, "close", close)
        yield
