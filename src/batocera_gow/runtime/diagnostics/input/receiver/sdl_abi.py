"""Stock SDL keyboard event ABI."""

import ctypes
from collections.abc import Sequence
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from ctypes import _CDataType  # pyright: ignore[reportPrivateUsage]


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
