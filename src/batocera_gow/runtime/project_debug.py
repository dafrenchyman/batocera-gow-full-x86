"""Startup-selected, bounded safe project events on the existing stderr channel."""

import json
import os
import socket
import stat
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path
from typing import Literal, TextIO

Component = Literal["startup", "runtime", "duckstation", "winebus"]
_MAX_EVENTS = 32
_MAX_BYTES = 8192
_MAX_LINE_BYTES = 512
_OPERATIONS = {
    "startup": frozenset({"policy", "identity", "selection", "launch"}),
    "runtime": frozenset({"policy", "selection", "dispatch"}),
    "duckstation": frozenset({"settings", "correction", "exec"}),
    "winebus": frozenset(
        {
            "identity",
            "lock",
            "prefix",
            "initialize",
            "flush",
            "files",
            "update",
            "service",
            "root",
            "registration",
            "ready",
        }
    ),
}
_OUTCOMES = frozenset(
    {"entered", "selected", "applied", "skipped", "ready", "initialized", "refused"}
)
_FACTS = {
    "backend": frozenset({"xwayland-openbox", "stock-labwc"}),
    "renderer": frozenset({"OpenGL", "Vulkan", "Software", "Automatic", "other"}),
    "platform": frozenset({"wayland", "xcb", "unset", "other"}),
    "reason": frozenset(
        {
            "native-wayland",
            "not-opengl",
            "visual-discovery",
            "invalid-visual",
            "settings",
            "exec",
            "operation",
        }
    ),
    "error": frozenset(
        {
            "OSError",
            "RuntimeError",
            "ValueError",
            "TypeError",
            "KeyError",
            "ReadinessError",
            "VisualError",
            "other",
        }
    ),
}


class DebugPolicyError(ValueError):
    """Reject malformed activation without echoing an environment value."""


def debug_value(environment: Mapping[str, str]) -> str:
    """Resolve the startup policy, defaulting only an absent value to off.

    Raises:
        DebugPolicyError: If GOW_DEBUG is anything other than exactly 0 or 1.
    """
    value = environment.get("GOW_DEBUG", "0")
    if value not in {"0", "1"}:
        message = (
            "GOW_DEBUG must be exactly 0 or 1; unset it for ordinary debug-off startup"
        )
        raise DebugPolicyError(message)
    return value


def _send_unix_stderr(fd: int, line: bytes) -> bool:
    """Offer one complete event to the inherited local stream used by uvloop."""
    # With an existing fd, SOCK_NONBLOCK sets only CPython's wrapper mode.
    # Without it, a non-None socket default timeout could change the fd flags.
    transport = socket.socket(type=socket.SOCK_STREAM | socket.SOCK_NONBLOCK, fileno=fd)
    try:
        if transport.family != socket.AF_UNIX:
            return False
        socket_type = transport.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE)
        if socket_type != socket.SOCK_STREAM:
            return False
        # Linux's minimum AF_UNIX send buffer keeps a <=512-byte send in one
        # kernel buffer. The whole buffer is queued or the call fails.
        flags = socket.MSG_DONTWAIT | socket.MSG_NOSIGNAL
        return transport.send(line, flags) == len(line)
    finally:
        transport.detach()


class ProjectEvents:
    """Snapshot one process's policy and bound its allowlisted stderr events.

    The borrowed stream is never closed or flushed. Pipe/FIFO writes use a
    private one-buffer splice. The local stream socket used by stock v44's
    uvloop relay uses a single nonblocking send. Neither changes inherited
    descriptor flags. Full, unavailable or unsupported sinks disable events,
    never launch or cleanup. At most 32 lines, 512 bytes per line and 8192 bytes
    total are attempted per writer. Raw child output is not accepted.
    The PID namespace inode associates exec descendants with their container
    session without accepting operator-supplied names, paths or environment data.
    """

    def __init__(
        self, *, component: Component, environment: Mapping[str, str], stream: TextIO
    ) -> None:
        """Resolve inherited policy once; retain no mutable environment mapping."""
        self._enabled: bool = debug_value(environment) == "1"
        self._component: Component = component
        self._stream: TextIO = stream
        self._events: int = 0
        self._bytes: int = 0
        self._session: int | None = None
        if self._enabled:
            # Namespace metadata is optional observation, not launch admission.
            with suppress(OSError):
                self._session = Path("/proc/self/ns/pid").stat().st_ino

    def emit(
        self, operation: str, outcome: str, facts: Mapping[str, str] | None = None
    ) -> None:
        """Write one finite safe event, rejecting unrecognized fields and values.

        Raises:
            ValueError: If a caller attempts to emit outside the fixed schema.
        """
        if operation not in _OPERATIONS[self._component] or outcome not in _OUTCOMES:
            message = "Project event operation or outcome is not allowlisted"
            raise ValueError(message)
        if facts is not None and any(
            name not in _FACTS or value not in _FACTS[name]
            for name, value in facts.items()
        ):
            message = "Project event fact is not allowlisted"
            raise ValueError(message)
        if not self._enabled or self._events >= _MAX_EVENTS:
            return
        line = (
            json.dumps(
                {
                    "project": "gow",
                    "schema": 1,
                    "component": self._component,
                    "session": self._session,
                    "actor": os.getpid(),
                    "operation": operation,
                    "outcome": outcome,
                    "facts": {} if facts is None else dict(facts),
                },
                separators=(",", ":"),
            ).encode("utf-8")
            + b"\n"
        )
        size = len(line)
        if size > _MAX_LINE_BYTES or self._bytes + size > _MAX_BYTES:
            self._enabled = False
            return
        self._events += 1
        self._bytes += size
        try:
            stderr_fd = self._stream.fileno()
            mode = os.fstat(stderr_fd).st_mode
            if stat.S_ISSOCK(mode):
                self._enabled = _send_unix_stderr(stderr_fd, line)
                return
            if not stat.S_ISFIFO(mode):
                # O_NONBLOCK does not bound regular-file/device writes.
                self._enabled = False
                return
            # Reopening procfs rechecks permissions after privilege drop; dup()
            # shares flags. Pipe-to-pipe splice uses existing write authority
            # and SPLICE_F_NONBLOCK without changing either inherited descriptor.
            read_fd, write_fd = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
            try:
                # One <=512-byte write to an empty private pipe occupies one
                # buffer. Linux splice moves that whole buffer under both pipe
                # locks or returns EAGAIN, so no partial JSON line can escape.
                if os.write(write_fd, line) != size:
                    self._enabled = False
                    return
                if (
                    os.splice(read_fd, stderr_fd, size, flags=os.SPLICE_F_NONBLOCK)
                    != size
                ):
                    self._enabled = False
            finally:
                os.close(write_fd)
                os.close(read_fd)
        except (OSError, ValueError):
            self._enabled = False

    def refused(
        self, operation: str, error: BaseException, *, reason: str = "operation"
    ) -> None:
        """Retain only an allowlisted error class, never exception text or argv."""
        name = type(error).__name__
        self.emit(
            operation=operation,
            outcome="refused",
            facts={
                "error": name if name in _FACTS["error"] else "other",
                "reason": reason,
            },
        )
