"""Generation descriptor identity, private grant revocation and exec sealing."""

import errno
import os
from pathlib import Path

STDERR_FILENO = 2


def descriptors() -> set[int]:
    """Return currently open descriptors, excluding the expired listing handle."""
    result: set[int] = set()
    for entry in Path("/proc/self/fd").iterdir():
        number = int(entry.name)
        try:
            os.fstat(number)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            result.add(number)
    return result


def identity(info: os.stat_result) -> tuple[int, int, int]:
    """Bind a retained filesystem object to its device, inode and device number."""
    return info.st_dev, info.st_ino, info.st_rdev


def seal_creation_grant(directory: int, expected: tuple[int, int, int]) -> None:
    """Revoke the exact UInput alias and close every copy of its directory FD.

    Mark other non-stdio descriptors noninheritable so later stock commands
    cannot inherit the retained creator or readers. Refuse a replaced alias.
    """
    directory_identity = identity(os.fstat(directory))
    try:
        current = os.stat("uinput", dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        if identity(current) != expected:
            message = "Shortcut private grant changed"
            raise RuntimeError(message)
        os.unlink("uinput", dir_fd=directory)
    for number in descriptors():
        if identity(os.fstat(number)) == directory_identity:
            os.close(number)
    for number in descriptors():
        if identity(os.fstat(number)) == directory_identity:
            message = "Shortcut directory grant remained open"
            raise RuntimeError(message)
        if number > STDERR_FILENO:
            os.set_inheritable(number, False)  # noqa: FBT003 - positional-only OS API.
            if os.get_inheritable(number):
                message = "Shortcut descriptor remained inheritable"
                raise RuntimeError(message)
