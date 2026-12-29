"""Stdlib record admission shared across execution boundaries."""

import math

ASCII_SPACE = 32


class NativeError(RuntimeError):
    """A prerequisite, observation or owned operation failed closed."""


def record(value: object) -> dict[str, object]:
    """Validate an external object without admitting non-string keys."""
    if not isinstance(value, dict) or any(not isinstance(k, str) for k in value):
        msg = "Expected an object"
        raise NativeError(msg)
    return {str(k): v for k, v in value.items()}


def sequence(value: object) -> list[object]:
    """Validate an external array."""
    if not isinstance(value, list):
        msg = "Expected an array"
        raise NativeError(msg)
    return list(value)


def text(value: object) -> str:
    """Require nonempty non-control text at a request boundary."""
    if (
        not isinstance(value, str)
        or not value
        or any(ord(c) < ASCII_SPACE for c in value)
    ):
        msg = "Expected nonempty literal text"
        raise NativeError(msg)
    return value


def number(value: object) -> float:
    """Require a positive finite duration."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        msg = "Expected finite positive duration"
        raise NativeError(msg)
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        msg = "Expected finite positive duration"
        raise NativeError(msg)
    return result


def text_number(value: object) -> int:
    """Require an observed nonnegative integer, never a truthy unknown."""
    if type(value) is not int or value < 0:
        message = "Expected a nonnegative storage integer"
        raise NativeError(message)
    return value
