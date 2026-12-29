"""Fixed keyboard holder framing, request binding and process credentials."""

import json
import socket
import struct
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.control import (
    KEYBOARD_MAX_MESSAGE,
    keyboard_control_object,
    keyboard_control_pairs,
)
from batocera_gow.runtime.input.requests import load_native_request

ROOT = Path("/run/gow-full-x86-native")


HOME = Path("/home/retro")


MAX_RECEIPT = 65536


MAX_SOURCE_LIFETIME = 30


FOCUS_INTERVAL = 0.2


PAIR_SIZE = 2


KEY_SPACE = 57


UNIX_SOCKET_FIELDS = 8


MAX_KERNEL_EVENTS = 16


SYN_DROPPED = 3


HOLDER_ARGC = 3


HOLDER_EDGES = ("down", "up")


EVENT = struct.Struct("llHHi")


def load_keyboard_request(
    env: Mapping[str, str], home: Path = HOME
) -> dict[str, object]:
    """Validate the keyboard request against this exact native init and home."""
    return load_native_request(
        env, prefix="GOW_NATIVE_KEYBOARD", filename="keyboard-request.json", home=home
    )


def send(connection: socket.socket, value: dict[str, object]) -> None:
    """Send one closed JSON reply on the inherited holder channel."""
    connection.sendall((json.dumps(value) + "\n").encode())


def receive(connection: socket.socket) -> dict[str, object]:
    """Read one bounded closed holder request without retaining partial input."""
    data = bytearray()
    while not data.endswith(b"\n"):
        block = connection.recv(min(1024, KEYBOARD_MAX_MESSAGE + 1 - len(data)))
        if not block or len(data) + len(block) > KEYBOARD_MAX_MESSAGE:
            message = "Holder channel closed or oversized"
            raise DiagnosticError(message)
        data.extend(block)
    return keyboard_control_object(
        json.loads(data, object_pairs_hook=keyboard_control_pairs)
    )


def status(pid: int) -> dict[str, str]:
    """Retain only the live process credential fields used by this fixture."""
    fields = dict(
        line.split(":", 1)
        for line in Path(f"/proc/{pid}/status").read_text().splitlines()
        if ":" in line
    )
    keys = (
        "Uid",
        "Gid",
        "Groups",
        "CapInh",
        "CapPrm",
        "CapEff",
        "CapBnd",
        "CapAmb",
        "NoNewPrivs",
    )
    return {key: fields.get(key, "").strip() for key in keys}
