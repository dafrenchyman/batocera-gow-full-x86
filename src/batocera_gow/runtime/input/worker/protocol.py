"""Bounded stock worker packets and authenticated neutralization barrier."""

import json
import select
import socket
from typing import cast

from batocera_gow.runtime.input.ordinary import COMPLETION_TIMEOUT, SYN_CONFIG

from .interfaces import Target

MAX_PACKET = 65536


def send(channel: socket.socket, message: dict[str, object]) -> None:
    """Send one bounded complete generation receipt on the borrowed channel."""
    packet = json.dumps(message, separators=(",", ":")).encode()
    if len(packet) > MAX_PACKET or channel.send(packet) != len(packet):
        error_message = "Shortcut child receipt exceeded packet bound"
        raise RuntimeError(error_message)


def receive(channel: socket.socket) -> dict[str, object]:
    """Receive one complete parent command, refusing EOF or malformed packets."""
    packet, _, flags, _ = cast(
        "tuple[bytes, list[tuple[int, int, bytes]], int, object]",
        channel.recvmsg(MAX_PACKET),
    )
    if not packet:
        message = "Shortcut parent closed its channel"
        raise EOFError(message)
    value = cast("object", json.loads(packet))
    if flags & socket.MSG_TRUNC or not isinstance(value, dict):
        message = "Invalid shortcut child command"
        raise ValueError(message)
    entries = cast("dict[object, object]", value)
    result: dict[str, object] = {}
    for key, item in entries.items():
        if not isinstance(key, str):
            message = "Invalid shortcut child command"
            raise TypeError(message)
        result[key] = item
    return result


def drain_target(*, channel: socket.socket, target: Target, token: int) -> None:
    """Emit a private terminal frame and await the root's authenticated ACK."""
    target.write(0, SYN_CONFIG, token)
    target.syn()
    send(channel, {"phase": "draining", "token": token})
    if not select.select([channel], [], [], COMPLETION_TIMEOUT)[0]:
        message = "Stock consumer did not acknowledge neutralization"
        raise TimeoutError(message)
    if receive(channel) != {"command": "retire", "token": token}:
        message = "Stock source retirement was not authorized"
        raise RuntimeError(message)
