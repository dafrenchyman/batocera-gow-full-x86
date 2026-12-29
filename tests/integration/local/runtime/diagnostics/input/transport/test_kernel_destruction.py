"""Close every retained creator descriptor without touching foreign input."""

import errno
import os
import pty
from contextlib import closing
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.transport import observations as diagnostic
from batocera_gow.runtime.input.process_pins import OwnedProcess


def test_creator_scan_closes_every_retained_copy_but_no_foreign_descriptor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only UI_GET_SYSNAME is modeled; FD duplication/closure and pidfd are real."""
    master, creator = pty.openpty()
    copies = [creator, os.dup(creator), os.dup(creator)]
    foreign = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    identity = os.fstat(creator)

    def kernel_sysname(descriptor: int) -> str:
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino, info.st_rdev) == (
            identity.st_dev,
            identity.st_ino,
            identity.st_rdev,
        ):
            return "input-receiver-owned"
        raise OSError(errno.ENOTTY, "not the modeled creator")

    monkeypatch.setattr(diagnostic, "sysname", kernel_sysname)
    try:
        with closing(OwnedProcess(os.getpid())) as pin:
            before = diagnostic.creator_descriptors(pin, "input-receiver-owned")
            actual: list[int] = []
            for row in before:
                descriptor = row["fd"]
                assert type(descriptor) is int
                actual.append(descriptor)
            assert sorted(actual) == sorted(copies)
            closed = diagnostic.close_creator_duplicates("input-receiver-owned")
            assert sorted(closed) == sorted(copies)
            assert diagnostic.creator_descriptors(pin, "input-receiver-owned") == []
        for descriptor in copies:
            with pytest.raises(OSError, match="Bad file descriptor") as error:
                os.fstat(descriptor)
            assert error.value.errno == errno.EBADF
        assert os.fstat(foreign).st_rdev == Path("/dev/null").stat().st_rdev
    finally:
        for descriptor in [*copies, master, foreign]:
            try:
                os.close(descriptor)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
