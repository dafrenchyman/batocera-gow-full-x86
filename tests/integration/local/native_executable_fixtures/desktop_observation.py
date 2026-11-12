"""Exercise real Xlib observations and fatal error policies in an owned child."""

import ctypes as c
import os
import sys
from typing import TYPE_CHECKING, ClassVar
from unittest.mock import patch

from batocera_gow.runtime import native_diagnostics as native

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    # ctypes exposes no public generic pointer annotation.
    from ctypes import _CDataType, _Pointer


# Independent public Xlib ABI, not the implementation's error-event definition.
class Error(c.Structure):
    """Independent public Xlib error ABI, not the implementation definition."""

    _fields_: ClassVar[
        "Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]"
    ] = (
        ("type", c.c_int),
        ("display", c.c_void_p),
        ("resourceid", c.c_ulong),
        ("serial", c.c_ulong),
        ("error_code", c.c_ubyte),
        ("request_code", c.c_ubyte),
        ("minor_code", c.c_ubyte),
    )

    def __init__(self) -> None:
        """Initialize the independently declared ctypes error fields."""
        super().__init__()
        self.type: int = 0
        self.display: int | None = None
        self.resourceid: int = 0
        self.serial: int = 0
        self.error_code: int = 0
        self.request_code: int = 0
        self.minor_code: int = 0


_ERROR_HANDLER = c.CFUNCTYPE(c.c_int, c.c_void_p, c.POINTER(Error))
_AFTER_REQUEST = c.CFUNCTYPE(c.c_int, c.c_void_p)


# Keep ordered real-Xlib scenarios in their owned child.
def main() -> None:  # noqa: C901, PLR0912, PLR0915
    """Run the selected observation against only the supplied private display."""
    x = c.CDLL(sys.argv[1])
    owned_display = sys.argv[2].encode("ascii")
    mode = sys.argv[3]
    x.XOpenDisplay.argtypes = [c.c_char_p]
    x.XOpenDisplay.restype = c.c_void_p
    if mode == "unauthenticated":
        connection = x.XOpenDisplay(owned_display)
        if connection:
            x.XCloseDisplay.argtypes = [c.c_void_p]
            x.XCloseDisplay(connection)
            raise SystemExit(2)
        raise SystemExit(0)

    class Connection:
        """Redirect only the library selection and the owned display target."""

        # Only redirect library selection and the constructor's connection target.
        # Every request, reply, allocation and error still belongs to actual Xlib.
        def __init__(self) -> None:
            """Keep a callable with the Xlib function's mutable ABI metadata."""

            def open_display(ignored: bytes | None) -> int | None:
                del ignored
                connection: int | None = x.XOpenDisplay(owned_display)
                return connection

            self.XOpenDisplay: Callable[[bytes | None], int | None] = open_display

        def __getattr__(self, name: str) -> object:
            """Borrow actual Xlib entry points, not modeled replies."""
            value: object = getattr(x, name)
            return value

    with patch.object(c, "CDLL", return_value=Connection()):
        desktop = native.Desktop()
    d = desktop.display
    assert d is not None
    other: int = x.XOpenDisplay(owned_display)
    assert other
    x.XCreateSimpleWindow.argtypes = [
        c.c_void_p,
        c.c_ulong,
        c.c_int,
        c.c_int,
        c.c_uint,
        c.c_uint,
        c.c_uint,
        c.c_ulong,
        c.c_ulong,
    ]
    x.XCreateSimpleWindow.restype = c.c_ulong
    x.XChangeProperty.argtypes = [
        c.c_void_p,
        c.c_ulong,
        c.c_ulong,
        c.c_ulong,
        c.c_int,
        c.c_int,
        c.c_void_p,
        c.c_int,
    ]
    x.XDeleteProperty.argtypes = [c.c_void_p, c.c_ulong, c.c_ulong]
    x.XDestroyWindow.argtypes = [c.c_void_p, c.c_ulong]
    x.XSync.argtypes = [c.c_void_p, c.c_int]
    x.XNextRequest.argtypes = [c.c_void_p]
    x.XNextRequest.restype = c.c_ulong
    x.XNoOp.argtypes = [c.c_void_p]
    x.XSetErrorHandler.argtypes = [c.c_void_p]
    x.XSetErrorHandler.restype = c.c_void_p
    x.XSetAfterFunction.argtypes = [c.c_void_p, c.c_void_p]
    x.XSetAfterFunction.restype = c.c_void_p

    active = int(x.XInternAtom(d, b"_NET_ACTIVE_WINDOW", 0))
    pid_atom = int(x.XInternAtom(d, b"_NET_WM_PID", 0))
    window = int(x.XCreateSimpleWindow(d, desktop.root, 0, 0, 20, 20, 0, 0, 0))
    second = int(x.XCreateSimpleWindow(d, desktop.root, 0, 0, 20, 20, 0, 0, 0))

    def set_property(
        window_id: int, atom: int, type_id: int, values: list[int], format_: int = 32
    ) -> None:
        """Publish an actual property and complete its requests."""
        data = (c.c_ulong * len(values))(*values)
        x.XChangeProperty(d, window_id, atom, type_id, format_, 0, data, len(values))
        x.XSync(d, 0)

    def get_property(connection: int, window_id: int, atom: int) -> int:
        """Read one actual property and release any Xlib allocation."""
        actual, count, remaining = c.c_ulong(), c.c_ulong(), c.c_ulong()
        format_ = c.c_int()
        data = c.POINTER(c.c_ubyte)()
        try:
            return int(
                x.XGetWindowProperty(
                    connection,
                    window_id,
                    atom,
                    0,
                    1,
                    0,
                    0,
                    c.byref(actual),
                    c.byref(format_),
                    c.byref(count),
                    c.byref(remaining),
                    c.byref(data),
                )
            )
        finally:
            if data:
                x.XFree(data)

    set_property(desktop.root, active, 33, [window])
    set_property(window, pid_atom, 6, [os.getpid()])
    assert desktop.active_pid() == os.getpid()

    try:
        if mode == "destroyed":
            x.XDestroyWindow(d, window)
            x.XSync(d, 0)
            window = 0
            # XGetWindowProperty delivers BadWindow synchronously, not only at XSync.
            assert desktop.active_pid() is None
            assert desktop.active_pid() is None
            set_property(second, pid_atom, 6, [os.getpid()])
            set_property(desktop.root, active, 33, [second])
            assert desktop.active_pid() == os.getpid()
        elif mode == "malformed":
            x.XDeleteProperty(d, window, pid_atom)
            assert desktop.active_pid() is None
            set_property(window, pid_atom, 6, [7], 8)
            assert desktop.active_pid() is None
            set_property(window, pid_atom, 6, [])
            assert desktop.active_pid() is None
            set_property(window, pid_atom, 6, [7, 8])
            assert desktop.active_pid() is None
            set_property(window, pid_atom, 6, [os.getpid()])
            x.XDeleteProperty(d, desktop.root, active)
            assert desktop.active_pid() is None
        elif mode == "render":
            normal = x.XInternAtom(d, b"_NET_WM_WINDOW_TYPE_NORMAL", 0)
            dialog = x.XInternAtom(d, b"_NET_WM_WINDOW_TYPE_DIALOG", 0)
            fullscreen = x.XInternAtom(d, b"_NET_WM_STATE_FULLSCREEN", 0)
            modal = x.XInternAtom(d, b"_NET_WM_STATE_MODAL", 0)
            type_atom = x.XInternAtom(d, b"_NET_WM_WINDOW_TYPE", 0)
            state_atom = x.XInternAtom(d, b"_NET_WM_STATE", 0)
            title_atom = x.XInternAtom(d, b"_NET_WM_NAME", 0)
            utf8 = x.XInternAtom(d, b"UTF8_STRING", 0)
            transient = x.XInternAtom(d, b"WM_TRANSIENT_FOR", 0)

            def title(value: bytes) -> None:
                """Change the real owned window's UTF-8 title."""
                text = c.create_string_buffer(value)
                x.XChangeProperty(d, window, title_atom, utf8, 8, 0, text, len(value))
                x.XSync(d, 0)

            set_property(window, type_atom, 4, [normal])
            set_property(window, state_atom, 4, [fullscreen])
            title(b"Synthetic private game")
            assert desktop.render_window(os.getpid())
            assert not desktop.render_window(os.getpid() + 1)
            title(b"DuckStation ")
            assert not desktop.render_window(os.getpid())
            title(b"Synthetic private game")
            set_property(window, type_atom, 4, [dialog])
            assert not desktop.render_window(os.getpid())
            set_property(window, type_atom, 4, [normal])
            set_property(window, state_atom, 4, [fullscreen, modal])
            assert not desktop.render_window(os.getpid())
            set_property(window, state_atom, 4, [])
            assert not desktop.render_window(os.getpid())
            set_property(window, state_atom, 4, [fullscreen])
            set_property(window, transient, 33, [second])
            assert not desktop.render_window(os.getpid())
            x.XDeleteProperty(d, window, transient)
            assert desktop.render_window(os.getpid())
            title(b"xemu | v0.8.134")
            assert desktop.render_window(os.getpid(), application="xemu")
            assert not desktop.render_window(os.getpid() + 1, application="xemu")
            title(b"Failed to load xemu config file")
            assert not desktop.render_window(os.getpid(), application="xemu")
            title(b"xemu | v0.8.134")
            set_property(window, type_atom, 4, [dialog])
            assert not desktop.render_window(os.getpid(), application="xemu")
            set_property(window, type_atom, 4, [normal])
            set_property(window, state_atom, 4, [fullscreen, modal])
            assert not desktop.render_window(os.getpid(), application="xemu")
            set_property(window, state_atom, 4, [fullscreen])
            # Bounded text reads reject incomplete titles, not their private prefix.
            title(b"x" * 4097)
            assert not desktop.render_window(os.getpid())
            x.XDestroyWindow(d, window)
            x.XSync(d, 0)
            window = 0
            assert not desktop.render_window(os.getpid())
        elif mode == "pending-default":
            # A preceding unrelated error must retain Xlib's fatal default policy.
            x.XDestroyWindow(d, second)
            x.XSync(d, 0)
            stale = second
            second = 0
            x.XDestroyWindow(d, stale)
            desktop.active_pid()
            raise SystemExit(3)
        elif mode == "restored-default":
            x.XDestroyWindow(d, window)
            x.XSync(d, 0)
            stale = window
            window = 0
            assert desktop.active_pid() is None
            get_property(d, stale, pid_atom)
            raise SystemExit(3)
        elif mode == "foreign-default":
            default = x.XSetErrorHandler(None)
            x.XSetErrorHandler(default)
            fired = False

            def foreign_request(display: int) -> int:
                nonlocal fired
                del display
                installed = x.XSetErrorHandler(None)
                x.XSetErrorHandler(installed)
                if not fired and installed != default:
                    fired = True
                    get_property(other, stale, pid_atom)
                return 0

            foreign_callback = _AFTER_REQUEST(foreign_request)
            x.XDestroyWindow(d, second)
            x.XSync(d, 0)
            stale = second
            second = 0
            x.XSetAfterFunction(d, c.cast(foreign_callback, c.c_void_p))
            desktop.cardinal(stale, "_NET_WM_PID")
            raise SystemExit(3)
        elif mode == "foreign-errors":
            events: list[tuple[int, int, int, int, int, int]] = []

            def previous(display: int, event: "_Pointer[Error]") -> int:
                error = event.contents
                events.append(
                    (
                        display,
                        error.resourceid,
                        error.serial,
                        error.error_code,
                        error.request_code,
                        error.minor_code,
                    )
                )
                return 0

            previous_callback = _ERROR_HANDLER(previous)
            old = x.XSetErrorHandler(c.cast(previous_callback, c.c_void_p))
            fired = False

            def during_request(display: int) -> int:
                nonlocal fired
                del display
                # Inject only while a temporary handler is installed. No fake errors.
                installed = x.XSetErrorHandler(c.cast(previous_callback, c.c_void_p))
                x.XSetErrorHandler(installed)
                if (
                    not fired
                    and installed != c.cast(previous_callback, c.c_void_p).value
                ):
                    fired = True
                    serial = x.XNextRequest(d) - 1
                    # Match serial/resource/opcode on a different Display connection.
                    while x.XNextRequest(other) < serial:
                        x.XNoOp(other)
                    assert x.XNextRequest(other) == serial
                    get_property(other, second, pid_atom)
                    # Same display/resource/opcode, different request serial.
                    get_property(d, second, pid_atom)
                    # BadAtom and a different request opcode must also be delegated.
                    get_property(d, desktop.root, 0x7FFFFFFF)
                    x.XDestroyWindow(d, second)
                    x.XSync(d, 0)
                return 0

            during_callback = _AFTER_REQUEST(during_request)
            x.XDestroyWindow(d, second)
            x.XSync(d, 0)
            old_after = x.XSetAfterFunction(d, c.cast(during_callback, c.c_void_p))
            try:
                assert desktop.cardinal(second, "_NET_WM_PID") is None
                assert fired
                assert [(e[3], e[4], e[5]) for e in events] == [
                    (3, 20, 0),
                    (3, 20, 0),
                    (5, 20, 0),
                    (3, 4, 0),
                ]
                assert events[0][0] == other
                assert events[1][0] == d
                assert events[0][2] != events[1][2]
                assert events[0][1] == events[1][1] == second
                # A subsequent real error reaches exactly the previous handler.
                get_property(d, second, pid_atom)
                assert len(events) == 5
                assert desktop.active_pid() == os.getpid()
            finally:
                x.XSetAfterFunction(d, old_after)
                restored = x.XSetErrorHandler(old)
                assert restored == c.cast(previous_callback, c.c_void_p).value
                second = 0
        else:
            raise SystemExit(4)
    finally:
        if window:
            x.XDestroyWindow(d, window)
        if second:
            x.XDestroyWindow(d, second)
        x.XCloseDisplay(other)
        desktop.close()


if __name__ == "__main__":
    main()
