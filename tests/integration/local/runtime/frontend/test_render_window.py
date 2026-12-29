"""Exercise render-window admission over explicit external properties."""

import ctypes
from typing import TYPE_CHECKING

import pytest

from batocera_gow.runtime.display import x11

if TYPE_CHECKING:
    from collections.abc import Callable


class AtomLibrary(ctypes.CDLL):
    """Supply known atom identities without loading an X11 shared library."""

    # CDLL initialization loads a library; atom identities here are local constants.
    def __init__(self) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Keep distinct normal, fullscreen and modal atoms."""
        self.XInternAtom: Callable[[int, bytes, int], int] = self.atom

    def atom(self, display: int, name: bytes, only_existing: int) -> int:
        """Resolve fixture properties using independently chosen server identities."""
        del display, only_existing
        return {
            b"_NET_WM_WINDOW_TYPE_NORMAL": 11,
            b"_NET_WM_STATE_FULLSCREEN": 12,
            b"_NET_WM_STATE_MODAL": 13,
        }[name]


class PropertyDesktop(x11.Desktop):
    """Retain production render qualification over explicit external properties."""

    # Desktop initialization connects to X11; this fixture supplies local properties.
    def __init__(self) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Start with a nonmodal fullscreen game window owned by PID 1234."""
        self.x: ctypes.CDLL = AtomLibrary()
        self.display: int | None = 123
        self.root: int = 1
        self.properties: dict[tuple[int, str], bytes | tuple[int, ...] | None] = {
            (1, "_NET_ACTIVE_WINDOW"): (2,),
            (2, "_NET_WM_PID"): (1234,),
            (2, "_NET_WM_WINDOW_TYPE"): (11,),
            (2, "_NET_WM_STATE"): (12,),
            (2, "_NET_WM_NAME"): b"private selected game title",
        }
        self.lose_focus: bool = False
        self.active_reads: int = 0

    def property_value(
        self, window: int, name: str, *, length: int = 1
    ) -> bytes | tuple[int, ...] | None:
        """Sample external properties, including a focus change during inspection."""
        del length
        if name == "_NET_ACTIVE_WINDOW":
            self.active_reads += 1
            if self.lose_focus and self.active_reads > 1:
                return (99,)
        return self.properties.get((window, name))


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "pid",
        "type",
        "windowed",
        "modal",
        "transient",
        "startup-title",
        "empty-title",
        "focus",
    ],
)
def test_render_qualification_requires_stable_owned_fullscreen_game_window(
    fault: str,
) -> None:
    """A title, active process or fullscreen property alone cannot qualify output."""
    desktop = PropertyDesktop()
    changes: dict[str, tuple[str, bytes | tuple[int, ...] | None]] = {
        "pid": ("_NET_WM_PID", (999,)),
        "type": ("_NET_WM_WINDOW_TYPE", (11, 14)),
        "windowed": ("_NET_WM_STATE", ()),
        "modal": ("_NET_WM_STATE", (12, 13)),
        "transient": ("WM_TRANSIENT_FOR", (99,)),
        "startup-title": ("_NET_WM_NAME", b"DuckStation setup"),
        "empty-title": ("_NET_WM_NAME", b"  "),
    }
    if fault in changes:
        name, value = changes[fault]
        desktop.properties[(2, name)] = value
    desktop.lose_focus = fault == "focus"
    assert desktop.render_window(1234) is (fault == "none")


@pytest.mark.parametrize(
    ("version", "title", "expected"),
    [
        ("0.8.134", b"xemu | v0.8.134", True),
        ("0.8.136", b"xemu | v0.8.136", True),
        ("0.8.136", b"xemu | v0.8.134", False),
        ("0.8.134", b"xemu | v0.8.136", False),
        (None, b"xemu | v0.8.136", False),
        ("0.8.136", b"xemu", False),
        ("0.8.136", b"private game title", False),
    ],
)
def test_xemu_window_requires_the_observed_backend_version(
    version: str | None, title: bytes, *, expected: bool
) -> None:
    """A stale or missing metadata version cannot authenticate a render title."""
    desktop = PropertyDesktop()
    desktop.properties[(2, "_NET_WM_NAME")] = title
    assert desktop.active_pid() == 1234
    assert (
        desktop.render_window(pid=1234, application="xemu", xemu_version=version)
        is expected
    )
