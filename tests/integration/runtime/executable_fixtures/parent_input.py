"""Real stock LabWC/SDL consumers for the parent-ingress regression.

This fixture intentionally exercises display/input mechanics, not GPU admission,
normal userdata initialization or client Moonlight packet delivery.
"""

import argparse
import ctypes
import os
import shlex
import socket
import struct
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import TextIO

from batocera_gow.runtime.labwc_session import NativeSession, native_environment
from batocera_gow.runtime.native_transport_consumer import Event, configure_sdl
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session_process import launch_process
from batocera_gow.runtime.stock_contract import StockContract

if not __package__:
    # The mounted /fixtures directory is an ordinary standalone namespace package.
    __package__ = Path(__file__).resolve().parent.name
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if __package__:
    from .parent_input_records import record
    from .parent_input_stock import (
        StockSession,
        combined_client,
        disconnect_client,
        initialize_stock_home,
    )
else:
    message = "Standalone fixture namespace package could not be established"
    raise RuntimeError(message)


class Arguments(argparse.Namespace):
    """Explicit fixture execution role and owned producer socket."""

    role: str | None = None
    display: str = ""
    backend: str | None = None
    stock: bool = False
    disconnect: bool = False


def input_event(event: Event, window_id: int) -> dict[str, object] | None:
    """Decode only the observed SDL2 public key/pointer ABI."""
    item: dict[str, object] = {"type": event.type}
    if event.type in (0x300, 0x301):
        item.update(
            scancode=event.key.keysym.scancode,
            sym=event.key.keysym.sym,
            mod=event.key.keysym.mod,
            repeat=event.key.repeat,
            focused=event.key.window == window_id,
        )
    elif event.type in (0x400, 0x401, 0x402, 0x403):
        # SDL2 public event ABI. Pointer data starts after type/time/window/which.
        raw = ctypes.string_at(ctypes.byref(event), 56)
        if event.type == 0x400:
            item.update(
                zip(
                    ("state", "x", "y", "xrel", "yrel"),
                    struct.unpack_from("=Iiiii", raw, 16),
                    strict=True,
                )
            )
        elif event.type in (0x401, 0x402):
            item.update(button=raw[16], state=raw[17], clicks=raw[18])
        else:
            item.update(
                zip(
                    ("x", "y", "direction"),
                    struct.unpack_from("=iiI", raw, 16),
                    strict=True,
                )
            )
    else:
        return None
    return item


def focus_sibling(
    sdl: ctypes.CDLL, window: int, sibling: int | None, *, unfocus: bool
) -> int | None:
    """Switch only the receiver and its explicitly owned focus sibling."""
    if unfocus and sibling is None:
        sdl.SDL_MinimizeWindow(window)
        sibling = sdl.SDL_CreateWindow(b"Owned focus sibling", 0, 0, 200, 150, 0x4)
        if not sibling:
            raise RuntimeError(sdl.SDL_GetError())
        sdl.SDL_RaiseWindow(sibling)
    elif not unfocus and sibling is not None:
        sdl.SDL_DestroyWindow(sibling)
        sibling = None
        sdl.SDL_RestoreWindow(window)
        sdl.SDL_RaiseWindow(window)
    return sibling


def poll_input(
    sdl: ctypes.CDLL, event: Event, window_id: int, events: list[dict[str, object]]
) -> None:
    """Drain only actual SDL events into the bounded receiver observation."""
    while sdl.SDL_PollEvent(ctypes.byref(event)):
        item = input_event(event, window_id)
        if item is None:
            continue
        events.append(item)
        if len(events) > 256:
            message = "Parent input event bound exceeded"
            raise RuntimeError(message)


def client(backend: str) -> int:
    """Observe actual input at stock SDL rather than echoing producer requests."""
    if backend == "wayland":
        os.execv(  # noqa: S606 - fixed owned compiled receiver, no caller-selected executable.
            "/shared/native-receiver", ["/shared/native-receiver"]
        )
    os.environ["SDL_VIDEODRIVER"] = backend
    stock = StockContract(ImageSelection.load(RUNTIME_ROOT / "image-selection.json"))
    sdl = ctypes.CDLL(stock.sdl2)
    configure_sdl(sdl)
    signatures = {
        "SDL_CreateRenderer": (
            ctypes.c_void_p,
            [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32],
        ),
        "SDL_RenderClear": (ctypes.c_int, [ctypes.c_void_p]),
        "SDL_RenderPresent": (None, [ctypes.c_void_p]),
        "SDL_DestroyRenderer": (None, [ctypes.c_void_p]),
        "SDL_SetRelativeMouseMode": (ctypes.c_int, [ctypes.c_int]),
        "SDL_GetMouseState": (
            ctypes.c_uint32,
            [ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)],
        ),
        "SDL_GetError": (ctypes.c_char_p, []),
        "SDL_RaiseWindow": (None, [ctypes.c_void_p]),
        "SDL_MinimizeWindow": (None, [ctypes.c_void_p]),
        "SDL_RestoreWindow": (None, [ctypes.c_void_p]),
    }
    for name, (result, arguments) in signatures.items():
        function = getattr(sdl, name)
        function.restype, function.argtypes = result, arguments
    if sdl.SDL_Init(0x20):
        raise RuntimeError(sdl.SDL_GetError())
    window = sdl.SDL_CreateWindow(
        b"Owned parent input receiver", 0, 0, 640, 480, 0x1 | 0x1000
    )
    if not window:
        raise RuntimeError(sdl.SDL_GetError())
    renderer = sdl.SDL_CreateRenderer(window, -1, 1)
    if not renderer:
        raise RuntimeError(sdl.SDL_GetError())
    events: list[dict[str, object]] = []
    event = Event()
    root = Path("/shared")
    relative = False
    sibling: int | None = None
    window_id = sdl.SDL_GetWindowID(window)
    try:
        deadline = time.monotonic() + 60
        while (
            time.monotonic() < deadline
            and not (root / "stop").exists()
            and not (root / "receiver-stop").exists()
        ):
            wanted = (root / "relative").exists()
            if wanted != relative:
                if sdl.SDL_SetRelativeMouseMode(int(wanted)):
                    raise RuntimeError(sdl.SDL_GetError())
                relative = wanted
            sibling = focus_sibling(
                sdl=sdl,
                window=window,
                sibling=sibling,
                unfocus=(root / "unfocus").exists(),
            )
            poll_input(sdl=sdl, event=event, window_id=window_id, events=events)
            count = ctypes.c_int()
            held = sdl.SDL_GetKeyboardState(ctypes.byref(count))
            x, y = ctypes.c_int(), ctypes.c_int()
            buttons = sdl.SDL_GetMouseState(ctypes.byref(x), ctypes.byref(y))
            sdl.SDL_RenderClear(renderer)
            sdl.SDL_RenderPresent(renderer)
            record(
                root / "receiver.json",
                {
                    "backend": sdl.SDL_GetCurrentVideoDriver().decode(),
                    "uid": os.getuid(),
                    "gid": os.getgid(),
                    "groups": os.getgroups(),
                    "focused": bool(sdl.SDL_GetWindowFlags(window) & 0x200),
                    "relative": relative,
                    "events": events,
                    "held": [index for index in range(count.value) if held[index]],
                    "buttons": buttons,
                    "pointer": [x.value, y.value],
                },
            )
            time.sleep(0.01)
        return 0
    finally:
        if sibling is not None:
            sdl.SDL_DestroyWindow(sibling)
        sdl.SDL_DestroyRenderer(renderer)
        sdl.SDL_DestroyWindow(window)
        sdl.SDL_Quit()


def software_process(
    command: Sequence[str],
    *,
    env: Mapping[str, str] | None,
    stdout: TextIO | int | None,
    stderr: int | None,
    pass_fds: Sequence[int],
) -> subprocess.Popen[bytes]:
    """Select only the fixture's software renderer, leaving production unchanged."""
    environment = dict(env or {})
    arguments = list(command)
    if "/usr/bin/labwc" in command:
        environment["WLR_RENDERER"] = "pixman"
        environment["WLR_LIBINPUT_NO_DEVICES"] = "1"
        # Only rendering differs in this fixture. The production launcher owns
        # the native helper and its loader scope; never inject a second preload.
    return launch_process(
        command=arguments,
        env=environment,
        stdout=stdout,
        stderr=stderr,
        pass_fds=pass_fds,
    )


def initialize_home(*, stock: bool) -> None:
    """Initialize only the disposable receiver home before dropping privileges."""
    home = Path("/home/retro")
    home.mkdir(mode=0o755, parents=True, exist_ok=True)
    os.chown(home, 1000, 1000)
    if stock:
        initialize_stock_home()
    else:
        for path in (home, home / "userdata", home / "userdata/system"):
            path.mkdir(parents=True, exist_ok=True)
            os.chown(path, 1000, 1000)
        configuration = home / "userdata/system/batocera.conf"
        configuration.write_text(
            "# Independently owned input fixture\n", encoding="ascii"
        )
        os.chown(configuration, 1000, 1000)


def display(
    display_name: str,
    backend: str,
    *,
    stock: bool = False,
    disconnect: bool = False,
) -> int:
    """Use the production preconnected handoff and actual stock LabWC child."""
    root = Path("/shared")
    runtime = root / "child"
    runtime.mkdir(mode=0o700)
    os.chown(runtime, 1000, 1000)
    initialize_home(stock=stock)
    mode = root / "mode.json"
    mode.write_text('{"width":640,"height":480,"refresh":30}', encoding="ascii")
    mode.chmod(0o644)
    settings = shlex.split((RUNTIME_ROOT / "bridge.env").read_text(encoding="utf-8"))
    setpriv = next(
        value.split("=", 1)[1] for value in settings if value.startswith("GOW_SETPRIV=")
    )
    app = native_environment(dict(os.environ), runtime)
    app.update(
        GOW_SESSION_MODE_FILE=str(mode),
        GOW_RESOLUTION_RECEIPT_DIR=str(runtime / "resolution"),
    )
    owner: NativeSession
    stock_owner: StockSession | None = None
    if stock:
        stock_owner = StockSession(
            launch_process, time.monotonic, time.sleep, disconnect=disconnect
        )
        owner = stock_owner
    else:
        owner = NativeSession(software_process, time.monotonic, time.sleep)
    try:
        with ExitStack() as resources, socket.socket(socket.AF_UNIX) as parent:
            parent.connect(str(root / display_name))
            if stock:
                environment = {
                    **app,
                    "GOW_SETPRIV": setpriv,
                    "GOW_CHILD_RUNTIME": str(runtime),
                    "GOW_SESSION_MODE_FILE": str(mode),
                    "SDL_AUDIODRIVER": "dummy",
                    "HOME": "/userdata/system",
                    "USER": "retro",
                    "LOGNAME": "retro",
                }
                status = owner.run(
                    command=[
                        sys.executable,
                        __file__,
                        "disconnect-client" if disconnect else "stock-client",
                        "--backend",
                        backend,
                    ],
                    env=environment,
                    selection=ImageSelection.load(
                        RUNTIME_ROOT / "image-selection.json"
                    ),
                    uid=1000,
                    gid=1000,
                    groups=sorted(
                        {1000}
                        | {
                            path.stat().st_gid
                            for path in Path("/dev/dri").glob("*")
                            if path.is_char_device() and path.stat().st_gid > 0
                        }
                    ),
                    parent=parent,
                )
                if disconnect:
                    record(
                        root / "session-exit.json",
                        {
                            "schema": 1,
                            "returncode": status,
                            "parent_terminal_requested": (
                                root / "parent-terminal-request.json"
                            ).exists(),
                        },
                    )
                return status
            compositor, _, _ = owner._start_display(  # noqa: SLF001 - approved production compositor boundary, not a modeled relay.
                command=[sys.executable, __file__, "client", "--backend", backend],
                env={"GOW_SETPRIV": setpriv},
                app=app,
                uid=1000,
                gid=1000,
                groups=[1000],
                parent=parent,
                runtime=runtime,
                resources=resources,
            )
            return compositor.wait(timeout=65)
    except RuntimeError as error:
        if stock and disconnect:
            # A vanished parent can revoke final admission before compositor
            # exit is reaped. Retain that real refusal, never turn it into zero.
            record(
                root / "session-exit.json",
                {
                    "schema": 1,
                    "returncode": 1,
                    "parent_terminal_requested": (
                        root / "parent-terminal-request.json"
                    ).exists(),
                    "error": type(error).__name__,
                    "failure": str(error),
                },
            )
        raise
    finally:
        owner.close()
        if stock_owner is not None:
            stock_owner.retain_withdrawal()
        log = runtime / "labwc.log"
        if log.exists():
            (root / "labwc.log").write_bytes(log.read_bytes())
        runtime.chmod(0o755)


def main() -> int:
    """Dispatch only the two finite fixture roles."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "role",
        choices=("display", "client", "stock-client", "disconnect-client"),
    )
    parser.add_argument("--display", default="")
    parser.add_argument("--backend", choices=("wayland", "x11"), required=True)
    parser.add_argument("--stock", action="store_true")
    parser.add_argument("--disconnect", action="store_true")
    arguments = parser.parse_args(namespace=Arguments())
    assert arguments.role is not None
    assert arguments.backend is not None
    if arguments.role == "stock-client":
        return combined_client(arguments.backend)
    if arguments.role == "disconnect-client":
        return disconnect_client(arguments.backend)
    if arguments.role == "client":
        return client(arguments.backend)
    return display(
        arguments.display,
        arguments.backend,
        stock=arguments.stock,
        disconnect=arguments.disconnect,
    )


if __name__ == "__main__":
    raise SystemExit(main())
