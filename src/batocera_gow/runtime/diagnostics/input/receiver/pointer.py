"""Motion-only pointer setup on the selected receiver's private LabWC socket."""

import os
import re
import socket
import stat
import struct
import time
from pathlib import Path

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.input.process_pins import OwnedProcess

_MANAGER_NAME = b"zwlr_virtual_pointer_manager_v1\0"


_HEADER = struct.Struct("=IHH")


_UINT = struct.Struct("=I")


_PEER = struct.Struct("=iII")


_DISPLAY, _REGISTRY, _GLOBALS_DONE, _MANAGER, _POINTER, _MOTION_DONE = range(1, 7)


_MAX_EVENTS = 128


_MAX_MESSAGE = 1024


_PRIVATE_DIRECTORY_MODE = 0o700


def _endpoint() -> Path:
    directory = Path(os.environ.get("XDG_RUNTIME_DIR", ""))
    display = os.environ.get("WAYLAND_DISPLAY", "")
    if (
        not directory.is_absolute()
        or str(directory) != os.environ.get("GOW_CHILD_RUNTIME")
        or "WAYLAND_SOCKET" in os.environ
        or re.fullmatch(r"wayland-[0-9]+", display) is None
    ):
        message = "LabWC pointer setup requires the independent inner Wayland socket"
        raise DiagnosticError(message)
    info = directory.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or stat.S_IMODE(info.st_mode) != _PRIVATE_DIRECTORY_MODE
        or (info.st_uid, info.st_gid) != (os.getuid(), os.getgid())
    ):
        message = "LabWC pointer setup requires the owned private runtime directory"
        raise DiagnosticError(message)
    endpoint = directory / display
    if not stat.S_ISSOCK(endpoint.lstat().st_mode):
        message = "Inner Wayland endpoint is not a socket"
        raise DiagnosticError(message)
    return endpoint


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        message = "LabWC pointer setup exceeded the existing drain deadline"
        raise TimeoutError(message)
    return remaining


def _request(object_id: int, opcode: int, /, *args: int) -> bytes:
    payload = struct.pack(f"={len(args)}I", *args)
    return _HEADER.pack(object_id, opcode, _HEADER.size + len(payload)) + payload


def _read(wire: socket.socket, size: int, *, deadline: float) -> bytearray:
    data = bytearray(size)
    tail = memoryview(data)
    while tail:
        wire.settimeout(_remaining(deadline))
        count = wire.recv_into(tail)
        if not count:
            message = "Inner Wayland socket closed before pointer setup completed"
            raise DiagnosticError(message)
        tail = tail[count:]
    return data


def _roundtrip(wire: socket.socket, callback: int, *, deadline: float) -> int:
    """Consume bounded registry/core events through the named wl_display.sync."""
    manager = 0
    for _ in range(_MAX_EVENTS):
        object_id, opcode, size = map(
            int, _HEADER.unpack(_read(wire, _HEADER.size, deadline=deadline))
        )
        if size % _UINT.size or not _HEADER.size <= size <= _MAX_MESSAGE:
            message = "Invalid inner Wayland event size during pointer setup"
            raise DiagnosticError(message)
        data = _read(wire, size - _HEADER.size, deadline=deadline)
        if (object_id, opcode, len(data)) == (callback, 0, _UINT.size):
            return manager
        if (object_id, opcode, len(data)) == (_DISPLAY, 1, _UINT.size):
            continue  # wl_display.delete_id
        if (object_id, opcode, len(data)) == (_REGISTRY, 1, _UINT.size):
            if _UINT.unpack(data)[0] == manager:
                manager = 0
        elif (object_id, opcode) == (_REGISTRY, 0) and len(data) >= 3 * _UINT.size:
            name, length = map(int, struct.unpack_from("=II", data))
            if (
                length == len(_MANAGER_NAME)
                and len(data) == 12 + length
                and data.startswith(_MANAGER_NAME, 8)
            ):
                (version,) = map(int, _UINT.unpack_from(data, 8 + length))
                if manager or not name or not version:
                    message = "Ambiguous inner Wayland virtual pointer manager"
                    raise DiagnosticError(message)
                manager = name
        else:
            message = "Inner Wayland reported an unexpected event during pointer setup"
            raise DiagnosticError(message)
    message = "Inner Wayland pointer setup exceeded the bounded event count"
    raise DiagnosticError(message)


def prepare_labwc_pointer(
    *, compositor: OwnedProcess, mode: ProducerMode, deadline: float
) -> tuple[int, int]:
    """Send motion and frame only, returning the final intended root position.

    The caller borrows this case's pin, already authenticated by its X11
    connection. A Wayland sync confirms processing, not receiver delivery.
    """
    endpoint = _endpoint()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as wire:
        wire.settimeout(_remaining(deadline))
        wire.connect(str(endpoint))
        peer = _PEER.unpack(
            wire.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)
        )
        if peer != (compositor.pid, os.getuid(), os.getgid()) or not compositor.valid():
            message = "Inner Wayland listener differs from the pinned LabWC process"
            raise DiagnosticError(message)
        wire.settimeout(_remaining(deadline))
        wire.sendall(
            _request(_DISPLAY, 1, _REGISTRY) + _request(_DISPLAY, 0, _GLOBALS_DONE)
        )
        manager = _roundtrip(wire, _GLOBALS_DONE, deadline=deadline)
        if not manager:
            message = "Private LabWC does not advertise the virtual pointer manager"
            raise DiagnosticError(message)
        x, y = 2 * mode.width // 3, mode.height // 2
        timestamp = (time.monotonic_ns() // 1_000_000) & 0xFFFFFFFF
        # Use two interior positions: entering a surface can consume the first motion.
        bind = struct.pack(
            "=IHH2I",
            _REGISTRY,
            0,
            24 + len(_MANAGER_NAME),
            manager,
            len(_MANAGER_NAME),
        )
        input_permitted()
        if not compositor.valid():
            message = "Pinned LabWC ended before pointer setup"
            raise DiagnosticError(message)
        wire.settimeout(_remaining(deadline))
        wire.sendall(
            bind
            + _MANAGER_NAME
            + struct.pack("=II", 1, _MANAGER)
            + _request(_MANAGER, 0, 0, _POINTER)
            + _request(
                _POINTER, 1, timestamp, mode.width // 3, y, mode.width, mode.height
            )
            + _request(_POINTER, 4)
            + _request(_POINTER, 1, timestamp, x, y, mode.width, mode.height)
            + _request(_POINTER, 4)
            + _request(_POINTER, 8)
            + _request(_MANAGER, 1)
            + _request(_DISPLAY, 0, _MOTION_DONE)
        )
        _roundtrip(wire, _MOTION_DONE, deadline=deadline)
        _remaining(deadline)
        if not compositor.valid():
            message = "Pinned LabWC ended during pointer setup"
            raise DiagnosticError(message)
        return x, y
