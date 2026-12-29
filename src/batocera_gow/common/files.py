"""Descriptor-relative filesystem pins and exclusive bounded records."""

import os
import stat
from pathlib import Path

from batocera_gow.common.records import NativeError

PRIVATE_FILE_MODE = 0o600


def identity(info: os.stat_result) -> list[int]:
    """Pin filesystem identity, including owner/group and file type."""
    return [
        info.st_dev,
        info.st_ino,
        stat.S_IFMT(info.st_mode),
        info.st_uid,
        info.st_gid,
    ]


def open_directory(path: Path) -> int:
    """Open every absolute component without following symlinks.

    Returns:
        An owned directory descriptor, which the caller must close.
    """
    if not path.is_absolute() or ".." in path.parts:
        msg = "Expected canonical absolute directory"
        raise NativeError(msg)
    descriptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor
            )
            os.close(descriptor)
            descriptor = child
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def read_at(
    directory: int,
    name: str,
    maximum: int = 16 * 1024 * 1024,
    *,
    owner: tuple[int, int] | None = None,
) -> bytes:
    """Read a bounded regular file, optionally requiring private owned evidence."""
    descriptor = os.open(
        name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
    )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
            msg = "Evidence is not a bounded regular file"
            raise NativeError(msg)
        if owner is not None and (
            (before.st_uid, before.st_gid) != owner
            or stat.S_IMODE(before.st_mode) != PRIVATE_FILE_MODE
            or before.st_nlink != 1
        ):
            msg = "Evidence is not an exclusively owned private file"
            raise NativeError(msg)
        chunks = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(remaining, 65536))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        after = os.fstat(descriptor)
        if remaining == 0 or (before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            msg = "Evidence changed during read"
            raise NativeError(msg)
        if owner is not None and (
            identity(before) != identity(after)
            or before.st_mode != after.st_mode
            or before.st_nlink != after.st_nlink
            or before.st_ctime_ns != after.st_ctime_ns
            or identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
            != identity(after)
        ):
            msg = "Owned evidence identity changed during read"
            raise NativeError(msg)
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def write_at(
    directory: int,
    name: str,
    data: bytes,
    mode: int = 0o600,
    *,
    owner: tuple[int, int] | None = None,
) -> None:
    """Publish a new regular file exclusively, refusing replacements."""
    descriptor = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        mode,
        dir_fd=directory,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        if owner is not None:
            os.fchown(stream.fileno(), *owner)
            os.fchmod(stream.fileno(), mode)
        stream.flush()
        os.fsync(stream.fileno())
