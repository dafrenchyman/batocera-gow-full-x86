"""Bind ordinary evmapy output to the owned stock daemon's existing final FD."""

from __future__ import annotations

import errno
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import socket
    from collections.abc import AsyncIterator, Callable, Mapping

ROUTE_NAME = "shortcut-ordinary.json"
ROOT = Path("/run/gow-full-x86-native")
ROUTE_MODE = 0o644
MAX_ROUTE_BYTES = 65536
INPUT_MAJOR = 13
EV_REL = 2
SYN_DROPPED = 3
SYN_CONFIG = 1
COMPLETION_TIMEOUT = 3.0


@dataclass
class StockCompletion:
    """Acknowledge this generation's terminal frame, never execute an action.

    The root owner authenticates the connected stock daemon independently.
    Reaching the marker in the original DeviceLoop's iterator proves all prior
    event handlers returned, including awaited pointer reset and command spawn.
    It does not prove the spawned command exited or an application consumed it.
    """

    channel: socket.socket
    generation: int
    token: int
    sent: bool = False

    def acknowledge(self, token: int) -> None:
        """Refuse foreign/repeated markers rather than approve early retirement."""
        if token != self.token or self.sent:
            raise OSError(errno.EIO, "Unexpected stock completion marker")
        packet = json.dumps(
            {"phase": "drained", "generation": self.generation, "token": token}
        ).encode("ascii")
        if self.channel.send(packet) != len(packet):
            raise OSError(errno.EIO, "Truncated stock completion acknowledgement")
        self.sent = True


class Event(Protocol):
    """The event fields shared by original evdev and stock DeviceLoop."""

    type: int
    code: int
    value: int


class Reader(Protocol):
    """Borrow only an existing ordinary evmapy target's evdev reader."""

    fd: int
    path: str
    name: str
    info: object

    def capabilities(
        self, *, verbose: bool = False, absinfo: bool = True
    ) -> dict[int, list[int]]:
        """Read the original source's kernel-advertised event capabilities."""
        ...

    def async_read_loop(self) -> AsyncIterator[Event]:
        """Read evdev events without replacing stock's consumer loop."""
        ...

    def close(self) -> None:
        """Release the admitted source reader."""
        ...


class Target(Protocol):
    """The existing stock daemon's sole final writer, never a new uinput device."""

    fd: int

    def write(self, etype: int, code: int, value: int) -> None:
        """Write one event through the retained final creator descriptor."""
        ...

    def syn(self) -> None:
        """Finish a frame on the same final device."""
        ...


def load_route(node: str | None, *, root: Path = ROOT) -> dict[str, object] | None:
    """Read the precise root publication; unrelated devices retain stock admission."""
    path = root / ROUTE_NAME
    try:
        descriptor = os.open(
            path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
        )
    except FileNotFoundError:
        return None
    try:
        before = os.fstat(descriptor)
        parent = root.stat(follow_symlinks=False)
        if (
            not stat.S_ISDIR(parent.st_mode)
            or parent.st_uid != 0
            or parent.st_mode & 0o022
            or not stat.S_ISREG(before.st_mode)
            or before.st_uid != 0
            or before.st_nlink != 1
            or stat.S_IMODE(before.st_mode) != ROUTE_MODE
            or before.st_size > MAX_ROUTE_BYTES
        ):
            msg = "Ordinary input route publication is not root-owned"
            raise PermissionError(msg)
        value = json.loads(os.read(descriptor, MAX_ROUTE_BYTES + 1))
        after = os.fstat(descriptor)
        current = path.stat(follow_symlinks=False)
        if any(
            (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            != (
                before.st_dev,
                before.st_ino,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            )
            for info in (after, current)
        ) or not isinstance(value, dict):
            msg = "Ordinary input route publication changed"
            raise RuntimeError(msg)
    finally:
        os.close(descriptor)
    if value.get("node") != node or node is None:
        return None
    node_path = Path(node)
    info = node_path.stat(follow_symlinks=False)
    if (
        not stat.S_ISCHR(info.st_mode)
        or os.major(info.st_rdev) != INPUT_MAJOR
        or info.st_uid != 0
        or value.get("node_identity") != [info.st_dev, info.st_ino, info.st_rdev]
        or value.get("phase") != "running"
        or value.get("name") != "evmapy"
    ):
        msg = "Ordinary input route no longer identifies its actual node"
        raise RuntimeError(msg)
    if (
        Path(str(value.get("sysname"))).name != value.get("sysname")
        or not (
            Path("/sys/class/input") / str(value["sysname"]) / node_path.name
        ).exists()
    ):
        msg = "Ordinary input route sysfs identity disagrees"
        raise RuntimeError(msg)
    return value


class OwnedInput:
    """Intercept only raw output; mapped events use unchanged stock loop behavior."""

    def __init__(  # noqa: PLR0913 - borrow the reader, writer and live stock ownership without a second state container.
        self,
        *,
        reader: Reader,
        target: Target,
        events: Mapping[str, list[int]],
        mappings: Callable[[], Mapping[int, str]],
        active: Callable[[int], bool],
        completion: StockCompletion | None = None,
    ) -> None:
        """Borrow the admitted reader, final writer and live stock ownership."""
        self.reader = reader
        self.target = target
        self.events = events
        self.mappings = mappings
        self.active = active
        self.held: dict[int, None] = {}
        self.dirty = False
        self.closed = False
        self.completion = completion
        self.fd = reader.fd
        self.path = reader.path
        self.name = reader.name
        self.info = reader.info

    def capabilities(
        self, *, verbose: bool = False, absinfo: bool = True
    ) -> dict[int, list[int]]:
        """Normalize an empty keyboard set for stock's association inspection only."""
        value = dict(self.reader.capabilities(verbose=verbose, absinfo=absinfo))
        value.setdefault(1, [])
        return value

    def _release(self) -> None:
        for code in self.held:
            self.target.write(1, code, 0)
        if self.held or self.dirty:
            self.target.syn()
        self.held.clear()
        self.dirty = False

    def close(self) -> None:
        """Release raw holds even if stock cancels a task before its first iteration."""
        if self.closed:
            return
        self.closed = True
        try:
            try:
                self._release()
            finally:
                self.reader.close()
        finally:
            if self.completion is not None:
                self.completion.channel.close()

    def _key(self, event: Event) -> bool:
        """Keep the press owner until release; return whether stock owns this edge."""
        if event.code in self.held:
            if event.value in (0, 2):
                self.target.write(1, event.code, event.value)
                self.dirty = True
            if event.value == 0:
                del self.held[event.code]
            return False
        if event.code in self.mappings() or self.active(event.code):
            return True
        if event.code not in self.events.get("1", []):
            raise OSError(errno.EIO, "Unconfigured ordinary keyboard output")
        if event.value == 1:
            self.target.write(1, event.code, 1)
            self.held[event.code] = None
            self.dirty = True
        return False

    async def async_read_loop(self) -> AsyncIterator[Event]:  # noqa: C901 - keep ordered stock dispatch and private terminal-frame handling together.
        """Preserve input order and hand all mapped activation/cancellation to stock."""
        async for event in self.reader.async_read_loop():
            if event.type == 0:
                if event.code == SYN_DROPPED:
                    self._release()
                    raise OSError(
                        errno.EIO, "Owned ordinary input lost synchronization"
                    )
                if event.code == SYN_CONFIG and self.completion is not None:
                    self.completion.acknowledge(event.value)
                    continue
                if self.completion is not None and self.completion.sent:
                    # Never deliver the private terminal frame's trailing SYN.
                    continue
                if event.code == 0 and self.dirty:
                    self.target.syn()
                    self.dirty = False
                yield event
            elif event.type == EV_REL:
                if event.code not in self.events.get("2", []):
                    raise OSError(errno.EIO, "Unconfigured ordinary relative output")
                self.target.write(2, event.code, event.value)
                self.dirty = True
            elif event.type == 1:
                if self._key(event):
                    yield event
            else:
                yield event
