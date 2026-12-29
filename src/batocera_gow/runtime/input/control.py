"""Decode bounded closed keyboard-control JSON shared with request admission."""

from .admission import DiagnosticError

KEYBOARD_MAX_MESSAGE = 4096


def keyboard_control_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Decode the closed keyboard protocol without duplicate JSON properties."""
    value = dict(pairs)
    if len(value) != len(pairs):
        message = "Duplicate keyboard control property"
        raise DiagnosticError(message)
    return value


def keyboard_control_object(value: object) -> dict[str, object]:
    """Require string-keyed keyboard control data without changing its values."""
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Keyboard control object required"
        raise DiagnosticError(message)
    return {str(key): item for key, item in value.items()}
