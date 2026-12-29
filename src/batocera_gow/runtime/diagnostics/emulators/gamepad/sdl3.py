"""Bounded sdl3 observations for owned emulator diagnostics."""

import ctypes
import os
import re
import stat
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from batocera_gow.runtime.diagnostics.emulators.configuration import SDL_MAX_GAMEPADS
from batocera_gow.runtime.diagnostics.input.receiver.evidence import require
from batocera_gow.runtime.emulators.media.catalog import XEMU_SDL

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.ctypes_abi import StructureFields


class SDL3GUID(ctypes.Structure):
    """SDL3 SDL_GUID, returned by value, not an SDL2 wrapper's guessed ABI."""

    _fields_: ClassVar["StructureFields"] = [("data", ctypes.c_uint8 * 16)]


def _sdl3_library(path: str = XEMU_SDL) -> ctypes.CDLL:
    """Declare the actual selected consumer's SDL3 ABI, including by-value GUIDs."""
    library = ctypes.CDLL(path)
    library.SDL_InitSubSystem.argtypes = [ctypes.c_uint32]
    library.SDL_InitSubSystem.restype = ctypes.c_bool
    library.SDL_Quit.argtypes = []
    library.SDL_Quit.restype = None
    library.SDL_GetGamepads.argtypes = [ctypes.POINTER(ctypes.c_int)]
    library.SDL_GetGamepads.restype = ctypes.POINTER(ctypes.c_uint32)
    library.SDL_GetGamepadPathForID.argtypes = [ctypes.c_uint32]
    library.SDL_GetGamepadPathForID.restype = ctypes.c_char_p
    library.SDL_GetGamepadNameForID.argtypes = [ctypes.c_uint32]
    library.SDL_GetGamepadNameForID.restype = ctypes.c_char_p
    library.SDL_GetJoystickGUIDForID.argtypes = [ctypes.c_uint32]
    library.SDL_GetJoystickGUIDForID.restype = SDL3GUID
    library.SDL_GUIDToString.argtypes = [SDL3GUID, ctypes.c_char_p, ctypes.c_int]
    library.SDL_GUIDToString.restype = None
    library.SDL_free.argtypes = [ctypes.c_void_p]
    library.SDL_free.restype = None
    return library


def sdl3_gamepad(
    device: int, mapping: str, name: str, *, library_path: str = XEMU_SDL
) -> dict[str, object]:
    """Observe SDL3's suite device and unambiguous GUID for stock port binding.

    The observer uses the consumer's effective mapping. The emulator's own
    mapped library and open pad FD are checked separately. This is not guest
    input evidence and does not inspect emulator private memory.
    """
    library = _sdl3_library(library_path)
    ids = None
    previous = os.environ.get("SDL_GAMECONTROLLERCONFIG")
    os.environ["SDL_GAMECONTROLLERCONFIG"] = mapping
    try:
        require(library.SDL_InitSubSystem(0x2000), "SDL3 gamepad initialization failed")
        count = ctypes.c_int()
        ids = library.SDL_GetGamepads(ctypes.byref(count))
        require(
            bool(ids) and 1 <= count.value <= SDL_MAX_GAMEPADS,
            "SDL3 gamepad topology unavailable",
        )
        matches = []
        guids = []
        for index in range(count.value):
            instance = ids[index]
            guid_buffer = ctypes.create_string_buffer(33)
            library.SDL_GUIDToString(
                library.SDL_GetJoystickGUIDForID(instance), guid_buffer, 33
            )
            guid = guid_buffer.value.decode("ascii")
            guids.append(guid)
            path = library.SDL_GetGamepadPathForID(instance)
            if path is None:
                continue
            info = Path(os.fsdecode(path)).stat()
            if stat.S_ISCHR(info.st_mode) and info.st_rdev == device:
                require(
                    library.SDL_GetGamepadNameForID(instance) == name.encode("utf-8"),
                    "SDL3 suite gamepad name differs",
                )
                matches.append(guid)
        require(len(matches) == 1, "SDL3 did not uniquely discover the suite pad")
        guid = matches[0]
        require(
            re.fullmatch(r"[a-f0-9]{32}", guid)
            and guid != "0" * 32
            and guids.count(guid) == 1,
            "SDL3 suite GUID is ambiguous",
        )
        expected_rows = [
            row for row in mapping.splitlines() if row.startswith(guid + ",")
        ]
        require(len(expected_rows) == 1, "Stock mapping does not select SDL3 GUID")
        return {
            "guid": guid,
            "discovered_gamepads": count.value,
            "matching_guid_gamepads": guids.count(guid),
            "suite_device_matched": True,
        }
    finally:
        if ids:
            library.SDL_free(ids)
        library.SDL_Quit()
        if previous is None:
            os.environ.pop("SDL_GAMECONTROLLERCONFIG", None)
        else:
            os.environ["SDL_GAMECONTROLLERCONFIG"] = previous
