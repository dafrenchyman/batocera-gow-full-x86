"""Create and drive the diagnostic source inside its single borrowed owner."""

import os
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.control import keyboard_control_object
from batocera_gow.runtime.input.devices import open_udev_monitor, read_ioctl_bits
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.sources import EventNode, device_identity, sysname
from batocera_gow.runtime.input.udev import UdevPublisher

from . import evidence, observation, protocol

if TYPE_CHECKING:
    from .borrowing import KeyboardOwner


def create(owner: "KeyboardOwner") -> None:
    """Start and attest the fixed holder before admitting its one owned source."""
    if owner.binding is None:
        message = "Keyboard source has no request binding"
        raise DiagnosticError(message)
    owner.monitor = open_udev_monitor()
    upstream, downstream = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    owner.channel = upstream
    upstream.settimeout(3)
    try:
        command = [
            sys.executable,
            "-m",
            "batocera_gow.runtime.diagnostics.input.keyboard.entrypoint",
            "holder",
            str(downstream.fileno()),
        ]
        owner.holder = subprocess.Popen(  # noqa: S603 - immutable holder module and one inherited socket FD, no caller command.
            command,
            env=owner.role_env,
            cwd="/opt/gow-full-x86",
            pass_fds=(downstream.fileno(),),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    finally:
        downstream.close()
    owner.holder_pin = OwnedProcess(owner.holder.pid, owner.supervisor)
    protocol.send(upstream, {"run_id": owner.binding["run_id"]})
    created = protocol.receive(upstream)
    descriptor = created.get("creator_fd")
    name = created.get("sysname")
    if type(descriptor) is not int or not isinstance(name, str):
        message = "Keyboard holder failed to attest creator"
        raise DiagnosticError(message)
    with owner.inspection():
        duplicate = owner.holder_pin.duplicate(descriptor)
        try:
            if sysname(duplicate) != name or not stat.S_ISCHR(
                os.fstat(duplicate).st_mode
            ):
                message = "Keyboard holder creator differs"
                raise DiagnosticError(message)
        finally:
            os.close(duplicate)
    owner.holder_receipt = {
        **process_receipt(owner.holder_pin),
        **created,
        "command": command,
        "credentials": protocol.status(owner.holder.pid),
    }
    fields = keyboard_control_object(owner.holder_receipt["credentials"])
    if (
        any(str(fields.get(key, "")).split() != ["0"] * 4 for key in ("Uid", "Gid"))
        or any(
            int(str(fields.get(key, "-1")), 16) != 0
            for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
        )
        or fields.get("NoNewPrivs") != "1"
        or created.get("dumpable") != 0
    ):
        message = "Keyboard holder confinement differs"
        raise DiagnosticError(message)
    admit_source(
        owner=owner, name=name, created=created, run_id=str(owner.binding["run_id"])
    )


def admit_source(
    owner: "KeyboardOwner",
    name: str,
    created: dict[str, object],
    run_id: str,
) -> None:
    """Admit the created source, stock mapping and initially neutral readers."""
    event, devt = device_identity(name)
    owner.node = EventNode(Path("/dev/input") / event, devt, owner.gid)
    if not owner.node.created:
        message = "Keyboard source node preexisted"
        raise DiagnosticError(message)
    owner.reader = owner.node.open()
    if owner.final.node is None:
        message = "Keyboard final node disappeared"
        raise DiagnosticError(message)
    owner.final_reader = owner.final.node.open()
    capabilities = {
        "0": read_ioctl_bits(descriptor=owner.reader, request=0x80804520, size=128),
        "1": read_ioctl_bits(descriptor=owner.reader, request=0x80804521, size=128),
    }
    if capabilities != {"0": [0, 1], "1": [139]}:
        message = "Keyboard source has unexpected kernel capabilities"
        raise DiagnosticError(message)
    owner.source_receipt = {
        "sysname": name,
        "name": created["name"],
        "devt": devt,
        "node": str(owner.node.path),
        "node_identity": list(owner.node.identity or ()),
        "capabilities": capabilities,
    }
    owner.publisher = UdevPublisher(
        syspath=Path("/sys/devices/virtual/input") / name / event,
        node=owner.node.path,
        devt=devt,
        valid=(lambda: source_valid(owner)),
        required_class="ID_INPUT_KEY",
        _ignored_seat="gow-key-menu-" + run_id,
    )
    owner.source_receipt.update(
        {
            "metadata": evidence.record_metadata(owner.publisher),
            "udev_properties": owner.publisher.properties,
            "classifier_path": owner.publisher.classifier_path,
        }
    )
    owner.observations["add"] = observation.wait_udev(owner, "add")
    owner.observations["details_admitted"] = observation.wait_mapping(
        owner, present=True
    )
    observation.drain(owner)
    if (
        owner.raw_events
        or owner.final_events
        or observation.active(owner.reader)
        or observation.active(owner.final_reader)
    ):
        message = "Keyboard fixture did not start neutral"
        raise DiagnosticError(message)
    owner.phase = "live"


def source_valid(owner: "KeyboardOwner") -> bool:
    """Observe holder, node and kernel identity without changing authority."""
    if owner.holder_pin is None or owner.node is None or owner.source_receipt is None:
        return False
    if not owner.holder_pin.valid():
        return False
    name = str(owner.source_receipt["sysname"])
    return device_identity(name) == (
        owner.node.path.name,
        owner.source_receipt["devt"],
    )


def edge(owner: "KeyboardOwner", phase: str) -> None:
    """Drive one fixed edge and require matching raw and same-final events."""
    owner.guard()
    owner.observations["details"] = observation.wait_mapping(owner, present=True)
    if owner.channel is None:
        message = "Keyboard holder channel absent"
        raise DiagnosticError(message)
    owner.guard(force_focus=True)
    protocol.send(owner.channel, {"phase": phase})
    if protocol.receive(owner.channel) != {"phase": phase}:
        message = "Keyboard holder phase acknowledgement differs"
        raise DiagnosticError(message)
    expected = [1] if phase == "down" else [1, 0]
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        owner.guard()
        observation.drain(owner)
        raw = [event[2] for event in owner.raw_events]
        final = [event[2] for event in owner.final_events]
        if raw == final == expected:
            break
        time.sleep(0.01)
    observation.drain(owner)
    if (
        [event[1:] for event in owner.raw_events]
        != [[139, value] for value in expected]
        or [event[1:] for event in owner.final_events]
        != [[57, value] for value in expected]
        or any(
            raw[0] > final[0]
            for raw, final in zip(owner.raw_events, owner.final_events, strict=True)
        )
        or observation.active(owner.reader) != ([139] if phase == "down" else [])
        or observation.active(owner.final_reader) != ([57] if phase == "down" else [])
    ):
        message = "Raw KEY_MENU and same-final SPACE edges differ"
        raise DiagnosticError(message)
    if phase == "up" and not (
        owner.raw_events[0][0]
        <= owner.final_events[0][0]
        <= owner.raw_events[1][0]
        <= owner.final_events[1][0]
    ):
        message = "Keyboard down/up kernel ordering differs"
        raise DiagnosticError(message)
    owner.phase = phase
    owner.observations["neutral"] = phase == "up"
