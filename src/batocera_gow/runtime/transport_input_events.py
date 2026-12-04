"""Drain bounded nonblocking kernel input observations without losing failures."""

import errno
import os
import struct

MAX_PHASE_EVENTS = 16
SYN_DROPPED = 3
_EVENT = struct.Struct("llHHi")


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
