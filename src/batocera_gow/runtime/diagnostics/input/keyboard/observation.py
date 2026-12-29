"""Observe raw/final events, stock mappings and matching udev notifications."""

import errno
import json
import os
import subprocess
import sys
import time
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.control import keyboard_control_object
from batocera_gow.runtime.input.devices import read_ioctl_bits

from . import protocol

if TYPE_CHECKING:
    from .borrowing import KeyboardOwner


def wait_udev(
    owner: "KeyboardOwner",
    action: str,
    *,
    cleanup: bool = False,
) -> dict[str, object]:
    """Wait for the matching source notification within its original bound."""
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if not cleanup:
            owner.check()
        if owner.monitor is not None:
            device = owner.monitor.poll(timeout=0.05)
            device_node = getattr(device, "device_node", None)
            if (
                device is not None
                and getattr(device, "action", None) == action
                and isinstance(device_node, str)
                and device_node
                == str(owner.node.path if owner.node is not None else "")
            ):
                return {
                    "action": action,
                    "node": device_node,
                    "monotonic_ns": time.monotonic_ns(),
                }
    message = "Matching keyboard udev notification absent"
    raise DiagnosticError(message)


def details_locked(owner: "KeyboardOwner") -> dict[str, object]:
    """Observe the actual pinned stock keyboard service and its mappings."""
    result = subprocess.run(
        [sys.executable, "-m", "batocera_gow.runtime.input.bus", "details"],
        env=owner.role_env,
        cwd="/opt/gow-full-x86",
        capture_output=True,
        timeout=3,
        check=True,
    )
    if len(result.stdout) > protocol.MAX_RECEIPT:
        message = "Stock keyboard details exceeded bound"
        raise DiagnosticError(message)
    value = keyboard_control_object(json.loads(result.stdout))
    if value.get("pid") != owner.final.process.pid or value.get("uid") != owner.uid:
        message = "Stock keyboard service owner differs"
        raise DiagnosticError(message)
    return value


def source_mappings(
    owner: "KeyboardOwner",
    mappings: list[object],
) -> list[list[object]]:
    """Select only mappings for this owner's source, refusing malformed pairs."""
    matching = []
    for mapping in mappings:
        if (
            not isinstance(mapping, list)
            or len(mapping) != protocol.PAIR_SIZE
            or not isinstance(mapping[0], list)
        ):
            message = "Stock keyboard mapping shape differs"
            raise DiagnosticError(message)
        if mapping[0][0] == str(owner.node.path if owner.node is not None else ""):
            matching.append(mapping)
    return matching


def wait_mapping(
    owner: "KeyboardOwner", *, present: bool, cleanup: bool = False
) -> dict[str, object]:
    """Observe source admission or withdrawal and retain the original context."""
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if not cleanup:
            owner.check()
        value = owner.details()
        context = value.get("context")
        mappings = value.get("mappings")
        if not isinstance(mappings, list):
            message = "Stock keyboard mappings are absent"
            raise DiagnosticError(message)
        if present and (
            not isinstance(context, list)
            or len(context) != protocol.PAIR_SIZE
            or context[0] != "emulationstation"
            or keyboard_control_object(context[1]).get("menu") != protocol.KEY_SPACE
        ):
            message = "Stock effective default keyboard context differs"
            raise DiagnosticError(message)
        matching = source_mappings(owner, mappings)
        if not present and not matching:
            return value
        if present and len(matching) == 1:
            associations = matching[0][1]
            if (
                isinstance(associations, list)
                and len(associations) == protocol.PAIR_SIZE
                and keyboard_control_object(associations[1]) == {"139": "menu"}
            ):
                pin = {
                    "context": context,
                    "mapping": matching[0],
                }
                if owner.context_pin is not None and owner.context_pin != pin:
                    message = "Stock keyboard admission or context changed"
                    raise DiagnosticError(message)
                owner.context_pin = pin
                return value
        time.sleep(0.02)
    message = "Stock keyboard mapping admission or revocation absent"
    raise DiagnosticError(message)


def active(descriptor: int | None) -> list[int]:
    """Read active kernel keys without opening or owning another descriptor."""
    return (
        []
        if descriptor is None
        else read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96)
    )


def read_events(owner: "KeyboardOwner", descriptor: int) -> bytes:
    """Read complete events, admitting source removal only after holder exit."""
    try:
        data = os.read(descriptor, protocol.EVENT.size * 64)
    except BlockingIOError:
        return b""
    except OSError as error:
        if (
            error.errno == errno.ENODEV
            and descriptor == owner.reader
            and owner.holder is not None
            and owner.holder.poll() is not None
        ):
            return b""
        raise
    if len(data) % protocol.EVENT.size:
        message = "Truncated keyboard kernel event"
        raise DiagnosticError(message)
    return data


def drain(owner: "KeyboardOwner") -> None:
    """Retain bounded raw and final key events, refusing dropped input."""
    for descriptor, events in (
        (owner.reader, owner.raw_events),
        (owner.final_reader, owner.final_events),
    ):
        if descriptor is None:
            continue
        while True:
            data = read_events(owner, descriptor)
            if not data:
                break
            for seconds, microseconds, type_, code, value in protocol.EVENT.iter_unpack(
                data
            ):
                if type_ == 1:
                    events.append([seconds * 1000000 + microseconds, code, value])
                elif type_ == 0 and code == protocol.SYN_DROPPED:
                    message = "Keyboard observation lost kernel events"
                    raise DiagnosticError(message)
            if len(events) > protocol.MAX_KERNEL_EVENTS:
                message = "Unexpected keyboard event volume"
                raise DiagnosticError(message)
