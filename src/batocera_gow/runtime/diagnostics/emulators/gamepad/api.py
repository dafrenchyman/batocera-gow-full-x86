"""Bounded gamepad api observations for owned emulator diagnostics."""

import ctypes
import importlib.util
from _ctypes import CFuncPtr
from collections.abc import Mapping
from typing import TYPE_CHECKING, ClassVar, Protocol, TypedDict, runtime_checkable

from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.ctypes_abi import StructureFields


class GamepadDefinition(TypedDict):
    """Validated owned controller asset consumed by uinput and stock SDL."""

    name: str
    buttons: list[int]
    axes: list[int]
    hat: list[int]
    expected_sdl_counts: list[int]
    bus: int
    vendor: int
    product: int
    version: int
    guide_code: int
    start_code: int


@runtime_checkable
class NativePad(Protocol):
    """Owned uinput device; its creator releases all holds before closing."""

    fd: int

    def write(self, event_type: int, code: int, value: int) -> None:
        """Write one event without synchronizing the frame."""
        ...

    def syn(self) -> None:
        """Publish a complete event frame."""
        ...

    def close(self) -> None:
        """Release the owned device descriptor."""
        ...


@runtime_checkable
class EventCodes(Protocol):
    """Stock evdev event classes used by this controller."""

    EV_KEY: int
    EV_ABS: int


@runtime_checkable
class UInputBackend(Protocol):
    """Stock evdev native helper used to identify the created device."""

    def get_sysname(self, descriptor: int) -> str:
        """Return the kernel sysname for an owned uinput descriptor."""
        ...


@runtime_checkable
class EvdevAPI(Protocol):
    """Small stock evdev contract, imported only for native device creation."""

    ecodes: EventCodes
    _uinput: UInputBackend

    def AbsInfo(  # noqa: N802, PLR0913, PLR0917  # Stock evdev's six-field native ABI.
        self,
        value: int,
        minimum: int,
        maximum: int,
        fuzz: int,
        flat: int,
        resolution: int,
    ) -> object:  # Exact stock library API.
        """Construct the stock absolute-axis information record."""
        ...

    def UInput(  # noqa: N802, PLR0913  # Stock evdev constructor keywords.
        self,
        *,
        events: object,
        name: str,
        bustype: int,
        vendor: int,
        product: int,
        version: int,
    ) -> NativePad:  # Exact stock library API.
        """Create a suite-owned device with only declared capabilities."""
        ...


@runtime_checkable
class SDLAPI(Protocol):
    """Stock PySDL2 calls used to qualify the suite pad before configgen."""

    SDL_INIT_JOYSTICK: int
    SDL_InitSubSystem: CFuncPtr

    def SDL_version(self) -> "SDLVersion":  # noqa: N802  # Exact stock library API.
        """Construct the actual PySDL2 structure accepted by its pointer ABI."""
        ...

    def SDL_GetVersion(self, version: object) -> None:  # noqa: N802  # Exact stock library API.
        """Write the stock SDL version ABI."""
        ...

    def SDL_JoystickUpdate(self) -> None:  # noqa: N802  # Exact stock library API.
        """Refresh the current joystick state."""
        ...

    def SDL_NumJoysticks(self) -> int:  # noqa: N802  # Exact stock library API.
        """Return the current joystick count."""
        ...

    def SDL_JoystickPathForIndex(self, index: int) -> bytes | None:  # noqa: N802  # Exact stock library API.
        """Return the native event node for an SDL index."""
        ...

    def SDL_GetError(self) -> bytes | None:  # noqa: N802  # Exact stock library API.
        """Return ephemeral diagnostic bytes that must not be retained."""
        ...

    def SDL_JoystickOpen(self, index: int) -> object:  # noqa: N802  # Exact stock library API.
        """Open the suite pad for state qualification."""
        ...

    def SDL_JoystickClose(self, joystick: object) -> None:  # noqa: N802  # Exact stock library API.
        """Close this observer's reader without destroying uinput."""
        ...

    def SDL_JoystickName(self, joystick: object) -> bytes:  # noqa: N802  # Exact stock library API.
        """Return the discovered pad name."""
        ...

    def SDL_JoystickNumButtons(self, joystick: object) -> int:  # noqa: N802  # Exact stock library API.
        """Return the discovered button count."""
        ...

    def SDL_JoystickNumAxes(self, joystick: object) -> int:  # noqa: N802  # Exact stock library API.
        """Return the discovered axis count."""
        ...

    def SDL_JoystickNumHats(self, joystick: object) -> int:  # noqa: N802  # Exact stock library API.
        """Return the discovered hat count."""
        ...

    def SDL_JoystickGetGUID(self, joystick: object) -> object:  # noqa: N802  # Exact stock library API.
        """Return the stock value-type GUID."""
        ...

    def SDL_JoystickGetGUIDString(  # noqa: N802  # Exact stock library API.
        self, guid: object, buffer: object, size: int
    ) -> None:
        """Write the GUID's hexadecimal representation."""
        ...

    def SDL_JoystickGetButton(self, joystick: object, index: int) -> int:  # noqa: N802  # Exact stock library API.
        """Read one qualified button."""
        ...

    def SDL_JoystickGetAxis(self, joystick: object, index: int) -> int:  # noqa: N802  # Exact stock library API.
        """Read one qualified axis."""
        ...

    def SDL_JoystickGetHat(self, joystick: object, index: int) -> int:  # noqa: N802  # Exact stock library API.
        """Read one qualified hat."""
        ...

    def SDL_QuitSubSystem(self, flags: int) -> None:  # noqa: N802  # Exact stock library API.
        """Close only the observer's initialized subsystem."""
        ...


class SDLVersion(ctypes.Structure):
    """SDL2's three-byte public version ABI."""

    _fields_: ClassVar["StructureFields"] = [
        ("major", ctypes.c_uint8),
        ("minor", ctypes.c_uint8),
        ("patch", ctypes.c_uint8),
    ]
    # ctypes' metaclass creates and initializes these native field descriptors.
    major: int  # pyright: ignore[reportUninitializedInstanceVariable]
    minor: int  # pyright: ignore[reportUninitializedInstanceVariable]
    patch: int  # pyright: ignore[reportUninitializedInstanceVariable]


class UdevDevice(Protocol):
    """Read-only stock classification properties for a device number."""

    properties: Mapping[str, str]


class UdevDevices(Protocol):
    """Stock pyudev device-number lookup used instead of trusting node names."""

    def from_device_number(self, context: object, kind: str, number: int) -> UdevDevice:
        """Resolve properties for the exact kernel character-device number."""
        ...


@runtime_checkable
class UdevAPI(Protocol):
    """Optional stock pyudev calls needed by native consumption checks."""

    Devices: UdevDevices

    def Context(self) -> object:  # noqa: N802  # Exact stock library API.
        """Create an observer context without publishing metadata."""
        ...


def stock_evdev() -> EvdevAPI:
    """Load stock evdev only when creating a native controller."""
    module = importlib.import_module("evdev")
    if not isinstance(module, EvdevAPI):
        message = "Stock evdev contract unavailable"
        raise ProbeError(message)
    return module


def stock_sdl() -> SDLAPI:
    """Load stock SDL2 bindings without borrowing host libraries."""
    module = importlib.import_module("sdl2")
    if not isinstance(module, SDLAPI):
        message = "Stock SDL contract unavailable"
        raise ProbeError(message)
    return module


def stock_udev() -> UdevAPI:
    """Load the stock read-only device classification observer."""
    module = importlib.import_module("pyudev")
    if not isinstance(module, UdevAPI):
        message = "Stock udev contract unavailable"
        raise ProbeError(message)
    return module
