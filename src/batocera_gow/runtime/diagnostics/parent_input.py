"""Installed real stock-SDL/Wayland parent-input consumers.

The maintained host adapter supplies the producer and control protocol. Session
initialization and supervision remain owned by the ordinary image ENTRYPOINT.
"""

import argparse
import ctypes
import os
import struct
import time
from pathlib import Path
from typing import Protocol, cast

from batocera_gow.runtime.native_transport_consumer import Event, configure_sdl
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

from .parent_input_records import record
from .parent_input_stock import combined_client, disconnect_client

SDL_MOUSEMOTION = 0x400
MAX_INPUT_EVENTS = 256


class Arguments(argparse.Namespace):
    """Explicit fixture execution role and owned producer socket."""


class _ParsedArguments(Protocol):
    """Attributes populated by the installed parent-input parser."""

    role: str
    backend: str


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
    elif event.type in (SDL_MOUSEMOTION, 0x401, 0x402, 0x403):
        # SDL2 public event ABI. Pointer data starts after type/time/window/which.
        raw = ctypes.string_at(ctypes.byref(event), 56)
        if event.type == SDL_MOUSEMOTION:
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
        if len(events) > MAX_INPUT_EVENTS:
            message = "Parent input event bound exceeded"
            raise RuntimeError(message)


def client(backend: str) -> int:
    """Observe actual input at stock SDL rather than echoing producer requests."""
    if backend == "wayland":
        # The fixed installed receiver replaces this actor without a supervisor.
        os.execv(  # noqa: S606
            "/opt/gow-full-x86/parent-input/native-receiver",
            ["/opt/gow-full-x86/parent-input/native-receiver"],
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


def main() -> int:
    """Dispatch only the two finite fixture roles."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "role",
        choices=("client", "stock-client", "disconnect-client"),
    )
    parser.add_argument("--backend", choices=("wayland", "x11"), required=True)
    # argparse populates the protocol fields only on the completed parse.
    parsed = parser.parse_args(namespace=Arguments())
    arguments = cast("_ParsedArguments", cast("object", parsed))
    if arguments.backend not in ("wayland", "x11"):
        message = "Unknown installed parent display backend"
        raise ValueError(message)
    if arguments.role == "stock-client":
        return combined_client(arguments.backend)
    if arguments.role == "disconnect-client":
        return disconnect_client(arguments.backend)
    return client(arguments.backend)


if __name__ == "__main__":
    raise SystemExit(main())
