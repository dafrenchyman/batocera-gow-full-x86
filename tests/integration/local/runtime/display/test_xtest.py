"""Exercise XTEST injection through independent typed library callbacks."""

import ctypes
import ctypes.util
import os
from functools import partial
from typing import TYPE_CHECKING

import pytest

import batocera_gow.runtime.input.xtest as input_xtest

if TYPE_CHECKING:
    from _ctypes import CFuncPtr as _CFuncPtr
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]


class XTestLibrary(ctypes.CDLL):
    """Provide typed C callbacks with independently configurable server limits."""

    # CDLL initialization loads a library; this fixture supplies only local callbacks.
    def __init__(self) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Expose no real shared library or desktop connection."""
        self.version: tuple[int, int] = (2, 1)
        self.bounds: tuple[int, int] = (8, 255)
        self.available: bool = True
        self.opened: bool = True
        self.accept: bool = True
        self.authorities: list[str | None] = []
        self.events: list[tuple[str, int, int]] = []
        self.closes: int = 0
        self.XOpenDisplay: _CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.c_char_p
        )(self.open)
        self.XCloseDisplay: _CFuncPtr = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)(
            self.close
        )
        integer_pointer = ctypes.POINTER(ctypes.c_int)
        self.XDisplayKeycodes: _CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_void_p, integer_pointer, integer_pointer
        )(self.keycodes)
        self.XFlush: _CFuncPtr = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)(
            self.flush
        )
        self.XTestQueryExtension: _CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_int,
            ctypes.c_void_p,
            integer_pointer,
            integer_pointer,
            integer_pointer,
            integer_pointer,
        )(self.query)
        self.XTestFakeKeyEvent: _CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong
        )(self.key)
        self.XTestFakeButtonEvent: _CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong
        )(self.button)
        self.XTestFakeRelativeMotionEvent: _CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_ulong
        )(self.motion)

    def open(self, display: bytes) -> int | None:
        """Sample the temporary authentication environment at connection time."""
        del display
        self.authorities.append(os.environ.get("XAUTHORITY"))
        return 123 if self.opened else None

    def close(self, display: int) -> int:
        """Count connection release without resetting desktop state."""
        del display
        self.closes += 1
        return 0

    def keycodes(
        self,
        display: int,
        minimum: "_Pointer[ctypes.c_int]",
        maximum: "_Pointer[ctypes.c_int]",
    ) -> int:
        """Return external server limits through real C pointer arguments."""
        del display
        minimum[0], maximum[0] = self.bounds
        return 0

    def query(
        self,
        display: int,
        event: "_Pointer[ctypes.c_int]",
        error: "_Pointer[ctypes.c_int]",
        major: "_Pointer[ctypes.c_int]",
        minor: "_Pointer[ctypes.c_int]",
    ) -> int:
        """Publish the configured extension version through its ABI."""
        del display, event, error
        major[0], minor[0] = self.version
        return int(self.available)

    def key(self, display: int, code: int, pressed: int, delay: int) -> int:
        """Retain the effective desktop keycode, not the Linux source code."""
        del display, delay
        self.events.append(("key", code, pressed))
        return int(self.accept)

    def button(self, display: int, code: int, pressed: int, delay: int) -> int:
        """Retain an X pointer-button edge."""
        del display, delay
        self.events.append(("button", code, pressed))
        return int(self.accept)

    def motion(self, display: int, dx: int, dy: int, delay: int) -> int:
        """Retain signed pointer movement after wire-boundary validation."""
        del display, delay
        self.events.append(("motion", dx, dy))
        return int(self.accept)

    def flush(self, display: int) -> int:
        """Return zero, which XFlush does not define as failure."""
        del display
        self.events.append(("flush", 0, 0))
        return 0


@pytest.fixture
def xtest_library(monkeypatch: pytest.MonkeyPatch) -> XTestLibrary:
    """Replace only native library loading with typed C ABI responses."""
    library = XTestLibrary()

    def load(name: str) -> ctypes.CDLL:
        del name
        return library

    monkeypatch.setattr(ctypes.util, "find_library", lambda name: "fixture-" + name)
    monkeypatch.setattr(ctypes, "CDLL", load)
    return library


@pytest.mark.parametrize("previous", [None, "/caller/authority"])
def test_xtest_authentication_is_scoped_and_connection_ownership_is_local(
    xtest_library: XTestLibrary,
    monkeypatch: pytest.MonkeyPatch,
    previous: str | None,
) -> None:
    """Restore caller authentication and reject use after one owned close."""
    if previous is None:
        monkeypatch.delenv("XAUTHORITY", raising=False)
    else:
        monkeypatch.setenv("XAUTHORITY", previous)
    sink = input_xtest.XTestSink(":fixture", "/owned/authority")
    try:
        assert xtest_library.authorities == ["/owned/authority"]
        assert os.environ.get("XAUTHORITY") == previous
        sink.key(30, pressed=True)
        sink.button(3, pressed=True)
        sink.motion(-32768, 32767)
        sink.flush()
        assert xtest_library.events == [
            ("key", 38, 1),
            ("button", 3, 1),
            ("motion", -32768, 32767),
            ("flush", 0, 0),
        ]
    finally:
        sink.close()
    sink.close()
    assert xtest_library.closes == 1
    with pytest.raises(RuntimeError, match="sink is closed"):
        sink.flush()


@pytest.mark.parametrize(
    ("fault", "reason", "closes"),
    [
        ("open", "cannot open authenticated", 0),
        ("missing-extension", "does not support XTEST", 1),
        ("old-version", "2.1 or newer", 1),
        ("invalid-bounds", "invalid keycode bounds", 1),
    ],
)
def test_xtest_partial_setup_releases_only_an_acquired_connection(
    xtest_library: XTestLibrary,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    reason: str,
    closes: int,
) -> None:
    """An unusable external server cannot leak a connection or authentication."""
    monkeypatch.setenv("XAUTHORITY", "/caller/cookie")
    if fault == "open":
        xtest_library.opened = False
    elif fault == "missing-extension":
        xtest_library.available = False
    elif fault == "old-version":
        xtest_library.version = (2, 0)
    else:
        xtest_library.bounds = (7, 256)
    with pytest.raises(RuntimeError, match=reason):
        input_xtest.XTestSink(":fixture", "/owned/cookie")
    assert xtest_library.closes == closes
    assert os.environ["XAUTHORITY"] == "/caller/cookie"
    assert xtest_library.events == []


@pytest.mark.parametrize(
    "operation", ["key-range", "key-bool", "button-bool", "motion-range"]
)
def test_xtest_invalid_input_never_reaches_the_desktop(
    xtest_library: XTestLibrary, operation: str
) -> None:
    """Validate server bounds and event integers before emitting any edge."""
    xtest_library.bounds = (20, 100)
    sink = input_xtest.XTestSink(":fixture", "/owned/cookie")
    try:
        actions = {
            "key-range": (
                partial(sink.key, linux_code=1, pressed=True),
                "Linux key 1 is outside this X display's keycode bounds",
            ),
            "key-bool": (
                partial(sink.key, linux_code=True, pressed=True),
                r"Linux key code must be an integer in 1\.\.247: True",
            ),
            "button-bool": (
                partial(sink.button, x_button=True, pressed=True),
                r"X button must be an integer in 1\.\.255: True",
            ),
            "motion-range": (
                partial(sink.motion, 32768, 0),
                r"relative X motion must be an integer in -32768\.\.32767: 32768",
            ),
        }
        action, reason = actions[operation]
        with pytest.raises(ValueError, match=reason):
            action()
        assert xtest_library.events == []
    finally:
        sink.close()


@pytest.mark.parametrize("operation", ["key", "button", "motion"])
def test_xtest_server_rejection_is_actionable_without_closing_borrowed_state(
    xtest_library: XTestLibrary, operation: str
) -> None:
    """Report failed injection rather than silently accepting a dropped event."""
    sink = input_xtest.XTestSink(":fixture", "/owned/cookie")
    xtest_library.accept = False
    try:
        actions = {
            "key": partial(sink.key, 30, pressed=True),
            "button": partial(sink.button, 1, pressed=True),
            "motion": partial(sink.motion, 1, -1),
        }
        action = actions[operation]
        with pytest.raises(RuntimeError, match="XTEST rejected"):
            action()
        assert xtest_library.closes == 0
    finally:
        sink.close()
