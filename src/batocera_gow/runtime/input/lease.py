"""Renewable input admission, independent of release and cleanup operations."""

import json
import math
import os
import stat
import time
from pathlib import Path

from .admission import DiagnosticError, object_value

_MAX_LEASE_BYTES = 4096
_INPUT_PERMISSION_UNAVAILABLE = "Native input permission unavailable"
_INPUT_PERMISSION_EXPIRED = "Native input permission expired or was revoked"


def require_input_lease(path: Path) -> None:
    """Validate one bounded root-controlled lease without following a symlink."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or info.st_size > _MAX_LEASE_BYTES
        ):
            message = "Unsafe native lease file"
            raise DiagnosticError(message)
        value = object_value(json.loads(stream.read(_MAX_LEASE_BYTES + 1)))
    expiry = value.get("expires")
    if (
        isinstance(expiry, bool)
        or not isinstance(expiry, (int, float))
        or not math.isfinite(expiry)
    ):
        message = "Invalid native lease expiry"
        raise DiagnosticError(message)
    if time.monotonic() >= expiry:
        raise InterruptedError(_INPUT_PERMISSION_EXPIRED)


def input_permitted() -> None:
    """Refuse further input when the coordinator's renewable lease is lost.

    A legacy probe without GOW_NATIVE_LEASE retains its existing operator gate.
    Release and cleanup operations must not call this guard.
    """
    name = os.environ.get("GOW_NATIVE_LEASE")
    if name is None:
        return
    try:
        require_input_lease(Path(name))
    except (OSError, ValueError, DiagnosticError, OverflowError) as error:
        raise InterruptedError(_INPUT_PERMISSION_UNAVAILABLE) from error


def input_lease_refusal_causes(error: BaseException) -> list[dict[str, object]]:
    """Describe the lease guard's explicit cause without copying paths or data.

    At most one caller wrapper and one lease cause are retained. Only this
    module's fixed guard messages identify a lease refusal; arbitrary exception
    messages, filenames, notes and implicit context are not evidence here.
    """
    gate: BaseException | None = error
    if not (
        isinstance(gate, InterruptedError)
        and gate.args == (_INPUT_PERMISSION_UNAVAILABLE,)
    ):
        gate = error.__cause__
        if not (
            isinstance(gate, InterruptedError)
            and gate.args == (_INPUT_PERMISSION_UNAVAILABLE,)
        ):
            return []
    cause = gate.__cause__
    if cause is None:
        return []
    if isinstance(cause, InterruptedError) and cause.args == (
        _INPUT_PERMISSION_EXPIRED,
    ):
        code, message = "expired", _INPUT_PERMISSION_EXPIRED
    elif isinstance(cause, FileNotFoundError):
        code, message = "missing", "Native lease file missing"
    elif isinstance(cause, (DiagnosticError, ValueError, OverflowError)):
        code, message = "invalid", "Invalid native lease file"
    elif isinstance(cause, OSError):
        code, message = "unavailable", "Native lease file could not be read"
    else:
        return []
    chain: list[dict[str, object]] = []
    if gate is not error:
        chain.append(
            {
                "class": "InterruptedError",
                "message": _INPUT_PERMISSION_UNAVAILABLE,
                "errno": None,
            }
        )
    chain.append(
        {
            "code": code,
            "class": type(cause).__name__[:128],
            "message": message,
            "errno": cause.errno if isinstance(cause, OSError) else None,
        }
    )
    return chain
