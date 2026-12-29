"""Bounded stock shortcut packets and actual output admission."""

import json
import socket
from collections.abc import Mapping
from pathlib import Path

ROOT = Path("/run/gow-full-x86-native")
MAX_PACKET = 65536
PAIR_SIZE = 2
COMMANDS = ("start", "stop", "clear")
CHORD_REQUEST_SECONDS = 5


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            message = "Duplicate shortcut control field"
            raise ValueError(message)
        result[key] = value
    return result


def packet(channel: socket.socket) -> dict[str, object]:
    """Read one bounded object without accepting truncated datagram prefixes."""
    data, _ancillary, flags, _address = channel.recvmsg(MAX_PACKET)
    if not data or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        message = "Shortcut control packet is absent or oversized"
        raise RuntimeError(message)
    value: object = json.loads(data, object_pairs_hook=_pairs)
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Shortcut control requires an object"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def send_packet(channel: socket.socket, value: Mapping[str, object]) -> None:
    """Send one fixed protocol response, never descriptors or command source."""
    data = json.dumps(dict(value), separators=(",", ":")).encode("ascii")
    if len(data) > MAX_PACKET or channel.send(data) != len(data):
        message = "Shortcut control response exceeds its bound"
        raise RuntimeError(message)


def target_events(value: object) -> dict[str, list[int]]:
    """Validate the two stock target event sets, not an all-keys substitute."""
    if not isinstance(value, dict) or set(value) != {"1", "2"}:
        message = "Stock shortcut target events differ"
        raise ValueError(message)
    result: dict[str, list[int]] = {}
    for key, maximum in (("1", 767), ("2", 15)):
        values: object = value[key]
        if (
            not isinstance(values, list)
            or any(type(item) is not int or not 0 <= item <= maximum for item in values)
            or len(set(values)) != len(values)
        ):
            message = "Stock shortcut target capability set is invalid"
            raise ValueError(message)
        result[key] = sorted(values)
    return result


def output_admitted(
    details: Mapping[str, object],
    node: str,
    configured: Mapping[str, list[int]],
    *,
    ordinary: Mapping[str, object] | None = None,
) -> bool:
    """Require real stock loop membership and a bound route for ordinary output."""
    context, mappings = details.get("context"), details.get("mappings")
    if (
        not isinstance(context, list)
        or len(context) != PAIR_SIZE
        or not isinstance(context[0], str)
        or not isinstance(context[1], dict)
        or not isinstance(mappings, list)
    ):
        message = "Stock shortcut admission or current context is malformed"
        raise ValueError(message)
    matching: list[list[object]] = []
    for mapping in mappings:
        if (
            not isinstance(mapping, list)
            or len(mapping) != PAIR_SIZE
            or not isinstance(mapping[0], list)
            or not mapping[0]
        ):
            message = "Stock shortcut device association is malformed"
            raise ValueError(message)
        if mapping[0][0] == node:
            matching.append(mapping)
    if not matching:
        return False
    if len(matching) != 1:
        message = "Stock shortcut target has ambiguous admission"
        raise RuntimeError(message)
    associations: object = matching[0][1]
    if (
        not isinstance(associations, list)
        or len(associations) != PAIR_SIZE
        or not isinstance(associations[1], dict)
    ):
        message = "Stock shortcut key associations are malformed"
        raise ValueError(message)
    mapped: dict[str, object] = associations[1]
    missing = [
        key for key in configured["1"] if not isinstance(mapped.get(str(key)), str)
    ]
    if (missing or configured["2"]) and (
        ordinary is None
        or ordinary.get("phase") != "running"
        or ordinary.get("node") != node
        or ordinary.get("events") != dict(configured)
    ):
        message = (
            "Configured shortcut output has no implemented ignored-seat delivery: "
            f"unmapped keys={missing}, relative={configured['2']}"
        )
        raise RuntimeError(message)
    # A stock-associated action may intentionally be absent in the CURRENT
    # emulator context. Preserve that stock no-op; never hard-code ES context.
    return True
