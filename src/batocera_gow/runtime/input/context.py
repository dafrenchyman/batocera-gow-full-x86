"""Read stable stock persisted context without acquiring write authority."""

import base64
import json
import os
import stat
from pathlib import Path

from batocera_gow.runtime.input.sources import node_identity

CONTEXT_PATH = Path("/var/run/hotkeygen.state")
MAX_RECEIPT = 65536


def context_file(uid: int, path: Path | None = None) -> dict[str, object] | None:
    """Observe stock's private persisted bytes without transferring write access."""
    path = CONTEXT_PATH if path is None else path
    try:
        descriptor = os.open(
            path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        )
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(descriptor)
        payload = os.read(descriptor, MAX_RECEIPT + 1)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid not in (0, uid)
            or info.st_nlink != 1
            or info.st_mode & 0o022
            or len(payload) > MAX_RECEIPT
        ):
            message = "Stock persisted context ownership is unsafe"
            raise PermissionError(message)
    finally:
        os.close(descriptor)
    after = path.stat(follow_symlinks=False)
    if (
        node_identity(after) != node_identity(info)
        or after.st_mtime_ns != info.st_mtime_ns
    ):
        message = "Stock context changed during ownership observation"
        raise RuntimeError(message)
    return {
        "path": str(path),
        "identity": [info.st_dev, info.st_ino],
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "nlink": info.st_nlink,
        "size": len(payload),
        "bytes_base64": base64.b64encode(payload).decode("ascii"),
        "value": json.loads(payload),
    }


def persisted_context() -> dict[str, object]:
    """Expose the stock-selected persisted context without granting write access."""
    descriptor = os.open(
        "/var/run/hotkeygen.state",
        os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
    )
    try:
        info = os.fstat(descriptor)
        payload = os.read(descriptor, MAX_RECEIPT + 1)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_mode & 0o022
            or len(payload) > MAX_RECEIPT
        ):
            msg = "Unsafe stock persisted context"
            raise RuntimeError(msg)
        value: object = json.loads(payload)
        if not isinstance(value, dict) or not isinstance(value.get("context"), dict):
            msg = "Stock persisted context is absent"
            raise ValueError(msg)  # noqa: TRY004 - malformed persisted stock JSON.
        return {str(key): item for key, item in value["context"].items()}
    finally:
        os.close(descriptor)


def default_context_name() -> str:
    """Read the actual packaged stock default, not an invented context label."""
    with Path("/etc/hotkeygen/default_context.conf").open("rb") as stream:
        payload = stream.read(MAX_RECEIPT + 1)
    value: object = json.loads(payload)
    name = value.get("name") if isinstance(value, dict) else None
    if len(payload) > MAX_RECEIPT or not isinstance(name, str):
        msg = "Actual stock default context is unavailable"
        raise ValueError(msg)
    return name
