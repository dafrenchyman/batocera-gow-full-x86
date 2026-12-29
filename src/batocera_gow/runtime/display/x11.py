"""Authenticated X11 connections, serialized properties and bounded pointer queries."""

import ctypes
import math
import os
import re
import socket
import struct
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import proc_fields

from .x11_protocol import X_ERROR_HANDLER, XErrorEvent, XImage

if TYPE_CHECKING:
    from collections.abc import Callable

    # ctypes exposes no public generic pointer annotation for its ABI pointers.
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]

    _XErrorCallback = Callable[[int, _Pointer["XErrorEvent"]], int]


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
_ZPIXMAP = 2
_RGB_MASKS = (0xFF0000, 0xFF00, 0xFF)
_X11_SETUP = struct.Struct("<BxHHH")
_X11_POINTER_REPLY = struct.Struct("<BBHIII16x")
_X11_QUERY_POINTER = 38

# XSetErrorHandler is process-global, not per Desktop or Display. Serialize our
# temporary scopes; unrelated Xlib users still receive their previous handler.
X11_ERROR_LOCK = threading.Lock()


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
_X11_PROPERTY_ERROR = X_ERROR_HANDLER(_property_error)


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
        fields = proc_fields(Path(f"/proc/{compositor.pid}/status"))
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
        with X11_ERROR_LOCK:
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
                request.previous = X_ERROR_HANDLER(previous_address)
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
