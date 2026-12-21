"""Exercise real Xlib observations and fatal error policies in an owned child."""

import ctypes as c
import json
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar
from unittest.mock import patch

from PIL import Image

from batocera_gow.runtime import native_diagnostics as native
from batocera_gow.runtime.diagnostics import transport_probe as transport
from batocera_gow.runtime.input_transport import OwnedProcess

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    # ctypes has no public aliases for its inherited field and pointer types.
    from ctypes import _CDataType, _Pointer  # pyright: ignore[reportPrivateUsage]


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


def root_children(x: c.CDLL, desktop: native.Desktop) -> tuple[int, ...]:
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


def receiver_client(x: c.CDLL, desktop: native.Desktop, mode: str) -> None:
    """Exercise the real shared consumer while the external manager owns mapping."""
    before = root_children(x, desktop)
    started = time.monotonic()
    refused = mode == "receiver-refusal-client"
    if refused:
        try:
            receiver = transport.Receiver(desktop=desktop)
        except transport.ProbeError:
            assert 2.9 <= time.monotonic() - started < 4
        else:
            receiver.close()
            message = "An unmapped receiver must refuse within its original budget"
            raise AssertionError(message)
    else:
        receiver = transport.Receiver(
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


def managed_receiver(
    x: c.CDLL, desktop: native.Desktop, connection: int, mode: str
) -> None:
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
        [sys.executable, __file__, *sys.argv[1:3], client_mode],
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
    root = Path(__file__).resolve().parents[4]
    helper = (
        root / "tests/integration/local/emulator_probe_helpers/bootstrap_process.py"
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
            bootstrap = native.object_value(result["bootstrap"])
            assert bootstrap["tree_status"] == "complete"
            actors = bootstrap["actors"]
            assert isinstance(actors, list)
            assert {native.object_value(row)["pid"] for row in actors} == {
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


def failure_pair(x: c.CDLL, desktop: native.Desktop, window: int, mode: str) -> bool:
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
    original.argtypes = [c.c_void_p, c.c_ulong, c.POINTER(native.XWindowAttributes)]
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


def stalled_pointer_query(desktop: native.Desktop) -> None:
    """A silent owned X server cannot extend the existing drain budget."""
    server = desktop.native_compositor
    assert server is not None
    proc_status = Path(f"/proc/{server.pid}/status")
    server.send(signal.SIGSTOP)
    try:
        limit = time.monotonic() + 0.5
        while "State:\tT" not in proc_status.read_text(encoding="ascii"):
            assert time.monotonic() < limit
            time.sleep(0.001)
        started = time.monotonic()
        try:
            desktop.native_pointer_child(deadline=started + 0.05)
        except TimeoutError:
            assert time.monotonic() - started < 0.5
        else:
            message = "Stopped X server must not return an admitted pointer target"
            raise AssertionError(message)
    finally:
        server.send(signal.SIGCONT)


def pointer_targets(
    x: c.CDLL, *, desktop: native.Desktop, focused: int, covering: int
) -> None:
    """Distinguish real core pointer targeting from unchanged keyboard focus."""
    x.XDisableAccessControl.argtypes = [c.c_void_p]
    x.XEnableAccessControl.argtypes = [c.c_void_p]
    x.XMapRaised.argtypes = [c.c_void_p, c.c_ulong]
    x.XWarpPointer.argtypes = [
        c.c_void_p,
        c.c_ulong,
        c.c_ulong,
        c.c_int,
        c.c_int,
        c.c_uint,
        c.c_uint,
        c.c_int,
        c.c_int,
    ]
    d = desktop.display
    # This private Xvfb has no TCP listener. Relax its cookie requirement
    # only while exercising the enrolled local listener's native setup shape.
    x.XDisableAccessControl(d)
    try:
        x.XWarpPointer(d, 0, focused, 0, 0, 0, 0, 10, 10)
        x.XSync(d, 0)
        assert desktop.native_pointer_child(deadline=time.monotonic() + 0.05) == focused
        x.XMapRaised(d, covering)
        x.XSync(d, 0)
        assert (
            desktop.native_pointer_child(deadline=time.monotonic() + 0.05) == covering
        )
        window, revert = c.c_ulong(), c.c_int()
        x.XGetInputFocus(d, c.byref(window), c.byref(revert))
        assert window.value == focused
        stalled_pointer_query(desktop)
    finally:
        x.XEnableAccessControl(d)
        x.XSync(d, 0)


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
        elif mode in ("native-listener", "native-pointer-target"):
            descriptor = int(x.XConnectionNumber(d))
            with socket.fromfd(descriptor, socket.AF_UNIX, socket.SOCK_STREAM) as wire:
                peer = struct.unpack(
                    "3i", wire.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                )
            assert peer[1:] == (os.getuid(), os.getgid())
            original_resolve, original_stat = Path.resolve, Path.stat
            expected = Path("/usr/bin/labwc")
            executable = Path(f"/proc/{peer[0]}/exe")

            def resolve(path: Path, *, strict: bool = False) -> Path:
                """Map only the pinned stock executable to this real Xvfb binary."""
                return original_resolve(
                    executable if path == expected else path, strict=strict
                )

            def stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
                """Keep actual executable inode checks on the real server."""
                return original_stat(
                    executable if path == expected else path,
                    follow_symlinks=follow_symlinks,
                )

            listener = OwnedProcess(peer[0])
            wrong = OwnedProcess(os.getpid())
            try:
                with (
                    patch.object(Path, "resolve", resolve),
                    patch.object(Path, "stat", stat),
                    patch.object(c, "CDLL", return_value=Connection()),
                ):
                    authenticated = native.Desktop(native_compositor=listener)
                    try:
                        set_property(window, pid_atom, 6, [os.getpid()])
                        x.XMapWindow(d, window)
                        x.XSetInputFocus(d, window, 1, 0)
                        x.XSync(d, 0)
                        observed = authenticated.menu_window(wrong)
                        assert observed is not None
                        assert observed["listener"] == {
                            "pid": listener.pid,
                            "start": listener.start,
                            "uid": os.getuid(),
                            "gid": os.getgid(),
                            "executable": "/usr/bin/labwc",
                            "authentication": "SO_PEERCRED-owned-compositor-listener",
                        }
                        if mode == "native-pointer-target":
                            pointer_targets(
                                x=x,
                                desktop=authenticated,
                                focused=window,
                                covering=second,
                            )
                    finally:
                        authenticated.close()
                    executable = Path("/proc/self/exe")
                    descriptors = set(Path("/proc/self/fd").iterdir())
                    rejected = False
                    try:
                        native.Desktop(native_compositor=wrong)
                    except native.DiagnosticError:
                        rejected = True
                    assert rejected
                    assert set(Path("/proc/self/fd").iterdir()) == descriptors
            finally:
                wrong.close()
                listener.close()
        elif mode == "destroyed":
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
        elif mode == "menu-window":
            fixture = Path(__file__).parents[3] / "unit/runtime/native_menu_fixture.py"
            child = subprocess.Popen(  # noqa: S603 - fixed owned stdlib fixture, no display/input producer.
                [sys.executable, str(fixture), "gl_sdl"], stdout=subprocess.PIPE
            )
            process = None
            try:
                assert child.stdout is not None
                assert select.select([child.stdout], [], [], 5)[0]
                assert child.stdout.readline().startswith(b"[GL]")
                process = OwnedProcess(child.pid)
                x.XDeleteProperty(d, desktop.root, active)
                assert desktop.menu_window(process) is None
                set_property(desktop.root, active, 33, [window])
                set_property(window, pid_atom, 6, [child.pid])
                x.XMapWindow(d, window)
                x.XSetInputFocus(d, window, 1, 0)
                x.XSync(d, 0)
                observed = desktop.menu_window(process)
                assert observed is not None
                assert observed["window"] == window
                assert observed["pid"] == child.pid
                assert observed["start"] == native.process_identity(child.pid)[1]
                set_property(window, pid_atom, 6, [os.getpid()])
                assert desktop.menu_window(process) is None
                set_property(window, pid_atom, 6, [child.pid])
                x.XMapWindow(d, second)
                x.XSetInputFocus(d, second, 1, 0)
                x.XSync(d, 0)
                assert desktop.menu_window(process) is None
                x.XSetInputFocus(d, window, 1, 0)
                x.XSync(d, 0)
                assert desktop.menu_window(process) == observed
                x.XDestroyWindow(d, window)
                x.XSync(d, 0)
                window = 0
                assert desktop.menu_window(process) is None
                set_property(second, pid_atom, 6, [child.pid])
                set_property(desktop.root, active, 33, [second])
                x.XSetInputFocus(d, second, 1, 0)
                x.XSync(d, 0)
                assert desktop.menu_window(process) is not None
                child.terminate()
                child.wait(timeout=5)
                # Real stale EWMH properties must not outlive the pinned process.
                assert desktop.menu_window(process) is None
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=5)
                if process is not None:
                    process.close()
                if child.stdout is not None:
                    child.stdout.close()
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
            title(b"xemu | v0.8.136")
            assert desktop.render_window(
                pid=os.getpid(), application="xemu", xemu_version="0.8.136"
            )
            assert not desktop.render_window(
                pid=os.getpid() + 1, application="xemu", xemu_version="0.8.136"
            )
            title(b"Failed to load xemu config file")
            assert not desktop.render_window(
                pid=os.getpid(), application="xemu", xemu_version="0.8.136"
            )
            title(b"xemu | v0.8.136")
            set_property(window, type_atom, 4, [dialog])
            assert not desktop.render_window(
                pid=os.getpid(), application="xemu", xemu_version="0.8.136"
            )
            set_property(window, type_atom, 4, [normal])
            set_property(window, state_atom, 4, [fullscreen, modal])
            assert not desktop.render_window(
                pid=os.getpid(), application="xemu", xemu_version="0.8.136"
            )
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
