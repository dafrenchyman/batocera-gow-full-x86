"""Exercise real Xlib observations and fatal error policies in an owned child."""

import ctypes as c
import json
import os
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar
from unittest.mock import patch

from PIL import Image

from batocera_gow.runtime.diagnostics.frontend import capture as native
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError
from batocera_gow.runtime.diagnostics.input.receiver.x11_receiver import Receiver
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.display.x11_protocol import XWindowAttributes
from batocera_gow.runtime.input.admission import object_value
from batocera_gow.runtime.input.process_pins import OwnedProcess
from tests.integration.local.runtime.frontend.desktop_errors import error_observation
from tests.integration.local.runtime.frontend.desktop_windows import window_observation

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from ctypes import _CDataType  # pyright: ignore[reportPrivateUsage]


class MapRequest(c.Structure):
    """Declare the window manager's independent public XMapRequestEvent ABI."""

    _fields_: ClassVar[
        "Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]"
    ] = (
        ("type", c.c_int),
        ("serial", c.c_ulong),
        ("send_event", c.c_int),
        ("display", c.c_void_p),
        ("parent", c.c_ulong),
        ("window", c.c_ulong),
    )


class ManagerEvent(c.Union):
    """Reserve complete XEvent storage for an actual window-manager request."""

    _fields_: ClassVar[
        "Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]"
    ] = (("type", c.c_int), ("map", MapRequest), ("pad", c.c_long * 24))


def root_children(x: c.CDLL, desktop: Desktop) -> tuple[int, ...]:
    """Read real children before closing the borrowed connection."""
    x.XQueryTree.argtypes = [
        c.c_void_p,
        c.c_ulong,
        c.POINTER(c.c_ulong),
        c.POINTER(c.c_ulong),
        c.POINTER(c.POINTER(c.c_ulong)),
        c.POINTER(c.c_uint),
    ]
    root, parent, count = c.c_ulong(), c.c_ulong(), c.c_uint()
    children = c.POINTER(c.c_ulong)()
    try:
        assert x.XQueryTree(
            desktop.display,
            desktop.root,
            c.byref(root),
            c.byref(parent),
            c.byref(children),
            c.byref(count),
        )
        return tuple(children[index] for index in range(count.value))
    finally:
        if children:
            x.XFree(children)


def receiver_client(x: c.CDLL, desktop: Desktop, mode: str) -> None:
    """Exercise the real shared consumer while the external manager owns mapping."""
    before = root_children(x, desktop)
    started = time.monotonic()
    refused = mode == "receiver-refusal-client"
    if refused:
        try:
            receiver = Receiver(desktop=desktop)
        except ProbeError:
            assert 2.9 <= time.monotonic() - started < 4
        else:
            receiver.close()
            message = "An unmapped receiver must refuse within its original budget"
            raise AssertionError(message)
    else:
        receiver = Receiver(
            desktop=None if mode == "receiver-legacy-client" else desktop
        )
        try:
            assert receiver.focused()
            assert receiver.read() == []
        finally:
            receiver.close()
    x.XSync(desktop.display, 0)
    assert root_children(x, desktop) == before
    observed = {
        "focused": not refused,
        "refused": refused,
        "window_cleanup": True,
        "borrowed_display": True,
    }
    sys.stdout.write(json.dumps(observed) + "\n")


def map_request(x: c.CDLL, connection: int) -> int:
    """Receive the manager's real request within one finite acquisition budget."""
    deadline = time.monotonic() + 5
    event = ManagerEvent()
    while True:
        remaining = deadline - time.monotonic()
        assert remaining > 0, "Receiver did not request an owned managed window"
        if not x.XPending(connection):
            assert select.select([x.XConnectionNumber(connection)], [], [], remaining)[
                0
            ]
        x.XNextEvent(connection, c.byref(event))
        if event.type == 20:
            return int(event.map.window)


def managed_receiver(x: c.CDLL, desktop: Desktop, connection: int, mode: str) -> None:
    """Withhold a genuine MapRequest until premature readiness or exit is excluded."""
    x.XSelectInput.argtypes = [c.c_void_p, c.c_ulong, c.c_long]
    x.XConnectionNumber.argtypes = [c.c_void_p]
    x.XPending.argtypes = [c.c_void_p]
    x.XNextEvent.argtypes = [c.c_void_p, c.POINTER(ManagerEvent)]
    x.XMapWindow.argtypes = [c.c_void_p, c.c_ulong]
    x.XSelectInput(connection, desktop.root, 1 << 20)
    x.XSync(connection, 0)
    client_mode = {
        "receiver-managed": "receiver-client",
        "receiver-unviewable": "receiver-refusal-client",
        "receiver-legacy": "receiver-legacy-client",
    }[mode]
    child = subprocess.Popen(  # noqa: S603 - Only this owned fixture is executed.
        [
            sys.executable,
            "-m",
            "tests.integration.local.runtime.frontend.desktop_observation",
            *sys.argv[1:3],
            client_mode,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        if mode != "receiver-legacy":
            window = map_request(x, connection)
            if mode == "receiver-managed":
                assert child.stdout is not None
                # Observe no ready record or fatal EOF while the WM holds mapping.
                # This external gate does not change the consumer's deadline.
                if select.select([child.stdout], [], [], 0.2)[0]:
                    output, errors = child.communicate(timeout=2)
                    message = (
                        f"Unmapped receiver returned {child.returncode}: "
                        f"{output}\n{errors}"
                    )
                    raise AssertionError(message)
                x.XMapWindow(connection, window)
                x.XSync(connection, 0)
        output, errors = child.communicate(timeout=5)
        assert child.returncode == 0, errors
        assert json.loads(output) == {
            "focused": mode != "receiver-unviewable",
            "refused": mode == "receiver-unviewable",
            "window_cleanup": True,
            "borrowed_display": True,
        }
        assert not x.XPending(connection), "Unexpected legacy WM dependency"
        sys.stdout.write(output)
    finally:
        if child.poll() is None:
            child.terminate()
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=2)
        if child.stdout is not None:
            child.stdout.close()
        if child.stderr is not None:
            child.stderr.close()


def failure_pair_images(path: Path, mode: str, result: dict[str, object]) -> None:
    """Check actual retained private pixels separately from lifecycle ownership."""
    if mode in ("failure-pair", "failure-bootstrap"):
        for name in ("emulator-failure.png", "emulator-failure-selected.png"):
            with Image.open(path.with_name(name)) as image:
                colors = image.convert("RGB").getcolors(maxcolors=16)
                assert image.size == (64, 64)
                assert colors
                assert len(colors) == 2
            assert path.with_name(name).stat().st_mode & 0o777 == 0o600
    elif mode == "failure-pair-loss":
        assert path.is_file()
        assert not path.with_name("emulator-failure-selected.png").exists()
        assert result["x_errors"]
    else:
        assert path.is_file()
        assert not path.with_name("emulator-failure-selected.png").exists()
        assert result["root_unjoined"] is True


def bootstrap_checkpoint(
    path: Path, selected: tuple[int, int, int]
) -> dict[str, object]:
    """Exercise the actual capture child with an owned original-launcher tree."""
    root = Path(__file__).resolve().parents[5]
    helper = (
        root
        / "tests/integration/local/runtime/diagnostics/emulators/xenia"
        / "executable_fixtures/bootstrap_process.py"
    )
    child = subprocess.Popen(  # noqa: S603 - Maintained inert owned launcher fixture.
        [sys.executable, "-S", str(helper), "normal", "private-bootstrap-title"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        assert child.stdout is not None
        descendant = int(child.stdout.readline())
        process = OwnedProcess(child.pid)
        try:
            with patch.object(native, "RUNTIME_ROOT", root / "build-assets/runtime"):
                result = native.capture_checkpoint(
                    path=path, selected=selected, launcher=(process.pid, process.start)
                )
            bootstrap = object_value(result["bootstrap"])
            assert bootstrap["tree_status"] == "complete"
            actors = bootstrap["actors"]
            assert isinstance(actors, list)
            assert {object_value(row)["pid"] for row in actors} == {
                child.pid,
                descendant,
            }
            assert "private-bootstrap-title" not in json.dumps(bootstrap)
            result["fixture_interpreter"] = list(sys.version_info[:3])
            result["fixture_module"] = str(Path(native.__file__).resolve())
            return result
        finally:
            process.close()
    finally:
        if child.stdin is not None:
            child.stdin.close()
        assert child.wait(timeout=3) == 0
        if child.stdout is not None:
            child.stdout.close()


def failure_pair(x: c.CDLL, desktop: Desktop, window: int, mode: str) -> bool:
    """Exercise actual paired pixels and mid-request loss, not native gameplay."""
    x.XResizeWindow.argtypes = [c.c_void_p, c.c_ulong, c.c_uint, c.c_uint]
    x.XResizeWindow(desktop.display, window, 64, 64)
    x.XMapWindow(desktop.display, window)
    x.XSetInputFocus(desktop.display, window, 1, 0)
    x.XCreateGC.argtypes = [c.c_void_p, c.c_ulong, c.c_ulong, c.c_void_p]
    x.XCreateGC.restype = c.c_void_p
    x.XSetForeground.argtypes = [c.c_void_p, c.c_void_p, c.c_ulong]
    x.XFillRectangle.argtypes = [
        c.c_void_p,
        c.c_ulong,
        c.c_void_p,
        c.c_int,
        c.c_int,
        c.c_uint,
        c.c_uint,
    ]
    x.XFreeGC.argtypes = [c.c_void_p, c.c_void_p]
    gc = x.XCreateGC(desktop.display, window, 0, None)
    try:
        x.XSetForeground(desktop.display, gc, 0x00FF00)
        x.XFillRectangle(desktop.display, window, gc, 0, 0, 32, 64)
    finally:
        x.XFreeGC(desktop.display, gc)
    x.XSync(desktop.display, 0)
    destroyed = False
    operation = "XGetWindowAttributes"
    original = getattr(x, operation)
    original.argtypes = [c.c_void_p, c.c_ulong, c.POINTER(XWindowAttributes)]
    original.restype = c.c_int

    def lose_window(*arguments: object) -> int:
        nonlocal destroyed
        x.XDestroyWindow(desktop.display, window)
        destroyed = True
        return int(original(*arguments))

    if mode == "failure-pair-loss":
        setattr(x, operation, lose_window)
    process = OwnedProcess(os.getpid())
    try:
        start = process.start + (
            1 if mode in ("failure-pair-stale", "failure-bootstrap-stale") else 0
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "emulator-failure.png"
            if mode.startswith("failure-bootstrap"):
                result = bootstrap_checkpoint(path, (process.pid, start, window))
            else:
                result = native.capture_failure_pair(
                    desktop=desktop, path=path, selected=(process.pid, start, window)
                )
            expected = {
                "failure-pair": "complete",
                "failure-pair-loss": "partial",
                "failure-pair-stale": "partial",
                "failure-bootstrap": "complete",
                "failure-bootstrap-stale": "partial",
            }[mode]
            assert result["status"] == expected
            assert process.valid()
            failure_pair_images(path, mode, result)
            assert desktop.dimensions() == (64, 64)
            sys.stdout.write(json.dumps(result) + "\n")
    finally:
        process.close()
        if mode == "failure-pair-loss":
            setattr(x, operation, original)
    return destroyed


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
        desktop = Desktop()
    d = desktop.display
    assert d is not None
    if mode in ("geometry-close-before-loss", "geometry-close-after-loss"):
        assert desktop.dimensions() == (64, 64)
        if mode == "geometry-close-before-loss":
            desktop.close()
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        assert sys.stdin.readline() == "close\n"
        try:
            if mode == "geometry-close-after-loss":
                desktop.close()
        finally:
            sys.stdout.write("python-finally\n")
            sys.stdout.flush()
        sys.stdout.write("published\n")
        sys.stdout.flush()
        return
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
    x.XMapWindow.argtypes = [c.c_void_p, c.c_ulong]
    x.XSetInputFocus.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_ulong]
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

    def retain_windows(current_window: int, current_second: int) -> None:
        """Keep the CLI cleanup handles current even when a scenario raises."""
        nonlocal window, second
        window, second = current_window, current_second

    try:
        if mode in {
            "failure-pair",
            "failure-pair-loss",
            "failure-pair-stale",
            "failure-bootstrap",
            "failure-bootstrap-stale",
        }:
            if failure_pair(x, desktop, window, mode):
                window = 0
        elif mode in {
            "receiver-client",
            "receiver-refusal-client",
            "receiver-legacy-client",
        }:
            with patch.object(c, "CDLL", return_value=Connection()):
                receiver_client(x, desktop, mode)
        elif mode in {
            "receiver-managed",
            "receiver-unviewable",
            "receiver-legacy",
        }:
            managed_receiver(x, desktop, other, mode)
        elif mode in {
            "native-listener",
            "native-pointer-target",
            "destroyed",
            "malformed",
            "menu-window",
            "render",
        }:
            window, second = window_observation(
                x=x,
                desktop=desktop,
                mode=mode,
                window=window,
                second=second,
                pid_atom=pid_atom,
                set_property=set_property,
                connection_factory=Connection,
                active=active,
                retain_windows=retain_windows,
            )
        elif mode in {
            "pending-default",
            "restored-default",
            "foreign-default",
            "foreign-errors",
        }:
            window, second = error_observation(
                x=x,
                desktop=desktop,
                other=other,
                mode=mode,
                window=window,
                second=second,
                pid_atom=pid_atom,
                get_property=get_property,
                retain_windows=retain_windows,
            )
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
