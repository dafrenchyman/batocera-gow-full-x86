"""Drain bounded nonblocking kernel input observations without losing failures."""

import errno
import os
import struct
import time
from contextlib import suppress

from batocera_gow.runtime.input.sources import EventNode

MAX_PHASE_EVENTS = 16
SYN_DROPPED = 3
_EVENT = struct.Struct("llHHi")
_POINTER_READ_EVENTS = 64
_POINTER_CODES = {
    "pad": frozenset({316, 304}),  # BTN_MODE, BTN_SOUTH
    "shortcut": frozenset({139}),  # KEY_MENU
    "final": frozenset({272}),  # BTN_LEFT
}


def drain_input_events(descriptor: int) -> tuple[list[list[int]], bool]:
    """Return ordered non-SYN events and ENODEV, rejecting loss or partial reads."""
    events: list[list[int]] = []
    while True:
        try:
            data = os.read(descriptor, _EVENT.size * 64)
        except BlockingIOError:
            return events, False
        except OSError as error:
            if error.errno == errno.ENODEV:
                return events, True
            raise
        if not data or len(data) % _EVENT.size:
            message = "Transport kernel reader returned EOF or partial event"
            raise RuntimeError(message)
        for _seconds, _micros, kind, code, value in _EVENT.iter_unpack(data):
            if kind == 0:
                if code == SYN_DROPPED:
                    message = "Transport kernel reader dropped synchronization"
                    raise RuntimeError(message)
            else:
                events.append([kind, code, value])
        if len(events) > MAX_PHASE_EVENTS:
            message = "Transport phase exceeded kernel event bound"
            raise RuntimeError(message)


def pointer_button_frames(descriptor: int, codes: frozenset[int]) -> dict[str, object]:
    """Read one finite checkpoint, retaining only keys committed by SYN_REPORT."""
    frames: list[dict[str, object]] = []
    keys: list[list[int]] = []
    receipt: dict[str, object] = {"coverage": "limit", "frames": frames}
    remaining = _POINTER_READ_EVENTS
    while remaining:
        try:
            data = os.read(descriptor, _EVENT.size * remaining)
        except BlockingIOError:
            receipt["coverage"] = "partial" if keys else "drained"
            break
        except OSError as error:
            receipt["coverage"] = (
                "withdrawn" if error.errno == errno.ENODEV else "read-error"
            )
            receipt["errno"] = error.errno
            break
        if not data or len(data) % _EVENT.size:
            receipt["coverage"] = "partial" if data else "eof"
            break
        remaining -= len(data) // _EVENT.size
        for seconds, micros, kind, code, value in _EVENT.iter_unpack(data):
            if kind == 0 and code == SYN_DROPPED:
                receipt["coverage"] = "dropped"
                return receipt
            if kind == 0 and code == 0 and keys:
                frames.append({"syn_us": seconds * 1_000_000 + micros, "keys": keys})
                keys = []
            elif kind == 1 and code in codes and value in (0, 1, 2):
                keys.append([code, value])
    return receipt


class PointerButtonObservation:
    """Own at most three passive readers for the selected receiver's one click."""

    def __init__(self, nodes: dict[str, EventNode | None]) -> None:
        """Open only already admitted case nodes, never accepting a path or FD."""
        self.readers: dict[str, int] = {}
        self.armed: dict[str, object] = {}
        for role in _POINTER_CODES:
            node = nodes.get(role)
            if node is None:
                self.armed[role] = {"status": "unavailable"}
                continue
            try:
                self.readers[role] = node.open()
            except (OSError, RuntimeError) as error:
                self.armed[role] = {
                    "status": "open-failed",
                    "errno": error.errno if isinstance(error, OSError) else None,
                }
            else:
                self.armed[role] = {
                    "status": "armed",
                    "node_identity": node.identity,
                    "observed_ns": time.monotonic_ns(),
                }

    def collect(self) -> dict[str, object]:
        """Snapshot immediately; never wait for a frame or resume after read loss."""
        report: dict[str, object] = {}
        for role, codes in _POINTER_CODES.items():
            reader = self.readers.get(role)
            if reader is None:
                report[role] = {"coverage": "not-reading", "frames": []}
                continue
            observed_ns = time.monotonic_ns()
            receipt = pointer_button_frames(reader, codes)
            receipt["read_started_ns"] = observed_ns
            receipt["read_ended_ns"] = time.monotonic_ns()
            report[role] = receipt
            if receipt["coverage"] != "drained":
                with suppress(OSError):
                    os.close(self.readers.pop(role))
        return report

    def close(self) -> None:
        """Close observation descriptors without affecting their live creators."""
        for reader in self.readers.values():
            with suppress(OSError):
                os.close(reader)
        self.readers.clear()
