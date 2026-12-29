"""Legacy worker credential and no-follow session authority admission."""

import json
import os
import re
import stat
from pathlib import Path

MAX_MESSAGE_BYTES = 8192
MAX_AUTHORITY_BYTES = 65536
PRIVATE_RUNTIME_MODE = 448
AUTHORITY_MODE = 384


def check_credentials(uid: int, gid: int) -> None:
    """Refuse execution unless every identity and capability matches the app."""
    status = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines()
        if ":" in line
    )
    if any(int(value) != uid for value in status["Uid"].split()):
        error_message = "worker did not drop all app UIDs"
        raise RuntimeError(error_message)
    if any(int(value) != gid for value in status["Gid"].split()):
        error_message = "worker did not drop all app GIDs"
        raise RuntimeError(error_message)
    if any(int(status[name], 16) for name in ("CapEff", "CapPrm", "CapAmb", "CapInh")):
        error_message = "worker retains capabilities"
        raise RuntimeError(error_message)
    if int(status["NoNewPrivs"]) != 1:
        error_message = "worker can gain new privileges"
        raise RuntimeError(error_message)


def validate_metadata_file(info: os.stat_result) -> None:
    """Reject metadata which is not bounded and controlled by root."""
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_mode & 0o022
        or info.st_size > MAX_MESSAGE_BYTES
    ):
        message = "unsafe session metadata"
        raise RuntimeError(message)


def session_runtime(uid: int, gid: int) -> Path:
    """Validate trusted session metadata and return its private cookie directory."""
    parent = Path("/run").lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022:
        error_message = "session metadata directory is not root-controlled"
        raise RuntimeError(error_message)
    fd = os.open(
        "/run/gow-full-x86-session.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        info = os.fstat(fd)
        validate_metadata_file(info)
        metadata: object = json.loads(os.read(fd, 8193))
    finally:
        os.close(fd)
    if not isinstance(metadata, dict):
        message = "invalid session metadata"
        raise TypeError(message)
    if (
        metadata["display"] != ":0"
        or metadata["puid"] != uid
        or metadata["pgid"] != gid
    ):
        error_message = "session identity does not match worker"
        raise RuntimeError(error_message)
    runtime_value = metadata.get("runtime")
    if not isinstance(runtime_value, str):
        message = "invalid session runtime"
        raise TypeError(message)
    runtime = Path(runtime_value)
    if (
        runtime.parent != Path("/tmp")  # noqa: S108 - fixed stock session root.
        or not re.fullmatch(r"gow-full-x86-[a-zA-Z0-9_-]+", runtime.name)
        or metadata["xauthority"] != str(runtime / "Xauthority")
    ):
        error_message = "unexpected session authority location"
        raise RuntimeError(error_message)
    return runtime


def validate_authority(info: os.stat_result, uid: int) -> None:
    """Require a finished private cookie inode belonging only to the app user."""
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != uid
        or stat.S_IMODE(info.st_mode) != AUTHORITY_MODE
        or info.st_nlink != 1
        or not 0 < info.st_size <= MAX_AUTHORITY_BYTES
    ):
        message = "unsafe or unfinished session authority"
        raise RuntimeError(message)


def open_authority(uid: int, gid: int) -> int:
    """Acquire the owned session cookie through no-follow directory descriptors."""
    runtime = session_runtime(uid, gid)
    temporary = os.open(
        "/tmp",  # noqa: S108 - fixed stock runtime; no-follow open below.
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
    )
    try:
        directory = os.open(
            runtime.name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=temporary,
        )
    finally:
        os.close(temporary)
    try:
        info = os.fstat(directory)
        if info.st_uid != uid or stat.S_IMODE(info.st_mode) != PRIVATE_RUNTIME_MODE:
            error_message = "unsafe private session runtime"
            raise RuntimeError(error_message)
        auth = os.open(
            "Xauthority", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
        )
        try:
            validate_authority(os.fstat(auth), uid)
        except BaseException:
            os.close(auth)
            raise
        else:
            return auth
    finally:
        os.close(directory)
