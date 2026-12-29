"""Bounded beta configuration admission and private durable file primitives."""

import base64
import os
import stat
from pathlib import Path

from batocera_gow.host.remote_payload.deployment.beta_observation import (
    BetaActivationError,
)
from batocera_gow.host.remote_payload.json_data import Json, text

CONFIG_BYTES = 4 * 1024**2
_PRIVATE_MODE = 0o600


def write_private(path: Path, data: bytes) -> None:
    """Create one exclusive no-follow private file and fsync its complete bytes."""
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, _PRIVATE_MODE
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def sync_directory(path: Path) -> None:
    """Fsync the borrowed no-follow directory after publishing private state."""
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def bounded_config(value: Json) -> str:
    """Require UTF-8 configuration text within the fixed character and byte limit."""
    document = text(value)
    if len(document) > CONFIG_BYTES or len(document.encode()) > CONFIG_BYTES:
        message = "Beta configuration exceeds its finite byte limit"
        raise BetaActivationError(message)
    return document


def read_config(path: Path) -> str:
    """Read only a no-follow regular configuration file within the fixed byte limit."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            message = "Beta configuration must remain a regular file"
            raise BetaActivationError(message)
        return bounded_config(stream.read(CONFIG_BYTES + 1).decode("utf-8"))


def config_pin(path: Path) -> dict[str, Json]:
    """Pin canonical owned configuration metadata and extended attributes."""
    if path.resolve(strict=True) != path:
        message = "Beta configuration must be a canonical regular file"
        raise BetaActivationError(message)
    info = path.stat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_size > CONFIG_BYTES
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o022
    ):
        message = "Beta configuration ownership or size is unsupported"
        raise BetaActivationError(message)
    return {
        "device": info.st_dev,
        "inode": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "size": info.st_size,
        "mtime_ns": info.st_mtime_ns,
        "ctime_ns": info.st_ctime_ns,
        "xattrs": {
            name: base64.b64encode(os.getxattr(path, name)).decode("ascii")
            for name in os.listxattr(path)
        },
    }
