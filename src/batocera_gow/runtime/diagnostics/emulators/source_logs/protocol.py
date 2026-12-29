"""Bounded private supervisor reports and shared settlement protocol limits."""

import array
import json
import socket
from contextlib import suppress

MAX_PACKET = 512
MAX_EXIT_CHILDREN = 4
CLEANUP_TIMEOUT = 6


def report(
    channel: socket.socket, values: list[object], *, pin: int | None = None
) -> None:
    """Send an authoritative report and optional borrowed pidfd.

    The private socket remains owned by its caller.
    """
    control = (
        []
        if pin is None
        else [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [pin]))]
    )
    # On probe abandonment, failed delivery cannot cause the reaper to orphan
    # its children. The peer's read EOF separately triggers forced cleanup.
    with suppress(BrokenPipeError, ConnectionResetError):
        channel.sendmsg([json.dumps(values).encode("ascii")], control)


def report_exit_diagnostics(channel: socket.socket, values: list[object]) -> None:
    """Offer one bounded supplement without delaying authoritative exit reports."""
    # Never delay the original report on a full queue, or retry a dropped sample.
    packet = json.dumps(values).encode("ascii")
    if len(packet) <= MAX_PACKET:
        with suppress(OSError):
            channel.send(packet, socket.MSG_DONTWAIT)
