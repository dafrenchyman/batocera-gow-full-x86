"""Validate versioned stock inventory records without touching their roots."""

import json
from pathlib import Path
from typing import NotRequired, TypedDict

INVENTORY_SCHEMA = 2


class Entry(TypedDict):
    """Metadata compared without following stock symlinks."""

    type: int
    mode: int
    uid: int
    gid: int
    mtime_ns: NotRequired[int]
    xattrs: dict[str, str]
    size: NotRequired[int]
    target: NotRequired[str]
    device: NotRequired[list[int]]
    hardlinks: NotRequired[list[str]]


class Snapshot(TypedDict):
    """Versioned inventory of absolute paths within one filesystem root."""

    schema: int
    entries: dict[str, Entry]


def mapping(value: object) -> dict[str, object]:
    """Validate an external JSON object's string keys.

    Raises:
        ValueError: If the value is not an object with string keys.
    """
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        message = "expected a JSON object"
        raise ValueError(message)
    return {key: item for key, item in value.items() if isinstance(key, str)}


def read_object(path: Path) -> dict[str, object]:
    """Read an explicit UTF-8 JSON object, rejecting non-object records."""
    return mapping(json.loads(path.read_text(encoding="utf-8")))


def integer(value: object) -> int:
    """Require an integer rather than silently accepting JSON booleans."""
    if not isinstance(value, int) or isinstance(value, bool):
        message = "expected an integer"
        # Invalid external JSON data is a domain value error, not caller misuse.
        raise ValueError(message)  # noqa: TRY004
    return value


def string(value: object) -> str:
    """Require a JSON string at a declared data boundary."""
    if not isinstance(value, str):
        message = "expected a string"
        # Invalid external JSON data is a domain value error, not caller misuse.
        raise ValueError(message)  # noqa: TRY004
    return value


def read_snapshot(path: Path) -> Snapshot:
    """Validate serialized inventory fields before metadata operations."""
    document = read_object(path)
    entries: dict[str, Entry] = {}
    for name, raw in mapping(document.get("entries")).items():
        data = mapping(raw)
        entry: Entry = {
            "type": integer(data.get("type")),
            "mode": integer(data.get("mode")),
            "uid": integer(data.get("uid")),
            "gid": integer(data.get("gid")),
            "mtime_ns": integer(data.get("mtime_ns")),
            "xattrs": {
                key: string(value) for key, value in mapping(data.get("xattrs")).items()
            },
        }
        if "size" in data:
            entry["size"] = integer(data["size"])
        if "target" in data:
            entry["target"] = string(data["target"])
        if "device" in data:
            device = data["device"]
            if not isinstance(device, list):
                message = "invalid device metadata"
                raise ValueError(message)
            entry["device"] = [integer(item) for item in device]
        if "hardlinks" in data:
            links = data["hardlinks"]
            if not isinstance(links, list):
                message = "invalid hardlink metadata"
                raise ValueError(message)
            entry["hardlinks"] = [string(item) for item in links]
        if set(data) != set(entry):
            message = "unsupported inventory fields"
            raise ValueError(message)
        entries[name] = entry
    return {"schema": integer(document.get("schema")), "entries": entries}
