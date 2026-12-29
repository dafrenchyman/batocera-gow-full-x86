"""Bounded gamepad observation observations for owned emulator diagnostics."""

import ctypes
import os
import stat
from _ctypes import CFuncPtr
from pathlib import Path
from typing import ClassVar, Protocol

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    MAX_PROCFS_BYTES,
    MAX_UDEV_RECORD_BYTES,
    PROC_MAP_REQUIRED_FIELDS,
    SDL_LOG_DEBUG_PRIORITY,
    SDL_LOG_INPUT_CATEGORY,
)


def loaded_object_observation(
    symbol: CFuncPtr,
    inventory_path: Path,  # Native symbol ABI.
) -> dict[str, object]:
    """Bind an actual function address to the inventoried file's mapped inode.

    Unexpected mapping names never leave the process. A version string or a
    library found on disk cannot establish loaded-object provenance.
    """
    address = ctypes.cast(symbol, ctypes.c_void_p).value
    if address is None:
        return {"status": "unavailable"}
    try:
        descriptor = os.open(inventory_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                return {"status": "unsafe"}
            with Path("/proc/self/maps").open("rb") as maps:
                raw = maps.read(1024 * 1024 + 1)
            if len(raw) > MAX_PROCFS_BYTES:
                return {"status": "oversize"}
            for line in raw.splitlines():
                fields = line.split(maxsplit=5)
                if len(fields) < PROC_MAP_REQUIRED_FIELDS:
                    continue
                start, end = (int(value, 16) for value in fields[0].split(b"-"))
                major, minor = (int(value, 16) for value in fields[3].split(b":"))
                if (
                    start <= address < end
                    and b"x" in fields[1]
                    and os.makedev(major, minor) == info.st_dev
                    and int(fields[4]) == info.st_ino
                ):
                    return {
                        "status": "mapped",
                        "inventory_path": str(inventory_path),
                    }
    except OSError as error:
        return {"status": "unavailable", "errno": error.errno}
    return {"status": "different-object"}


class SDLDiscoveryMode:
    """Observe the stock discovery branch without changing hints or discovery.

    Only fixed SDL input-log categories survive. Restore the borrowed logger
    and its priority even when initialization fails; do not retain log bytes.
    """

    CALLBACK: ClassVar[type[CFuncPtr]] = ctypes.CFUNCTYPE(
        None, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_char_p
    )
    MESSAGES: ClassVar[dict[bytes, str]] = {
        b"Using udev for joystick device discovery": "udev_selected",
        b"udev disabled by SDL_JOYSTICK_DISABLE_UDEV": "fallback_disabled",
        b"Container detected, disabling udev integration": "fallback_sandbox",
        b"udev init failed, disabling udev integration": "fallback_init_failed",
    }

    def __init__(self, library: ctypes.CDLL) -> None:
        """Borrow the current SDL logger and replace it until explicit close."""
        self.library: ctypes.CDLL = library
        self.observed: dict[str, bool] = {}
        self.original: CFuncPtr = self.CALLBACK()
        self.userdata: ctypes.c_void_p = ctypes.c_void_p()
        library.SDL_LogGetOutputFunction.argtypes = [
            ctypes.POINTER(self.CALLBACK),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        library.SDL_LogGetOutputFunction.restype = None
        library.SDL_LogSetOutputFunction.argtypes = [self.CALLBACK, ctypes.c_void_p]
        library.SDL_LogSetOutputFunction.restype = None
        library.SDL_LogGetPriority.argtypes = [ctypes.c_int]
        library.SDL_LogGetPriority.restype = ctypes.c_int
        library.SDL_LogSetPriority.argtypes = [ctypes.c_int, ctypes.c_int]
        library.SDL_LogSetPriority.restype = None
        library.SDL_LogGetOutputFunction(
            ctypes.byref(self.original), ctypes.byref(self.userdata)
        )
        self.priority: int = int(library.SDL_LogGetPriority(7))
        self.callback: CFuncPtr = self.CALLBACK(self.observe)
        library.SDL_LogSetOutputFunction(self.callback, None)
        library.SDL_LogSetPriority(7, min(self.priority, 2))

    def observe(
        self, _userdata: int | None, category: int, priority: int, message: bytes | None
    ) -> None:
        """Classify only exact upstream messages, forwarding prior log behavior."""
        if (
            category == SDL_LOG_INPUT_CATEGORY
            and priority == SDL_LOG_DEBUG_PRIORITY
            and message is not None
            and message in self.MESSAGES
        ):
            self.observed[self.MESSAGES[message]] = True
        if self.original and (
            category != SDL_LOG_INPUT_CATEGORY or priority >= self.priority
        ):
            self.original(self.userdata, category, priority, message)

    def close(self) -> None:
        """Restore the borrowed SDL logger before dropping callback references."""
        self.library.SDL_LogSetPriority(7, self.priority)
        self.library.SDL_LogSetOutputFunction(self.original, self.userdata)


class JoystickDiscoveryAPI(Protocol):
    """Borrowed stock SDL discovery calls, without controller overrides."""

    def SDL_JoystickUpdate(self) -> None:  # noqa: N802  # Exact stock library API.
        """Refresh joystick discovery through the stock SDL implementation."""
        ...

    def SDL_NumJoysticks(self) -> int:  # noqa: N802  # Exact stock library API.
        """Return the current number of stock-discovered joysticks."""
        ...

    def SDL_JoystickPathForIndex(self, index: int) -> bytes | None:  # noqa: N802  # Exact stock library API.
        """Return an ephemeral event-node path, or no path."""
        ...

    def SDL_GetError(self) -> bytes | None:  # noqa: N802  # Exact stock library API.
        """Return ephemeral error bytes without retaining their contents."""
        ...


class SDLGamepadDiscovery:
    """Match the actual SDL device while retaining only first/latest counters.

    Paths, names and SDL error bytes are never retained. Evidence is diagnostic,
    not a substitute for opening and qualifying the discovered controller.
    """

    def __init__(self, sdl: JoystickDiscoveryAPI, device: int) -> None:
        """Borrow discovery calls and bind only the suite's kernel device number."""
        self.sdl: JoystickDiscoveryAPI
        self.device: int
        self.sdl, self.device = sdl, device
        self.evidence: dict[str, object] = {
            "polls": 0,
            "first": None,
            "latest": None,
        }
        self.polls: int = 0

    def poll(self) -> int | None:
        """Return SDL index plus one only on an exact character-device match.

        Existing filesystem failures still raise after recording numeric errno;
        a diagnostic must not turn an inaccessible candidate into success.
        """
        self.polls += 1
        observation: dict[str, object] = {
            "joysticks": None,
            "checked": 0,
            "pathless": 0,
            "matching_index": None,
            "path_stat_errno": None,
        }
        checked, pathless = 0, 0
        try:
            self.sdl.SDL_JoystickUpdate()
            count = self.sdl.SDL_NumJoysticks()
            observation["joysticks"] = count
            for index in range(count):
                node = self.sdl.SDL_JoystickPathForIndex(index)
                checked += 1
                if not node:
                    pathless += 1
                    continue
                info = Path(os.fsdecode(node)).stat()
                if stat.S_ISCHR(info.st_mode) and info.st_rdev == self.device:
                    observation["matching_index"] = index
                    return index + 1
        except OSError as error:
            observation["path_stat_errno"] = error.errno
            raise
        else:
            return None
        finally:
            observation.update(
                checked=checked,
                pathless=pathless,
                sdl_error_present=bool(self.sdl.SDL_GetError()),
            )
            self.evidence["polls"] = self.polls
            if self.evidence["first"] is None:
                self.evidence["first"] = observation
            self.evidence["latest"] = observation


def gamepad_device_observation(
    node: Path, device: int, udev_data: Path = Path("/run/udev/data")
) -> dict[str, object]:
    """Read only the suite node and its bounded, no-follow udev record.

    Classification values are reduced to fixed categories. Missing, unsafe or
    unreadable metadata remains an observation, never publication authority.
    """
    result: dict[str, object] = {}
    try:
        descriptor = os.open(
            node, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            info = os.fstat(descriptor)
            result["node"] = {
                "status": "opened",
                "identity_matches": stat.S_ISCHR(info.st_mode)
                and info.st_rdev == device,
            }
        finally:
            os.close(descriptor)
    except OSError as error:
        result["node"] = {"status": "unavailable", "errno": error.errno}
    record = udev_data / f"c{os.major(device)}:{os.minor(device)}"
    try:
        descriptor = os.open(
            record, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                result["udev"] = {"status": "unsafe"}
                return result
            raw = os.read(descriptor, 4097)
        finally:
            os.close(descriptor)
    except FileNotFoundError:
        result["udev"] = {"status": "missing"}
        return result
    except OSError as error:
        result["udev"] = {"status": "unavailable", "errno": error.errno}
        return result
    if len(raw) > MAX_UDEV_RECORD_BYTES:
        result["udev"] = {"status": "oversize"}
        return result
    properties = {}
    for key in (
        "ID_INPUT",
        "ID_INPUT_JOYSTICK",
        "ID_INPUT_KEY",
        "ID_INPUT_KEYBOARD",
        "ID_INPUT_MOUSE",
        "ID_INPUT_ACCELEROMETER",
        "ID_INPUT_TOUCHSCREEN",
        "ID_CLASS",
    ):
        prefix = b"E:" + key.encode("ascii") + b"="
        values = [
            line[len(prefix) :] for line in raw.splitlines() if line.startswith(prefix)
        ]
        if not values:
            value = "absent"
        elif len(values) != 1:
            value = "ambiguous"
        elif key == "ID_CLASS" and values[0] == b"joystick":
            value = "joystick"
        else:
            value = "1" if values[0] == b"1" else "other"
        properties[key] = value
    result["udev"] = {"status": "read", "properties": properties}
    return result
