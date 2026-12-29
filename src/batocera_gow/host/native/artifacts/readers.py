"""Bounded no-follow reads and original private artifact identity."""

import json
import os
import stat
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError, record


def _file_pin(info: os.stat_result, parent: os.stat_result) -> dict[str, object]:
    return {
        "file": [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns],
        "parent": [parent.st_dev, parent.st_ino],
    }


def retention_file_pin(
    directory: Path, name: str, *, exact_change: bool = False
) -> dict[str, object]:
    """Inspect one original private regular member without locks or writes."""
    relative = Path(name)
    if (
        relative.is_absolute()
        or not relative.parts
        or ".." in relative.parts
        or relative.as_posix() != name
    ):
        message = "Unsafe original diagnostic member"
        raise NativeError(message)
    descriptor = -1
    try:
        descriptor = open_directory((directory / relative).parent)
        parent = os.fstat(descriptor)
        info = os.stat(relative.name, dir_fd=descriptor, follow_symlinks=False)
        if (
            parent.st_uid != os.getuid()
            or parent.st_mode & 0o077
            or not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
        ):
            message = "Unsafe original diagnostic member"
            raise NativeError(message)
    except OSError as error:
        message = "Original diagnostic member is unavailable"
        raise NativeError(message) from error
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    pin = _file_pin(info, parent)
    if exact_change:
        pin["changed"] = info.st_ctime_ns
    return pin


def retention_record(path: Path) -> dict[str, object]:
    """Read one original ownership record without changing evidence."""
    try:
        return record(json.loads(read_private_artifact(path)))
    except (ValueError, TypeError) as error:
        message = "Malformed original diagnostic ownership record"
        raise NativeError(message) from error


def read_private_artifact(
    path: Path,
    maximum: int = 16 * 1024 * 1024,
    *,
    pin: Mapping[str, object] | None = None,
) -> bytes:
    """Read bounded owner-only evidence through no-follow pinned components.

    Args:
        path: Exact selected local artifact, never a directory scan.
        maximum: Maximum allowed bytes, including for retained real PNG evidence.
        pin: Optional original private publication identity.

    Returns:
        Stable file bytes. No content is printed or copied into public output.

    Raises:
        NativeError: If evidence is unavailable, unreadable, unsafe or changed.
    """
    try:
        parent = open_directory(path.absolute().parent)
        try:
            parent_info = os.fstat(parent)
            if parent_info.st_uid != os.getuid() or parent_info.st_mode & 0o077:
                msg = "Reproduction parent must be an owner-only directory"
                raise NativeError(msg)
            descriptor = os.open(
                path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
            )
        finally:
            os.close(parent)
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.getuid()
                or before.st_mode & 0o077
                or before.st_nlink != 1
                or before.st_size > maximum
            ):
                msg = "Reproduction record must be bounded, private and regular"
                raise NativeError(msg)
            if pin is not None and (
                {**_file_pin(before, parent_info), "changed": before.st_ctime_ns} != pin
            ):
                msg = "Original private evidence artifact changed"
                raise NativeError(msg)
            data = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
            if len(data) > maximum or (
                before.st_ino,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            ) != (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                msg = "Reproduction record changed during read"
                raise NativeError(msg)
    except OSError as error:
        msg = "Private evidence artifact is unavailable or unreadable"
        raise NativeError(msg) from error
    else:
        return data
