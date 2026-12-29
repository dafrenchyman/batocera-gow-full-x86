"""Bounded records observations for owned emulator diagnostics."""

from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError


def record(value: object) -> dict[str, object]:
    """Borrow a mutable report object, rejecting malformed external records."""
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Native observation object malformed"
        raise ProbeError(message)
    return value


def records(value: object) -> list[dict[str, object]]:
    """Validate a transport source list without assuming JSON field types."""
    if not isinstance(value, list):
        message = "Native observation list malformed"
        raise ProbeError(message)
    return [record(item) for item in value]


def text(value: object) -> str:
    """Require a string without disclosing a rejected private value."""
    if not isinstance(value, str):
        message = "Native observation text malformed"
        raise ProbeError(message)
    return value


def integer(value: object) -> int:
    """Require an integer rather than accepting JSON booleans as device IDs."""
    if isinstance(value, bool) or not isinstance(value, int):
        message = "Native observation integer malformed"
        raise ProbeError(message)
    return value


def strings(value: object) -> list[str]:
    """Borrow an error list only after validating its public text entries."""
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        message = "Native observation text list malformed"
        raise ProbeError(message)
    return value


def integer_list(value: object) -> list[int]:
    """Validate controller event codes before granting them to uinput."""
    if not isinstance(value, list):
        message = "Suite gamepad event list malformed"
        raise ProbeError(message)
    return [integer(item) for item in value]


def optional_record(value: object) -> dict[str, object] | None:
    """Keep absent optional diagnostics absent instead of inventing evidence."""
    return None if value is None else record(value)
