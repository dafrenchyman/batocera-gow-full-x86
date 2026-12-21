"""Observe one stock SDL2 window, its events, focus and actual keyboard state.

The inherited socket carries snapshot requests only. It cannot inject input or
select another window. SDL's observed backend is checked before any ready reply.
"""

import argparse
import ctypes
import os
import select
import signal
import socket
import stat
import time
from _ctypes import CFuncPtr
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path
from types import FrameType
from typing import TYPE_CHECKING, ClassVar

from .input_transport import process_stat
from .native_diagnostics import DiagnosticError
from .resolution_adapter import ProducerMode, load_producer_mode
from .resources import RUNTIME_ROOT
from .selection import ImageSelection
from .stock_contract import StockContract
from .stock_shortcut_service import packet, send_packet

if TYPE_CHECKING:
    # Match the inherited ctypes structure fields; no public alias exists.
    from ctypes import _CDataType  # pyright: ignore[reportPrivateUsage]

SPACE_SCANCODE = 44
MAX_EVENTS = 256
MAX_SECONDS = 70
DRM_MAJOR = 226
SDL_QUIT = 0x100
SDL_KEYDOWN = 0x300
SDL_KEYUP = 0x301
SPACE_KEYCODE = 32
PIXEL_TOLERANCE = 3

type SDLFields = Sequence[
    tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]
]


class Keysym(ctypes.Structure):
    """SDL2 public keyboard symbol ABI on the selected x86_64 stock image."""

    scancode: int  # pyright: ignore[reportUninitializedInstanceVariable]
    sym: int  # pyright: ignore[reportUninitializedInstanceVariable]

    _fields_: ClassVar[SDLFields] = [
        ("scancode", ctypes.c_int),
        ("sym", ctypes.c_int32),
        ("mod", ctypes.c_uint16),
        ("unused", ctypes.c_uint32),
    ]


class Keyboard(ctypes.Structure):
    """SDL_KeyboardEvent, including the real per-window repeat bit."""

    type: int  # pyright: ignore[reportUninitializedInstanceVariable]
    timestamp: int  # pyright: ignore[reportUninitializedInstanceVariable]
    window: int  # pyright: ignore[reportUninitializedInstanceVariable]
    repeat: int  # pyright: ignore[reportUninitializedInstanceVariable]
    keysym: Keysym  # pyright: ignore[reportUninitializedInstanceVariable]

    _fields_: ClassVar[SDLFields] = [
        ("type", ctypes.c_uint32),
        ("timestamp", ctypes.c_uint32),
        ("window", ctypes.c_uint32),
        ("state", ctypes.c_uint8),
        ("repeat", ctypes.c_uint8),
        ("padding", ctypes.c_uint8 * 2),
        ("keysym", Keysym),
    ]


class Event(ctypes.Union):
    """The 56-byte SDL2 event union with pointer-width alignment."""

    type: int  # pyright: ignore[reportUninitializedInstanceVariable]
    key: Keyboard  # pyright: ignore[reportUninitializedInstanceVariable]

    _fields_: ClassVar[SDLFields] = [
        ("type", ctypes.c_uint32),
        ("key", Keyboard),
        ("padding", ctypes.c_uint8 * 56),
        ("alignment", ctypes.c_uint64),
    ]


def configure_sdl(library: ctypes.CDLL) -> None:
    """Declare the stock SDL2 ABI rather than relying on ctypes integer defaults."""
    signatures = {
        "SDL_Init": (ctypes.c_int, [ctypes.c_uint32]),
        "SDL_Quit": (None, []),
        "SDL_GetCurrentVideoDriver": (ctypes.c_char_p, []),
        "SDL_GL_SetAttribute": (ctypes.c_int, [ctypes.c_int, ctypes.c_int]),
        "SDL_CreateWindow": (
            ctypes.c_void_p,
            [
                ctypes.c_char_p,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_uint32,
            ],
        ),
        "SDL_DestroyWindow": (None, [ctypes.c_void_p]),
        "SDL_GetWindowID": (ctypes.c_uint32, [ctypes.c_void_p]),
        "SDL_GetWindowSize": (
            None,
            [
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
            ],
        ),
        "SDL_GL_GetDrawableSize": (
            None,
            [
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
            ],
        ),
        "SDL_GetWindowFlags": (ctypes.c_uint32, [ctypes.c_void_p]),
        "SDL_PollEvent": (ctypes.c_int, [ctypes.POINTER(Event)]),
        "SDL_GetKeyboardState": (
            ctypes.POINTER(ctypes.c_uint8),
            [ctypes.POINTER(ctypes.c_int)],
        ),
        "SDL_GL_CreateContext": (ctypes.c_void_p, [ctypes.c_void_p]),
        "SDL_GL_DeleteContext": (None, [ctypes.c_void_p]),
        "SDL_GL_SwapWindow": (None, [ctypes.c_void_p]),
        "SDL_GL_GetProcAddress": (ctypes.c_void_p, [ctypes.c_char_p]),
    }
    for name, (result, arguments) in signatures.items():
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments


def require(value: object, message: str) -> None:
    """Refuse missing SDL observations without relying on interpreter asserts."""
    if not value:
        raise DiagnosticError(message)


@dataclass(frozen=True)
class GLCommands:
    """Keep context-resolved C callables together until the context is closed."""

    clear_color: CFuncPtr
    clear: CFuncPtr
    finish: CFuncPtr
    read_pixels: CFuncPtr
    get_error: CFuncPtr


class Consumer:
    """Own one SDL window and a bounded allowlisted event transcript."""

    def __init__(
        self, *, backend: str, library: ctypes.CDLL, role: str | None = None
    ) -> None:
        """Keep native roles unchanged and distinguish the two legacy X11 windows."""
        require(
            role is None or (backend == "x11" and role in ("foreground", "cover")),
            "Invalid SDL consumer role/backend",
        )
        self.backend, self.library, self.role = backend, library, role
        self.window: int | None = None
        self.context: int | None = None
        self.mode: ProducerMode | None = None
        self.gl_commands: GLCommands | None = None
        self.events: list[dict[str, object]] = []
        self.running = True
        self.state: dict[str, object] = {
            "schema": 1,
            "status": "starting",
            "pid": os.getpid(),
            "start": process_stat(os.getpid())[1],
            "events": self.events,
            "credentials": {
                "uid": list(os.getresuid()),
                "gid": list(os.getresgid()),
                "groups": sorted(os.getgroups()),
            },
            "frames_submitted": 0,
        }
        if role is not None:
            self.state["role"] = role

    def stop(self, _number: int, _frame: FrameType | None) -> None:
        """Let the owned parent terminate normally and observe a zero exit."""
        self.running = False

    def open(self) -> None:
        """Create a real fullscreen stock SDL/GLES window and verify its backend."""
        sdl = self.library
        configure_sdl(sdl)
        require(sdl.SDL_Init(0x20) == 0, "Stock SDL video initialization failed")
        actual: bytes | None = sdl.SDL_GetCurrentVideoDriver()
        self.state["backend_actual"] = actual.decode("ascii") if actual else None
        require(
            self.state["backend_actual"] == self.backend, "Actual SDL backend differs"
        )
        for attribute, value in ((21, 4), (17, 2), (18, 0), (5, 1)):
            require(
                sdl.SDL_GL_SetAttribute(attribute, value) == 0,
                "SDL GLES attribute failed",
            )
        self.window = sdl.SDL_CreateWindow(
            ("GoW transport " + (self.role or self.backend)).encode("ascii"),
            0x2FFF0000,
            0x2FFF0000,
            640,
            480,
            0x1007,
        )
        require(self.window, "SDL diagnostic window creation failed")
        self.context = sdl.SDL_GL_CreateContext(self.window)
        require(self.context, "SDL diagnostic GLES context failed")
        self.state["window_id"] = int(sdl.SDL_GetWindowID(self.window))
        require(self.state["window_id"], "SDL diagnostic window identity missing")
        if self.role is None:
            mode_file = os.environ.get("GOW_SESSION_MODE_FILE")
            require(mode_file, "Immutable SDL producer mode receipt missing")
            mode = load_producer_mode(Path(mode_file or ""))
        else:
            mode = ProducerMode.from_environment(os.environ)
            self.state["producer_source"] = "gamescope-environment"
            self.state["display"] = os.environ.get("DISPLAY")
        self.mode = mode
        self.state["producer"] = asdict(mode)
        self.open_gl()

    def open_gl(self) -> None:
        """Resolve actual GL identity, device and drawing functions for this context."""
        sdl = self.library
        address = sdl.SDL_GL_GetProcAddress(b"glGetString")
        require(address, "Stock GLES identity function missing")
        get_string = ctypes.CFUNCTYPE(ctypes.c_char_p, ctypes.c_uint)(address)
        gl: dict[str, str] = {}
        for name, code in (
            ("vendor", 0x1F00),
            ("renderer", 0x1F01),
            ("version", 0x1F02),
        ):
            value = get_string(code)
            require(value, "Actual GLES identity missing")
            gl[name] = value.decode("utf-8", "replace") if value else ""
        self.state["gl"] = gl
        require(
            not any(
                term in gl["renderer"].lower()
                for term in (
                    "llvmpipe",
                    "softpipe",
                    "swrast",
                    "software rasterizer",
                    "swiftshader",
                )
            ),
            "SDL consumer uses a software GPU renderer",
        )
        render_name = os.environ.get("WLR_RENDER_DRM_DEVICE")
        opened: set[int] = set()
        for entry in Path("/proc/self/fd").iterdir():
            try:
                info = entry.stat()
            except FileNotFoundError:
                continue
            if stat.S_ISCHR(info.st_mode) and os.major(info.st_rdev) == DRM_MAJOR:
                opened.add(info.st_rdev)
        if self.role is not None:
            candidates = [
                path
                for path in Path("/dev/dri").glob("renderD*")
                if stat.S_ISCHR(path.stat().st_mode) and path.stat().st_rdev in opened
            ]
            require(len(candidates) == 1, "Legacy SDL opened render node is ambiguous")
            render_name = str(candidates[0])
        require(render_name, "Configured native GPU render device missing")
        render = Path(render_name or "")
        selected = render.stat()
        require(stat.S_ISCHR(selected.st_mode), "Selected render node is not a device")
        require(
            selected.st_rdev in opened,
            "SDL consumer did not open the configured native GPU",
        )
        self.state["gpu"] = {
            "render": str(render),
            "devt": selected.st_rdev,
            "opened": sorted(opened),
        }
        address = sdl.SDL_GL_GetProcAddress(b"glClearColor")
        require(address, "Stock GLES clear-color function missing")
        clear_color = ctypes.CFUNCTYPE(None, *([ctypes.c_float] * 4))(address)
        self.state["color_rgba"] = (
            [26, 179, 51, 255]
            if (self.role or self.backend) in ("wayland", "foreground")
            else [179, 26, 153, 255]
        )
        address = sdl.SDL_GL_GetProcAddress(b"glClear")
        require(address, "Stock GLES clear function missing")
        clear = ctypes.CFUNCTYPE(None, ctypes.c_uint)(address)
        address = sdl.SDL_GL_GetProcAddress(b"glFinish")
        require(address, "Stock GLES finish function missing")
        finish = ctypes.CFUNCTYPE(None)(address)
        address = sdl.SDL_GL_GetProcAddress(b"glReadPixels")
        require(address, "Stock GLES readback function missing")
        read_pixels = ctypes.CFUNCTYPE(
            None,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.POINTER(ctypes.c_uint8),
        )(address)
        address = sdl.SDL_GL_GetProcAddress(b"glGetError")
        require(address, "Stock GLES error function missing")
        get_error = ctypes.CFUNCTYPE(ctypes.c_uint)(address)
        self.gl_commands = GLCommands(
            clear_color, clear, finish, read_pixels, get_error
        )

    def observe(self) -> dict[str, object]:
        """Drain actual SDL events and sample independent held/focus state."""
        sdl = self.library
        event = Event()
        while sdl.SDL_PollEvent(ctypes.byref(event)):
            if event.type == SDL_QUIT:
                self.running = False
            elif event.type in (SDL_KEYDOWN, SDL_KEYUP):
                require(
                    event.key.window == self.state["window_id"],
                    "Foreign SDL window key",
                )
                require(
                    event.key.keysym.scancode == SPACE_SCANCODE
                    and event.key.keysym.sym == SPACE_KEYCODE,
                    "Unexpected SDL diagnostic key identity",
                )
                require(
                    len(self.events) < MAX_EVENTS, "SDL diagnostic event bound exceeded"
                )
                self.events.append(
                    {
                        "kind": "key",
                        "key": "SPACE",
                        "window_id": int(event.key.window),
                        "action": "press" if event.type == SDL_KEYDOWN else "release",
                        "repeat": bool(event.key.repeat),
                        "focused": bool(sdl.SDL_GetWindowFlags(self.window) & 0x200),
                        "server_ms": int(event.key.timestamp),
                        "index": len(self.events),
                        "monotonic_ns": time.monotonic_ns(),
                    }
                )
        count = ctypes.c_int()
        held = sdl.SDL_GetKeyboardState(ctypes.byref(count))
        require(
            count.value > SPACE_SCANCODE and bool(held),
            "Actual SDL held state unavailable",
        )
        self.state["space_held"] = bool(held[SPACE_SCANCODE])
        self.state["focused"] = bool(sdl.SDL_GetWindowFlags(self.window) & 0x200)
        mode = self.mode
        require(mode is not None, "Immutable SDL producer mode missing")
        if mode is None:
            message = "Immutable SDL producer mode missing"
            raise DiagnosticError(message)
        width, height = ctypes.c_int(), ctypes.c_int()
        for name, field in (
            ("SDL_GetWindowSize", "window_dimensions"),
            ("SDL_GL_GetDrawableSize", "drawable_dimensions"),
        ):
            getattr(sdl, name)(self.window, ctypes.byref(width), ctypes.byref(height))
            self.state[field] = [width.value, height.value]
            require(
                self.state[field] == [mode.width, mode.height],
                "SDL window/drawable differs from immutable producer geometry",
            )
        self.state["sampled_ns"] = time.monotonic_ns()
        return self.state

    def draw_frame(self) -> None:
        """Submit one normal frame, proving one center pixel before becoming ready."""
        gl = self.gl_commands
        if gl is None:
            message = "SDL GLES context functions missing"
            raise DiagnosticError(message)
        color = self.state["color_rgba"]
        if not isinstance(color, list):
            message = "SDL diagnostic color missing"
            raise DiagnosticError(message)
        gl.clear_color(*(channel / 255 for channel in color))
        gl.clear(0x4000)
        if "readback_rgba" not in self.state:
            dimensions = self.state["drawable_dimensions"]
            if not isinstance(dimensions, list):
                message = "SDL drawable geometry missing"
                raise DiagnosticError(message)
            pixel = (ctypes.c_uint8 * 4)()
            gl.finish()
            gl.read_pixels(
                dimensions[0] // 2, dimensions[1] // 2, 1, 1, 0x1908, 0x1401, pixel
            )
            error = int(gl.get_error())
            self.state["readback_gl_error"] = error
            self.state["readback_rgba"] = list(pixel)
            require(error == 0, "GLES readback error")
            require(
                all(
                    abs(int(pixel[index]) - color[index]) <= PIXEL_TOLERANCE
                    for index in range(3)
                ),
                "Rendered pixel mismatch",
            )
        self.library.SDL_GL_SwapWindow(self.window)
        self.state["frames_submitted"] = int(str(self.state["frames_submitted"])) + 1
        self.state["status"] = "ready"

    def run(self, channel: socket.socket) -> int:
        """Present the static test frame once, then observe until TERM or deadline."""
        try:
            self.open()
            deadline = time.monotonic() + MAX_SECONDS
            while self.running and time.monotonic() < deadline:
                self.observe()
                if self.state["frames_submitted"] == 0:
                    self.draw_frame()
                if select.select([channel], [], [], 0.01)[0]:
                    request = packet(channel)
                    require(
                        set(request) == {"command"}
                        and request["command"] == "snapshot",
                        "Invalid SDL observation request",
                    )
                    send_packet(channel, self.observe())
            require(not self.running, "SDL diagnostic consumer deadline expired")
        except (OSError, ValueError, RuntimeError) as error:
            self.state["status"] = "failed"
            self.state["error"] = str(error)
            with suppress(OSError):
                send_packet(channel, self.state)
            return 1
        else:
            return 0
        finally:
            if self.context:
                self.library.SDL_GL_DeleteContext(self.context)
            if self.window:
                self.library.SDL_DestroyWindow(self.window)
            self.library.SDL_Quit()


class Arguments(argparse.Namespace):
    """Closed installed consumer arguments; no event or target selector."""

    # Both options remain required. These only initialize argparse's storage.
    backend: str = ""
    channel: int = -1
    role: str | None = None


def main() -> int:
    """Run at the inherited confined app identity on its owned native display."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("wayland", "x11"), required=True)
    parser.add_argument("--channel", type=int, required=True)
    parser.add_argument("--role", choices=("foreground", "cover"))
    arguments = Arguments()
    parser.parse_args(namespace=arguments)
    require(os.getuid() != 0, "SDL diagnostic consumer must be non-root")
    require(
        os.getresuid() == (os.getuid(),) * 3 and os.getresgid() == (os.getgid(),) * 3,
        "SDL consumer has mixed application credentials",
    )
    fields = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines()
        if ":" in line
    )
    require(
        all(
            int(fields[key], 16) == 0
            for key in ("CapEff", "CapPrm", "CapAmb", "CapInh")
        )
        and int(fields["NoNewPrivs"]) == 1,
        "SDL diagnostic consumer is not confined",
    )
    require(
        os.environ.get("SDL_VIDEODRIVER") == arguments.backend,
        "Consumer-local SDL driver missing",
    )
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    require(
        (arguments.role is not None) is (selection.release == "43.1"),
        "SDL role does not match the selected stock display contract",
    )
    stock = StockContract(selection)
    with socket.socket(fileno=arguments.channel) as channel:
        consumer = Consumer(
            backend=arguments.backend,
            library=ctypes.CDLL(stock.sdl2),
            role=arguments.role,
        )
        signal.signal(signal.SIGTERM, consumer.stop)
        signal.signal(signal.SIGINT, consumer.stop)
        return consumer.run(channel)


if __name__ == "__main__":
    raise SystemExit(main())
