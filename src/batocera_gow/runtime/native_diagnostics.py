# pyright: reportImportCycles=false
# The frontend imports resolution_contract only after readiness; that collector
# borrows this module's Desktop after initialization, not during module loading.
"""Authenticated owned-display capture and packaged native inspection.

The inspect command reads identities only. The frontend observer is launched as
an app-UID child of the ordinary frontend, never by Docker exec.
"""

import contextlib
import ctypes
import fcntl
import json
import math
import os
import re
import select
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, Literal

from . import resources
from .diagnostics import xenia_bootstrap
from .input_transport import (
    INPUT_DEVICE_MAJOR,
    OwnedProcess,
    device_identity,
    final_input_descriptors,
    node_identity,
    sysname,
)
from .input_worker import open_authority
from .integration_cases import native_session_command
from .native_ordinary import ROOT as ORDINARY_ROOT
from .native_ordinary import ROUTE_NAME, load_route
from .resolution_adapter import ProducerMode
from .resources import RUNTIME_ROOT
from .selection import ImageSelection

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    # ctypes exposes no public generic pointer annotation for its ABI pointers.
    from ctypes import _CDataType, _Pointer  # pyright: ignore[reportPrivateUsage]

    _XErrorCallback = Callable[[int, _Pointer["XErrorEvent"]], int]


_MAX_LEASE_BYTES = 4096
_INPUT_PERMISSION_UNAVAILABLE = "Native input permission unavailable"
_INPUT_PERMISSION_EXPIRED = "Native input permission expired or was revoked"
_MAX_DISPLAY_DIMENSION = 8192
_NATIVE_PEER_CREDENTIAL_BYTES = struct.calcsize("iII")
_MAX_STRIDE_PADDING = 4096
_PROPERTY_LONG_BITS = 32
_PROPERTY_BYTE_BITS = 8
_BYTES_PER_LONG = 4
_MAX_PROPERTY_LONGS = 1024
_MAX_ATOM_LONGS = 16
_BAD_WINDOW = 3
_GET_PROPERTY = 20
_PROC_START_FIELD = 19
_SECCOMP_FILTER = 2
_FRONTEND_ALARM_GRACE = 15
_ANCESTRY_ERROR = "Capability-free non-root app ancestry not observed"
_APP_IDENTITY_ERROR = "App real/effective/saved identity differs"
_CREDENTIAL_KEYS = (
    "Uid",
    "Gid",
    "Groups",
    "CapInh",
    "CapEff",
    "CapPrm",
    "CapAmb",
    "NoNewPrivs",
)
_ID_SLOTS = 4
_OWNER_PERMISSION_SHIFT = 6
_GROUP_PERMISSION_SHIFT = 3
_PAIR_SIZE = 2
_ROOT_PUBLICATION_MODE = 0o644
_READ_WRITE_PERMISSION = 0o6
_SESSION_ARGUMENTS = [b"/opt/gow-full-x86/runtime.py", b"session"]
_SESSION_ARGUMENT_COUNT = len(_SESSION_ARGUMENTS)
_ZPIXMAP = 2
_RGB_MASKS = (0xFF0000, 0xFF00, 0xFF)
_CAPTURE_ARGUMENT_COUNT = 2
_FAILURE_CAPTURE_ARGUMENT_COUNT = 5
_BOOTSTRAP_CAPTURE_ARGUMENT_COUNT = 7
_X11_SETUP = struct.Struct("<BxHHH")
_X11_POINTER_REPLY = struct.Struct("<BBHIII16x")
_X11_QUERY_POINTER = 38
# Stock ES publishes this fixed flag inside the disposable session's private /tmp.
# frontend_ready_flag requires an app-owned regular file before accepting it.
_NATIVE_INIT_KEYS = (
    "start_time_ticks",
    "pid_namespace_device",
    "pid_namespace_inode",
    "executable_device",
    "executable_inode",
)
_NATIVE_INIT_ARGUMENTS = [b"/opt/gow-full-x86/runtime.py", b"entrypoint"]
_LEGACY_TRANSPORT_INIT_ARGUMENTS = [
    b"/opt/gow-full-x86/startup.py",
    b"--",
    b"/opt/gow-full-x86/entrypoint.sh",
    *(os.fsencode(value) for value in native_session_command("transport/lifecycle")),
    b"",
]
_MAX_INIT_COMMAND_BYTES = 4096
_FRONTEND_READY_NAME = "/tmp/emulationstation.ready"  # noqa: S108
_KEYBOARD_RECEIPT = "/run/gow-full-x86-native/keyboard.json"
_KEYBOARD_REQUEST = "/home/retro/.native-control/keyboard-request.json"
_KEYBOARD_INSPECTION_LOCK = "/run/gow-full-x86-native/keyboard-inspection.lock"
_KEYBOARD_LOCK_TIMEOUT = 3.0
_KEYBOARD_PRIVATE_MODE = 0o600
_KEYBOARD_LIMIT = 65536
_MAX_TRANSPORT_ENVIRONMENT = 65536
_KEYBOARD_ERROR = "Native keyboard source observation refused"
_KEYBOARD_HOLDER_ARGC = 5
_KEYBOARD_IDENTITY_FIELDS = 5
_KEYBOARD_CREATOR_COUNTS = (2, 3, 4)
_KEYBOARD_BINDING_KEYS = {
    "schema",
    "run_id",
    "image",
    "build_id",
    "container_id",
    "token",
    "home",
    "control",
    "init",
}

_SHORTCUT_STATE = "/run/gow-full-x86-native/shortcut-state.json"
_SHORTCUT_INSPECTION_LOCK = "/run/gow-full-x86-native/shortcut-inspection.lock"
_SHORTCUT_ERROR = "Native shortcut creator observation refused"
_SHORTCUT_BASE_KEYS = {"schema", "generation", "phase", "uid", "gid"}
_SHORTCUT_RUNNING_KEYS = {
    "child",
    "creator",
    "grant_identity",
    "grant_path",
    "sysname",
    "event",
    "devt",
    "node_identity",
    "events",
    "output",
}
_SHORTCUT_ARGC = 10
_SHORTCUT_PUBLIC_MODE = 0o644
_SHORTCUT_NODE_IDENTITY_FIELDS = 3
_STANDARD_ERROR_DESCRIPTOR = 2
_FINAL_CREATOR_COUNT = 2


class DiagnosticError(RuntimeError):
    """An actual runtime prerequisite or observation was not established."""


def object_value(value: object) -> dict[str, object]:
    """Require an object and retain its values without unchecked JSON typing.

    JSON keys are strings; non-JSON callers retain the existing string-key
    normalization. Values remain opaque until their consuming boundary checks them.
    """
    if not isinstance(value, dict):
        message = "Diagnostic object missing"
        raise DiagnosticError(message)
    entries: dict[object, object] = value
    return {str(key): item for key, item in entries.items()}


def read_root_control_file(path: Path, limit: int) -> tuple[bytes, os.stat_result]:
    """Read a bounded root-owned control file and return its opened identity.

    The final component must be a regular file with a single link and no
    group/other write permission. The caller validates the parent directory.
    """
    descriptor = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_nlink != 1
            or info.st_mode & 0o022
            or info.st_size > limit
        ):
            message = "Unsafe root keyboard control file"
            raise DiagnosticError(message)
        data = stream.read(limit + 1)
        if len(data) > limit:
            message = "Oversized keyboard control file"
            raise DiagnosticError(message)
        return data, info


def require_input_lease(path: Path) -> None:
    """Validate one bounded root-controlled lease without following a symlink."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or info.st_size > _MAX_LEASE_BYTES
        ):
            message = "Unsafe native lease file"
            raise DiagnosticError(message)
        value = object_value(json.loads(stream.read(_MAX_LEASE_BYTES + 1)))
    expiry = value.get("expires")
    if (
        isinstance(expiry, bool)
        or not isinstance(expiry, (int, float))
        or not math.isfinite(expiry)
    ):
        message = "Invalid native lease expiry"
        raise DiagnosticError(message)
    if time.monotonic() >= expiry:
        raise InterruptedError(_INPUT_PERMISSION_EXPIRED)


def input_permitted() -> None:
    """Refuse further input when the coordinator's renewable lease is lost.

    A legacy probe without GOW_NATIVE_LEASE retains its existing operator gate.
    Release and cleanup operations must not call this guard.
    """
    name = os.environ.get("GOW_NATIVE_LEASE")
    if name is None:
        return
    try:
        require_input_lease(Path(name))
    except (OSError, ValueError, DiagnosticError, OverflowError) as error:
        raise InterruptedError(_INPUT_PERMISSION_UNAVAILABLE) from error


def input_lease_refusal_causes(error: BaseException) -> list[dict[str, object]]:
    """Describe the lease guard's explicit cause without copying paths or data.

    At most one caller wrapper and one lease cause are retained. Only this
    module's fixed guard messages identify a lease refusal; arbitrary exception
    messages, filenames, notes and implicit context are not evidence here.
    """
    gate: BaseException | None = error
    if not (
        isinstance(gate, InterruptedError)
        and gate.args == (_INPUT_PERMISSION_UNAVAILABLE,)
    ):
        gate = error.__cause__
        if not (
            isinstance(gate, InterruptedError)
            and gate.args == (_INPUT_PERMISSION_UNAVAILABLE,)
        ):
            return []
    cause = gate.__cause__
    if cause is None:
        return []
    if isinstance(cause, InterruptedError) and cause.args == (
        _INPUT_PERMISSION_EXPIRED,
    ):
        code, message = "expired", _INPUT_PERMISSION_EXPIRED
    elif isinstance(cause, FileNotFoundError):
        code, message = "missing", "Native lease file missing"
    elif isinstance(cause, (DiagnosticError, ValueError, OverflowError)):
        code, message = "invalid", "Invalid native lease file"
    elif isinstance(cause, OSError):
        code, message = "unavailable", "Native lease file could not be read"
    else:
        return []
    chain: list[dict[str, object]] = []
    if gate is not error:
        chain.append(
            {
                "class": "InterruptedError",
                "message": _INPUT_PERMISSION_UNAVAILABLE,
                "errno": None,
            }
        )
    chain.append(
        {
            "code": code,
            "class": type(cause).__name__[:128],
            "message": message,
            "errno": cause.errno if isinstance(cause, OSError) else None,
        }
    )
    return chain


def publish_selected_log(directory: Path, lines: list[str]) -> None:
    """Publish caller-selected observations, never raw environment/config dumps.

    The caller must select nonsecret diagnostic lines. This function does not
    redact arbitrary input and never reads application logs itself.
    """
    resources.publish_bytes(
        directory / "selected.log", ("\n".join(lines) + "\n").encode("utf-8")
    )


class XWindowAttributes(ctypes.Structure):
    """Native-width XGetWindowAttributes result, including its viewability state."""

    _fields_: ClassVar[
        "Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]"
    ] = [
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("width", ctypes.c_int),
        ("height", ctypes.c_int),
        ("border_width", ctypes.c_int),
        ("depth", ctypes.c_int),
        ("visual", ctypes.c_void_p),
        ("root", ctypes.c_ulong),
        ("window_class", ctypes.c_int),
        ("bit_gravity", ctypes.c_int),
        ("win_gravity", ctypes.c_int),
        ("backing_store", ctypes.c_int),
        ("backing_planes", ctypes.c_ulong),
        ("backing_pixel", ctypes.c_ulong),
        ("save_under", ctypes.c_int),
        ("colormap", ctypes.c_ulong),
        ("map_installed", ctypes.c_int),
        ("map_state", ctypes.c_int),
        ("all_event_masks", ctypes.c_long),
        ("your_event_mask", ctypes.c_long),
        ("do_not_propagate_mask", ctypes.c_long),
        ("override_redirect", ctypes.c_int),
        ("screen", ctypes.c_void_p),
    ]


class XImage(ctypes.Structure):
    """The stable libX11 image prefix needed for explicit pixel validation."""

    # ctypes' metaclass creates and initializes these native field descriptors.
    width: int  # pyright: ignore[reportUninitializedInstanceVariable]
    height: int  # pyright: ignore[reportUninitializedInstanceVariable]
    xoffset: int  # pyright: ignore[reportUninitializedInstanceVariable]
    image_format: int  # pyright: ignore[reportUninitializedInstanceVariable]
    data: int | None  # pyright: ignore[reportUninitializedInstanceVariable]
    byte_order: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bitmap_unit: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bitmap_bit_order: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bitmap_pad: int  # pyright: ignore[reportUninitializedInstanceVariable]
    depth: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bytes_per_line: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bits_per_pixel: int  # pyright: ignore[reportUninitializedInstanceVariable]
    red_mask: int  # pyright: ignore[reportUninitializedInstanceVariable]
    green_mask: int  # pyright: ignore[reportUninitializedInstanceVariable]
    blue_mask: int  # pyright: ignore[reportUninitializedInstanceVariable]

    _fields_: ClassVar[
        "Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]"
    ] = (
        ("width", ctypes.c_int),
        ("height", ctypes.c_int),
        ("xoffset", ctypes.c_int),
        ("image_format", ctypes.c_int),
        ("data", ctypes.c_void_p),
        ("byte_order", ctypes.c_int),
        ("bitmap_unit", ctypes.c_int),
        ("bitmap_bit_order", ctypes.c_int),
        ("bitmap_pad", ctypes.c_int),
        ("depth", ctypes.c_int),
        ("bytes_per_line", ctypes.c_int),
        ("bits_per_pixel", ctypes.c_int),
        ("red_mask", ctypes.c_ulong),
        ("green_mask", ctypes.c_ulong),
        ("blue_mask", ctypes.c_ulong),
    )


class XErrorEvent(ctypes.Structure):
    """Public Xlib error-event ABI, including native-width resource and serial."""

    # ctypes' metaclass creates and initializes these native field descriptors.
    event_type: int  # pyright: ignore[reportUninitializedInstanceVariable]
    display: int | None  # pyright: ignore[reportUninitializedInstanceVariable]
    resourceid: int  # pyright: ignore[reportUninitializedInstanceVariable]
    serial: int  # pyright: ignore[reportUninitializedInstanceVariable]
    error_code: int  # pyright: ignore[reportUninitializedInstanceVariable]
    request_code: int  # pyright: ignore[reportUninitializedInstanceVariable]
    minor_code: int  # pyright: ignore[reportUninitializedInstanceVariable]

    _fields_: ClassVar[
        "Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]"
    ] = (
        ("event_type", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("resourceid", ctypes.c_ulong),
        ("serial", ctypes.c_ulong),
        ("error_code", ctypes.c_ubyte),
        ("request_code", ctypes.c_ubyte),
        ("minor_code", ctypes.c_ubyte),
    )


_X_ERROR_HANDLER = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(XErrorEvent)
)
# XSetErrorHandler is process-global, not per Desktop or Display. Serialize our
# temporary scopes; unrelated Xlib users still receive their previous handler.
_X11_ERROR_LOCK = threading.Lock()


class _PropertyRequest:
    """Keep the exact request and previous handler alive during native dispatch."""

    # XSetErrorHandler supplies this after installing our callback; ready gates reads.
    previous: "_XErrorCallback"  # pyright: ignore[reportUninitializedInstanceVariable]

    def __init__(self, display: int, window: int, serial: int) -> None:
        """Pin one connection/window/request triple until handler restoration."""
        self.display: int = display
        self.window: int = window
        self.serial: int = serial
        self.ready: threading.Event = threading.Event()


_x11_property_request: _PropertyRequest


def _property_error(display: int, event: "_Pointer[XErrorEvent]") -> int:
    """Ignore only this request's BadWindow and delegate every other error."""
    request = _x11_property_request
    # XSetErrorHandler installs before it returns the old pointer. A foreign
    # thread entering in that interval must wait for the original policy.
    request.ready.wait()
    error = event.contents
    if (
        display == request.display
        and error.display == request.display
        and error.serial == request.serial
        and error.resourceid == request.window
        and error.error_code == _BAD_WINDOW
        and error.request_code == _GET_PROPERTY
        and error.minor_code == 0
    ):
        return 0
    return int(request.previous(display, event))


# The C callback must outlive a temporary scope: another native thread can
# already hold its address when restoration removes it from Xlib.
_X11_PROPERTY_ERROR = _X_ERROR_HANDLER(_property_error)


def _x11_remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if not math.isfinite(remaining) or remaining <= 0:
        message = "Native X11 pointer query exceeded the pointer preparation deadline"
        raise TimeoutError(message)
    return remaining


def _x11_read(*, wire: socket.socket, size: int, deadline: float) -> bytearray:
    data = bytearray(size)
    remaining = memoryview(data)
    while remaining:
        wire.settimeout(_x11_remaining(deadline))
        count = wire.recv_into(remaining)
        if count == 0:
            message = "Native X11 pointer query connection closed"
            raise DiagnosticError(message)
        remaining = remaining[count:]
    return data


class Desktop:
    """Open only the authenticated display inherited from the owned app."""

    def __init__(self, *, native_compositor: OwnedProcess | None = None) -> None:
        """Own one connection; refuse root or an unauthenticated session.

        Args:
            native_compositor: Borrowed live pin of the already admitted native
                compositor. The caller must match its start to the root-owned
                session status. Native authentication checks this exact listener,
                executable, credentials and PID namespace instead of requiring
                the legacy cookie environment.

        Raises:
            DiagnosticError: If the inherited environment or X11 authentication
                does not identify the ordinary application display.
        """
        self.native_compositor = native_compositor
        legacy_invalid = native_compositor is None and (
            os.environ.get("DISPLAY") != ":0" or not os.environ.get("XAUTHORITY")
        )
        native_invalid = (
            native_compositor is not None
            and re.fullmatch(r":[0-9]+", os.environ.get("DISPLAY", "")) is None
        )
        if os.getuid() == 0 or legacy_invalid or native_invalid:
            message = "Expected non-root authenticated owned X11 environment"
            raise DiagnosticError(message)
        self.x: ctypes.CDLL = ctypes.CDLL("libX11.so.6")
        self._configure_xlib()
        connection: object = self.x.XOpenDisplay(None)
        if not isinstance(connection, int) or not connection:
            message = "Cannot authenticate to owned X11 display"
            raise DiagnosticError(message)
        self.display: int | None = connection
        self.screen: int = int(self.x.XDefaultScreen(self.display))
        self.root: int = int(self.x.XRootWindow(self.display, self.screen))
        try:
            if native_compositor is not None:
                self._native_listener()
        except BaseException:
            self.close()
            raise

    def _configure_xlib(self) -> None:
        """Declare the Xlib ABI before opening the owned connection."""
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x.XDefaultScreen.argtypes = [ctypes.c_void_p]
        self.x.XRootWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.x.XRootWindow.restype = ctypes.c_ulong
        self.x.XDisplayWidth.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.x.XDisplayHeight.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        self.x.XInternAtom.restype = ctypes.c_ulong
        self.x.XGetWindowProperty.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_long,
            ctypes.c_long,
            ctypes.c_int,
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte)),
        ]
        self.x.XGetWindowProperty.restype = ctypes.c_int
        self.x.XNextRequest.argtypes = [ctypes.c_void_p]
        self.x.XNextRequest.restype = ctypes.c_ulong
        self.x.XLockDisplay.argtypes = [ctypes.c_void_p]
        self.x.XLockDisplay.restype = None
        self.x.XUnlockDisplay.argtypes = [ctypes.c_void_p]
        self.x.XUnlockDisplay.restype = None
        self.x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.x.XSync.restype = ctypes.c_int
        self.x.XSetErrorHandler.argtypes = [ctypes.c_void_p]
        self.x.XSetErrorHandler.restype = ctypes.c_void_p
        self.x.XFree.argtypes = [ctypes.c_void_p]
        self.x.XGetImage.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_ulong,
            ctypes.c_int,
        ]
        self.x.XGetImage.restype = ctypes.POINTER(XImage)
        self.x.XDestroyImage.argtypes = [ctypes.POINTER(XImage)]
        self.x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.x.XConnectionNumber.argtypes = [ctypes.c_void_p]
        self.x.XConnectionNumber.restype = ctypes.c_int
        self.x.XGetInputFocus.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int),
        ]
        self.x.XGetInputFocus.restype = ctypes.c_int

    def _native_listener(self) -> dict[str, object] | None:
        """Authenticate the actual inherited listener, never an arbitrary X server."""
        compositor = self.native_compositor
        if compositor is None:
            if (
                self.display is None
                or os.environ.get("DISPLAY") != ":0"
                or not os.environ.get("XAUTHORITY")
            ):
                message = "Legacy authenticated X11 environment changed"
                raise DiagnosticError(message)
            return {
                "authentication": "inherited-XAUTHORITY-cookie",
                "display": ":0",
            }
        executable = Path(f"/proc/{compositor.pid}/exe")
        fields = _proc_fields(Path(f"/proc/{compositor.pid}/status"))
        if (
            self.display is None
            or not compositor.valid()
            or executable.resolve(strict=True)
            != Path("/usr/bin/labwc").resolve(strict=True)
            or not os.path.samestat(executable.stat(), Path("/usr/bin/labwc").stat())
            or Path(f"/proc/{compositor.pid}/ns/pid").stat().st_ino
            != Path("/proc/self/ns/pid").stat().st_ino
            or [int(value) for value in fields["Uid"].split()] != [os.getuid()] * 4
            or [int(value) for value in fields["Gid"].split()] != [os.getgid()] * 4
        ):
            message = "Native X11 listener differs from the pinned owned compositor"
            raise DiagnosticError(message)
        descriptor = int(self.x.XConnectionNumber(self.display))
        with socket.fromfd(
            descriptor, socket.AF_UNIX, socket.SOCK_STREAM
        ) as connection:
            peer = struct.unpack(
                "iII",
                connection.getsockopt(
                    socket.SOL_SOCKET, socket.SO_PEERCRED, _NATIVE_PEER_CREDENTIAL_BYTES
                ),
            )
        if peer != (compositor.pid, os.getuid(), os.getgid()) or not compositor.valid():
            message = (
                "Native X11 listener peer differs from pinned compositor: "
                f"pid={peer[0]} uid={peer[1]} gid={peer[2]}"
            )
            raise DiagnosticError(message)
        return {
            "pid": compositor.pid,
            "start": compositor.start,
            "uid": os.getuid(),
            "gid": os.getgid(),
            "executable": "/usr/bin/labwc",
            "authentication": "SO_PEERCRED-owned-compositor-listener",
        }

    def native_pointer_child(self, *, deadline: float) -> int:
        """Read the core pointer's root child on the same owned native listener.

        Returns zero for the root itself or another screen. This does not sample
        the compositor seat, inject motion, or consume the receiver's event queue.
        The native listener must allow local setup without a cookie. Each socket
        operation shares the caller's existing absolute preparation deadline.
        """
        compositor = self.native_compositor
        if compositor is None or self.display is None:
            message = "Native X11 pointer query requires an owned compositor"
            raise DiagnosticError(message)
        self._native_listener()
        descriptor = int(self.x.XConnectionNumber(self.display))
        with socket.fromfd(descriptor, socket.AF_UNIX, socket.SOCK_STREAM) as original:
            endpoint = original.getpeername()
            peer = original.getsockopt(
                socket.SOL_SOCKET, socket.SO_PEERCRED, _NATIVE_PEER_CREDENTIAL_BYTES
            )
        if not isinstance(endpoint, (str, bytes)) or not endpoint:
            message = "Owned native X11 listener has no reconnectable local address"
            raise DiagnosticError(message)
        # Xlib's synchronous QueryPointer has no deadline. Use an independent
        # local socket for only X11 setup and one read-only core request.
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as wire:
            wire.settimeout(_x11_remaining(deadline))
            wire.connect(endpoint)
            observed_peer = wire.getsockopt(
                socket.SOL_SOCKET, socket.SO_PEERCRED, _NATIVE_PEER_CREDENTIAL_BYTES
            )
            if observed_peer != peer or not compositor.valid():
                message = "Native X11 pointer query peer differs from owned listener"
                raise DiagnosticError(message)
            wire.settimeout(_x11_remaining(deadline))
            wire.sendall(struct.pack("<Bx5H", ord("l"), 11, 0, 0, 0, 0))
            status, major, _, words = _X11_SETUP.unpack(
                _x11_read(wire=wire, size=_X11_SETUP.size, deadline=deadline)
            )
            if (status, major) != (1, 11):
                message = "Owned native X11 listener refused local pointer query setup"
                raise DiagnosticError(message)
            _x11_read(wire=wire, size=words * 4, deadline=deadline)
            wire.settimeout(_x11_remaining(deadline))
            wire.sendall(struct.pack("<BxHI", _X11_QUERY_POINTER, 2, self.root))
            response = _x11_read(
                wire=wire, size=_X11_POINTER_REPLY.size, deadline=deadline
            )
        reply, same_screen, sequence, words, root, child = _X11_POINTER_REPLY.unpack(
            response
        )
        if (
            (reply, sequence, words) != (1, 1, 0)
            or (same_screen, root == self.root) not in ((1, True), (0, False))
            or not compositor.valid()
        ):
            message = "Native X11 pointer reply did not match the owned query"
            raise DiagnosticError(message)
        _x11_remaining(deadline)
        return child if same_screen else 0

    def menu_window(self, process: OwnedProcess) -> dict[str, object] | None:
        """Join a focused real X11 window to one pinned consumer lifetime.

        Returns None for absent, destroyed, unfocused or wrong-process windows.
        The caller must compare the returned identity across its capture while
        retaining both borrowed process pins. Native listener drift raises.
        """
        listener = self._native_listener()
        if not process.valid():
            return None
        window = self.cardinal(self.root, "_NET_ACTIVE_WINDOW")
        if not window or self.cardinal(window, "_NET_WM_PID") != process.pid:
            return None
        focus, revert = ctypes.c_ulong(), ctypes.c_int()
        self.x.XGetInputFocus(self.display, ctypes.byref(focus), ctypes.byref(revert))
        if (
            focus.value != window
            or self.cardinal(self.root, "_NET_ACTIVE_WINDOW") != window
            or self.cardinal(window, "_NET_WM_PID") != process.pid
            or not process.valid()
            or self._native_listener() != listener
        ):
            return None
        return {
            "window": window,
            "pid": process.pid,
            "start": process.start,
            "active": True,
            "listener": listener,
        }

    def property_value(
        self, window: int, name: str, *, length: int = 1
    ) -> bytes | tuple[int, ...] | None:
        """Read a bounded complete property under the exact BadWindow scope.

        Text and atom arrays use the same authenticated connection and request
        ownership as scalar EWMH identities. Destroyed windows stay unavailable.
        """
        global _x11_property_request  # noqa: PLW0603

        # XSetErrorHandler requires a process-global callback and native callers
        # must observe the same pinned request throughout this serialized scope.
        if self.display is None:
            message = "Owned X11 display connection is closed"
            raise DiagnosticError(message)
        if not 0 < length <= _MAX_PROPERTY_LONGS:
            message = "Invalid owned X11 property read bound"
            raise DiagnosticError(message)

        actual, count, remaining = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_ulong()
        format_ = ctypes.c_int()
        data = ctypes.POINTER(ctypes.c_ubyte)()
        atom = int(self.x.XInternAtom(self.display, name.encode(), 1))
        if not atom:
            return None
        with _X11_ERROR_LOCK:
            self.x.XLockDisplay(self.display)
            try:
                # Deliver earlier queued errors under the unchanged policy.
                self.x.XSync(self.display, 0)
                request = _PropertyRequest(
                    self.display, window, int(self.x.XNextRequest(self.display))
                )
                _x11_property_request = request
                previous_address = self.x.XSetErrorHandler(
                    ctypes.cast(_X11_PROPERTY_ERROR, ctypes.c_void_p)
                )
                # Xlib returns its actual default handler, never a NULL fallback.
                request.previous = _X_ERROR_HANDLER(previous_address)
                request.ready.set()
                try:
                    status = int(
                        self.x.XGetWindowProperty(
                            self.display,
                            window,
                            atom,
                            0,
                            length,
                            0,
                            0,
                            ctypes.byref(actual),
                            ctypes.byref(format_),
                            ctypes.byref(count),
                            ctypes.byref(remaining),
                            ctypes.byref(data),
                        )
                    )
                finally:
                    self.x.XSetErrorHandler(previous_address)
            finally:
                self.x.XUnlockDisplay(self.display)
        try:
            if status == 0 and remaining.value == 0 and data:
                if format_.value == _PROPERTY_LONG_BITS and count.value <= length:
                    values = ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))
                    return tuple(int(values[index]) for index in range(count.value))
                if (
                    format_.value == _PROPERTY_BYTE_BITS
                    and count.value <= length * _BYTES_PER_LONG
                ):
                    return ctypes.string_at(data, count.value)
            return None
        finally:
            if data:
                self.x.XFree(data)

    def cardinal(self, window: int, name: str) -> int | None:
        """Read one complete scalar, retaining the destroyed-window policy."""
        value = self.property_value(window, name)
        return value[0] if isinstance(value, tuple) and len(value) == 1 else None

    def window_title(self, window: int) -> bytes | None:
        """Read complete bounded UTF-8 title bytes, never a scalar-sized prefix."""
        value = self.property_value(window, "_NET_WM_NAME", length=_MAX_PROPERTY_LONGS)
        return value if isinstance(value, bytes) else None

    def render_window(
        self,
        pid: int,
        *,
        application: str = "duckstation",
        xemu_version: str | None = None,
    ) -> bool:
        """Require an active fullscreen nonmodal render window for the backend.

        DuckStation changes its title after OnSystemStarted. Xemu's fixed SDL
        title must match the version observed from its stock metadata helper.
        Neither title alone proves output; callers must also observe the selected
        disc and authenticated pixels.
        Private titles stay in memory.
        """
        window = self.cardinal(self.root, "_NET_ACTIVE_WINDOW")
        if not window or self.cardinal(window, "_NET_WM_PID") != pid:
            return False
        type_ = self.property_value(
            window, "_NET_WM_WINDOW_TYPE", length=_MAX_ATOM_LONGS
        )
        state = self.property_value(window, "_NET_WM_STATE", length=_MAX_ATOM_LONGS)
        title = self.window_title(window)
        normal = int(self.x.XInternAtom(self.display, b"_NET_WM_WINDOW_TYPE_NORMAL", 1))
        fullscreen = int(
            self.x.XInternAtom(self.display, b"_NET_WM_STATE_FULLSCREEN", 1)
        )
        modal = int(self.x.XInternAtom(self.display, b"_NET_WM_STATE_MODAL", 1))
        return (
            isinstance(type_, tuple)
            and type_ == (normal,)
            and isinstance(state, tuple)
            and fullscreen != 0
            and fullscreen in state
            and modal not in state
            and self.cardinal(window, "WM_TRANSIENT_FOR") is None
            and isinstance(title, bytes)
            and bool(title.strip())
            and (
                (application == "duckstation" and not title.startswith(b"DuckStation"))
                or (
                    application == "xemu"
                    and xemu_version is not None
                    and title == ("xemu | v" + xemu_version).encode("utf-8")
                )
                or (application == "xenia-canary" and title.startswith(b"Xenia"))
            )
            and self.cardinal(self.root, "_NET_ACTIVE_WINDOW") == window
        )

    def active_pid(self) -> int | None:
        """Return the active owned-window PID, not a process-name heuristic."""
        window = self.cardinal(self.root, "_NET_ACTIVE_WINDOW")
        return self.cardinal(window, "_NET_WM_PID") if window else None

    def dimensions(self) -> tuple[int, int]:
        """Read bounded dimensions from this authenticated X11 connection."""
        width = int(self.x.XDisplayWidth(self.display, self.screen))
        height = int(self.x.XDisplayHeight(self.display, self.screen))
        if (
            not 0 < width <= _MAX_DISPLAY_DIMENSION
            or not 0 < height <= _MAX_DISPLAY_DIMENSION
        ):
            message = "Invalid owned display dimensions"
            raise DiagnosticError(message)
        return width, height

    def screenshot(self, path: Path) -> dict[str, object]:
        """Publish authenticated root pixels using the unchanged stock Pillow.

        Only bounded little-endian 32-bit BGRX images with the expected masks
        are accepted. Xlib pixels, the Pillow image and the exclusive temporary
        file are released on every path. The authenticated display stays open.

        Args:
            path: Absent PNG destination in a caller-owned private directory.

        Returns:
            Basename, dimensions, SHA-256 and the actual capture mechanism.

        Raises:
            DiagnosticError: If dimensions, pixels or their format are unavailable.
            OSError: If exclusive PNG publication or cleanup fails.
        """
        # Only capture needs Pillow. Inspection/imports remain usable with stdlib,
        # while actual captures use Batocera's unchanged stock installation.
        from PIL import Image  # noqa: PLC0415

        width, height = self.dimensions()
        image: _Pointer[XImage] = self.x.XGetImage(
            self.display,
            self.root,
            0,
            0,
            width,
            height,
            ctypes.c_ulong(-1).value,
            _ZPIXMAP,
        )
        if not image:
            message = "Authenticated XGetImage failed"
            raise DiagnosticError(message)
        try:
            info = image.contents
            stride = int(info.bytes_per_line)
            if (
                int(info.bits_per_pixel) != _PROPERTY_LONG_BITS
                or int(info.byte_order) != 0
                or (int(info.red_mask), int(info.green_mask), int(info.blue_mask))
                != _RGB_MASKS
                or not width * _BYTES_PER_LONG
                <= stride
                <= width * _BYTES_PER_LONG + _MAX_STRIDE_PADDING
            ):
                message = "Unsupported XGetImage pixel format"
                raise DiagnosticError(message)
            pixel_address = info.data
            if not pixel_address:
                message = "Authenticated XGetImage returned no pixel data"
                raise DiagnosticError(message)
            pixels = ctypes.string_at(pixel_address, stride * height)
            temporary = path.with_name(path.name + ".partial")
            descriptor = os.open(
                temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
            )
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    with Image.frombytes(
                        "RGB", (width, height), pixels, "raw", "BGRX", stride
                    ) as captured:
                        captured.save(stream, format="PNG")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.link(temporary, path, follow_symlinks=False)
            finally:
                temporary.unlink()
            return {
                "path": path.name,
                "width": width,
                "height": height,
                "mechanism": "authenticated-libX11-XGetImage-stock-Pillow",
            }
        finally:
            self.x.XDestroyImage(image)

    def close(self) -> None:
        """Close this borrowed-session connection without affecting the display."""
        if self.display:
            self.x.XCloseDisplay(self.display)
            self.display = None


def _validate_timeout(timeout: float) -> None:
    """Reject nonfinite or nonpositive observation deadlines before side effects."""
    if isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
        message = "Expected a finite positive diagnostic timeout"
        raise DiagnosticError(message)


def capture_checkpoint(
    path: Path,
    timeout: float = 10,
    *,
    selected: tuple[int, int, int] | None = None,
    launcher: tuple[int, int] | None = None,
) -> dict[str, object]:
    """Bound a fresh authenticated X11 capture in an owned app-UID child.

    Use the stable image launcher, not the installed module's source directory.
    The child inherits the application credentials and authenticated environment.
    Captured output is consumed only as structured screenshot metadata.

    Raises:
        DiagnosticError: If the child cannot run, times out or rejects capture.
        ValueError: If successful child output is not valid JSON.
    """
    _validate_timeout(timeout)
    command = [
        sys.executable,
        str(RUNTIME_ROOT / "native_diagnostics.py"),
        "capture" if selected is None and launcher is None else "capture-failure",
        str(path),
    ]
    if selected is not None or launcher is not None:
        command.extend(str(value) for value in (selected or (0, 0, 0)))
    if launcher is not None:
        command.extend(str(value) for value in launcher)
    try:
        # The interpreter and absolute installed launcher are owned, not request data.
        completed = subprocess.run(  # noqa: S603
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        message = "Owned screenshot capture unavailable or timed out"
        raise DiagnosticError(message) from error
    if completed.returncode:
        message = "Owned screenshot capture failed"
        raise DiagnosticError(message)
    return object_value(json.loads(completed.stdout))


def _capture_failure_drawable(
    desktop: Desktop, path: Path, window: int, result: dict[str, object]
) -> dict[str, object]:
    """Read only the original full-screen drawable in the existing capture child."""
    root = desktop.root
    errors: list[dict[str, int]] = []

    def error_handler(_display: int, event: "_Pointer[XErrorEvent]") -> int:
        """Contain capture errors in this single-display isolated child."""
        error = event.contents
        errors.append({"code": error.error_code, "request": error.request_code})
        return 0

    callback = _X_ERROR_HANDLER(error_handler)

    x = desktop.x
    x.XGetWindowAttributes.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(XWindowAttributes),
    ]
    x.XGetWindowAttributes.restype = ctypes.c_int
    x.XTranslateCoordinates.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong),
    ]
    x.XTranslateCoordinates.restype = ctypes.c_int
    with _X11_ERROR_LOCK:
        x.XSync(desktop.display, 0)
        previous = x.XSetErrorHandler(ctypes.cast(callback, ctypes.c_void_p))
        try:
            attributes = XWindowAttributes()
            available = x.XGetWindowAttributes(
                desktop.display, window, ctypes.byref(attributes)
            )
            left, top, child = ctypes.c_int(), ctypes.c_int(), ctypes.c_ulong()
            translated = x.XTranslateCoordinates(
                desktop.display,
                window,
                root,
                0,
                0,
                ctypes.byref(left),
                ctypes.byref(top),
                ctypes.byref(child),
            )
            x.XSync(desktop.display, 0)
            result["geometry"] = {
                "width": attributes.width,
                "height": attributes.height,
                "depth": attributes.depth,
                "class": attributes.window_class,
                "map_state": attributes.map_state,
                "x": left.value,
                "y": top.value,
            }
            viewable = 2
            if (
                not available
                or not translated
                or errors
                or attributes.window_class != 1
                or attributes.map_state != viewable
                or attributes.root != root
                or (attributes.width, attributes.height) != desktop.dimensions()
                or (left.value, top.value) != (0, 0)
            ):
                msg = "Original drawable is not viewable/fullscreen"
                raise DiagnosticError(msg)
            desktop.root = window
            metadata = desktop.screenshot(
                path.with_name("emulator-failure-selected.png")
            )
            x.XSync(desktop.display, 0)
            if errors:
                msg = "Original drawable capture failed"
                raise DiagnosticError(msg)
            return metadata
        finally:
            desktop.root = root
            x.XSync(desktop.display, 0)
            x.XSetErrorHandler(previous)
            result["x_errors"] = errors


def capture_failure_pair(
    desktop: Desktop, path: Path, selected: tuple[int, int, int]
) -> dict[str, object]:
    """Capture the root and selected window, retaining partial failure evidence.

    Args:
        desktop: The capture child's isolated X11 connection.
        path: Destination for the root image.
        selected: The original process PID, start time in ticks, and X11 window ID.

    Returns:
        Capture status, observed identity guards, and metadata for available images.
    """
    pid, start, window = selected
    result: dict[str, object] = {
        "status": "invalid",
        "stage": "pin",
        "captures": {},
        "guards": [],
    }
    captures: dict[str, object] = {}
    guards: list[dict[str, object]] = []
    result.update(captures=captures, guards=guards)
    pin: OwnedProcess | None = None
    root = desktop.root
    root_attempted = False

    def guard(process: OwnedProcess, stage: str) -> None:
        """Retain actual operands before rejecting an invalid original bracket."""
        observed = desktop.menu_window(process)
        live_pin = process.valid()
        valid = (
            live_pin
            and process.start == start
            and observed is not None
            and observed["window"] == window
            and observed["start"] == start
        )
        guards.append(
            {"stage": stage, "live": live_pin, "window": observed, "valid": valid}
        )
        if not valid:
            msg = "Original failure-capture actor/window changed"
            raise DiagnosticError(msg)

    try:
        pin = OwnedProcess(pid)
        guard(pin, "before-root")
        result["stage"] = "root"
        root_attempted = True
        captures["root"] = desktop.screenshot(path)
        guard(pin, "after-root")
        result["stage"] = "selected"
        captures["selected"] = _capture_failure_drawable(desktop, path, window, result)
        guard(pin, "after-selected")
        result.update(status="complete", stage="complete")
    except (OSError, RuntimeError, ValueError) as error:
        if not root_attempted:
            # Preserve the existing root diagnostic once, without claiming an
            # original-actor join when its admission failed before any capture.
            result["root_unjoined"] = True
            try:
                captures["root"] = desktop.screenshot(path)
            except (OSError, RuntimeError, ValueError) as root_error:
                result["root_error"] = {
                    "class": type(root_error).__name__,
                    "errno": getattr(root_error, "errno", None),
                }
        result["status"] = "partial" if captures else "invalid"
        result["error"] = {
            "class": type(error).__name__,
            "errno": getattr(error, "errno", None),
        }
    finally:
        desktop.root = root
        if pin is not None:
            pin.close()
    return result


def bus_connection_identity(
    env: Mapping[str, str], name: str
) -> tuple[int, int] | None:
    """Read the selected private bus owner's PID and UID, never a host bus.

    An unclaimed service returns None. Connection, authorization, protocol and
    timeout failures refuse startup rather than masquerade as delayed readiness.
    """
    address = env.get("DBUS_SYSTEM_BUS_ADDRESS")
    if not address:
        message = "Private bus address is missing"
        raise RuntimeError(message)
    executable = shutil.which("dbus-send", path=env.get("PATH"))
    if executable is None:
        message = "Private bus owner query requires dbus-send"
        raise RuntimeError(message)
    values: list[int] = []
    for method in ("GetConnectionUnixProcessID", "GetConnectionUnixUser"):
        result = subprocess.run(  # noqa: S603 - fixed bus API and validated private address, no shell.
            [
                executable,
                "--bus=" + address,
                "--print-reply",
                "--reply-timeout=1000",
                "--dest=org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus." + method,
                "string:" + name,
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if result.returncode:
            if "org.freedesktop.DBus.Error.NameHasNoOwner:" in result.stderr:
                return None
            message = "Private bus owner query failed: " + result.stderr.strip()
            raise RuntimeError(message)
        match = re.fullmatch(
            r"method return [^\n]*\n\s+uint32 ([0-9]+)\s*", result.stdout
        )
        if match is None:
            message = "Private bus owner query returned an invalid identity"
            raise RuntimeError(message)
        values.append(int(match[1]))
    return values[0], values[1]


def transport_ready(path: Path) -> dict[str, object] | None:
    """Require a ready worker and exactly one pinned final stock source.

    Missing status or incomplete readiness returns None. Unsafe ownership,
    writable/nonregular status, failed transport or inconsistent final-source
    identities raise DiagnosticError. This reads evidence only; it neither
    authorizes input nor proves a process is still alive.
    """
    try:
        info = path.lstat()
        status = object_value(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_mode & 0o022
        or status.get("error")
    ):
        message = "Unsafe or failed transport status"
        raise DiagnosticError(message)
    sources = status.get("sources")
    if not isinstance(sources, list):
        message = "Transport sources missing"
        raise DiagnosticError(message)
    finals: list[dict[str, object]] = []
    for source in sources:
        record = object_value(source)
        if record.get("name") == "batocera hotkeys":
            finals.append(record)
    if (
        status.get("ready") is not True
        or status.get("worker_connected") is not True
        or not finals
    ):
        return None
    approved = status.get("approved_process_ids")
    if (
        len(finals) != 1
        or finals[0].get("role") != "final"
        or not all(
            finals[0].get(k) is not None for k in ("source_pid", "sysname", "node")
        )
        or not isinstance(approved, list)
    ):
        message = "Final source identity/approved process ancestry is not pinned"
        raise DiagnosticError(message)
    return {
        "ready": True,
        "worker_connected": True,
        "final": finals[0],
        "app_uid": status.get("app_uid"),
        "pid": status.get("pid"),
        "start": status.get("start"),
        "approved_process_ids": approved,
    }


def process_identity(pid: int) -> tuple[int, int]:
    """Read the live parent and start ticks used by the transport ProcessTree.

    Raises:
        DiagnosticError: If proc does not describe a live process.
    """
    if pid <= 0:
        raise DiagnosticError(_ANCESTRY_ERROR)
    value = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    try:
        fields = value[value.rindex(")") + 2 :].split()
        if fields[0] in ("Z", "X", "x"):
            raise DiagnosticError(_ANCESTRY_ERROR)
        identity = int(fields[1]), int(fields[_PROC_START_FIELD])
    except (IndexError, ValueError) as error:
        raise DiagnosticError(_ANCESTRY_ERROR) from error
    return identity


def _proc_fields(path: Path) -> dict[str, str]:
    """Read proc status fields without retaining command lines or environments."""
    return dict(
        line.split(":", 1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if ":" in line
    )


def _confined_credentials(fields: dict[str, str], uid: int, gid: int) -> None:
    """Require all four identities, zero inheritable/effective grants and NNP."""
    if (
        fields.get("Uid", "").split() != [str(uid)] * _ID_SLOTS
        or fields.get("Gid", "").split() != [str(gid)] * _ID_SLOTS
    ):
        raise DiagnosticError(_APP_IDENTITY_ERROR)
    if (
        any(
            fields.get(key, "").strip() != "0000000000000000"
            for key in ("CapInh", "CapEff", "CapPrm", "CapAmb")
        )
        or fields.get("NoNewPrivs", "").strip() != "1"
    ):
        raise DiagnosticError(_ANCESTRY_ERROR)


def _approved_process_ids(status: dict[str, object]) -> set[int]:
    """Reject absent, duplicate, boolean or non-live-range approval identities."""
    approved = status.get("approved_process_ids")
    if not isinstance(approved, list) or not approved:
        raise DiagnosticError(_ANCESTRY_ERROR)
    approved_ids: set[int] = set()
    for pid in approved:
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 1:
            raise DiagnosticError(_ANCESTRY_ERROR)
        approved_ids.add(pid)
    if len(approved_ids) != len(approved):
        raise DiagnosticError(_ANCESTRY_ERROR)
    return approved_ids


def _session_command(command: list[bytes]) -> bool:
    """Match the stable installed session launcher, never a process-name guess."""
    return command[1 : 1 + _SESSION_ARGUMENT_COUNT] == _SESSION_ARGUMENTS


def _is_application_process(
    pid: int,
    uid: int,
    approved_ids: set[int],
    fields: dict[str, str],
    command: list[bytes],
) -> bool:
    """Include every app-UID, approved or non-inspector packaged process."""
    return (
        pid in approved_ids
        or str(uid) in fields.get("Uid", "").split()
        or (
            pid not in (1, os.getpid())
            and any(argument.startswith(b"/opt/gow-full-x86/") for argument in command)
        )
    )


def _uinput_actor(
    credential: dict[str, object],
    identities: dict[int, tuple[int, int, int]],
    root: int,
    identity: tuple[int, int],
    uinput: os.stat_result,
) -> dict[str, object]:
    """Revalidate a pinned actor's ancestry, credentials and uinput permissions."""
    uid, gid = identity
    pid = credential["pid"]
    if not isinstance(pid, int):
        raise DiagnosticError(_ANCESTRY_ERROR)
    ancestor = pid
    visited: set[int] = set()
    while ancestor != root:
        if ancestor in visited or ancestor not in identities:
            raise DiagnosticError(_ANCESTRY_ERROR)
        visited.add(ancestor)
        ancestor = identities[ancestor][0]
    current = _proc_fields(Path(f"/proc/{pid}/status"))
    if any(
        current.get(key, "").strip() != value
        for key, value in credential.items()
        if key != "pid"
    ):
        raise DiagnosticError(_ANCESTRY_ERROR)
    groups = [*str(credential["Groups"]).split(), str(gid)]
    if uinput.st_uid == uid:
        shift = _OWNER_PERMISSION_SHIFT
    elif str(uinput.st_gid) in groups:
        shift = _GROUP_PERMISSION_SHIFT
    else:
        shift = 0
    if (uinput.st_mode >> shift) & _READ_WRITE_PERMISSION != _READ_WRITE_PERMISSION:
        message = "Native app cannot read/write uinput"
        raise DiagnosticError(message)
    parent, start, _ = identities[pid]
    return {
        "pid": pid,
        "parent_pid": parent,
        "start_time_ticks": start,
        "application_root_pid": root,
        "read_write": True,
    }


def application_credential(
    fields: dict[str, str],
    pid: int,
    uid: int,
    gid: int,
    *,
    selection: Literal["legacy-approved", "native-live"],
) -> dict[str, object]:
    """Validate one observed app identity under the selected diagnostic contract.

    Legacy-approved actors retain their bounding ceiling, but cannot hold active,
    inheritable or ambient grants and must have no-new-privileges set. Native-live
    actors must additionally have an empty bounding set.

    Args:
        fields: Kernel proc status fields for the observed process.
        pid: Process identity retained in the receipt.
        uid: Required real, effective, saved and filesystem user identity.
        gid: Required real, effective, saved and filesystem group identity.
        selection: Approved legacy or strict native application contract.

    Returns:
        Observed credentials, including the bounding set for native actors.

    Raises:
        DiagnosticError: If any required identity or privilege operand differs.
    """
    _confined_credentials(fields, uid, gid)
    credential: dict[str, object] = {
        "pid": pid,
        **{key: fields.get(key, "").strip() for key in _CREDENTIAL_KEYS},
    }
    if selection == "native-live":
        bounding = fields.get("CapBnd")
        if bounding is None or bounding.strip() != "0000000000000000":
            raise DiagnosticError(_ANCESTRY_ERROR)
        credential["CapBnd"] = bounding.strip()
    return credential


def _application_snapshot(
    approved_ids: set[int],
    uid: int,
    gid: int,
    handles: contextlib.ExitStack,
    *,
    selection: Literal["legacy-approved", "native-live"],
) -> tuple[list[dict[str, object]], dict[int, tuple[int, int, int]], list[int]]:
    """Observe confined candidates and pin them within one selection pass.

    Legacy credentials include historical or unapproved observations; only
    approved live actors are pinned. Native credentials are published only after
    a successful live pin. Native roots and every published lifetime are checked
    by the caller, so an exited required actor never becomes optional.
    Every acquired pidfd transfers immediately to the borrowed cleanup stack.
    """
    credentials: list[dict[str, object]] = []
    identities: dict[int, tuple[int, int, int]] = {}
    roots: list[int] = []
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        pid = int(path.name)
        try:
            fields = _proc_fields(path / "status")
            command = (path / "cmdline").read_bytes().split(b"\0")
            if not _is_application_process(pid, uid, approved_ids, fields, command):
                continue
            credential = application_credential(
                fields=fields, pid=pid, uid=uid, gid=gid, selection=selection
            )
            if selection == "legacy-approved":
                credentials.append(credential)
                if pid not in approved_ids:
                    continue
            descriptor = os.pidfd_open(pid)
            handles.callback(os.close, descriptor)
            if select.select([descriptor], [], [], 0)[0]:
                continue
            parent, start = process_identity(pid)
            identities[pid] = parent, start, descriptor
            if selection == "native-live":
                credentials.append(credential)
            if parent == 1 and _session_command(command):
                roots.append(pid)
        except (FileNotFoundError, ProcessLookupError):
            continue
    return credentials, identities, roots


def application_credentials(
    status: dict[str, object], uid: int, gid: int, uinput: os.stat_result
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Qualify live approved actors, never authority from names or shared UID.

    The root-controlled status supplies ProcessTree approval. Every observed
    app-UID process must be confined, including the separate XTEST worker, but
    only approved live descendants of the single PID1 session may be actors.
    Borrowed proc observations and uinput metadata are never modified. All
    pidfds opened here close before return, including after partial failure.

    Returns:
        All app credentials and approved actors' numeric uinput evidence.

    Raises:
        DiagnosticError: If approval, live ancestry, credentials or actor device
            permission is missing or inconsistent.
    """
    approved_ids = _approved_process_ids(status)
    with contextlib.ExitStack() as handles:
        credentials, identities, roots = _application_snapshot(
            approved_ids, uid, gid, handles, selection="legacy-approved"
        )
        if len(roots) != 1:
            raise DiagnosticError(_ANCESTRY_ERROR)
        root = roots[0]
        actors = [
            _uinput_actor(credential, identities, root, (uid, gid), uinput)
            for credential in credentials
            if credential["pid"] in identities
        ]
        for pid, (parent, start, descriptor) in identities.items():
            if select.select([descriptor], [], [], 0)[0] or process_identity(pid) != (
                parent,
                start,
            ):
                raise DiagnosticError(_ANCESTRY_ERROR)
        if not _session_command(
            Path(f"/proc/{root}/cmdline").read_bytes().split(b"\0")
        ):
            raise DiagnosticError(_ANCESTRY_ERROR)
        return credentials, actors


def _legacy_transport_roots(
    status: dict[str, object],
) -> tuple[int, int, dict[str, object]]:
    """Resolve only root-approved legacy Worker and final-creator identities."""
    worker_pid = status.get("worker_pid")
    sources = status.get("sources")
    if (
        type(worker_pid) is not int
        or worker_pid <= 1
        or not isinstance(sources, list)
        or len(sources) != 1
        or ImageSelection.load(RUNTIME_ROOT / "image-selection.json").display_backend
        != "xwayland-openbox"
    ):
        message = "Legacy transport Worker/final identity missing"
        raise DiagnosticError(message)
    source = object_value(sources[0])
    creator_pid = source.get("source_pid")
    if (
        type(creator_pid) is not int
        or creator_pid <= 1
        or creator_pid not in _approved_process_ids(status)
    ):
        message = "Legacy transport final creator missing"
        raise DiagnosticError(message)
    return worker_pid, creator_pid, source


def _legacy_final_reader(
    worker: OwnedProcess, creator: OwnedProcess, source: dict[str, object]
) -> tuple[Path, os.stat_result, list[int]]:
    """Observe the sole final reader without changing its device or lifetime."""
    node = Path(str(source.get("node")))
    info = node.stat()
    if (
        not stat.S_ISCHR(info.st_mode)
        or os.major(info.st_rdev) != INPUT_DEVICE_MAJOR
        or source.get("role") != "final"
        or source.get("name") != "batocera hotkeys"
    ):
        message = "Legacy transport final node differs"
        raise DiagnosticError(message)
    try:
        descriptors = final_input_descriptors(worker.pid, info)
    except RuntimeError as error:
        message = "Legacy transport Worker final reader differs"
        raise DiagnosticError(message) from error
    if len(descriptors) != 1 or not worker.valid() or not creator.valid():
        message = "Legacy transport Worker final reader differs"
        raise DiagnosticError(message)
    return node, info, descriptors


def _legacy_worker_mode(worker_pid: int) -> ProducerMode:
    """Read producer operands from the bounded live Worker environment."""
    with Path(f"/proc/{worker_pid}/environ").open("rb") as stream:
        raw_environment = stream.read(_MAX_TRANSPORT_ENVIRONMENT + 1)
    if len(raw_environment) > _MAX_TRANSPORT_ENVIRONMENT:
        message = "Legacy transport Worker environment exceeds bound"
        raise DiagnosticError(message)
    environment: dict[str, str] = {}
    for item in raw_environment.split(b"\0"):
        if b"=" in item:
            key, value = item.decode("utf-8").split("=", 1)
            environment[key] = value
    return ProducerMode.from_environment(environment)


def _legacy_authority_reader(
    status: dict[str, object],
    *,
    worker_pid: int,
    uid: int,
    gid: int,
    handles: contextlib.ExitStack,
) -> None:
    """Retain the root-selected cookie and verify the ready Worker's sole reader."""
    # Worker opens this cookie before ready, without startup DISPLAY/XAUTHORITY.
    try:
        authority = open_authority(uid, gid)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        message = "Legacy transport Worker display is unauthenticated"
        raise DiagnosticError(message) from error
    handles.callback(os.close, authority)
    cookie = os.fstat(authority)
    authority_readers: list[int] = []
    for descriptor in Path(f"/proc/{worker_pid}/fd").iterdir():
        try:
            observed = descriptor.stat()
        except FileNotFoundError:
            continue
        if (observed.st_dev, observed.st_ino) == (cookie.st_dev, cookie.st_ino):
            authority_readers.append(int(descriptor.name))
    if status.get("worker_connected") is not True or len(authority_readers) != 1:
        message = "Legacy transport Worker display is unauthenticated"
        raise DiagnosticError(message)


def legacy_transport_inspection(
    status: dict[str, object],
    credentials: list[dict[str, object]],
    *,
    uid: int,
    gid: int,
) -> dict[str, object]:
    """Observe the legacy Worker's sole final reader during explicit inspection.

    Root-published process pins are checked against live pidfds. This bounded
    diagnostic observation does not add scans to the ordinary Broker loop.
    """
    worker_pid, creator_pid, source = _legacy_transport_roots(status)
    with contextlib.ExitStack() as handles:
        worker = OwnedProcess(worker_pid)
        handles.callback(worker.close)
        creator = OwnedProcess(creator_pid)
        handles.callback(creator.close)
        credential = next(
            (row for row in credentials if row.get("pid") == worker_pid), {}
        )
        if worker.start != status.get("worker_start") or not credential:
            message = "Legacy transport Worker lifetime differs"
            raise DiagnosticError(message)
        node, info, descriptors = _legacy_final_reader(
            worker=worker, creator=creator, source=source
        )
        mode = _legacy_worker_mode(worker_pid)
        _legacy_authority_reader(
            status,
            worker_pid=worker_pid,
            uid=uid,
            gid=gid,
            handles=handles,
        )
        worker_identity = _keyboard_process_identity(worker_pid)
        if (
            not worker.valid()
            or worker_identity["start"] != worker.start
            or worker_identity["parent"] != worker.parent
            or not creator.valid()
            or node_identity(node.stat()) != node_identity(info)
        ):
            message = "Legacy transport process changed during inspection"
            raise DiagnosticError(message)
        return {
            **status,
            "worker": worker_identity,
            "input_fds": descriptors,
            "final_source_start": creator.start,
            "receiver_ancestor": status.get("pid"),
            "producer": {
                "width": mode.width,
                "height": mode.height,
                "refresh": mode.refresh,
            },
            "display": ":0",
        }


def _native_roots(
    status: dict[str, object],
    gid: int,
) -> tuple[tuple[int, int], dict[str, object]]:
    """Validate root-published native actor identities before inspecting proc."""
    sources = status.get("sources")
    if not isinstance(sources, list) or len(sources) != 1:
        message = "Native final source is not unique"
        raise DiagnosticError(message)
    final = object_value(sources[0])
    daemon, compositor = final.get("source_pid"), status.get("compositor_pid")
    if (
        type(daemon) is not int
        or type(compositor) is not int
        or min(daemon, compositor) <= 1
        or daemon == compositor
        or final.get("role") != "final"
        or final.get("name") != "batocera hotkeys"
        or status.get("app_gid") != gid
    ):
        message = "Native display/input roots are not established"
        raise DiagnosticError(message)
    return (daemon, compositor), final


def native_init_identity() -> dict[str, int]:
    """Authenticate the immutable root session init, never its PID/name alone."""
    parent, start = process_identity(1)
    fields = _proc_fields(Path("/proc/1/status"))
    with Path("/proc/1/cmdline").open("rb") as stream:
        command = stream.read(_MAX_INIT_COMMAND_BYTES + 1)
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    arguments = command.split(b"\0")
    valid_command = (
        arguments[1:] == _LEGACY_TRANSPORT_INIT_ARGUMENTS
        if selection.display_backend == "xwayland-openbox"
        else arguments[1:3] == _NATIVE_INIT_ARGUMENTS
    )
    if (
        parent != 0
        or any(
            fields.get(key, "").split() != ["0"] * _ID_SLOTS for key in ("Uid", "Gid")
        )
        or len(command) > _MAX_INIT_COMMAND_BYTES
        or not valid_command
    ):
        message = "Native owned init identity is not established"
        raise DiagnosticError(message)
    namespace = Path("/proc/1/ns/pid").stat()
    executable = Path("/proc/1/exe").stat()
    return {
        "start_time_ticks": start,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }


def _check_native_init(expected: dict[str, int], descriptor: int) -> None:
    """Retain the separate init's exact identity and lifetime through inspection."""
    if select.select([descriptor], [], [], 0)[0] or native_init_identity() != expected:
        message = "Native owned init identity changed during inspection"
        raise DiagnosticError(message)


def _pin_native_init(
    value: object, handles: contextlib.ExitStack
) -> tuple[dict[str, int], int]:
    """Require bounded numeric host-pinned init facts before admitting adoptees."""
    message = "Native owned init identity is not established"
    if not isinstance(value, dict):
        raise DiagnosticError(message)
    supplied = object_value(value)
    if set(supplied) != set(_NATIVE_INIT_KEYS):
        raise DiagnosticError(message)
    expected: dict[str, int] = {}
    for key, item in supplied.items():
        if type(item) is not int or item < 0 or item > (1 << 64) - 1:
            raise DiagnosticError(message)
        expected[key] = item
    if any(
        expected[key] == 0
        for key in ("start_time_ticks", "pid_namespace_inode", "executable_inode")
    ):
        raise DiagnosticError(message)
    descriptor = os.pidfd_open(1)
    handles.callback(os.close, descriptor)
    _check_native_init(expected, descriptor)
    return expected, descriptor


def _native_ancestry(
    pid: int,
    roots: tuple[int, ...],
    identities: dict[int, tuple[int, int, int]],
) -> None:
    """Require ancestry within the authenticated owned session, including adoptees."""
    current, visited = pid, set()
    while current not in roots:
        if current in visited or current not in identities:
            message = "Native process is outside owned app ancestry"
            raise DiagnosticError(message)
        visited.add(current)
        current = identities[current][0]


def _native_creator(
    credential: dict[str, object],
    *,
    uinput: os.stat_result,
) -> list[int]:
    """Refuse raw node permission and return actual retained creator descriptors."""
    pid = credential["pid"]
    groups = set(str(credential["Groups"]).split())
    groups.update(str(credential["Gid"]).split())
    if "0" in groups:
        message = "Native app retains supplementary root group"
        raise DiagnosticError(message)
    uid = str(credential["Uid"]).split()[0]
    shift = (
        _OWNER_PERMISSION_SHIFT
        if str(uinput.st_uid) == uid
        else _GROUP_PERMISSION_SHIFT
        if str(uinput.st_gid) in groups
        else 0
    )
    if (uinput.st_mode >> shift) & _READ_WRITE_PERMISSION:
        message = "Native application has raw UInput node authority"
        raise DiagnosticError(message)
    retained: list[int] = []
    for descriptor in Path(f"/proc/{pid}/fd").iterdir():
        try:
            info = descriptor.stat()
        except FileNotFoundError:
            continue
        if stat.S_ISCHR(info.st_mode) and info.st_rdev == uinput.st_rdev:
            retained.append(int(descriptor.name))
    return retained


def _native_final_admission(
    status: dict[str, object],
    roots: tuple[int, int],
    final: dict[str, object],
    identities: dict[int, tuple[int, int, int]],
) -> None:
    """Recheck the pinned final source and actual current libinput descriptors."""
    daemon, compositor = roots
    final_node = final.get("node")
    if not isinstance(final_node, str):
        message = "Native final event node is absent"
        raise DiagnosticError(message)
    if len(final_input_descriptors(compositor, Path(final_node).stat())) != 1:
        message = "Native compositor has no final input descriptor"
        raise DiagnosticError(message)
    if identities[compositor][1] != status.get("compositor_start") or identities[
        daemon
    ][1] != status.get("final_source_start"):
        message = "Native display/input root identity changed"
        raise DiagnosticError(message)
    descriptor = os.open(
        final_node, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
    )
    try:
        if _keyboard_bits(descriptor, 0x80084522, 8) != [0, 1, 8]:
            msg = "Native final relative capabilities differ"
            raise DiagnosticError(msg)
    finally:
        os.close(descriptor)


def _shortcut_require(*, condition: bool) -> None:
    if not condition:
        raise DiagnosticError(_SHORTCUT_ERROR)


def _shortcut_state_bytes() -> tuple[bytes, list[int]]:
    path = Path(_SHORTCUT_STATE)
    try:
        payload, identity = _root_observation_bytes(path, _KEYBOARD_LIMIT)
    except DiagnosticError as error:
        raise DiagnosticError(_SHORTCUT_ERROR) from error
    info = path.lstat()
    _shortcut_require(
        condition=info.st_uid == info.st_gid == 0
        and stat.S_IMODE(info.st_mode) == _SHORTCUT_PUBLIC_MODE
        and [info.st_dev, info.st_ino] == identity
    )
    return payload, identity


def _shortcut_events(value: object) -> dict[str, list[int]]:
    _shortcut_require(condition=isinstance(value, dict) and set(value) == {"1", "2"})
    events = object_value(value)
    observed: dict[str, list[int]] = {}
    for key, maximum in (("1", 767), ("2", 15)):
        codes = events[key]
        _shortcut_require(condition=isinstance(codes, list))
        if not isinstance(codes, list):
            raise DiagnosticError(_SHORTCUT_ERROR)
        checked: list[int] = []
        for code in codes:
            _shortcut_require(condition=type(code) is int and 0 <= code <= maximum)
            if isinstance(code, int):
                checked.append(code)
        _shortcut_require(condition=checked == sorted(set(checked)))
        observed[key] = checked
    return observed


def _shortcut_child(
    state: dict[str, object], init: dict[str, int], handles: contextlib.ExitStack
) -> tuple[OwnedProcess, dict[str, int]]:
    expected = object_value(state["child"])
    child, identity = _keyboard_process(expected, handles)
    _shortcut_require(
        condition=set(expected) == set(identity)
        and child.pid > 1
        and identity["parent"] == 1
        and all(
            identity[key] == init[key]
            for key in (
                "pid_namespace_device",
                "pid_namespace_inode",
                "executable_device",
                "executable_inode",
            )
        )
    )
    with Path(f"/proc/{child.pid}/cmdline").open("rb") as stream:
        command = stream.read(_MAX_INIT_COMMAND_BYTES + 1)
    argv = command.rstrip(b"\0").split(b"\0")
    _shortcut_require(
        condition=len(command) <= _MAX_INIT_COMMAND_BYTES
        and len(argv) == _SHORTCUT_ARGC
        and argv[:5]
        == [
            sys.executable.encode(),
            b"-E",
            b"-s",
            b"-B",
            b"/opt/gow-full-x86/stock_shortcut_worker.py",
        ]
        and all(item.isdigit() for item in argv[5:9])
        and argv[7] == str(state["uid"]).encode()
        and argv[8] == str(state["gid"]).encode()
    )
    fields = _proc_fields(Path(f"/proc/{child.pid}/status"))
    uid, gid = state["uid"], state["gid"]
    if not isinstance(uid, int) or not isinstance(gid, int):
        raise DiagnosticError(_SHORTCUT_ERROR)
    _confined_credentials(fields, uid, gid)
    _shortcut_require(
        condition=fields.get("CapBnd", "").strip() == "0000000000000000"
        and "0" not in fields.get("Groups", "").split()
        and re.fullmatch(rb"(?:[1-9][0-9]*(?:,[1-9][0-9]*)*)?", argv[9]) is not None
        and set(argv[9].decode().split(",")) - {""}
        == set(fields.get("Groups", "").split())
        # Linux changes proc ownership to root for a nondumpable app process.
        and Path(f"/proc/{child.pid}/fd").stat().st_uid == 0
    )
    _root_observation_bytes(
        Path(__file__).with_name("stock_shortcut_worker.py"), 1024 * 1024
    )
    _root_observation_bytes(Path("/opt/gow-full-x86/stock_shortcut_worker.py"), 4096)
    return child, identity


def _shortcut_target(state: dict[str, object]) -> None:
    events = _shortcut_events(state["events"])
    kernel_name = state["sysname"]
    _shortcut_require(
        condition=isinstance(kernel_name, str)
        and re.fullmatch(r"input[0-9]+", kernel_name) is not None
    )
    if not isinstance(kernel_name, str):
        raise DiagnosticError(_SHORTCUT_ERROR)
    event, devt = device_identity(kernel_name)
    node = Path("/dev/input") / event
    info = node.lstat()
    _shortcut_require(
        condition=state["event"] == str(node)
        and type(state["devt"]) is int
        and state["devt"] == devt
        and stat.S_ISCHR(info.st_mode)
        and info.st_rdev == devt
        and info.st_uid == 0
        and not info.st_mode & 0o002
        and state["node_identity"] == list(node_identity(info))
    )
    descriptor = os.open(
        node, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
    )
    try:
        _shortcut_require(
            condition=node_identity(os.fstat(descriptor)) == node_identity(info)
        )
        name = bytearray(256)
        fcntl.ioctl(descriptor, 0x81004506, name, True)  # noqa: FBT003
        _shortcut_require(condition=name.split(b"\0", 1)[0] == b"evmapy")
        expected_types = [0, *(int(key) for key, codes in events.items() if codes)]
        _shortcut_require(
            condition=_keyboard_bits(descriptor, 0x80084520, 8) == expected_types
            and _keyboard_bits(descriptor, 0x80604521, 96) == events["1"]
            and _keyboard_bits(descriptor, 0x80084522, 8) == events["2"]
        )
    finally:
        os.close(descriptor)
    _shortcut_require(condition=node_identity(node.lstat()) == node_identity(info))


def _shortcut_owned_admission(state: dict[str, object]) -> None:  # noqa: PLR0915 - independently reobserve root publication, actual kernel caps and unchanged stock admission.
    """Reobserve the root route, final kernel union and actual stock loop membership."""
    events = _shortcut_events(state["events"])
    if not any(events.values()):
        _shortcut_require(condition=not os.path.lexists(ORDINARY_ROOT / ROUTE_NAME))
        return
    path = ORDINARY_ROOT / ROUTE_NAME
    payload, identity = _root_observation_bytes(path, _KEYBOARD_LIMIT)
    route = load_route(str(state["event"]))
    _shortcut_require(condition=route is not None)
    if route is None:
        raise DiagnosticError(_SHORTCUT_ERROR)
    _shortcut_require(
        condition=route.get("schema") == 1
        and route.get("generation") == state["generation"]
        and route.get("child") == state["child"]
        and route.get("uid") == state["uid"]
        and route.get("node_identity") == state["node_identity"]
        and route.get("sysname") == state["sysname"]
        and route.get("events") == events
    )
    final = object_value(route.get("final"))
    final_path = Path(str(final.get("node")))
    info = final_path.stat(follow_symlinks=False)
    _shortcut_require(
        condition=stat.S_ISCHR(info.st_mode)
        and info.st_uid == 0
        and final.get("node_identity") == list(node_identity(info))
    )
    descriptor = os.open(
        final_path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
    )
    try:
        actual = {
            "1": _keyboard_bits(descriptor, 0x80604521, 96),
            "2": _keyboard_bits(descriptor, 0x80084522, 8),
        }
        _shortcut_require(
            condition=node_identity(os.fstat(descriptor)) == node_identity(info)
            and actual == final.get("events")
            and actual["2"] == [0, 1, 8]
            and all(set(codes) <= set(actual[kind]) for kind, codes in events.items())
        )
    finally:
        os.close(descriptor)
    with contextlib.ExitStack() as handles:
        daemon, _identity = _keyboard_process(final.get("process"), handles)
        number = final.get("creator_fd")
        _shortcut_require(condition=type(number) is int)
        if not isinstance(number, int):
            raise DiagnosticError(_SHORTCUT_ERROR)
        duplicate = daemon.duplicate(number)
        try:
            _shortcut_require(condition=sysname(duplicate) == final.get("sysname"))
        finally:
            os.close(duplicate)
        address = route.get("bus_address")
        _shortcut_require(condition=isinstance(address, str))
        result = subprocess.run(
            [
                sys.executable,
                "-E",
                "-s",
                "-B",
                "-m",
                "batocera_gow.runtime.native_keyboard",
                "details",
            ],
            env={"PATH": os.defpath, "DBUS_SYSTEM_BUS_ADDRESS": str(address)},
            cwd=RUNTIME_ROOT,
            capture_output=True,
            check=True,
            timeout=3,
        )
        details = object_value(json.loads(result.stdout))
        _shortcut_require(
            condition=len(result.stdout) <= _KEYBOARD_LIMIT
            and details.get("pid") == daemon.pid
            and details.get("uid") == state["uid"]
        )
        mappings = details.get("mappings")
        context = details.get("context")
        _shortcut_require(
            condition=isinstance(mappings, list)
            and isinstance(context, list)
            and len(context) == _PAIR_SIZE
            and isinstance(context[0], str)
            and isinstance(context[1], dict)
        )
        if not isinstance(mappings, list):
            raise DiagnosticError(_SHORTCUT_ERROR)
        matching = [
            item
            for item in mappings
            if isinstance(item, list)
            and len(item) == _PAIR_SIZE
            and isinstance(item[0], list)
            and item[0]
            and item[0][0] == state["event"]
        ]
        _shortcut_require(condition=len(matching) == 1)
        associations = matching[0][1]
        _shortcut_require(
            condition=isinstance(associations, list)
            and len(associations) == _PAIR_SIZE
            and isinstance(associations[0], dict)
            and isinstance(associations[1], dict)
        )
        if (
            not isinstance(associations, list)
            or not isinstance(associations[0], dict)
            or not isinstance(associations[1], dict)
        ):
            raise DiagnosticError(_SHORTCUT_ERROR)
        expected = {
            str(key): value
            for key, value in associations[0].items()
            if str(key).isdigit() and int(str(key)) in events["1"]
        }
        _shortcut_require(
            condition=associations[1] == expected
            and all(isinstance(value, str) for value in expected.values())
            and daemon.valid()
        )
    _shortcut_require(
        condition=_root_observation_bytes(path, _KEYBOARD_LIMIT) == (payload, identity)
    )


@contextlib.contextmanager
def _shortcut_snapshot(  # noqa: PLR0915 - one pinned generation must remain live through the complete before/after audit.
    *, uid: int, gid: int, uinput: os.stat_result, expected_init: object
) -> Iterator[dict[str, object]]:
    """Hold real process pins and reread root publication around the whole audit."""
    path = Path(_SHORTCUT_STATE)
    payload, publication = _shortcut_state_bytes()
    state = object_value(json.loads(payload))
    phase = state.get("phase")
    generation = state.get("generation")
    _shortcut_require(
        condition=type(state.get("schema")) is int
        and state["schema"] == 1
        and type(generation) is int
        and 0 <= generation < (1 << 64)
        and type(state.get("uid")) is int
        and state["uid"] == uid
        and type(state.get("gid")) is int
        and state["gid"] == gid
        and uid > 0
        and gid > 0
        and phase in ("inactive", "running", "stopped")
        and set(state)
        == (
            _SHORTCUT_BASE_KEYS | _SHORTCUT_RUNNING_KEYS
            if phase == "running"
            else _SHORTCUT_BASE_KEYS
        )
    )
    with contextlib.ExitStack() as handles:
        init, init_fd = _pin_native_init(expected_init, handles)
        child: OwnedProcess | None = None
        identity: dict[str, int] | None = None
        if phase == "running":
            child, identity = _shortcut_child(state, init, handles)
            events = _shortcut_events(state["events"])
            creator = state["creator"]
            output = state["output"]
            _shortcut_require(
                condition=output in ("usable", "inactive-no-output", "action-only")
                and (output == "usable") == bool(events["1"] or events["2"])
            )
            grant = state["grant_path"]
            _shortcut_require(
                condition=isinstance(grant, str)
                and grant.startswith(str(path.parent) + "/")
                and Path(grant).name == "uinput"
                and ".." not in Path(grant).parts
                and not os.path.lexists(grant)
            )
            grant_identity = state["grant_identity"]
            _shortcut_require(
                condition=isinstance(grant_identity, list)
                and len(grant_identity) == _SHORTCUT_NODE_IDENTITY_FIELDS
                and all(type(item) is int and item >= 0 for item in grant_identity)
                and grant_identity[2] == os.makedev(10, 223)
            )
            numbers: list[int] = []
            for entry in Path(f"/proc/{child.pid}/fd").iterdir():
                number = int(entry.name)
                info = entry.stat()
                if number > _STANDARD_ERROR_DESCRIPTOR:
                    fdinfo = _proc_fields(Path(f"/proc/{child.pid}/fdinfo/{number}"))
                    _shortcut_require(
                        condition=bool(int(fdinfo.get("flags", "0"), 8) & os.O_CLOEXEC)
                    )
                _shortcut_require(
                    condition=not (
                        stat.S_ISDIR(info.st_mode)
                        and str(entry.readlink()).removesuffix(" (deleted)")
                        == str(Path(str(grant)).parent)
                    )
                )
                if stat.S_ISCHR(info.st_mode) and info.st_rdev == uinput.st_rdev:
                    numbers.append(number)
                    _shortcut_require(
                        condition=type(creator) is int
                        and number == creator
                        and info.st_nlink == 0
                        and info.st_rdev == os.makedev(10, 223)
                        and list(node_identity(info)) == state["grant_identity"]
                        and str(entry.readlink()) == str(grant) + " (deleted)"
                    )
            if creator is None:
                _shortcut_require(
                    condition=not numbers
                    and output != "usable"
                    and all(
                        state[key] is None
                        for key in (
                            "sysname",
                            "event",
                            "devt",
                            "node_identity",
                        )
                    )
                )
            else:
                _shortcut_require(
                    condition=type(creator) is int and numbers == [creator]
                )
                if not isinstance(creator, int):
                    raise DiagnosticError(_SHORTCUT_ERROR)
                before = _keyboard_creators(uinput)
                duplicate = child.duplicate(creator)
                try:
                    _shortcut_require(
                        condition=list(node_identity(os.fstat(duplicate)))
                        == state["grant_identity"]
                    )
                    _shortcut_require(condition=sysname(duplicate) == state["sysname"])
                    _shortcut_require(condition=os.fstat(duplicate).st_nlink == 0)
                finally:
                    os.close(duplicate)
                _shortcut_require(condition=_keyboard_creators(uinput) == before)
                _shortcut_target(state)
                _shortcut_owned_admission(state)
        yield dict(state)
        if child is not None:
            _shortcut_require(
                condition=child.valid()
                and _keyboard_process_identity(child.pid) == identity
            )
            _shortcut_child(state, init, handles)
            if state["sysname"] is not None:
                _shortcut_target(state)
                _shortcut_owned_admission(state)
        _check_native_init(init, init_fd)
        final_payload, final_publication = _shortcut_state_bytes()
        _shortcut_require(
            condition=(final_payload, final_publication) == (payload, publication)
        )


def stock_shortcut_service_observation(
    *, uid: int, gid: int, uinput: os.stat_result, expected_init: object
) -> dict[str, object]:
    """Observe one root-published generation without trusting application claims."""
    with (
        stock_shortcut_inspection(),
        _shortcut_snapshot(
            uid=uid, gid=gid, uinput=uinput, expected_init=expected_init
        ) as observed,
    ):
        return observed


def _suite_creator_pairs(uinput: os.stat_result) -> list[tuple[int, int]]:
    """Independently admit only the fixed root-owned suite pad creator pair."""
    path = Path("/run/gow-full-x86-native/suite-pad.json")
    if not os.path.lexists(path):
        return []
    payload, publication = _root_observation_bytes(path, _KEYBOARD_LIMIT)
    info = path.lstat()
    _shortcut_require(
        condition=info.st_uid == info.st_gid == 0
        and stat.S_IMODE(info.st_mode) == _ROOT_PUBLICATION_MODE
        and [info.st_dev, info.st_ino] == publication
    )
    state = object_value(json.loads(payload))
    if state.get("phase") == "stopped":
        _shortcut_require(condition=set(state) == {"phase"})
        return []
    _shortcut_require(
        condition=state.get("phase") == "running"
        and state.get("creator") == 1
        and state.get("definition")
        == json.loads((RUNTIME_ROOT / "suite-gamepad.json").read_bytes())
    )
    source = object_value(state["source"])
    node_path = source.get("node")
    _shortcut_require(
        condition=isinstance(node_path, str)
        and node_path.startswith("/dev/input/event")
    )
    if not isinstance(node_path, str):
        raise DiagnosticError(_SHORTCUT_ERROR)
    node = Path(node_path)
    node_info = node.stat(follow_symlinks=False)
    _shortcut_require(
        condition=stat.S_ISCHR(node_info.st_mode)
        and list(node_identity(node_info)) == state.get("node_identity")
        and source.get("source_pid") == 1
        and source.get("name") == "GoW native regression gamepad"
    )
    descriptors = state.get("creator_fds")
    _shortcut_require(
        condition=isinstance(descriptors, list)
        and len(descriptors) == _PAIR_SIZE
        and all(type(number) is int for number in descriptors)
        and len(set(descriptors)) == _PAIR_SIZE
    )
    if not isinstance(descriptors, list):
        raise DiagnosticError(_SHORTCUT_ERROR)
    pairs: list[tuple[int, int]] = []
    actor = OwnedProcess(1)
    try:
        _shortcut_require(condition=actor.start == state.get("creator_start"))
        for number in descriptors:
            if not isinstance(number, int):
                raise DiagnosticError(_SHORTCUT_ERROR)
            duplicate = actor.duplicate(number)
            try:
                _shortcut_require(
                    condition=node_identity(os.fstat(duplicate))
                    == node_identity(uinput)
                    and sysname(duplicate) == source.get("sysname")
                )
            finally:
                os.close(duplicate)
            pairs.append((1, number))
        _shortcut_require(
            condition=device_identity(str(source["sysname"]))
            == (node.name, node_info.st_rdev)
        )
    finally:
        actor.close()
    final_payload, final_publication = _root_observation_bytes(path, _KEYBOARD_LIMIT)
    _shortcut_require(
        condition=(final_payload, final_publication) == (payload, publication)
    )
    return pairs


def _native_creator_audit(  # noqa: PLR0913 - explicit identities and the owning stack delimit this all-process audit.
    *,
    uinput: os.stat_result,
    daemon: int,
    final: dict[str, object],
    shortcut: dict[str, object],
    observed_creators: list[tuple[int, int]] | None,
    handles: contextlib.ExitStack,
) -> None:
    """Close the all-process set before duplicating either fixed final creator."""
    observed = _keyboard_creators(uinput)
    expected = list(observed_creators or [])
    suite_pairs = _suite_creator_pairs(uinput)
    for pair in suite_pairs:
        if pair not in expected:
            expected.append(pair)
    shortcut_pair: tuple[int, int] | None = None
    if shortcut.get("phase") == "running" and type(shortcut.get("creator")) is int:
        child = object_value(shortcut["child"])
        pid, number = child.get("pid"), shortcut["creator"]
        if not isinstance(pid, int) or not isinstance(number, int):
            raise DiagnosticError(_SHORTCUT_ERROR)
        shortcut_pair = pid, number
    if observed_creators is None:
        final_pairs = [
            pair
            for pair in observed
            if pair[0] in (1, daemon) and pair not in suite_pairs
        ]
        _shortcut_require(
            condition=len(final_pairs) == _FINAL_CREATOR_COUNT
            and {pid for pid, _number in final_pairs} == {1, daemon}
        )
        expected.extend(final_pairs)
    else:
        final_pairs = [
            pair
            for pair in expected
            if pair[0] in (1, daemon) and pair not in suite_pairs
        ]
    if shortcut_pair is not None and shortcut_pair not in expected:
        expected.append(shortcut_pair)
    _shortcut_require(
        condition=observed == sorted(expected) and len(set(expected)) == len(expected)
    )
    for pid, number in final_pairs:
        try:
            actor = OwnedProcess(pid)
        except ProcessLookupError as error:
            message = "Native app identity changed during inspection"
            raise DiagnosticError(message) from error
        handles.callback(actor.close)
        original = Path(f"/proc/{pid}/fd/{number}").stat()
        _shortcut_require(condition=node_identity(original) == node_identity(uinput))
        duplicate = actor.duplicate(number)
        try:
            _shortcut_require(condition=sysname(duplicate) == final.get("sysname"))
        finally:
            os.close(duplicate)
    _shortcut_require(condition=_keyboard_creators(uinput) == observed)


def _native_exited_applications(
    identities: dict[int, tuple[int, int, int]],
    roots: tuple[int, int],
    shortcut_pid: object,
) -> set[int]:
    """Revalidate pinned lifetimes, omitting only positively exited optional apps.

    The caller keeps every descriptor open through this check and the init audit.
    Missing proc metadata alone never proves that the pinned process exited.
    """
    exited_pids: set[int] = set()
    for pid, (parent, start, descriptor) in identities.items():
        exited = bool(select.select([descriptor], [], [], 0)[0])
        if exited and pid not in roots and pid != shortcut_pid:
            exited_pids.add(pid)
            continue
        try:
            current_identity = None if exited else process_identity(pid)
        except FileNotFoundError:
            if (
                pid not in roots
                and pid != shortcut_pid
                and select.select([descriptor], [], [], 0)[0]
            ):
                exited_pids.add(pid)
                continue
            raise
        if exited or current_identity != (parent, start):
            message = "Native app identity changed during inspection"
            raise DiagnosticError(message)
    return exited_pids


def native_application_credentials(  # noqa: C901, PLR0913 - keep app/init gates and the final creator audit in one pinned lifetime.
    status: dict[str, object],
    uid: int,
    gid: int,
    uinput: os.stat_result,
    expected_init: object,
    *,
    shortcut: dict[str, object] | None = None,
    observe_creators: "Callable[[], list[tuple[int, int]]] | None" = None,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Pin confined native actors and the sole final evdev creator."""
    if shortcut is None:
        with stock_shortcut_inspection():
            if os.path.lexists(Path(_SHORTCUT_STATE)):
                with _shortcut_snapshot(
                    uid=uid, gid=gid, uinput=uinput, expected_init=expected_init
                ) as observed:
                    return native_application_credentials(
                        status=status,
                        uid=uid,
                        gid=gid,
                        uinput=uinput,
                        expected_init=expected_init,
                        shortcut=observed,
                        observe_creators=observe_creators,
                    )
            return native_application_credentials(
                status=status,
                uid=uid,
                gid=gid,
                uinput=uinput,
                expected_init=expected_init,
                shortcut={},
                observe_creators=observe_creators,
            )
    shortcut_child = (
        object_value(shortcut["child"]) if shortcut.get("phase") == "running" else {}
    )
    shortcut_pid = shortcut_child.get("pid")
    shortcut_creator = shortcut.get("creator")
    roots, final = _native_roots(status, gid)
    daemon, _compositor = roots
    with contextlib.ExitStack() as handles:
        init_identity, init_descriptor = _pin_native_init(expected_init, handles)
        credentials, identities, _legacy_roots = _application_snapshot(
            set(roots),
            uid,
            gid,
            handles,
            selection="native-live",
        )
        if not set(roots).issubset(identities):
            message = "Native display/input roots are no longer live"
            raise DiagnosticError(message)
        actors: list[dict[str, object]] = []
        for credential in credentials:
            pid = credential["pid"]
            if not isinstance(pid, int) or pid not in identities:
                message = "Native application identity was not pinned"
                raise DiagnosticError(message)
            _native_ancestry(pid, (*roots, 1), identities)
            try:
                retained = _native_creator(credential, uinput=uinput)
            except FileNotFoundError:
                descriptor = identities[pid][2]
                if (
                    pid not in roots
                    and pid != shortcut_pid
                    and select.select([descriptor], [], [], 0)[0]
                ):
                    continue
                raise
            if pid == daemon:
                if len(retained) != 1:
                    message = "Stock service lacks its sole retained creator"
                    raise DiagnosticError(message)
                actors.append(
                    {
                        "pid": pid,
                        "parent_pid": identities[pid][0],
                        "start_time_ticks": identities[pid][1],
                        "retained_creator": True,
                        "raw_node_authority": False,
                    }
                )
            elif pid == shortcut_pid:
                expected = [] if shortcut_creator is None else [shortcut_creator]
                _shortcut_require(condition=retained == expected)
            elif retained:
                message = "Non-service native process retained UInput"
                raise DiagnosticError(message)
        _native_final_admission(status, roots, final, identities)
        observed_creators = observe_creators() if observe_creators is not None else None
        _native_creator_audit(
            uinput=uinput,
            daemon=daemon,
            final=final,
            shortcut=shortcut,
            observed_creators=observed_creators,
            handles=handles,
        )
        exited_pids = _native_exited_applications(
            identities=identities, roots=roots, shortcut_pid=shortcut_pid
        )
        _check_native_init(init_identity, init_descriptor)
        return (
            [
                credential
                for credential in credentials
                if credential["pid"] not in exited_pids
            ]
            if exited_pids
            else credentials,
            actors,
        )


def _keyboard_require(*, condition: bool) -> None:
    if not condition:
        raise DiagnosticError(_KEYBOARD_ERROR)


def _root_observation_bytes(
    path: Path, limit: int, *, parent_identity: object = None
) -> tuple[bytes, list[int]]:
    """Read root bytes beneath root ancestry or an exact pinned control directory."""
    with contextlib.ExitStack() as handles:
        directory: int | None = None
        if parent_identity is None:
            for parent in path.parents:
                info = parent.lstat()
                _keyboard_require(
                    condition=stat.S_ISDIR(info.st_mode)
                    and info.st_uid == 0
                    and not info.st_mode & 0o022
                )
        else:
            directory = os.open(
                path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            handles.callback(os.close, directory)
            info = os.fstat(directory)
            _keyboard_require(
                condition=info.st_uid == 0
                and not info.st_mode & 0o022
                and parent_identity
                == [
                    info.st_dev,
                    info.st_ino,
                    stat.S_IFMT(info.st_mode),
                    info.st_uid,
                    info.st_gid,
                ]
            )
        descriptor = os.open(
            path=path.name if directory is not None else path,
            flags=os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory,
        )
        handles.callback(os.close, descriptor)
        before = os.fstat(descriptor)
        _keyboard_require(
            condition=stat.S_ISREG(before.st_mode)
            and before.st_uid == 0
            and before.st_nlink == 1
            and not before.st_mode & 0o022
            and 0 < before.st_size <= limit
        )
        payload = os.read(descriptor, limit + 1)
        after = os.fstat(descriptor)
        current = (
            path.lstat()
            if directory is None
            else os.stat(path=path.name, dir_fd=directory, follow_symlinks=False)
        )
        _keyboard_require(
            condition=len(payload) == before.st_size
            and all(
                getattr(before, key) == getattr(after, key)
                for key in (
                    "st_dev",
                    "st_ino",
                    "st_size",
                    "st_mode",
                    "st_uid",
                    "st_gid",
                    "st_nlink",
                    "st_mtime_ns",
                    "st_ctime_ns",
                )
            )
            and (current.st_dev, current.st_ino) == (before.st_dev, before.st_ino)
        )
        return payload, [before.st_dev, before.st_ino]


def _keyboard_binding(value: object, expected_init: object) -> dict[str, object]:
    _keyboard_require(condition=isinstance(value, dict))
    binding = object_value(value)
    _keyboard_require(
        condition=set(binding) == _KEYBOARD_BINDING_KEYS
        and type(binding.get("schema")) is int
        and binding["schema"] == 1
        and binding.get("init") == expected_init
    )
    build_id = binding.get("build_id")
    _keyboard_require(
        condition=isinstance(build_id, str)
        and re.fullmatch(r"[0-9a-f]{32}", build_id) is not None
    )
    container = binding.get("container_id")
    _keyboard_require(
        condition=isinstance(container, str)
        and re.fullmatch(r"[0-9a-f]{64}", container) is not None
    )
    image = binding.get("image")
    _keyboard_require(
        condition=isinstance(image, str)
        and re.fullmatch(r"sha256:[0-9a-f]{64}", image) is not None
    )
    for key in ("run_id", "token"):
        item = binding.get(key)
        _keyboard_require(
            condition=isinstance(item, str)
            and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", item) is not None
        )
    for key in ("home", "control"):
        identity = binding.get(key)
        _keyboard_require(
            condition=isinstance(identity, list)
            and len(identity) == _KEYBOARD_IDENTITY_FIELDS
            and all(type(item) is int and item >= 0 for item in identity)
        )
    return binding


def _keyboard_process_identity(pid: int) -> dict[str, int]:
    parent, start = process_identity(pid)
    namespace = Path(f"/proc/{pid}/ns/pid").stat()
    executable = Path(f"/proc/{pid}/exe").stat()
    return {
        "pid": pid,
        "parent": parent,
        "start": start,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }


def _keyboard_process(
    value: object, handles: contextlib.ExitStack
) -> tuple[OwnedProcess, dict[str, int]]:
    expected = object_value(value)
    pid = expected.get("pid")
    _keyboard_require(condition=type(pid) is int and pid > 0)
    if not isinstance(pid, int):
        raise DiagnosticError(_KEYBOARD_ERROR)
    process = OwnedProcess(pid)
    handles.callback(process.close)
    observed = _keyboard_process_identity(pid)
    _keyboard_require(
        condition=all(
            type(expected.get(key)) is int and expected[key] == item
            for key, item in observed.items()
        )
        and observed["parent"] in (0, 1)
        and process.valid()
    )
    return process, observed


def _keyboard_creators(uinput: os.stat_result) -> list[tuple[int, int]]:
    """Enumerate every actual proc FD, including init, root actors and this reader."""
    observed: list[tuple[int, int]] = []
    for process in Path("/proc").iterdir():
        if not process.name.isdecimal():
            continue
        try:
            for descriptor in (process / "fd").iterdir():
                try:
                    info = descriptor.stat()
                except FileNotFoundError:
                    continue
                if stat.S_ISCHR(info.st_mode) and info.st_rdev == uinput.st_rdev:
                    observed.append((int(process.name), int(descriptor.name)))
        except FileNotFoundError:
            continue
    return sorted(observed)


def _keyboard_metadata(value: object, devt: int) -> dict[str, object]:
    metadata = object_value(value)
    path = Path(f"/run/udev/data/c{os.major(devt)}:{os.minor(devt)}")
    _keyboard_require(condition=metadata.get("path") == str(path))
    payload, identity = _root_observation_bytes(path, 4096)
    _keyboard_require(
        condition=metadata.get("identity") == identity
        and metadata.get("bytes") == payload.decode("ascii")
    )
    return metadata


def _keyboard_bits(descriptor: int, request: int, size: int) -> list[int]:
    data = bytearray(size)
    fcntl.ioctl(descriptor, request, data, True)  # noqa: FBT003 - mutable ioctl buffer.
    return [bit for bit in range(size * 8) if data[bit // 8] & (1 << (bit % 8))]


def _keyboard_device(
    value: object, *, raw: bool, phase: str, name: str | None = None
) -> dict[str, object]:
    source = object_value(value)
    kernel_name = source.get("sysname")
    _keyboard_require(
        condition=isinstance(kernel_name, str)
        and re.fullmatch(r"input[0-9]+", kernel_name) is not None
    )
    if not isinstance(kernel_name, str):
        raise DiagnosticError(_KEYBOARD_ERROR)
    event, devt = device_identity(kernel_name)
    node = Path("/dev/input") / event
    info = node.lstat()
    _keyboard_require(
        condition=source.get("node") == str(node)
        and type(source.get("devt")) is int
        and source["devt"] == devt
        and stat.S_ISCHR(info.st_mode)
        and info.st_rdev == devt
        and info.st_uid == 0
        and not info.st_mode & 0o002
        and source.get("node_identity") == list(node_identity(info))
    )
    metadata = _keyboard_metadata(source.get("metadata"), devt)
    if raw:
        records = str(metadata["bytes"]).splitlines()
        _keyboard_require(
            condition="E:LIBINPUT_IGNORE_DEVICE=1" in records
            and "E:ID_SEAT=" + str(name) in records
        )
    descriptor = os.open(
        node, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
    )
    try:
        _keyboard_require(
            condition=node_identity(os.fstat(descriptor)) == node_identity(info)
        )
        data = bytearray(256)
        fcntl.ioctl(descriptor, 0x81004506, data, True)  # noqa: FBT003
        actual_name = data.split(b"\0", 1)[0].decode("utf-8")
        _keyboard_require(condition=actual_name == name)
        if raw:
            _keyboard_require(
                condition=source.get("name") == name
                and source.get("capabilities") == {"0": [0, 1], "1": [139]}
                and _keyboard_bits(descriptor, 0x80084520, 8) == [0, 1]
                and _keyboard_bits(descriptor, 0x80604521, 96) == [139]
            )
        else:
            _keyboard_require(
                condition=source.get("relative_capabilities") == [0, 1, 8]
                and _keyboard_bits(descriptor, 0x80084522, 8) == [0, 1, 8]
            )
        pressed = _keyboard_bits(descriptor, 0x80604518, 96)
        expected_key = 139 if raw else 57
        _keyboard_require(
            condition=pressed == ([expected_key] if phase == "down" else [])
        )
    finally:
        os.close(descriptor)
    _keyboard_require(condition=node_identity(node.lstat()) == node_identity(info))
    return source


def _keyboard_absent(holder: object, source: object) -> None:
    if holder is not None:
        identity = object_value(holder)
        pid, start = identity.get("pid"), identity.get("start")
        _keyboard_require(
            condition=type(pid) is int and pid > 1 and type(start) is int and start > 0
        )
        try:
            text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        except FileNotFoundError:
            pass
        else:
            fields = text[text.rindex(")") + 2 :].split()
            _keyboard_require(condition=int(fields[_PROC_START_FIELD]) != start)
    if source is not None:
        previous = object_value(source)
        kernel_name, node = previous.get("sysname"), previous.get("node")
        _keyboard_require(
            condition=isinstance(kernel_name, str)
            and re.fullmatch(r"input[0-9]+", kernel_name) is not None
            and isinstance(node, str)
            and re.fullmatch(r"/dev/input/event[0-9]+", node) is not None
        )
        metadata = object_value(previous.get("metadata"))
        devt = previous.get("devt")
        _keyboard_require(condition=type(devt) is int and devt >= 0)
        if not isinstance(devt, int):
            raise DiagnosticError(_KEYBOARD_ERROR)
        metadata_path = f"/run/udev/data/c{os.major(devt)}:{os.minor(devt)}"
        _keyboard_require(condition=metadata.get("path") == metadata_path)
        for path in (
            Path(f"/sys/devices/virtual/input/{kernel_name}"),
            Path(str(node)),
            Path(metadata_path),
        ):
            _keyboard_require(condition=not os.path.lexists(path))


def _keyboard_holder(
    receipt: dict[str, object],
    init: dict[str, int],
    handles: contextlib.ExitStack,
) -> tuple[OwnedProcess, dict[str, int], dict[str, object]]:
    holder_value = object_value(receipt.get("holder"))
    holder, identity = _keyboard_process(holder_value, handles)
    _keyboard_require(condition=holder.pid > 1 and holder.parent == 1)
    _keyboard_require(
        condition=node_identity(Path(f"/proc/{holder.pid}/cwd").stat())
        == node_identity(Path("/opt/gow-full-x86").stat())
    )
    with Path(f"/proc/{holder.pid}/cmdline").open("rb") as stream:
        command = stream.read(_MAX_INIT_COMMAND_BYTES + 1)
    argv = command.rstrip(b"\0").split(b"\0")
    _keyboard_require(
        condition=len(command) <= _MAX_INIT_COMMAND_BYTES
        and len(argv) == _KEYBOARD_HOLDER_ARGC
        and argv[:4]
        == [
            sys.executable.encode(),
            b"-m",
            b"batocera_gow.runtime.native_keyboard",
            b"holder",
        ]
        and argv[4].isdigit()
        and holder_value.get("command") == [item.decode() for item in argv]
    )
    _keyboard_require(
        condition=identity["pid_namespace_device"] == init["pid_namespace_device"]
        and identity["pid_namespace_inode"] == init["pid_namespace_inode"]
        and identity["executable_device"] == init["executable_device"]
        and identity["executable_inode"] == init["executable_inode"]
    )
    credentials = _proc_fields(Path(f"/proc/{holder.pid}/status"))
    _confined_credentials(credentials, 0, 0)
    _keyboard_require(
        condition=credentials.get("CapBnd", "").strip() == "0000000000000000"
        and credentials.get("Groups", "").split() in ([], ["0"])
        and type(holder_value.get("dumpable")) is int
        and holder_value["dumpable"] == 0
        and holder_value.get("credentials")
        == {
            key: credentials.get(key, "").strip()
            for key in (*_CREDENTIAL_KEYS, "CapBnd")
        }
    )
    return holder, identity, holder_value


def _keyboard_directory_pins(binding: dict[str, object]) -> None:
    for key, path in (
        ("home", Path("/home/retro")),
        ("control", Path("/home/retro/.native-control")),
    ):
        info = path.lstat()
        _keyboard_require(
            condition=stat.S_ISDIR(info.st_mode)
            and binding.get(key)
            == [
                info.st_dev,
                info.st_ino,
                stat.S_IFMT(info.st_mode),
                info.st_uid,
                info.st_gid,
            ]
        )
        if key == "control":
            _keyboard_require(condition=info.st_uid == 0 and not info.st_mode & 0o022)


def _keyboard_final(
    receipt: dict[str, object],
    status: dict[str, object],
    phase: str,
    handles: contextlib.ExitStack,
) -> tuple[dict[str, object], OwnedProcess, OwnedProcess]:
    final = _keyboard_device(
        receipt.get("final"), raw=False, phase=phase, name="batocera hotkeys"
    )
    gid = status.get("app_gid")
    _keyboard_require(condition=type(gid) is int and gid > 0)
    if not isinstance(gid, int):
        raise DiagnosticError(_KEYBOARD_ERROR)
    roots, published_final = _native_roots(status, gid)
    daemon = OwnedProcess(roots[0])
    handles.callback(daemon.close)
    compositor = OwnedProcess(roots[1])
    handles.callback(compositor.close)
    _keyboard_require(
        condition=final.get("source_pid") == daemon.pid
        and final.get("start") == daemon.start == status.get("final_source_start")
        and all(
            final.get(key) == published_final.get(key)
            for key in ("sysname", "node", "name")
        )
        and final.get("compositor_pid") == compositor.pid
        and final.get("compositor_start")
        == compositor.start
        == status.get("compositor_start")
    )
    final_node = Path(str(final["node"])).stat()
    descriptors = final_input_descriptors(compositor.pid, final_node)
    _keyboard_require(
        condition=len(descriptors) == 1
        and descriptors == final.get("input_fds") == status.get("input_fds")
    )
    return final, daemon, compositor


def _keyboard_creator_observations(
    expected: list[tuple[OwnedProcess, object, object]],
    uinput: os.stat_result,
) -> list[tuple[int, int]]:
    expected_fds: list[tuple[int, int]] = []
    for actor, number, _kernel_name in expected:
        _keyboard_require(condition=type(number) is int and number >= 0)
        if not isinstance(number, int):
            raise DiagnosticError(_KEYBOARD_ERROR)
        expected_fds.append((actor.pid, number))
    _keyboard_require(
        condition=len(expected_fds) in _KEYBOARD_CREATOR_COUNTS
        and len(set(expected_fds)) == len(expected_fds)
        and _keyboard_creators(uinput) == sorted(expected_fds)
    )
    # Close the exact role set before any duplicate, with at most four entries.
    for actor, number, kernel_name in expected:
        if not isinstance(number, int):
            raise DiagnosticError(_KEYBOARD_ERROR)
        duplicate = actor.duplicate(number)
        try:
            info = os.fstat(duplicate)
            _keyboard_require(
                condition=stat.S_ISCHR(info.st_mode)
                and info.st_rdev == uinput.st_rdev
                and sysname(duplicate) == kernel_name
            )
        finally:
            os.close(duplicate)
    _keyboard_require(condition=_keyboard_creators(uinput) == sorted(expected_fds))
    return sorted(expected_fds)


@contextlib.contextmanager
def native_keyboard_inspection() -> Iterator[None]:
    """Serialize opt-in creator duplication and independent all-process audits.

    The session owner must create the stable root0600 lock before diagnostic
    startup. This reader never creates or replaces it. Each scope opens its own
    file description so root threads and separate inspector processes serialize.
    Only lock acquisition waits, for at most three seconds. A creator mismatch
    is never retried or exempted.

    Raises:
        DiagnosticError: If lock authority changes or acquisition times out.
        OSError: If the existing lock cannot be safely opened.
    """
    with _creator_inspection(Path(_KEYBOARD_INSPECTION_LOCK)):
        yield


@contextlib.contextmanager
def stock_shortcut_inspection(root: Path | None = None) -> Iterator[None]:
    """Serialize shortcut publication before any optional keyboard lock.

    Args:
        root: The session owner's explicit runtime directory. Independent readers
            omit it and inspect only the fixed installed runtime.
    """
    path = (
        Path(_SHORTCUT_INSPECTION_LOCK)
        if root is None
        else root / "shortcut-inspection.lock"
    )
    state = Path(_SHORTCUT_STATE) if root is None else root / "shortcut-state.json"
    if not os.path.lexists(path) and not os.path.lexists(state):
        yield
        return
    with _creator_inspection(path, shortcut=True):
        yield


@contextlib.contextmanager
def _creator_inspection(path: Path, *, shortcut: bool = False) -> Iterator[None]:
    require = _shortcut_require if shortcut else _keyboard_require
    for parent in path.parents:
        info = parent.lstat()
        require(
            condition=stat.S_ISDIR(info.st_mode)
            and info.st_uid == 0
            and not info.st_mode & 0o022
        )
    descriptor = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    )
    try:
        info = os.fstat(descriptor)
        require(
            condition=stat.S_ISREG(info.st_mode)
            and info.st_uid == info.st_gid == 0
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == _KEYBOARD_PRIVATE_MODE
        )
        identity = info.st_dev, info.st_ino
        deadline = time.monotonic() + _KEYBOARD_LOCK_TIMEOUT
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                require(condition=remaining > 0)
                time.sleep(min(0.01, remaining))
        require(
            condition=(path.lstat().st_dev, path.lstat().st_ino) == identity
            and os.fstat(descriptor).st_nlink == 1
        )
        yield
        require(
            condition=(path.lstat().st_dev, path.lstat().st_ino) == identity
            and os.fstat(descriptor).st_nlink == 1
        )
    finally:
        os.close(descriptor)


def native_keyboard_observation(
    status: dict[str, object],
    uinput: os.stat_result,
    expected_init: object,
    binding: object,
) -> dict[str, object]:
    """Inspect the root keyboard receipt only with an explicit exact host binding.

    Pins init, supervisor, holder and final daemon, independently reads kernel
    device/metadata state, and closes every temporary creator duplicate before
    the second all-process enumeration. App-provided receipt copies are ignored.
    This observes current state, not historical input delivery or rendered UI.

    Raises:
        DiagnosticError: If any expected authority, lifetime or state differs.
        OSError: If a required real kernel or filesystem observation is unavailable.
    """
    expected_binding = _keyboard_binding(binding, expected_init)
    with stock_shortcut_inspection(), native_keyboard_inspection():
        return _native_keyboard_observation(
            status=status,
            uinput=uinput,
            expected_init=expected_init,
            expected_binding=expected_binding,
        )


def _keyboard_pending_request(
    receipt: dict[str, object], expected_binding: dict[str, object]
) -> tuple[bytes, list[int]] | None:
    if receipt.get("binding") is not None:
        _keyboard_require(condition=receipt["binding"] == expected_binding)
        return None
    _keyboard_require(
        condition="binding" in receipt
        and receipt.get("phase") == "absent"
        and all(
            key in receipt and receipt[key] is None
            for key in ("holder", "source", "client")
        )
    )
    path = Path(_KEYBOARD_REQUEST)
    payload, identity = _root_observation_bytes(
        path=path, limit=_MAX_LEASE_BYTES, parent_identity=expected_binding["control"]
    )
    info = path.lstat()
    _keyboard_require(
        condition=stat.S_IMODE(info.st_mode) == _KEYBOARD_PRIVATE_MODE
        and info.st_uid == info.st_gid == 0
        and object_value(json.loads(payload)) == expected_binding
    )
    return payload, identity


def _native_keyboard_observation(  # noqa: PLR0915 - the locked receipt and live resource observations form one indivisible snapshot.
    status: dict[str, object],
    uinput: os.stat_result,
    expected_init: object,
    expected_binding: dict[str, object],
) -> dict[str, object]:
    path = Path(_KEYBOARD_RECEIPT)
    payload, receipt_identity = _root_observation_bytes(path, _KEYBOARD_LIMIT)
    receipt = object_value(json.loads(payload))
    phase = receipt.get("phase")
    _keyboard_require(
        condition=type(receipt.get("schema")) is int
        and receipt["schema"] == 1
        and "binding" in receipt
        and phase in ("absent", "live", "down", "up", "neutral", "withdrawn")
    )
    if not isinstance(phase, str):
        raise DiagnosticError(_KEYBOARD_ERROR)
    pending_request = _keyboard_pending_request(receipt, expected_binding)
    with contextlib.ExitStack() as handles:
        init, init_fd = _pin_native_init(expected_init, handles)
        shortcut: dict[str, object] = {}
        if os.path.lexists(Path(_SHORTCUT_STATE)):
            uid, gid = status.get("app_uid"), status.get("app_gid")
            _shortcut_require(condition=type(uid) is int and type(gid) is int)
            if not isinstance(uid, int) or not isinstance(gid, int):
                raise DiagnosticError(_SHORTCUT_ERROR)
            shortcut = handles.enter_context(
                _shortcut_snapshot(
                    uid=uid, gid=gid, uinput=uinput, expected_init=expected_init
                )
            )
        _keyboard_directory_pins(expected_binding)
        supervisor, supervisor_identity = _keyboard_process(
            receipt.get("supervisor"), handles
        )
        _keyboard_require(condition=supervisor.pid == 1)
        final, daemon, compositor = _keyboard_final(
            receipt=receipt, status=status, phase=phase, handles=handles
        )
        expected_creators: list[tuple[OwnedProcess, object, object]] = [
            (daemon, final.get("creator_fd"), final.get("sysname")),
            (supervisor, final.get("supervisor_creator_fd"), final.get("sysname")),
        ]
        if shortcut.get("phase") == "running" and shortcut.get("creator") is not None:
            shortcut_actor, _identity = _keyboard_process(shortcut["child"], handles)
            expected_creators.append(
                (shortcut_actor, shortcut["creator"], shortcut["sysname"])
            )
        holder_identity: dict[str, int] | None = None
        holder: OwnedProcess | None = None
        live_source = phase in ("live", "down", "up", "neutral")
        if live_source:
            holder, holder_identity, holder_value = _keyboard_holder(
                receipt=receipt, init=init, handles=handles
            )
            source = _keyboard_device(
                receipt.get("source"),
                raw=True,
                phase=phase,
                name="gow-key-menu-" + str(expected_binding["run_id"]),
            )
            expected_creators.append(
                (holder, holder_value.get("creator_fd"), source["sysname"])
            )
        else:
            _keyboard_require(
                condition=phase != "absent"
                or (receipt.get("holder") is None and receipt.get("source") is None)
            )
            _keyboard_require(
                condition=phase != "withdrawn"
                or (
                    receipt.get("holder") is not None
                    and receipt.get("source") is not None
                )
            )
            _keyboard_absent(receipt.get("holder"), receipt.get("source"))
        expected_fds = _keyboard_creator_observations(expected_creators, uinput)
        _keyboard_require(
            condition=supervisor.valid()
            and daemon.valid()
            and compositor.valid()
            and _keyboard_process_identity(1) == supervisor_identity
        )
        if holder is not None:
            _keyboard_require(
                condition=holder_identity is not None
                and holder.valid()
                and _keyboard_process_identity(holder.pid) == holder_identity
            )
        _keyboard_device(final, raw=False, phase=phase, name="batocera hotkeys")
        _keyboard_require(
            condition=final_input_descriptors(
                compositor.pid, Path(str(final["node"])).stat()
            )
            == final.get("input_fds")
        )
        if live_source:
            _keyboard_device(
                receipt.get("source"),
                raw=True,
                phase=phase,
                name="gow-key-menu-" + str(expected_binding["run_id"]),
            )
        else:
            _keyboard_absent(receipt.get("holder"), receipt.get("source"))
        _check_native_init(init, init_fd)
        final_payload, final_identity = _root_observation_bytes(path, _KEYBOARD_LIMIT)
        _keyboard_require(
            condition=final_payload == payload and final_identity == receipt_identity
        )
        if pending_request is not None:
            _keyboard_require(
                condition=_keyboard_pending_request(receipt, expected_binding)
                == pending_request
            )
        _keyboard_require(
            condition=all(actor.valid() for actor, _fd, _name in expected_creators)
        )
        _keyboard_require(condition=compositor.valid())
        return {
            "schema": 1,
            "binding": expected_binding,
            "phase": phase,
            "pending_admission": pending_request is not None,
            "source_live": live_source,
            "holder": holder_identity,
            "source": receipt.get("source"),
            "final": final,
            "shortcut_input": shortcut,
            "creators": [
                {"pid": pid, "fd": number} for pid, number in sorted(expected_fds)
            ],
            "receipt_identity": receipt_identity,
            "receipt": receipt,
        }


def _inventory_presence(value: object) -> dict[str, object]:
    """Observe declared installed paths without hashing project or stock files."""
    inventory = object_value(value)
    observed: dict[str, object] = {}
    for name in inventory:
        if (
            name != "/lib/libudev.so.1.6.3"
            and not name.startswith(("/opt/gow-full-x86/", "/usr/", "/etc/hotkeygen/"))
        ) or ".." in name.split("/"):
            message = "Invalid inventory inspection path"
            raise DiagnosticError(message)
        path = Path(name)
        info = path.lstat()
        if not (
            stat.S_ISREG(info.st_mode)
            or stat.S_ISDIR(info.st_mode)
            or stat.S_ISLNK(info.st_mode)
        ):
            message = "Installed inventory path is not a file"
            raise DiagnosticError(message)
        link = ""
        if stat.S_ISLNK(info.st_mode):
            # Preserve the exact upstream spelling without following the link.
            link = os.readlink(path)  # noqa: PTH115
        observed[name] = {
            "type": stat.S_IFMT(info.st_mode),
            "mode": stat.S_IMODE(info.st_mode),
            "uid": info.st_uid,
            "gid": info.st_gid,
            "size": info.st_size if stat.S_ISREG(info.st_mode) else 0,
            "link": link,
        }
    return observed


def _package_permissions() -> None:
    """Inspect root, additive ancestors and every staged child without mutation."""
    for path in (
        Path("/"),
        Path("/opt"),
        Path("/opt/gow-full-x86"),
        *Path("/opt/gow-full-x86").rglob("*"),
    ):
        info = path.lstat()
        if (
            info.st_uid != 0
            or (not stat.S_ISLNK(info.st_mode) and info.st_mode & 0o022)
            or any(
                key in os.listxattr(path, follow_symlinks=False)
                for key in ("system.posix_acl_access", "system.posix_acl_default")
            )
        ):
            message = "Additive package is writable or has ACLs"
            raise DiagnosticError(message)


def inspect_runtime(request: dict[str, object]) -> dict[str, object]:
    """Read installed paths and app credentials without launching a probe.

    The request supplies installed inventory paths and the positive application UID/GID.
    Only allowlisted stock/additive paths are observed. Package ancestry, ACLs,
    confined userdata, supervisor status, seccomp and pinned live actors must
    all agree before numeric observations are returned. Nothing is written.
    Explicit keyboard_source inspection holds the shared root lock across this
    entire snapshot, including unchanged app credential and lifetime checks.

    Raises:
        DiagnosticError: If an integrity, containment or security check fails.
        OSError: If required runtime files or kernel observations are unavailable.
    """
    with stock_shortcut_inspection():
        if "keyboard_source" in request:
            with native_keyboard_inspection():
                return _inspect_runtime(request)
        return _inspect_runtime(request)


def _inspect_runtime(  # noqa: C901, PLR0915 - package, userdata, identity and source gates remain in their security-significant order.
    request: dict[str, object],
) -> dict[str, object]:
    observed = _inventory_presence(request.get("inventory"))
    _package_permissions()
    userdata = Path("/userdata")
    home_userdata = Path("/home/retro/userdata")
    # Match the raw stock target exactly. Path.readlink normalizes spelling and
    # would admit differently spelled targets that this containment gate rejects.
    if (
        not userdata.is_symlink()
        or os.readlink(userdata) != "/home/retro/userdata"  # noqa: PTH115
        or home_userdata.is_symlink()
        or not home_userdata.is_dir()
    ):
        message = "Userdata is not confined to the native disposable home"
        raise DiagnosticError(message)
    userdata_info = home_userdata.stat()
    status_path = Path("/run/gow-full-x86-input-transport.json")
    status_info = status_path.lstat()
    if (
        not stat.S_ISREG(status_info.st_mode)
        or status_info.st_uid != 0
        or status_info.st_mode & 0o022
    ):
        message = "Supervisor PID/app identity is not established"
        raise DiagnosticError(message)
    status = object_value(json.loads(status_path.read_text(encoding="utf-8")))
    uid, gid = request.get("uid"), request.get("gid")
    if type(uid) is not int or type(gid) is not int or uid <= 0 or gid <= 0:
        raise DiagnosticError(_APP_IDENTITY_ERROR)
    if status.get("pid") != 1 or status.get("app_uid") != uid or status.get("error"):
        message = "Supervisor PID/app identity is not established"
        raise DiagnosticError(message)
    own_status = _proc_fields(Path("/proc/self/status"))
    if own_status.get("Seccomp", "").strip() != str(_SECCOMP_FILTER):
        message = "Effective container seccomp filter missing"
        raise DiagnosticError(message)
    uinput = Path("/dev/uinput").stat()
    if not stat.S_ISCHR(uinput.st_mode):
        message = "Native uinput device missing"
        raise DiagnosticError(message)
    native = status.get("display_backend") == "stock-labwc"
    keyboard: dict[str, object] = {}

    def observe_creators() -> list[tuple[int, int]]:
        """Add source authority only after the unchanged app/init/lifetime gates."""
        _keyboard_require(condition=native)
        raw = _native_keyboard_observation(
            status=status,
            uinput=uinput,
            expected_init=request.get("native_init"),
            expected_binding=_keyboard_binding(
                request["keyboard_source"], request.get("native_init")
            ),
        )
        keyboard["keyboard_source"] = raw
        entries = raw["creators"]
        if not isinstance(entries, list):
            raise DiagnosticError(_KEYBOARD_ERROR)
        pairs: list[tuple[int, int]] = []
        for entry in entries:
            pair = object_value(entry)
            pid, number = pair.get("pid"), pair.get("fd")
            if type(pid) is not int or type(number) is not int:
                raise DiagnosticError(_KEYBOARD_ERROR)
            pairs.append((pid, number))
        return pairs

    shortcut: dict[str, object] = {}
    if native:
        with contextlib.ExitStack() as handles:
            if os.path.lexists(Path(_SHORTCUT_STATE)):
                shortcut = handles.enter_context(
                    _shortcut_snapshot(
                        uid=uid,
                        gid=gid,
                        uinput=uinput,
                        expected_init=request.get("native_init"),
                    )
                )
            credentials, actors = native_application_credentials(
                status=status,
                uid=uid,
                gid=gid,
                uinput=uinput,
                expected_init=request.get("native_init"),
                shortcut=shortcut,
                observe_creators=(
                    observe_creators if "keyboard_source" in request else None
                ),
            )
    else:
        if "keyboard_source" in request:
            _keyboard_require(condition=False)
        credentials, actors = application_credentials(status, uid, gid, uinput)
    legacy_transport: dict[str, object] = {}
    if not native and request.get("transport_diagnostic") is True:
        legacy_transport = legacy_transport_inspection(
            status=status, credentials=credentials, uid=uid, gid=gid
        )
    return {
        "inventory": observed,
        **keyboard,
        **(
            {
                "display_backend": "stock-labwc",
                "native_input": status,
                "shortcut_input": shortcut,
            }
            if native
            else (
                {
                    "display_backend": "xwayland-openbox",
                    "legacy_input": legacy_transport,
                }
                if legacy_transport
                else {}
            )
        ),
        "credentials": credentials,
        "supervisor_pid": status.get("pid"),
        "effective_seccomp": _SECCOMP_FILTER,
        "uinput": [os.major(uinput.st_rdev), os.minor(uinput.st_rdev)],
        "uinput_actors": actors,
        "approved_process_ids": (
            [credential["pid"] for credential in credentials]
            if native
            else status.get("approved_process_ids")
        ),
        "userdata": {
            "link": "/home/retro/userdata",
            "identity": [
                userdata_info.st_dev,
                userdata_info.st_ino,
                userdata_info.st_uid,
            ],
        },
    }


def frontend_ready_flag(path: Path, uid: int) -> list[int] | None:
    """Read ES's stock post-splash readiness flag in the private container.

    Batocera ES 2c29a330e487210a7d51ad2650bb7b280ea44c86 sets this
    after closeSplashScreen, preload, input initialization and goToStart.
    """
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != uid:
        message = "Stock ES ready flag is not an app-owned regular file"
        raise DiagnosticError(message)
    return [info.st_dev, info.st_ino, info.st_uid]


def _frontend_observation(
    desktop: Desktop, directory: Path, handles: contextlib.ExitStack
) -> dict[str, object] | None:
    """Capture only a ready, confined ES window while pinning both live actors.

    Newly opened pidfds transfer to the observer's cleanup stack, including when
    later qualification fails. The display and cleanup stack remain borrowed.
    """
    ready = transport_ready(Path("/run/gow-full-x86-input-transport.json"))
    pid = desktop.active_pid()
    if ready is None or pid is None:
        return None
    approved = ready["approved_process_ids"]
    if not isinstance(approved, list) or pid not in approved:
        message = "Active ES window is not an approved app descendant"
        raise DiagnosticError(message)
    executable = Path(f"/proc/{pid}/exe").resolve().name
    flag = frontend_ready_flag(Path(_FRONTEND_READY_NAME), os.getuid())
    if executable != "emulationstation" or flag is None:
        return None
    try:
        _confined_credentials(
            _proc_fields(Path(f"/proc/{pid}/status")), os.getuid(), os.getgid()
        )
    except DiagnosticError as error:
        message = "Active frontend lost non-root capability-free identity"
        raise DiagnosticError(message) from error
    descriptor = os.pidfd_open(pid)
    handles.callback(os.close, descriptor)
    final = object_value(ready.get("final"))
    final_pid = final.get("source_pid")
    if type(final_pid) is not int or final_pid not in approved:
        message = "Final source process is not an approved app descendant"
        raise DiagnosticError(message)
    final_descriptor = os.pidfd_open(final_pid)
    handles.callback(os.close, final_descriptor)
    if select.select([descriptor, final_descriptor], [], [], 0)[0]:
        message = "Frontend died before readiness capture"
        raise DiagnosticError(message)
    capture = capture_checkpoint(directory / "frontend-ready.png")
    after = transport_ready(Path("/run/gow-full-x86-input-transport.json"))
    if (
        select.select([descriptor, final_descriptor], [], [], 0)[0]
        or desktop.active_pid() != pid
        or frontend_ready_flag(Path(_FRONTEND_READY_NAME), os.getuid()) != flag
        or after is None
        or after.get("final") != ready.get("final")
    ):
        message = "Pinned frontend/transport identity changed during capture"
        raise DiagnosticError(message)
    return {
        "status": "passed",
        "frontend": {
            "pid": pid,
            "executable": executable,
            "active_window": True,
            "completed_initialization": True,
            "ready_flag_identity": flag,
            "pinned_final_source_live": True,
        },
        "transport": ready,
        "captures": [capture],
    }


def _wait_frontend(
    desktop: Desktop,
    directory: Path,
    deadline: float,
    handles: contextlib.ExitStack,
) -> dict[str, object]:
    """Wait for the first lease, then require uninterrupted permission/readiness."""
    armed = False
    while time.monotonic() < deadline:
        try:
            input_permitted()
            armed = True
        except InterruptedError:
            if armed:
                raise
            # Before the first inspection lease this observer remains read-only.
            time.sleep(0.05)
            continue
        observation = _frontend_observation(desktop, directory, handles)
        if observation is not None:
            if os.environ.get("GOW_INTEGRATION_CASE", "").startswith("frontend/"):
                # The collector imports this module's authenticated Desktop.
                # Resolve only after initialization, at genuine ready state.
                from .resolution_contract import collect_resolution_contract  # noqa: PLC0415 - the collector borrows this module's Desktop after initialization.

                observation["resolution_contract"] = collect_resolution_contract(
                    selection=ImageSelection.load(
                        RUNTIME_ROOT / "image-selection.json"
                    ),
                    directory=directory,
                    deadline=deadline,
                )
            return observation
        time.sleep(0.05)
    message = "Normal frontend/ready worker/final source deadline expired"
    raise DiagnosticError(message)


def _failure_capture(directory: Path) -> list[dict[str, object]]:
    """Retain one actual failed-checkpoint capture or an explicit unavailability."""
    try:
        capture = capture_checkpoint(directory / "frontend-failure.png")
    except (OSError, DiagnosticError):
        return [{"status": "unavailable", "checkpoint": "frontend-failure"}]
    return [capture]


def _frontend_startup(directory: Path, timeout: float) -> tuple[Desktop, float]:
    """Validate the app observer, publish startup and transfer its open display."""
    if os.getuid() == 0:
        message = "Frontend observer must use app UID"
        raise DiagnosticError(message)
    _validate_timeout(timeout)
    deadline = time.monotonic() + timeout
    resources.publish_json(
        directory / "startup.json",
        {
            "uid": os.getuid(),
            "gid": os.getgid(),
            "mode": "normal-frontend-observer",
        },
    )
    return Desktop(), deadline


def _observation_error(error: OSError | ValueError | DiagnosticError) -> str:
    """Keep explicit refusal reasons but discard arbitrary private OS/parser text."""
    if isinstance(error, DiagnosticError) or (
        isinstance(error, InterruptedError) and error.errno is None
    ):
        return str(error)
    if isinstance(error, OSError):
        return "Frontend runtime observation unavailable"
    return "Frontend runtime observation malformed"


def observe_frontend(directory: Path, timeout: float) -> int:
    """Observe the ordinary frontend's active ES window and stock ready flag.

    Both the stock post-splash flag and active pinned ES window are required.
    A splash, a process alone or arbitrary pixels cannot pass. The supplied
    directory must already be test-owned. Evidence is published exclusively,
    without replacing prior files. All opened displays/pidfds close on failure.

    Returns:
        Zero only after a qualified capture, otherwise one with failure evidence.

    Raises:
        OSError: If evidence publication or resource cleanup fails.
    """
    result: dict[str, object] = {
        "schema": 1,
        "status": "failed",
        "captures": [],
        "errors": [],
    }
    desktop: Desktop | None = None
    try:
        with contextlib.ExitStack() as handles:
            try:
                desktop, deadline = _frontend_startup(directory, timeout)
                handles.callback(desktop.close)
                result.update(_wait_frontend(desktop, directory, deadline, handles))
            except (OSError, ValueError, DiagnosticError) as error:
                result["errors"] = [_observation_error(error)]
                if desktop is not None:
                    result["captures"] = _failure_capture(directory)
    finally:
        selected_errors = result["errors"]
        lines = (
            [str(value) for value in selected_errors]
            if isinstance(selected_errors, list)
            else []
        )
        publish_selected_log(
            directory, ["normal frontend observation: " + str(result["status"]), *lines]
        )
        resources.publish_json(directory / "frontend-probe.json", result)
    return 0 if result["status"] == "passed" else 1


def _failure_checkpoint(arguments: list[str]) -> dict[str, object]:
    """Retain setup operands and pixels inside the existing capture child's bound."""
    selected = tuple(int(value) for value in arguments[2:5])
    bootstrap = (
        xenia_bootstrap.snapshot(
            (int(arguments[5]), int(arguments[6])),
            owner_pid=os.getppid(),
            directory=Path(arguments[1]).parent,
        )
        if len(arguments) == _BOOTSTRAP_CAPTURE_ARGUMENT_COUNT
        else None
    )
    result: dict[str, object] = {
        "status": "invalid",
        "root_unjoined": True,
        "captures": {},
    }
    desktop = None
    try:
        desktop = Desktop()
        if selected[0]:
            result = capture_failure_pair(
                desktop=desktop,
                path=Path(arguments[1]),
                selected=(selected[0], selected[1], selected[2]),
            )
        else:
            result["captures"] = {"root": desktop.screenshot(Path(arguments[1]))}
    except (OSError, RuntimeError, ValueError) as error:
        result["error"] = {
            "class": type(error).__name__,
            "errno": getattr(error, "errno", None),
        }
    finally:
        if desktop is not None:
            desktop.close()
    if bootstrap is not None:
        result["bootstrap"] = bootstrap
    return result


def main() -> int:
    """Expose bounded inspection or the normal frontend's child observer."""
    arguments = sys.argv[1:]
    if len(arguments) == _CAPTURE_ARGUMENT_COUNT and arguments[0] == "capture":
        desktop = Desktop()
        try:
            json.dump(desktop.screenshot(Path(arguments[1])), sys.stdout)
        finally:
            desktop.close()
        return 0
    if (
        len(arguments)
        in (_FAILURE_CAPTURE_ARGUMENT_COUNT, _BOOTSTRAP_CAPTURE_ARGUMENT_COUNT)
        and arguments[0] == "capture-failure"
    ):
        json.dump(_failure_checkpoint(arguments), sys.stdout)
        return 0
    if arguments == ["inspect"]:
        json.dump(inspect_runtime(object_value(json.load(sys.stdin))), sys.stdout)
        return 0
    if arguments == ["frontend"]:

        def interrupted(signum: int, _frame: object) -> None:
            """Abort observation but retain evidence and owned-resource cleanup."""
            message = "Frontend observer interrupted: " + str(signum)
            raise InterruptedError(message)

        for signum in (signal.SIGALRM, signal.SIGINT, signal.SIGTERM):
            signal.signal(signum, interrupted)
        try:
            timeout = float(os.environ["GOW_NATIVE_FRONTEND_TIMEOUT"])
            _validate_timeout(timeout)
        except (KeyError, ValueError, DiagnosticError) as error:
            message = "Expected a finite positive frontend diagnostic timeout"
            raise DiagnosticError(message) from error
        signal.alarm(int(timeout) + _FRONTEND_ALARM_GRACE)
        return observe_frontend(Path(os.environ["GOW_NATIVE_RESULTS"]), timeout)
    message = "Expected inspect or frontend diagnostic mode"
    raise DiagnosticError(message)


if __name__ == "__main__":
    raise SystemExit(main())
