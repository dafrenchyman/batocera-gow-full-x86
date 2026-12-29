"""The owned authenticated X11 receiver window lifetime."""

import ctypes
import time
from collections.abc import Callable
from typing import ClassVar

from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.display.x11_protocol import XWindowAttributes
from batocera_gow.runtime.input.lease import input_permitted

from .evidence import (
    BUTTON_PRESS,
    BUTTON_RELEASE,
    IS_VIEWABLE,
    KEY_PRESS,
    KEY_RELEASE,
    POINTER_MOTION,
    CollectedEvents,
    Event,
    ProbeError,
    require,
)
from .polling import wait_for
from .x11_abi import XAttributes, XEvent


class Receiver:
    """Read only events addressed to this frontend's own X11 window."""

    KEY_NAMES: ClassVar[tuple[str, ...]] = (
        "Control_L",
        "Shift_L",
        "F9",
        "F10",
        "F11",
        "F12",
    )

    def __init__(self, *, desktop: Desktop | None = None) -> None:
        """Own a window, borrowing an authenticated native connection if supplied."""
        self.desktop = desktop
        self.x: ctypes.CDLL = ctypes.CDLL("libX11.so.6")
        signatures = {
            "XOpenDisplay": (ctypes.c_void_p, [ctypes.c_char_p]),
            "XDefaultScreen": (ctypes.c_int, [ctypes.c_void_p]),
            "XRootWindow": (ctypes.c_ulong, [ctypes.c_void_p, ctypes.c_int]),
            "XDisplayWidth": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_int]),
            "XDisplayHeight": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_int]),
            "XCreateSimpleWindow": (
                ctypes.c_ulong,
                [
                    ctypes.c_void_p,
                    ctypes.c_ulong,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_uint,
                    ctypes.c_uint,
                    ctypes.c_uint,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                ],
            ),
            "XChangeWindowAttributes": (
                ctypes.c_int,
                [
                    ctypes.c_void_p,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.POINTER(XAttributes),
                ],
            ),
            "XSelectInput": (
                ctypes.c_int,
                [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_long],
            ),
            "XStoreName": (
                ctypes.c_int,
                [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_char_p],
            ),
            "XMapRaised": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_ulong]),
            "XGetWindowAttributes": (
                ctypes.c_int,
                [
                    ctypes.c_void_p,
                    ctypes.c_ulong,
                    ctypes.POINTER(XWindowAttributes),
                ],
            ),
            "XSetInputFocus": (
                ctypes.c_int,
                [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong],
            ),
            "XGetInputFocus": (
                ctypes.c_int,
                [
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_ulong),
                    ctypes.POINTER(ctypes.c_int),
                ],
            ),
            "XSync": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_int]),
            "XPending": (ctypes.c_int, [ctypes.c_void_p]),
            "XNextEvent": (ctypes.c_int, [ctypes.c_void_p, ctypes.POINTER(XEvent)]),
            "XStringToKeysym": (ctypes.c_ulong, [ctypes.c_char_p]),
            "XKeysymToKeycode": (ctypes.c_ubyte, [ctypes.c_void_p, ctypes.c_ulong]),
            "XQueryKeymap": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_void_p]),
            "XWarpPointer": (
                ctypes.c_int,
                [
                    ctypes.c_void_p,
                    ctypes.c_ulong,
                    ctypes.c_ulong,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_uint,
                    ctypes.c_uint,
                    ctypes.c_int,
                    ctypes.c_int,
                ],
            ),
            "XDestroyWindow": (ctypes.c_int, [ctypes.c_void_p, ctypes.c_ulong]),
            "XCloseDisplay": (ctypes.c_int, [ctypes.c_void_p]),
        }
        for name, (result, args) in signatures.items():
            function = getattr(self.x, name)
            function.restype, function.argtypes = result, args
        opened: object = (
            desktop.display if desktop is not None else self.x.XOpenDisplay(None)
        )
        if not isinstance(opened, int) or not opened:
            message = "authenticated XOpenDisplay failed"
            raise ProbeError(message)
        self.display: int | None = opened
        self.window: int = 0
        self.origin: float = time.monotonic()
        self.unknown: int = 0
        self.names: dict[int, str] = {}
        try:
            for name in self.KEY_NAMES:
                code = int(
                    self.x.XKeysymToKeycode(
                        self.display, self.x.XStringToKeysym(name.encode("ascii"))
                    )
                )
                require(
                    code and code not in self.names, "X keymap lacks distinct " + name
                )
                self.names[code] = name
            screen = self.x.XDefaultScreen(self.display)
            root = self.x.XRootWindow(self.display, screen)
            self.window = int(
                self.x.XCreateSimpleWindow(
                    self.display,
                    root,
                    0,
                    0,
                    self.x.XDisplayWidth(self.display, screen),
                    self.x.XDisplayHeight(self.display, screen),
                    0,
                    0,
                    0,
                )
            )
            require(self.window, "X11 receiver window creation failed")
            attributes = XAttributes()
            attributes.override_redirect = int(desktop is None)
            self.x.XChangeWindowAttributes(
                self.display, self.window, 1 << 9, ctypes.byref(attributes)
            )
            self.x.XStoreName(
                self.display, self.window, b"GoW stock input transport diagnostic"
            )
            self.x.XSelectInput(self.display, self.window, 1 | 2 | 4 | 8 | 64)
            self.x.XMapRaised(self.display, self.window)
            self.x.XSync(self.display, 0)
            if desktop is None:
                self.x.XSetInputFocus(self.display, self.window, 1, 0)
                self.x.XSync(self.display, 0)
                wait_for("receiver focus", self.focused, 3)
            else:
                self._focus_managed()
        except BaseException:
            self.close()
            raise

    def _focus_managed(self) -> None:
        """Acquire managed focus within the original three-second budget."""
        attributes = XWindowAttributes()
        deadline = time.monotonic() + 3
        requested = False

        def ready() -> bool:
            nonlocal requested
            if time.monotonic() >= deadline:
                return False
            if not requested:
                if (
                    not self.x.XGetWindowAttributes(
                        self.display, self.window, ctypes.byref(attributes)
                    )
                    or attributes.map_state != IS_VIEWABLE
                ):
                    return False
                if time.monotonic() >= deadline:
                    return False
                self.x.XSetInputFocus(self.display, self.window, 1, 0)
                self.x.XSync(self.display, 0)
                requested = True
            return self.focused() and time.monotonic() <= deadline

        wait_for("receiver focus", ready, 3)

    def focused(self) -> bool:
        """Check that the actual input focus still belongs to this window."""
        window, revert = ctypes.c_ulong(), ctypes.c_int()
        self.x.XGetInputFocus(self.display, ctypes.byref(window), ctypes.byref(revert))
        return window.value == self.window

    def read(self) -> list[Event]:
        """Drain ordered events, retaining only the diagnostic allowlist."""
        events: list[Event] = []
        while self.x.XPending(self.display):
            event = XEvent()
            self.x.XNextEvent(self.display, ctypes.byref(event))
            if event.type not in (
                KEY_PRESS,
                KEY_RELEASE,
                BUTTON_PRESS,
                BUTTON_RELEASE,
                POINTER_MOTION,
            ):
                continue
            key = event.key
            require(
                key.window == self.window and not key.send_event,
                "receiver got an event outside its owned authenticated window",
            )
            at_us = round((time.monotonic() - self.origin) * 1000000)
            server_time_ms = int(key.time)
            row: Event
            if event.type in (KEY_PRESS, KEY_RELEASE):
                if key.keycode not in self.names:
                    # Do not retain unrelated session keys or their identities.
                    self.unknown += 1
                    continue
                row = {
                    "at_us": at_us,
                    "server_time_ms": server_time_ms,
                    "kind": "key",
                    "key": self.names[key.keycode],
                    "action": "press" if event.type == KEY_PRESS else "release",
                }
            elif event.type in (BUTTON_PRESS, BUTTON_RELEASE):
                if key.keycode != 1:
                    self.unknown += 1
                    continue
                row = {
                    "at_us": at_us,
                    "server_time_ms": server_time_ms,
                    "kind": "button",
                    "button": 1,
                    "action": "press" if event.type == BUTTON_PRESS else "release",
                }
            else:
                row = {
                    "at_us": at_us,
                    "server_time_ms": server_time_ms,
                    "kind": "motion",
                    "x": int(key.x_root),
                    "y": int(key.y_root),
                }
            events.append(row)
        return events

    def collect(self, seconds: float) -> list[Event]:
        """Collect for a bounded interval while checking permission each poll."""
        deadline = time.monotonic() + seconds
        events: list[Event] = []
        while True:
            input_permitted()
            events.extend(self.read())
            if time.monotonic() >= deadline:
                return events
            time.sleep(0.005)

    def until(
        self,
        row: CollectedEvents,
        predicate: Callable[[list[Event]], bool],
        description: str,
        timeout: float = 3,
    ) -> None:
        """Append events until an observable scenario condition is satisfied."""
        deadline = time.monotonic() + timeout
        while True:
            input_permitted()
            row["events"].extend(self.read())
            if predicate(row["events"]):
                return
            if time.monotonic() >= deadline:
                message = "timeout waiting for receiver " + description
                raise ProbeError(message)
            time.sleep(0.005)

    def reset_pointer(self) -> None:
        """Warp and drain before a legacy or combined receiver assertion."""
        self.x.XWarpPointer(self.display, 0, self.window, 0, 0, 0, 0, 200, 200)
        self.x.XSync(self.display, 0)
        self.collect(0.05)

    def held(self) -> list[str]:
        """Read current held state only for the diagnostic key allowlist."""
        bits = ctypes.create_string_buffer(32)
        self.x.XQueryKeymap(self.display, bits)
        return sorted(
            name
            for code, name in self.names.items()
            if bits.raw[code // 8] & (1 << (code % 8))
        )

    def close(self) -> None:
        """Destroy this window and close its display even if destruction fails."""
        display = self.display
        if display is None:
            return
        try:
            if self.window:
                self.x.XDestroyWindow(display, self.window)
        finally:
            if self.desktop is None:
                self.x.XCloseDisplay(display)
            self.display = None
