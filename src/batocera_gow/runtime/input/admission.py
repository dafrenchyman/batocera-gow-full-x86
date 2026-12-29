"""Bounded root-control reads and explicit runtime observation refusals."""

import os
import stat
from pathlib import Path

_KEYBOARD_ERROR = "Native keyboard source observation refused"
_SHORTCUT_ERROR = "Native shortcut creator observation refused"


class DiagnosticError(RuntimeError):
    """An actual runtime prerequisite or observation was not established."""


def object_value(value: object) -> dict[str, object]:
    """Require an object and retain its values without unchecked JSON typing.

    JSON keys are strings; non-JSON callers retain the existing string-key
    normalization. Values remain opaque until their consuming boundary checks them.
    """
    if not isinstance(value, dict):
        message = "Diagnostic object missing"
        raise DiagnosticError(message)
    entries: dict[object, object] = value
    return {str(key): item for key, item in entries.items()}


def read_root_control_file(path: Path, limit: int) -> tuple[bytes, os.stat_result]:
    """Read a bounded root-owned control file and return its opened identity.

    The final component must be a regular file with a single link and no
    group/other write permission. The caller validates the parent directory.
    """
    descriptor = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_nlink != 1
            or info.st_mode & 0o022
            or info.st_size > limit
        ):
            message = "Unsafe root keyboard control file"
            raise DiagnosticError(message)
        data = stream.read(limit + 1)
        if len(data) > limit:
            message = "Oversized keyboard control file"
            raise DiagnosticError(message)
        return data, info


def require_keyboard_observation(*, condition: bool) -> None:
    """Refuse a missing keyboard authority or observation prerequisite."""
    if not condition:
        raise DiagnosticError(_KEYBOARD_ERROR)


def require_shortcut_observation(*, condition: bool) -> None:
    """Refuse a missing stock shortcut authority or observation prerequisite."""
    if not condition:
        raise DiagnosticError(_SHORTCUT_ERROR)
