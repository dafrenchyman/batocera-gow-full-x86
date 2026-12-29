"""Typed SDL/GLES observations and controlled external kernel operands."""

import ctypes
import os
import stat
from collections import deque
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import sdl_abi as receiver_sdl_abi
from batocera_gow.runtime.diagnostics.input.receiver import (
    sdl_consumer as receiver_sdl_consumer,
)

if TYPE_CHECKING:
    from _ctypes import CFuncPtr

    # Native callback pointers have no public generic ctypes annotation.
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]


class SDLLibrary(ctypes.CDLL):
    """Feed typed external SDL events and independently controlled kernel-held bits."""

    def __init__(self, backend: str = "wayland") -> None:  # pyright: ignore[reportMissingSuperCall]
        """Load no graphics library and create no window or input device."""
        self.events: deque[receiver_sdl_abi.Event] = deque()
        self.bits = (ctypes.c_uint8 * 128)()
        self.focused = True
        self.backend = backend
        self.window_dimensions = [320, 240]
        self.drawable_dimensions = [320, 240]
        self.geometry_queries = 0
        self.swaps = 0
        self.reads: list[tuple[int, ...]] = []
        self.timeline: list[str] = []
        self.last_color: tuple[float, ...] = ()
        self.gl_error = 0
        self.pixel = [26, 179, 51, 255] if backend == "wayland" else [179, 26, 153, 255]
        self.driver = ctypes.create_string_buffer(backend.encode("ascii"))
        self.gl_strings = {
            0x1F00: ctypes.create_string_buffer(b"Fixture GPU vendor"),
            0x1F01: ctypes.create_string_buffer(b"Fixture hardware renderer"),
            0x1F02: ctypes.create_string_buffer(b"OpenGL ES 2 fixture"),
        }
        self.SDL_Init = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint32)(
            lambda _flags: 0
        )
        self.SDL_Quit = ctypes.CFUNCTYPE(None)(lambda: self.timeline.append("quit"))
        self.SDL_GetCurrentVideoDriver = ctypes.CFUNCTYPE(ctypes.c_void_p)(
            lambda: ctypes.addressof(self.driver)
        )
        self.SDL_GL_SetAttribute = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_int, ctypes.c_int
        )(lambda _key, _value: 0)
        self.SDL_CreateWindow = ctypes.CFUNCTYPE(
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint32,
        )(lambda *_arguments: 1)
        self.SDL_DestroyWindow = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(
            lambda _window: self.timeline.append("destroy")
        )
        self.SDL_GetWindowID = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)(
            lambda _window: 37
        )
        size_function = ctypes.CFUNCTYPE(
            None,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
        )
        self.SDL_GetWindowSize = size_function(self.window_size)
        self.SDL_GL_GetDrawableSize = size_function(self.drawable_size)
        self.SDL_GL_CreateContext = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(
            lambda _window: 2
        )
        self.SDL_GL_DeleteContext = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(
            lambda _context: self.timeline.append("delete-context")
        )
        self.SDL_GL_SwapWindow = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(self.swap)
        self.gl_functions = {
            b"glGetString": ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_uint)(
                lambda code: ctypes.addressof(self.gl_strings[code])
            ),
            b"glClearColor": ctypes.CFUNCTYPE(None, *([ctypes.c_float] * 4))(
                self.clear_color
            ),
            b"glClear": ctypes.CFUNCTYPE(None, ctypes.c_uint)(
                lambda _mask: self.timeline.append("clear")
            ),
            b"glFinish": ctypes.CFUNCTYPE(None)(lambda: self.timeline.append("finish")),
            b"glReadPixels": ctypes.CFUNCTYPE(
                None,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.POINTER(ctypes.c_uint8),
            )(self.read_pixels),
            b"glGetError": ctypes.CFUNCTYPE(ctypes.c_uint)(lambda: self.gl_error),
        }
        self.SDL_GL_GetProcAddress = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_char_p)(
            lambda name: ctypes.cast(self.gl_functions[name], ctypes.c_void_p).value,
        )
        self.SDL_PollEvent: CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.POINTER(receiver_sdl_abi.Event)
        )(self.poll)
        self.SDL_GetWindowFlags: CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_uint32, ctypes.c_void_p
        )(self.flags)
        self.SDL_GetKeyboardState: CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)
        )(self.keyboard)
        self.SDL_GetKeyboardState.restype = ctypes.POINTER(ctypes.c_uint8)

    def poll(self, destination: "_Pointer[receiver_sdl_abi.Event]") -> int:
        """Copy a real SDL ABI packet rather than a production-shaped event dict."""
        if not self.events:
            return 0
        row = self.events.popleft()
        ctypes.memmove(destination, ctypes.byref(row), ctypes.sizeof(row))
        return 1

    def flags(self, _window: int) -> int:
        """Return the external window's actual focus flag independently of events."""
        return 0x200 if self.focused else 0

    def keyboard(self, count: "_Pointer[ctypes.c_int]") -> int:
        """Expose a real C keyboard-state pointer which does not count event pairs."""
        count[0] = 128
        return ctypes.addressof(self.bits)

    def window_size(
        self,
        _window: int,
        width: "_Pointer[ctypes.c_int]",
        height: "_Pointer[ctypes.c_int]",
    ) -> None:
        """Sample controlled external window dimensions through real C pointers."""
        self.geometry_queries += 1
        width[0], height[0] = self.window_dimensions

    def drawable_size(
        self,
        _window: int,
        width: "_Pointer[ctypes.c_int]",
        height: "_Pointer[ctypes.c_int]",
    ) -> None:
        """Keep drawable geometry independently mutable from the window size."""
        self.geometry_queries += 1
        width[0], height[0] = self.drawable_dimensions

    def clear_color(self, *channels: float) -> None:
        """Retain the real float ABI arguments independently of readback bytes."""
        self.last_color = channels
        self.timeline.append("clear-color")

    def swap(self, _window: int) -> None:
        """Observe the actual external swap call before ready/frame publication."""
        self.swaps += 1
        self.timeline.append("swap")

    def read_pixels(  # noqa: PLR0913, PLR0917 - exact GLES callback ABI
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        format_: int,
        type_: int,
        destination: "_Pointer[ctypes.c_uint8]",
    ) -> None:
        """Write actual byte-buffer ABI data with independently controlled faults."""
        self.reads.append((x, y, width, height, format_, type_))
        self.timeline.append("read")
        for index, value in enumerate(self.pixel):
            destination[index] = value


def sdl_key(
    action: int, *, window: int = 37, repeat: int = 0
) -> receiver_sdl_abi.Event:
    """Use SDL2's published numeric SPACE scancode/symbol, not production constants."""
    event = receiver_sdl_abi.Event()
    event.type = action
    event.key.window = window
    event.key.keysym.scancode = 44
    event.key.keysym.sym = 32
    event.key.repeat = repeat
    event.key.timestamp = 1234
    return event


@pytest.fixture(params=["wayland", "x11"])
def graphics_runtime(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> Iterator[tuple[SDLLibrary, receiver_sdl_consumer.Consumer]]:
    """Keep real SDL/GLES C ABI, immutable bytes and fd enumeration at fake kernels."""
    mode = tmp_path / "producer.json"
    mode.write_text('{"width":320,"height":240,"refresh":60}', encoding="ascii")
    mode.chmod(0o644)
    mode_identity = mode.stat()
    render = tmp_path / "configured-render"
    render.write_bytes(b"external GPU fd fixture")
    descriptor = os.open(render, os.O_RDONLY)
    opened = Path("/proc/self/fd") / str(descriptor)
    original_stat, original_fstat = Path.stat, os.fstat

    def root_mode(fd: int) -> os.stat_result:
        info = original_fstat(fd)
        if (info.st_dev, info.st_ino) == (mode_identity.st_dev, mode_identity.st_ino):
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    def gpu_stat(
        path: Path, *, follow_symlinks: bool = True
    ) -> os.stat_result | SimpleNamespace:
        if path in (render, opened):
            return SimpleNamespace(
                st_mode=stat.S_IFCHR | 0o600, st_rdev=os.makedev(226, 144)
            )
        return original_stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(mode))
    monkeypatch.setenv("WLR_RENDER_DRM_DEVICE", str(render))
    monkeypatch.setattr(os, "fstat", root_mode)
    monkeypatch.setattr(Path, "stat", gpu_stat)
    library = SDLLibrary(str(request.param))
    observed = receiver_sdl_consumer.Consumer(
        backend=str(request.param), library=library
    )
    try:
        yield library, observed
    finally:
        os.close(descriptor)
