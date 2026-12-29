"""Borrow the closed keyboard phase API within one original deadline."""

import json
import math
import socket
import time
from pathlib import Path
from types import TracebackType
from typing import Self

from batocera_gow.runtime.input.admission import DiagnosticError, object_value
from batocera_gow.runtime.input.control import (
    KEYBOARD_MAX_MESSAGE,
    keyboard_control_pairs,
)

KEYBOARD_MAX_RESPONSE = 4 * 65536


KEYBOARD_PHASES = ("idle", "down", "up", "withdraw", "abort")


def parse_phase(data: bytes) -> str:
    """Accept one closed newline-delimited request, with no extra properties."""
    if (
        len(data) > KEYBOARD_MAX_MESSAGE
        or not data.endswith(b"\n")
        or data.count(b"\n") != 1
    ):
        message = "Invalid keyboard control framing"
        raise DiagnosticError(message)
    value = object_value(json.loads(data, object_pairs_hook=keyboard_control_pairs))
    phase = value.get("phase")
    if (
        set(value) != {"phase"}
        or not isinstance(phase, str)
        or phase not in KEYBOARD_PHASES
    ):
        message = "Invalid keyboard control phase"
        raise DiagnosticError(message)
    return phase


class KeyboardClient:
    """Borrow the closed phase API, never an event or creator descriptor.

    One connection owns the entire sequence. EOF, including exception unwinding,
    revokes the fixture. Abort is always allowed, independently of the lease.
    """

    def __init__(
        self,
        path: Path = Path("/run/gow-full-x86-native/keyboard.sock"),
        *,
        deadline: float | None = None,
    ) -> None:
        """Configure the original absolute observer deadline without connecting."""
        if deadline is not None and not math.isfinite(deadline):
            message = "Keyboard deadline must be finite"
            raise ValueError(message)
        self.path = path
        self.deadline = deadline
        self.connection: socket.socket | None = None

    def __enter__(self) -> Self:
        """Connect once to the root-owned, group-readable phase endpoint."""
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connection.settimeout(self._timeout())
            connection.connect(str(self.path))
            self.connection = connection
        except BaseException:
            connection.close()
            raise
        return self

    def _timeout(self, *, cleanup: bool = False) -> float:
        if cleanup or self.deadline is None:
            return 12
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            message = "Original keyboard observation deadline expired"
            raise TimeoutError(message)
        return min(12, remaining)

    def request(self, phase: str) -> dict[str, object]:
        """Request one literal phase and return the root receipt copied in reply."""
        request = (json.dumps({"phase": phase}) + "\n").encode()
        parse_phase(request)
        connection = self.connection
        if connection is None:
            message = "Keyboard client is not connected"
            raise DiagnosticError(message)
        connection.settimeout(self._timeout(cleanup=phase == "abort"))
        connection.sendall(request)
        response = bytearray()
        while not response.endswith(b"\n"):
            connection.settimeout(self._timeout(cleanup=phase == "abort"))
            block = connection.recv(
                min(KEYBOARD_MAX_MESSAGE, KEYBOARD_MAX_RESPONSE + 1 - len(response))
            )
            if not block or len(response) + len(block) > KEYBOARD_MAX_RESPONSE:
                message = "Keyboard root response absent or oversized"
                raise DiagnosticError(message)
            response.extend(block)
        value = object_value(json.loads(response))
        if value.get("schema") != 1 or value.get("error") is not None:
            message = "Keyboard root refused phase"
            raise DiagnosticError(message)
        self._timeout(cleanup=phase == "abort")
        return value

    def close(self) -> None:
        """Close the lease-owning connection without requiring a valid input lease."""
        if self.connection is not None:
            connection, self.connection = self.connection, None
            connection.close()

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Revoke control even when the caller's observation fails."""
        self.close()
