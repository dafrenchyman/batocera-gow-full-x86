"""Fixed-cache metadata and bounded private Canary failure-log retention."""

import base64
import contextlib
import errno
import os
import stat
from pathlib import Path

from batocera_gow.runtime.resources import publish_json

from .tree import operand_error

_MAX_LOG_TAIL = 65536


def _parent_directory(path: Path, handles: contextlib.ExitStack) -> int:
    """Pin fixed components without following intermediate directory symlinks."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    descriptor = os.open(path.anchor, flags)
    handles.callback(os.close, descriptor)
    for component in path.parts[1:-1]:
        descriptor = os.open(component, flags, dir_fd=descriptor)
        handles.callback(os.close, descriptor)
    return descriptor


def _cache_stat(path: Path) -> os.stat_result:
    """Pin each fixed directory without following intermediate cache symlinks."""
    with contextlib.ExitStack() as handles:
        descriptor = _parent_directory(path, handles)
        return os.stat(path.name, dir_fd=descriptor, follow_symlinks=False)


def cache_metadata(path: Path) -> dict[str, object]:
    """Return metadata without following cache symlinks or exporting their targets."""
    try:
        value = _cache_stat(path)
    except OSError as error:
        return {
            "status": "missing" if isinstance(error, FileNotFoundError) else "unknown",
            "error": operand_error(error),
        }
    return {
        "status": "observed",
        "device": value.st_dev,
        "inode": value.st_ino,
        "mode": value.st_mode,
        "uid": value.st_uid,
        "gid": value.st_gid,
        "size": value.st_size,
        "mtime_ns": value.st_mtime_ns,
    }


def _log_metadata(value: os.stat_result) -> dict[str, int]:
    return {
        "device": value.st_dev,
        "inode": value.st_ino,
        "mode": value.st_mode,
        "uid": value.st_uid,
        "gid": value.st_gid,
        "nlink": value.st_nlink,
        "size": value.st_size,
        "mtime_ns": value.st_mtime_ns,
        "ctime_ns": value.st_ctime_ns,
    }


def _log_sample(
    *, descriptor: int, parent: int, name: str
) -> tuple[dict[str, object], list[dict[str, object]]]:
    before = os.fstat(descriptor)
    if (
        not stat.S_ISREG(before.st_mode)
        or before.st_uid != os.getuid()
        or before.st_nlink != 1
        or before.st_mode & 0o022
    ):
        msg = "Default Canary log ownership or type differs"
        raise ValueError(msg)
    clipped = before.st_size > _MAX_LOG_TAIL
    regions = (
        [
            (0, _MAX_LOG_TAIL // 2),
            (before.st_size - _MAX_LOG_TAIL // 2, _MAX_LOG_TAIL // 2),
        ]
        if clipped
        else [(0, min(before.st_size, _MAX_LOG_TAIL))]
    )
    segments: list[dict[str, object]] = []
    read_bytes = 0
    for offset, count in regions:
        data = os.pread(descriptor, count, offset)
        read_bytes += len(data)
        segments.append(
            {
                "offset": offset,
                "bytes": len(data),
                "content_base64": base64.b64encode(data).decode("ascii"),
            }
        )
    after = os.fstat(descriptor)
    named_error: dict[str, object] | None = None
    try:
        named = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except OSError as error:
        named = None
        named_error = operand_error(error)
        named_status = "missing" if isinstance(error, FileNotFoundError) else "unknown"
    else:
        named_status = "observed"
    stable = (
        _log_metadata(before) == _log_metadata(after)
        and named is not None
        and (named.st_dev, named.st_ino) == (before.st_dev, before.st_ino)
        and read_bytes == min(before.st_size, _MAX_LOG_TAIL)
    )
    summary: dict[str, object] = {
        "status": "changed"
        if not stable
        else "partial-head-tail"
        if clipped
        else "observed",
        "before": _log_metadata(before),
        "after": _log_metadata(after),
        "named_status": named_status,
        "named_error": named_error,
        "clipped": clipped,
        "gap_bytes": max(0, before.st_size - _MAX_LOG_TAIL),
        "read_bytes": read_bytes,
        "segments": [
            {"offset": offset, "requested_bytes": count} for offset, count in regions
        ],
    }
    return summary, segments


def retain_default_log(*, directory: Path, path: Path) -> dict[str, object]:
    """Keep actual bounded bytes in the existing private artifact boundary only."""
    result: dict[str, object] = {
        "status": "unknown",
        "fixed_default_only": True,
        "private_bytes_in_summary": False,
    }
    try:
        with contextlib.ExitStack() as handles:
            parent = _parent_directory(path, handles)
            descriptor = os.open(
                path.name,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                dir_fd=parent,
            )
            handles.callback(os.close, descriptor)
            summary, segments = _log_sample(
                descriptor=descriptor, parent=parent, name=path.name
            )
            result.update(summary)
            name = "xenia-failure-log-private.json"
            publish_json(
                directory / name,
                {"schema": 1, "metadata": summary, "segments": segments},
            )
            result["private_artifact"] = name
    except (OSError, ValueError) as error:
        result["status"] = (
            "missing"
            if isinstance(error, FileNotFoundError)
            else "permission"
            if isinstance(error, PermissionError)
            else "unsafe-path"
            if isinstance(error, OSError)
            and error.errno in (errno.ELOOP, errno.ENOTDIR)
            else "refused"
        )
        result["error"] = operand_error(error)
    return result
