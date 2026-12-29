"""Bounded app-owned prepared mapping receipts and exact stopped-file removal."""

import errno
import os
import re
import stat
from pathlib import Path
from typing import cast

from .descriptors import identity
from .protocol import MAX_PACKET

CONFIGURATION = Path("/var/run/evmapy")
MAX_CONFIGURATION_BYTES = 1048576
MAX_CONFIGURATIONS = 256


def _stable_file(info: os.stat_result) -> tuple[object, ...]:
    return (
        identity(info),
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _record(directory: int, name: str) -> dict[str, object]:
    descriptor = os.open(
        name,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
        dir_fd=directory,
    )
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_uid != os.geteuid()
            or before.st_size > MAX_CONFIGURATION_BYTES
        ):
            message = "Unsafe stock prepared configuration"
            raise RuntimeError(message)
        data = bytearray()
        while len(data) <= MAX_CONFIGURATION_BYTES:
            chunk = os.read(
                descriptor, min(MAX_PACKET, MAX_CONFIGURATION_BYTES + 1 - len(data))
            )
            if not chunk:
                break
            data.extend(chunk)
        after = os.fstat(descriptor)
        current = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (
            len(data) > MAX_CONFIGURATION_BYTES
            or _stable_file(before) != _stable_file(after)
            or _stable_file(current) != _stable_file(before)
        ):
            message = "Stock prepared configuration changed while reading"
            raise RuntimeError(message)
        return {
            "name": name,
            "device": before.st_dev,
            "inode": before.st_ino,
            "uid": before.st_uid,
            "gid": before.st_gid,
            "mode": before.st_mode,
            "size": len(data),
            "content": bytes(data).decode("utf-8"),
        }
    finally:
        os.close(descriptor)


def snapshot_prepared() -> list[dict[str, object]]:
    """Return bounded receipts for the current app-owned prepared mapping files.

    The worker verifies this snapshot again after construction. Its receipts
    authorize clear_prepared to remove matching files after the worker stops.
    """
    directory = os.open(
        CONFIGURATION, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        names: list[str] = []
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.name.endswith(".json"):
                    names.append(entry.name)
                    if len(names) > MAX_CONFIGURATIONS:
                        message = "Too many stock prepared configurations"
                        raise RuntimeError(message)
        records: list[dict[str, object]] = []
        total = 0
        for name in sorted(names):
            record = _record(directory, name)
            size = record["size"]
            if not isinstance(size, int):
                message = "Invalid stock configuration byte count"
                raise TypeError(message)
            total += size
            if total > MAX_CONFIGURATION_BYTES:
                message = "Stock prepared configurations exceed byte bound"
                raise RuntimeError(message)
            records.append(record)
        return records
    finally:
        os.close(directory)


def clear_prepared(records: list[object]) -> None:
    """Remove only unchanged, app-owned prepared files from a stopped generation.

    Unknown, replaced and changed files are preserved. Empty ownership is a no-op.
    This must be called only after permanent application confinement.
    """
    if not records:
        return
    if len(records) > MAX_CONFIGURATIONS:
        message = "Invalid prepared configuration ownership"
        raise ValueError(message)
    directory = os.open(
        CONFIGURATION, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        for record in records:
            if not isinstance(record, dict):
                message = "Invalid prepared configuration receipt"
                raise TypeError(message)
            name = cast("dict[object, object]", record).get("name")
            if (
                not isinstance(name, str)
                or re.fullmatch(r"[^/\x00]+\.json", name) is None
                or name.startswith(".")
            ):
                message = "Invalid prepared configuration name"
                raise ValueError(message)
            try:
                current = _record(directory, name)
            except RuntimeError:
                continue
            except OSError as error:
                if error.errno in (errno.ENOENT, errno.ELOOP, errno.EACCES):
                    continue
                raise
            if current == record:
                os.unlink(name, dir_fd=directory)
    finally:
        os.close(directory)
