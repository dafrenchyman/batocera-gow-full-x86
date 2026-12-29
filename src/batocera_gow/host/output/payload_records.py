"""Admission of original payload intents, outcomes and availability records."""

import stat
from pathlib import Path

from batocera_gow.host.output.payload_contracts import PIN_PARTS, standalone_mode
from batocera_gow.host.output.records import read_record


def attempt_boundary(output: Path, directory: Path) -> bool:
    """Recognize only direct attempt children, without granting ownership."""
    return directory.parent == output and directory.name.startswith("attempt-")


def intent_entry(value: object, *, mode: int | None = None) -> dict[str, object]:
    """Admit an exact original payload kind and five-part inode ownership pin."""
    if not isinstance(value, dict) or set(value) != {"kind", "pin"}:
        message = "Invalid original payload retirement binding"
        raise ValueError(message)
    pin = value.get("pin")
    if (
        value.get("kind") not in ("final", "intermediate")
        or not isinstance(pin, list)
        or len(pin) != PIN_PARTS
        or any(type(part) is not int or part < 0 for part in pin)
        or (
            mode is not None
            and (
                value.get("kind") != "intermediate"
                or not mode <= pin[2] <= (mode | 0o7777)
            )
        )
    ):
        message = "Invalid original payload retirement binding"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def retirement_mode(output: Path, parent: Path, name: object) -> int | None:
    """Validate a parent-bound original intent path and standalone payload type."""
    if not isinstance(name, str):
        message = "Invalid payload retirement path"
        raise TypeError(message)
    relative = Path(name)
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or relative.as_posix() != name
        or (output / relative).parent != parent
    ):
        message = "Invalid payload retirement path"
        raise ValueError(message)
    if not attempt_boundary(output, parent):
        return None
    mode = standalone_mode(relative.name)
    if mode is None:
        message = "Unknown standalone payload retirement path"
        raise ValueError(message)
    return mode


def retirement_payloads(
    output: Path, path: Path, *, outcomes: bool
) -> dict[str, object]:
    """Refuse corrupt retirement evidence before deleting any associated bytes."""
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return {}
    if not stat.S_ISREG(mode):
        message = "Payload retirement record must be a regular file"
        raise ValueError(message)
    record = read_record(path)
    payloads = record.get("payloads")
    if (
        type(record.get("schema")) is not int
        or record["schema"] != 1
        or not isinstance(payloads, dict)
    ):
        message = "Unsupported payload retirement record"
        raise ValueError(message)
    result: dict[str, object] = {}
    for name, value in payloads.items():
        expected_mode = retirement_mode(output=output, parent=path.parent, name=name)
        if outcomes:
            if (
                not isinstance(value, dict)
                or type(value.get("available")) is not bool
                or value.get("disposition")
                not in ("retired", "deletion-failed", "identity-or-use-changed")
            ):
                message = "Invalid payload retirement outcome"
                raise ValueError(message)
            intent_entry(value.get("intent"), mode=expected_mode)
        else:
            intent_entry(value, mode=expected_mode)
        result[str(name)] = value
    return result


def availability_record(path: Path) -> bool:
    """Recognize an existing compact availability record without mutating it."""
    try:
        value = read_record(path)
    except (OSError, ValueError):
        return False
    return value.get("schema") == 1 and isinstance(value.get("artifacts"), dict)
