"""Exercise Xlib error-handler delegation against real owned connections."""

import ctypes as c
import os
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from ctypes import _CDataType, _Pointer  # pyright: ignore[reportPrivateUsage]

    from batocera_gow.runtime.display.x11 import Desktop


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


def error_observation(  # noqa: C901, PLR0913, PLR0915 - explicit borrowed Xlib handles retain each original error-policy scenario in one callback scope.
    *,
    x: c.CDLL,
    desktop: "Desktop",
    other: int,
    mode: str,
    window: int,
    second: int,
    pid_atom: int,
    retain_windows: "Callable[[int, int], None]",
    get_property: "Callable[[int, int, int], int]",
) -> tuple[int, int]:
    """Retain real serial, connection and callback matching during Xlib errors."""
    d = desktop.display
    assert d is not None
    if mode == "pending-default":
        # A preceding unrelated error must retain Xlib's fatal default policy.
        x.XDestroyWindow(d, second)
        x.XSync(d, 0)
        stale = second
        second = 0
        retain_windows(window, second)
        x.XDestroyWindow(d, stale)
        desktop.active_pid()
        raise SystemExit(3)
    if mode == "restored-default":
        x.XDestroyWindow(d, window)
        x.XSync(d, 0)
        stale = window
        window = 0
        retain_windows(window, second)
        assert desktop.active_pid() is None
        get_property(d, stale, pid_atom)
        raise SystemExit(3)
    if mode == "foreign-default":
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
        retain_windows(window, second)
        x.XSetAfterFunction(d, c.cast(foreign_callback, c.c_void_p))
        desktop.cardinal(stale, "_NET_WM_PID")
        raise SystemExit(3)
    if mode == "foreign-errors":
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
            if not fired and installed != c.cast(previous_callback, c.c_void_p).value:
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
            retain_windows(window, second)
    return window, second
