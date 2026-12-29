"""Validate visuals against a real, explicitly selected X11 screen."""

import ctypes as c
import sys

from batocera_gow.runtime.emulators.duckstation.visual import (
    LiveVisual,
    VisualError,
    VisualInfo,
)


def main() -> None:
    """Accept only visuals belonging to the owned connection screen."""
    # Only bypass EGL initialization, which this X11-only control does not qualify.
    session = object.__new__(LiveVisual)
    session.x = x = c.CDLL(sys.argv[1])
    x.XOpenDisplay.argtypes = [c.c_char_p]
    x.XOpenDisplay.restype = c.c_void_p
    x.XDefaultScreen.argtypes = [c.c_void_p]
    x.XDefaultScreen.restype = c.c_int
    x.XDefaultVisual.argtypes = [c.c_void_p, c.c_int]
    x.XDefaultVisual.restype = c.c_void_p
    x.XVisualIDFromVisual.argtypes = [c.c_void_p]
    x.XVisualIDFromVisual.restype = c.c_ulong
    x.XGetVisualInfo.argtypes = [
        c.c_void_p,
        c.c_long,
        c.POINTER(VisualInfo),
        c.POINTER(c.c_int),
    ]
    x.XGetVisualInfo.restype = c.POINTER(VisualInfo)
    x.XFree.argtypes = [c.c_void_p]
    x.XCloseDisplay.argtypes = [c.c_void_p]
    session.connection = x.XOpenDisplay((sys.argv[2] + ".1").encode())
    assert session.connection
    assert x.XDefaultScreen(session.connection) == 1
    try:
        current = x.XVisualIDFromVisual(x.XDefaultVisual(session.connection, 1))
        foreign = x.XVisualIDFromVisual(x.XDefaultVisual(session.connection, 0))
        assert current != foreign
        session.validate(current)
        for visual in (foreign, 0, 0xFFFFFFFF):
            try:
                session.validate(visual)
            except VisualError:
                pass
            else:
                message = "Foreign or nonexistent screen visual accepted"
                raise RuntimeError(message)
    finally:
        x.XCloseDisplay(session.connection)


if __name__ == "__main__":
    main()
