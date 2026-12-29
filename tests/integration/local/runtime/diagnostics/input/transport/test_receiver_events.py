"""Observe authenticated X11 event filtering without a display connection."""

import ctypes
import time
from collections import deque
from typing import TYPE_CHECKING

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
    x11_abi,
    x11_receiver,
)

if TYPE_CHECKING:
    # ctypes has no public generic annotation for the pointers its callbacks use.
    from _ctypes import CFuncPtr as _CFuncPtr
    from collections.abc import Callable
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]

    from batocera_gow.runtime.display.x11 import Desktop


class EventLibrary(ctypes.CDLL):
    """Deliver typed XEvent buffers at the receiver's external queue boundary."""

    # CDLL initialization loads a library; this fixture supplies local event callbacks.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, events: list[x11_abi.XEvent]
    ) -> None:
        """Retain a finite independent sequence of server observations."""
        self.events: deque[x11_abi.XEvent] = deque(events)
        self.closes: int = 0
        self.destroy_failure: bool = False
        self.XPending: Callable[[int], int] = self.pending
        self.XNextEvent: _CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(x11_abi.XEvent)
        )(self.next_event)
        self.XDestroyWindow: Callable[[int, int], int] = self.destroy
        self.XCloseDisplay: Callable[[int], int] = self.close_display

    def pending(self, display: int) -> int:
        """Report whether another external event is queued."""
        del display
        return len(self.events)

    def next_event(self, display: int, destination: "_Pointer[x11_abi.XEvent]") -> int:
        """Copy one external event into the consumer's actual native buffer."""
        del display
        destination[0] = self.events.popleft()
        return 0

    def destroy(self, display: int, window: int) -> int:
        """Optionally fail window release before display cleanup."""
        del display, window
        if self.destroy_failure:
            message = "window teardown failed"
            raise OSError(message)
        return 0

    def close_display(self, display: int) -> int:
        """Count owned display releases."""
        del display
        self.closes += 1
        return 0


class EventReceiver(x11_receiver.Receiver):
    """Retain production event filtering and lifetime with no native connection."""

    # Receiver initialization opens X11 and creates a real window.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, library: EventLibrary
    ) -> None:
        """Own a synthetic window and diagnostic key allowlist."""
        self.x: ctypes.CDLL = library
        self.desktop: Desktop | None = None
        self.display: int | None = 123
        self.window: int = 456
        self.names: dict[int, str] = {38: "Control_L", 96: "F12"}
        self.origin: float = time.monotonic()
        self.unknown: int = 0


def server_event(
    kind: int, code: int = 0, *, window: int = 456, synthetic: bool = False
) -> x11_abi.XEvent:
    """Build external server data independently of receiver output dictionaries."""
    event = x11_abi.XEvent()
    event.type = kind
    event.key.window = window
    event.key.send_event = int(synthetic)
    event.key.keycode = code
    event.key.time = 1234
    event.key.x_root = -12
    event.key.y_root = 34
    return event


def test_receiver_discards_private_keys_but_counts_unexpected_shortcut_events() -> None:
    """Keep ordered allowlisted output while retaining no unrelated key identity."""
    library = EventLibrary(
        [
            server_event(12),
            server_event(2, 38),
            server_event(2, 65),
            server_event(4, 2),
            server_event(4, 1),
            server_event(6),
            server_event(3, 38),
            server_event(5, 1),
        ]
    )
    receiver = EventReceiver(library)
    try:
        rows = receiver.read()
        assert evidence.keys(rows) == [
            ["Control_L", "press"],
            ["Control_L", "release"],
        ]
        assert evidence.buttons(rows) == [[1, "press"], [1, "release"]]
        assert [(row["x"], row["y"]) for row in rows if row["kind"] == "motion"] == [
            (-12, 34)
        ]
        assert receiver.unknown == 2
        assert len(rows) == 5
        assert all(row["server_time_ms"] == 1234 for row in rows)
        assert receiver.read() == []
        assert all("keycode" not in row for row in rows)
    finally:
        receiver.close()
    receiver.close()
    assert library.closes == 1


@pytest.mark.parametrize("fault", ["foreign-window", "synthetic"])
def test_receiver_refuses_events_not_from_its_authenticated_owned_window(
    fault: str,
) -> None:
    """Neither SendEvent spoofing nor a foreign window qualifies as input."""
    library = EventLibrary(
        [
            server_event(
                2,
                38,
                window=999 if fault == "foreign-window" else 456,
                synthetic=fault == "synthetic",
            )
        ]
    )
    receiver = EventReceiver(library)
    try:
        with pytest.raises(evidence.ProbeError, match="owned authenticated window"):
            receiver.read()
    finally:
        receiver.close()
    assert library.closes == 1


def test_receiver_destroy_failure_still_closes_connection_once() -> None:
    """Release display ownership even when its window cannot be destroyed."""
    library = EventLibrary([])
    library.destroy_failure = True
    receiver = EventReceiver(library)
    with pytest.raises(OSError, match="window teardown failed"):
        receiver.close()
    receiver.close()
    assert library.closes == 1
    assert receiver.display is None
