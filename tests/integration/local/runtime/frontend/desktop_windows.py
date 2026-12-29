"""Exercise real window properties and pinned compositor observations."""

import ctypes as c
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_identity

if TYPE_CHECKING:
    from collections.abc import Callable


def stalled_pointer_query(desktop: Desktop) -> None:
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
    x: c.CDLL, *, desktop: Desktop, focused: int, covering: int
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


def window_observation(  # noqa: C901, PLR0912, PLR0913, PLR0915 - explicit borrowed window handles preserve the original scenarios and cleanup callback.
    *,
    x: c.CDLL,
    desktop: Desktop,
    mode: str,
    window: int,
    second: int,
    pid_atom: int,
    retain_windows: "Callable[[int, int], None]",
    active: int,
    set_property: "Callable[..., None]",
    connection_factory: "Callable[[], object]",
) -> tuple[int, int]:
    """Run a direct window scenario without taking connection cleanup ownership."""
    d = desktop.display
    assert d is not None
    if mode in ("native-listener", "native-pointer-target"):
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
                patch.object(c, "CDLL", return_value=connection_factory()),
            ):
                authenticated = Desktop(native_compositor=listener)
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
                    Desktop(native_compositor=wrong)
                except DiagnosticError:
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
        retain_windows(window, second)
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
        fixture = (
            Path(__file__).parents[4]
            / "unit/runtime/diagnostics/frontend/executable_fixtures/menu.py"
        )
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
            assert observed["start"] == process_identity(child.pid)[1]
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
            retain_windows(window, second)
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
        retain_windows(window, second)
        assert not desktop.render_window(os.getpid())
    return window, second
