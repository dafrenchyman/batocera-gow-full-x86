"""Owned stock emulator native launch and Guide+Start exit diagnostic.

Run only as native Cmd through the packaged supervisor and entrypoint. The
coordinator validates effective mounts and isolation before renewing the lease.
Private media selection reuses the maintained mounted-media implementation.
"""

import base64
import configparser
import contextlib
import ctypes
import filecmp
import importlib
import importlib.util
import json
import os
import re
import runpy
import secrets
import select
import signal
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
import xml.etree.ElementTree as ET
from _ctypes import CFuncPtr
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict
from functools import partial
from pathlib import Path
from types import FrameType
from typing import TYPE_CHECKING, ClassVar, Protocol, TypedDict, runtime_checkable

from batocera_gow.runtime import native_gamepad, xenia_install, xenia_process
from batocera_gow.runtime.duckstation_backend import active_backend
from batocera_gow.runtime.duckstation_install import (
    OVERRIDE_NAME,
    command_asset,
    launcher_environment,
)
from batocera_gow.runtime.duckstation_wrapper import CasePreservingConfigParser
from batocera_gow.runtime.emulator_lifecycle import (
    BlankCheckpointError,
    EmulatorLifecycle,
    ExitBudgets,
    MrBoomCompletion,
    MrBoomLifecycle,
    Observation,
    PrivateOutput,
    ProcessIdentity,
    TransitionError,
    stock_termination,
)
from batocera_gow.runtime.input_transport import (
    OwnedProcess,
    live,
    node_identity,
    process_stat,
)
from batocera_gow.runtime.integration_cases import NATIVE_REPLAY_RECORD
from batocera_gow.runtime.integration_logs import (
    contain_duckstation_logs,
    settled_source_log,
    source_log_exit_admitted,
    validate_duckstation_logs,
)
from batocera_gow.runtime.media_catalog import (
    DUCKSTATION_PACKAGE_SOURCE,
    MRBOOM_CONTENT,
    XEMU_HDD,
    XEMU_HDD_USE,
    XEMU_PACKAGE_SOURCE,
    XEMU_SDL,
    EmulatorCase,
    emulator_case,
    load_catalog,
    object_record,
)
from batocera_gow.runtime.mounted_media import (
    MediaError,
    MediaSelection,
    inspect_media,
    inspect_xiso,
    read_selection,
    select_media,
    select_stock_mrboom,
    write_selection,
)
from batocera_gow.runtime.native_diagnostics import (
    Desktop,
    DiagnosticError,
    capture_checkpoint,
    input_lease_refusal_causes,
    input_permitted,
    publish_selected_log,
    transport_ready,
)
from batocera_gow.runtime.native_frontend import capture_native, native_status
from batocera_gow.runtime.native_keyboard import process_receipt, read_ioctl_bits
from batocera_gow.runtime.native_stock_lifecycle import (
    ArgumentsPendingError,
    command_line,
)
from batocera_gow.runtime.resolution_adapter import ProducerMode, load_producer_mode
from batocera_gow.runtime.resolution_contract import collect_resolution_contract
from batocera_gow.runtime.resources import RUNTIME_ROOT, publish_json
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from batocera_gow.runtime.session_process import unreaped_child_identity
from batocera_gow.runtime.session_timing import (
    inspect_retroarch_hotkey_delay,
    inspect_retroarch_timing,
)
from batocera_gow.runtime.source_log_supervisor import SourceLogLauncher
from batocera_gow.runtime.stock_contract import (
    STOCK_LOOKUP_REFUSAL,
    STOCK_UNKNOWN_EMULATOR,
    StockContract,
)
from batocera_gow.runtime.stock_shortcut_service import request as native_request
from batocera_gow.runtime.system_pipe_scan import sample_pipe_writers
from batocera_gow.runtime.system_winebus import checked_readiness
from batocera_gow.runtime.transport_input_events import drain_input_events

from . import legacy_hotkey_metadata, xenia
from .renderer_provider import actor_receipt, clock_record
from .transport_probe import (
    CONTEXT as LEGACY_CONTEXT,
)
from .transport_probe import (
    Probe,
    ProbeError,
    require,
    wait_for,
)

if TYPE_CHECKING:
    # Structure._fields_ has no public equivalent to the exact stubs' field type.
    from _ctypes import _CDataType  # pyright: ignore[reportPrivateUsage]

    _StructureFields = Sequence[
        tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]
    ]

CATALOG = Path("/usr/share/emulationstation/es_systems.cfg")
HOTKEYGEN = Path("/usr/bin/hotkeygen")
ROMS = Path("/home/retro/userdata/roms")
LAUNCH_ROMS = Path("/userdata/roms")
PROFILE = Path("/userdata/system/configs/emulationstation/es_input.cfg")
DUCKSTATION_SETTINGS = Path("/userdata/system/configs/duckstation/settings.ini")
XEMU_CONFIG = Path("/userdata/system/configs/xemu/xemu.toml")
XEMU_FILES = {
    "flashrom_path": "/userdata/bios/Complex_4627.bin",
    "bootrom_path": "/userdata/bios/mcpx_1.0.bin",
    "hdd_path": "/userdata/saves/xbox/xbox_hdd.qcow2",
    "eeprom_path": "/userdata/saves/xbox/xemu_eeprom.bin",
}
ASSERTIONS = "stock-native-observed-exit-v3"
CONTROLS = (
    "none",
    "withhold-readiness",
    "withhold-chord",
    "wrong-window",
    "pre-chord-death",
    "launcher-error",
    "early-native-exit",
)

# Bounds belong to the pinned stock schemas and private diagnostic contract.
SDL_CONTROL_COUNTS = 3
SDL_GUID_LENGTH = 32
MAX_RESET_HELPER_ARGV_BYTES = 4096
MAX_DAEMON_READER_FDS = 256
MAX_DAEMON_FDINFO_BYTES = 4096
MAX_DAEMON_READER_SAMPLES = 3
MAX_LEGACY_CHORD_EVENTS = 16
LEGACY_CHORD_SECONDS = 2
LEGACY_CHORD_HOLD_SECONDS = 0.25
LEGACY_CHORD_QUIET_SECONDS = 0.05
MRBOOM_CORE_HZ = 60
LEGACY_EXIT_RELATIVE_EVENT = 2
LEGACY_EXIT_AXIS_VALUE = -10000
SDL_MAPPING_PREFIX_FIELDS = 2
SDL_MAX_GAMEPADS = 64
SDL_LOG_INPUT_CATEGORY = 7
SDL_LOG_DEBUG_PRIORITY = 2
MAX_EVENT_CODE = 0xFFFF
MAX_ENVIRONMENT_BYTES = 262144
MAX_METADATA_BYTES = 65536
MAX_PROCFS_BYTES = 1024 * 1024
MAX_UDEV_RECORD_BYTES = 4096
MAX_LEADER_STAT_BYTES = 4096
MAX_FIRST_USE_BYTES = 4096
MAX_XENIA_CANDIDATE_OBSERVATIONS = 8
PROC_MAP_REQUIRED_FIELDS = 5
PROC_STAT_REQUIRED_FIELDS = 20
STOCK_XBOX_HDD_BYTES = 4521984
MIN_RENDER_WIDTH = 256
MIN_RENDER_HEIGHT = 224
MIN_RENDER_COLORS = 2
MAX_EXCEPTION_BYTES = 8192
MAX_EXCEPTION_LINES = 128
MAX_EXCEPTION_FRAMES = 8
MAX_ERRNO = 4095
MAX_STARTUP_LINES = 256
LINUX_INPUT_MAJOR = 13
MAX_X11_VISUAL = 0xFFFFFFFF
DUCKSTATION_VISUAL_ARGUMENT_FIELDS = 7
DUCKSTATION_ARGUMENT_FIELDS = 5
NEWLINE_BYTE = 10
SDL_AXIS_QUALIFICATION_THRESHOLD = -16000


def _record(value: object) -> dict[str, object]:
    """Borrow a mutable report object, rejecting malformed external records."""
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Native observation object malformed"
        raise ProbeError(message)
    return value


def _records(value: object) -> list[dict[str, object]]:
    """Validate a transport source list without assuming JSON field types."""
    if not isinstance(value, list):
        message = "Native observation list malformed"
        raise ProbeError(message)
    return [_record(item) for item in value]


def _text(value: object) -> str:
    """Require a string without disclosing a rejected private value."""
    if not isinstance(value, str):
        message = "Native observation text malformed"
        raise ProbeError(message)
    return value


def _integer(value: object) -> int:
    """Require an integer rather than accepting JSON booleans as device IDs."""
    if isinstance(value, bool) or not isinstance(value, int):
        message = "Native observation integer malformed"
        raise ProbeError(message)
    return value


def _strings(value: object) -> list[str]:
    """Borrow an error list only after validating its public text entries."""
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        message = "Native observation text list malformed"
        raise ProbeError(message)
    return value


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


def _integer_list(value: object) -> list[int]:
    """Validate controller event codes before granting them to uinput."""
    if not isinstance(value, list):
        message = "Suite gamepad event list malformed"
        raise ProbeError(message)
    return [_integer(item) for item in value]


def _gamepad_definition(path: Path) -> GamepadDefinition:
    """Read the staged suite asset, never a file adjacent to installed source."""
    value = _record(json.loads(path.read_text(encoding="utf-8")))
    definition: GamepadDefinition = {
        "name": _text(value["name"]),
        "buttons": _integer_list(value["buttons"]),
        "axes": _integer_list(value["axes"]),
        "hat": _integer_list(value["hat"]),
        "expected_sdl_counts": _integer_list(value["expected_sdl_counts"]),
        "bus": _integer(value["bus"]),
        "vendor": _integer(value["vendor"]),
        "product": _integer(value["product"]),
        "version": _integer(value["version"]),
        "guide_code": _integer(value["guide_code"]),
        "start_code": _integer(value["start_code"]),
    }
    require(
        definition["name"]
        and len(definition["expected_sdl_counts"]) == SDL_CONTROL_COUNTS
        and definition["guide_code"] in definition["buttons"]
        and definition["start_code"] in definition["buttons"]
        and all(
            0 <= code <= MAX_EVENT_CODE
            for codes in (definition["buttons"], definition["axes"], definition["hat"])
            for code in codes
        ),
        "Suite gamepad definition invalid",
    )
    return definition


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

    _fields_: ClassVar["_StructureFields"] = [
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


class HotkeysGenerator(Protocol):
    """Stock configgen's authoritative shortcut declaration."""

    def getHotkeysContext(self) -> dict[str, object]:  # noqa: N802  # Exact stock library API.
        """Return the stock shortcut context, never a project replacement."""
        ...


@runtime_checkable
class DuckstationGeneratorAPI(Protocol):
    """Stock firmware lookup and shortcut generator used by the Qt backend."""

    bios_lists: object

    def find_bios(self, lists: object) -> Mapping[str, str]:
        """Return stock-recognized firmware names without copying content."""
        ...

    def DuckstationGenerator(self) -> HotkeysGenerator:  # noqa: N802  # Exact stock library API.
        """Construct the unchanged stock shortcut generator."""
        ...


@runtime_checkable
class XemuGeneratorAPI(Protocol):
    """Stock xemu shortcut declaration."""

    def XemuGenerator(self) -> HotkeysGenerator:  # noqa: N802  # Exact stock library API.
        """Construct the unchanged stock generator."""
        ...


@runtime_checkable
class LibretroGeneratorAPI(Protocol):
    """Stock RetroArch shortcut declaration."""

    def LibretroGenerator(self) -> HotkeysGenerator:  # noqa: N802  # Exact stock library API.
        """Construct the unchanged stock generator."""
        ...


@runtime_checkable
class V44DuckstationFirmwareAPI(Protocol):
    """The inspected44 stock firmware discovery function."""

    def _find_bios(self) -> Mapping[str, str]:
        """Return stock-recognized firmware names without copying content."""
        ...


@runtime_checkable
class HotkeyContextAPI(Protocol):
    """Selected44 stock conversion from declared keys to the live numeric mapping."""

    def get_hotkeys_context(
        self, context: dict[str, object], *, include_common: bool
    ) -> dict[str, object]:
        """Use the daemon's unchanged conversion without adding common actions."""
        ...


def _hotkeys(path: Path) -> dict[str, object]:
    """Read a stock context as typed JSON without preserving private text."""
    return _record(json.loads(path.read_text(encoding="utf-8")))


def _stock_sources(probe: Probe) -> list[dict[str, object]]:
    """Validate transport sources before reading producer identities."""
    return _records(probe.status().get("sources", []))


def _exit_binding(context: dict[str, object]) -> object:
    """Read the stock exit action only after validating its keys object."""
    return _record(context["keys"]).get("exit")


def _validate_exit_context(
    observed: dict[str, object],
    expected: dict[str, object],
    backend: str,
    *,
    numeric: bool = False,
) -> None:
    """Keep all backends on the unchanged stock generator's exit action."""
    declared = expected
    if numeric:
        stock = importlib.import_module("hotkeygen.utils")
        if not isinstance(stock, HotkeyContextAPI):
            message = "Stock live context conversion unavailable"
            raise ProbeError(message)
        expected = stock.get_hotkeys_context(expected, include_common=False)
    require(
        observed["name"] == expected["name"]
        and _exit_binding(observed) == _exit_binding(expected),
        "Unchanged stock generator exit context missing",
    )
    if backend in ("duckstation", "xemu", "xenia-canary"):
        require(
            _exit_binding(declared) == ["KEY_LEFTALT", "KEY_F4"],
            "Unchanged stock standalone exit binding missing",
        )
    if backend == "xemu":
        require(observed["name"] == "xemu", "Unchanged stock xemu exit context missing")


def _optional_record(value: object) -> dict[str, object] | None:
    """Keep absent optional diagnostics absent instead of inventing evidence."""
    return None if value is None else _record(value)


def _opened_input_devices(pid: int) -> set[tuple[int, int]]:
    """Observe exact opened Linux input device numbers for a pinned process."""
    opened: set[tuple[int, int]] = set()
    for path in Path(f"/proc/{pid}/fd").iterdir():
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        if stat.S_ISCHR(info.st_mode) and os.major(info.st_rdev) == LINUX_INPUT_MAJOR:
            opened.add((os.major(info.st_rdev), os.minor(info.st_rdev)))
    return opened


def _process_environment(pid: int, selected: Sequence[bytes]) -> dict[bytes, bytes]:
    """Read bounded selected stock fields; never retain other environment bytes."""
    with Path(f"/proc/{pid}/environ").open("rb") as stream:
        raw = stream.read(262145)
    require(
        len(raw) <= MAX_ENVIRONMENT_BYTES, "Native process environment exceeds limit"
    )
    environment: dict[bytes, bytes] = {}
    for entry in raw.split(b"\0"):
        key, separator, value = entry.partition(b"=")
        if separator and key in selected:
            require(key not in environment, "Duplicate native stock environment")
            environment[key] = value
    return environment


def _stock_evdev() -> EvdevAPI:
    """Load stock evdev only when creating a native controller."""
    module = importlib.import_module("evdev")
    if not isinstance(module, EvdevAPI):
        message = "Stock evdev contract unavailable"
        raise ProbeError(message)
    return module


def _stock_sdl() -> SDLAPI:
    """Load stock SDL2 bindings without borrowing host libraries."""
    module = importlib.import_module("sdl2")
    if not isinstance(module, SDLAPI):
        message = "Stock SDL contract unavailable"
        raise ProbeError(message)
    return module


def _stock_udev() -> UdevAPI:
    """Load the stock read-only device classification observer."""
    module = importlib.import_module("pyudev")
    if not isinstance(module, UdevAPI):
        message = "Stock udev contract unavailable"
        raise ProbeError(message)
    return module


def _stock_duckstation_generator() -> DuckstationGeneratorAPI:
    """Load stock PS1 firmware and shortcut declarations without replacing them."""
    module = importlib.import_module(
        "configgen.generators.duckstation.duckstationGenerator"
    )
    if not isinstance(module, DuckstationGeneratorAPI):
        message = "Stock DuckStation generator contract unavailable"
        raise ProbeError(message)
    return module


def _stock_xemu_generator() -> XemuGeneratorAPI:
    """Load the stock Xbox shortcut declaration."""
    module = importlib.import_module("configgen.generators.xemu.xemuGenerator")
    if not isinstance(module, XemuGeneratorAPI):
        message = "Stock xemu generator contract unavailable"
        raise ProbeError(message)
    return module


def _stock_libretro_generator() -> LibretroGeneratorAPI:
    """Load the stock RetroArch shortcut declaration."""
    module = importlib.import_module("configgen.generators.libretro.libretroGenerator")
    if not isinstance(module, LibretroGeneratorAPI):
        message = "Stock libretro generator contract unavailable"
        raise ProbeError(message)
    return module


def _suite_profile() -> ET.Element | None:
    """Read only the suite-generated controller XML in the disposable home."""
    root = ET.parse(PROFILE)  # noqa: S314  # Fixed suite-owned generated XML, not media.
    return root.getroot().find("inputConfig")


def _profile_button(profile: ET.Element | None, name: str) -> str:
    """Read a required stock-generated button binding with explicit failure."""
    if profile is None:
        message = "Stock controller profile missing"
        raise ProbeError(message)
    item = profile.find(f"input[@name='{name}']")
    if item is None:
        message = "Stock controller button missing"
        raise ProbeError(message)
    return _text(item.get("id"))


class CoreInfo(ctypes.Structure):
    """The stable libretro retro_system_info ABI, queried without retro_init."""

    _fields_: ClassVar["_StructureFields"] = [
        ("library_name", ctypes.c_char_p),
        ("library_version", ctypes.c_char_p),
        ("valid_extensions", ctypes.c_char_p),
        ("need_fullpath", ctypes.c_bool),
        ("block_extract", ctypes.c_bool),
    ]
    # ctypes' metaclass creates and initializes these native field descriptors.
    library_name: bytes | None  # pyright: ignore[reportUninitializedInstanceVariable]
    library_version: bytes | None  # pyright: ignore[reportUninitializedInstanceVariable]


def parse_retroarch_version(metadata: str) -> str:
    """Extract one stock ``Version:`` record, never compiler or build-date numbers.

    Args:
        metadata: Captured output from the packaged RetroArch ``--version``.

    Returns:
        The numeric RetroArch version without its build date.

    Raises:
        ProbeError: If the version record is missing, malformed or duplicated.
    """
    records = [line for line in metadata.splitlines() if line.startswith("Version:")]
    require(len(records) == 1, "Actual RetroArch version metadata missing or ambiguous")
    version = re.fullmatch(
        r"Version: ([0-9]+\.[0-9]+\.[0-9]+) "
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
        r"(?:[1-9]|[12][0-9]|3[01]) [0-9]{4}",
        records[0],
    )
    if version is None:
        message = "Actual RetroArch version metadata malformed"
        raise ProbeError(message)
    return version.group(1)


def _close_partial_output(
    *, output: PrivateOutput, writer: int, failure: BaseException
) -> None:
    """Close both acquired pipe ends without replacing a later creation error."""
    for role in ("writer", "reader"):
        try:
            if role == "writer":
                os.close(writer)
            else:
                output.close()
        except (OSError, RuntimeError) as error:
            failure.add_note(
                json.dumps(
                    {
                        "operation": "close-private-output-" + role,
                        "class": type(error).__name__,
                        "errno": error.errno if isinstance(error, OSError) else None,
                        "message": str(error)[:8192],
                    }
                )
            )


class _MetadataCommand:
    """Own informational child output through execution, retention and cleanup."""

    def __init__(
        self,
        arguments: list[str],
        *,
        role: str,
        directory: Path | None,
        environment: Mapping[str, str] | None,
    ) -> None:
        self.output, self.stdout_writer = PrivateOutput.open_pipe()
        try:
            self.errors, self.stderr_writer = PrivateOutput.open_pipe()
        except BaseException as error:
            _close_partial_output(
                output=self.output, writer=self.stdout_writer, failure=error
            )
            raise
        self.arguments = arguments
        self.role = role
        self.directory = directory
        self.environment = environment
        self.child: subprocess.Popen[bytes] | None = None
        self.failure: BaseException | None = None
        self.observation: dict[str, object] = {
            "schema": 1,
            "role": role,
            "started_monotonic": time.monotonic(),
            "timeout_seconds": 5,
            "output_observation": "ready-before-creation",
            "process_coverage": "not-observed",
            "requested_argv": arguments,
        }

    def execute(self) -> tuple[bytes | None, bytes | None]:
        """Read both streams within the original execution and settlement bounds."""
        try:
            self.child = subprocess.Popen(  # noqa: S603 - fixed installed informational command at each caller.
                self.arguments,
                stdout=self.stdout_writer,
                stderr=self.stderr_writer,
                env=self.environment,
            )
        finally:
            os.close(self.stdout_writer)
            os.close(self.stderr_writer)
        self.observation["pid"] = self.child.pid
        try:
            parent, start = unreaped_child_identity(self.child)
            self.observation.update(parent=parent, start=start)
        except (ProcessLookupError, FileNotFoundError):
            self.observation["process_coverage"] = "missed"
        except OSError as error:
            self.observation["process_coverage"] = "unavailable"
            self.observation["observation_error"] = {
                "class": type(error).__name__,
                "errno": error.errno,
            }
        else:
            self.observation["process_coverage"] = "observed"
        self.child.wait(timeout=5)
        settle = time.monotonic() + 0.25
        stdout = self.output.read_complete(timeout=0.25)
        remaining = settle - time.monotonic()
        stderr = self.errors.read_complete(timeout=remaining) if remaining > 0 else None
        require(
            stdout is not None and stderr is not None,
            "Actual metadata output incomplete",
        )
        return stdout, stderr

    def stop(self) -> None:
        """Settle only this child, retaining a cleanup failure behind the original."""
        try:
            if self.child is not None and self.child.poll() is None:
                self.child.terminate()
                try:
                    self.child.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.child.kill()
                    self.child.wait(timeout=1)
        except (OSError, subprocess.SubprocessError) as error:
            self.observation["cleanup_failure"] = {
                "class": type(error).__name__,
                "message": str(error)[:8192],
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if self.failure is None:
                self.failure = error

    def retain(self) -> None:
        """Snapshot original bytes before fallible metadata publication."""
        settle = time.monotonic() + 0.25
        self.output.read_complete(timeout=0.25)
        remaining = settle - time.monotonic()
        if remaining > 0:
            self.errors.read_complete(timeout=remaining)
        original, state = self.output.snapshot_original()
        diagnostic, diagnostic_state = self.errors.snapshot_original()
        self.observation.update(
            returncode=self.child.returncode if self.child is not None else None,
            exit_observed=self.child is not None and self.child.returncode is not None,
            stdout_eof=state["eof"],
            stderr_eof=diagnostic_state["eof"],
            stdout_state=state,
            stderr_state=diagnostic_state,
            stdout_base64=base64.b64encode(original).decode("ascii"),
            stderr_base64=base64.b64encode(diagnostic).decode("ascii"),
            failure=(
                {
                    "class": type(self.failure).__name__,
                    "message": str(self.failure)[:8192],
                    "errno": self.failure.errno
                    if isinstance(self.failure, OSError)
                    else None,
                }
                if self.failure is not None
                else None
            ),
        )
        if isinstance(self.failure, subprocess.TimeoutExpired):
            self.failure.output, self.failure.stderr = original, diagnostic
        if self.directory is not None:
            try:
                publish_json(
                    self.directory / (self.role + "-metadata-private.json"),
                    self.observation,
                )
            except (OSError, RuntimeError, ValueError, TypeError) as error:
                if self.failure is None:
                    self.failure = error
                else:
                    self.failure.add_note(
                        "Metadata output retention failed: " + type(error).__name__
                    )

    def finish(self) -> None:
        """Preserve retention-before-close ordering even during cancellation."""
        try:
            self.stop()
            self.retain()
        finally:
            for close in (self.output.close, self.errors.close):
                try:
                    close()
                except (OSError, RuntimeError) as error:
                    if self.failure is None:
                        self.failure = error
        if self.failure is not None:
            raise self.failure


class _XeniaFirstUseCommand:
    """Own the first-use helper and its output within one fixed deadline."""

    def __init__(
        self,
        *,
        argv: list[str],
        environment: Mapping[str, str],
        directory: Path,
        operation: dict[str, object],
    ) -> None:
        self.output, self.stdout_writer = PrivateOutput.open_pipe()
        try:
            self.errors, self.stderr_writer = PrivateOutput.open_pipe()
        except BaseException as error:
            _close_partial_output(
                output=self.output, writer=self.stdout_writer, failure=error
            )
            raise
        self.argv = argv
        self.environment = environment
        self.directory = directory
        self.operation = operation
        self.child: subprocess.Popen[bytes] | None = None
        self.pin: OwnedProcess | None = None
        self.failure: BaseException | None = None
        self.stderr_at_refusal: dict[str, object] | None = None

    def execute(self, deadline: float) -> bytes | None:
        """Run and drain inside the existing ten-second helper deadline."""
        try:
            self.operation["output_observation"] = "ready-before-creation"
            publish_json(
                self.directory / "xenia-first-use-operation.json", self.operation
            )
            self.child = subprocess.Popen(  # noqa: S603 - immutable stock Wine and installed first-use helper.
                self.argv,
                env=self.environment,
                stdout=self.stdout_writer,
                stderr=self.stderr_writer,
            )
        finally:
            os.close(self.stdout_writer)
            os.close(self.stderr_writer)
        self.operation["pid"] = self.child.pid
        try:
            self.pin = OwnedProcess(self.child.pid)
        except (ProcessLookupError, FileNotFoundError):
            self.operation["process_coverage"] = "missed"
        except OSError as error:
            self.operation["process_coverage"] = "unavailable"
            self.operation["observation_error"] = {
                "class": type(error).__name__,
                "errno": error.errno,
            }
        else:
            self.operation.update(process_coverage="observed", start=self.pin.start)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(self.argv, 10)
        self.child.wait(timeout=remaining)
        self.operation["helper_exited_before_deadline"] = time.monotonic() < deadline
        remaining = deadline - time.monotonic()
        payload = (
            self.output.read_complete(timeout=remaining) if remaining > 0 else None
        )
        remaining = deadline - time.monotonic()
        diagnostic = (
            self.errors.read_complete(timeout=remaining) if remaining > 0 else None
        )
        if diagnostic is None:
            self.stderr_at_refusal = self._sample_stderr_at_refusal()
        require(
            payload is not None and diagnostic is not None,
            "Xenia first-use output incomplete",
        )
        return payload

    def _sample_stderr_at_refusal(self) -> dict[str, object]:
        """Distinguish a surviving writer from a reader that has not seen EOF."""
        try:
            descriptor, inode = self.errors.pipe_reader_identity()
            poller = select.poll()
            poller.register(descriptor, select.POLLIN)
            events = poller.poll(0)
            mask = events[0][1] if events else 0
        except (OSError, ValueError) as error:
            return {"status": "unavailable", "errno": getattr(error, "errno", None)}
        if mask & select.POLLNVAL:
            return {"status": "invalid", "mask": mask}
        observed = time.monotonic()
        result: dict[str, object] = {
            "status": "sampled",
            "observed_monotonic": observed,
            "mask": mask,
            "hangup": bool(mask & select.POLLHUP),
        }
        if not result["hangup"]:
            result["writers"] = sample_pipe_writers(
                proc=Path("/proc"),
                deadline=observed + 0.1,
                pipes={"stderr": inode},
                include_comm=True,
            )
        return result

    def stop(self) -> None:
        """Stop an unfinished helper without granting more execution time."""
        try:
            if self.child is not None and self.child.poll() is None:
                self.operation["cleanup_terminated"] = True
                self.child.kill()
                self.child.wait(timeout=1)
        except (OSError, subprocess.SubprocessError) as error:
            self.operation["cleanup_failure"] = {
                "class": type(error).__name__,
                "errno": error.errno if isinstance(error, OSError) else None,
                "message": str(error)[:8192],
            }
            if self.failure is None:
                self.failure = error

    def retain(self) -> None:
        """Settle diagnostic readers and preserve bytes before publication."""
        settle = time.monotonic() + 0.25
        self.output.read_complete(timeout=0.25)
        remaining = settle - time.monotonic()
        if remaining > 0:
            self.errors.read_complete(timeout=remaining)
        stdout, stdout_state = self.output.snapshot_original()
        stderr, stderr_state = self.errors.snapshot_original()
        self.operation.update(
            returncode=self.child.returncode if self.child is not None else None,
            stdout_bytes=stdout_state["observed_bytes"],
            stderr_bytes=stderr_state["observed_bytes"],
            exit_observed=self.child is not None and self.child.returncode is not None,
            stdout_eof=stdout_state["eof"],
            stderr_eof=stderr_state["eof"],
        )
        if isinstance(self.failure, subprocess.TimeoutExpired):
            self.failure.output, self.failure.stderr = stdout, stderr
        try:
            publish_json(
                self.directory / "xenia-first-use-private.json",
                {
                    **self.operation,
                    "timed_out": isinstance(self.failure, subprocess.TimeoutExpired),
                    "stdout_base64": base64.b64encode(
                        stdout[:MAX_FIRST_USE_BYTES]
                    ).decode("ascii"),
                    "stdout_truncated": stdout_state["truncated"] is True
                    or len(stdout) > MAX_FIRST_USE_BYTES,
                    "stderr_base64": base64.b64encode(stderr[: xenia.MAX_BYTES]).decode(
                        "ascii"
                    ),
                    "stderr_truncated": stderr_state["truncated"] is True
                    or len(stderr) > xenia.MAX_BYTES,
                    "stdout_state": stdout_state,
                    "stderr_state": stderr_state,
                    **(
                        {"stderr_at_refusal": self.stderr_at_refusal}
                        if self.stderr_at_refusal is not None
                        else {}
                    ),
                },
            )
        except (OSError, RuntimeError, ValueError, TypeError) as error:
            self.operation["retention_failure"] = {
                "category": type(error).__name__,
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if self.failure is None:
                raise

    def close(self) -> None:
        """Close both readers and then the helper pin, preserving the first error."""
        closers = [self.output.close, self.errors.close]
        if self.pin is not None:
            closers.append(self.pin.close)
        for close in closers:
            try:
                close()
            except (OSError, RuntimeError) as error:
                self.operation["close_failure"] = {
                    "class": type(error).__name__,
                    "errno": error.errno if isinstance(error, OSError) else None,
                }
                if self.failure is None:
                    self.failure = error

    def finish(self) -> None:
        """Finalize diagnostics before closing handles, including cancellation."""
        self.operation["completed_monotonic"] = time.monotonic()
        try:
            self.stop()
            self.retain()
        except (OSError, RuntimeError, ValueError, TypeError) as error:
            self.operation["diagnostic_failure"] = {
                "class": type(error).__name__,
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if self.failure is None:
                self.failure = error
        finally:
            self.close()
        if self.failure is not None:
            raise self.failure

    def run(self, deadline: float) -> tuple[subprocess.Popen[bytes], bytes]:
        """Preserve any original failure before fallible finalization."""
        try:
            payload = self.execute(deadline)
        except BaseException as error:
            self.failure = error
            self.operation["status"] = (
                "timed-out"
                if isinstance(error, subprocess.TimeoutExpired)
                else "failed"
            )
            raise
        else:
            self.operation["status"] = "returned"
        finally:
            self.finish()
        if self.child is None or payload is None:
            message = "Xenia first-use helper did not return complete output"
            raise ProbeError(message)
        return self.child, payload


def _metadata_output(
    arguments: list[str],
    *,
    role: str,
    directory: Path | None,
    environment: Mapping[str, str] | None = None,
) -> tuple[bytes, bytes, int]:
    """Own a five-second informational child and retain bytes before reduction."""
    command = _MetadataCommand(
        arguments, role=role, directory=directory, environment=environment
    )
    try:
        stdout, stderr = command.execute()
    except BaseException as error:
        command.failure = error
        raise
    finally:
        command.finish()
    child = command.child
    if child is None or child.returncode is None or stdout is None or stderr is None:
        message = "Owned metadata child did not complete"
        raise ProbeError(message)
    return stdout, stderr, child.returncode


def backend_versions(
    case: EmulatorCase,
    *,
    directory: Path | None = None,
) -> dict[str, str]:
    """Read stock metadata only; this never launches content or supplies exit proof."""
    stdout, stderr, code = _metadata_output(
        ["/usr/bin/retroarch", "--version"],
        role="retroarch",
        directory=directory,
    )
    if code:
        raise subprocess.CalledProcessError(
            code,
            ["/usr/bin/retroarch", "--version"],
            output=stdout,
            stderr=stderr,
        )
    version = parse_retroarch_version(
        (stdout + b"\n" + stderr).decode("utf-8", errors="replace")
    )
    core = ctypes.CDLL(case.core_path)
    core.retro_get_system_info.argtypes = [ctypes.POINTER(CoreInfo)]
    core.retro_get_system_info.restype = None
    info = CoreInfo()
    core.retro_get_system_info(ctypes.byref(info))
    name = info.library_name.decode("ascii") if info.library_name else ""
    core_version = info.library_version.decode("ascii") if info.library_version else ""
    require(name == case.library, "Actual core library identity differs")
    require(
        re.fullmatch(r"[A-Za-z0-9 ._+()/-]{1,80}", core_version),
        "Actual core version metadata missing",
    )
    return {
        "retroarch_version": version,
        "core_library": name,
        "core_version": core_version,
    }


def parse_duckstation_version(output: str, exit_code: int) -> dict[str, object]:
    """Select one complete version record without retaining surrounding diagnostics.

    The pinned Qt parser returns EXIT_FAILURE for informational mode.
    Package-source provenance never fills missing runtime observations.

    Args:
        output: Captured streams separated by a newline at their boundary.
        exit_code: Observed informational command status, which must be one.

    Returns:
        The safe version record and its tag/branch, including blank SCM fields.

    Raises:
        ProbeError: If the status differs or version records are absent,
            malformed or duplicated.
    """
    records = [
        line
        for line in output.splitlines()
        if line.lstrip().startswith("DuckStation Version")
    ]
    require(len(records) == 1, "Actual DuckStation metadata missing or ambiguous")
    match = re.fullmatch(
        r"DuckStation Version ([A-Za-z0-9._+-]{0,80}) \(([A-Za-z0-9._+-]{0,80})\)",
        records[0],
    )
    if exit_code != 1 or match is None:
        message = "Actual DuckStation metadata malformed"
        raise ProbeError(message)
    return {
        "argument": "-version",
        "exit_code": exit_code,
        "output": records[0],
        "tag": match[1],
        "branch": match[2],
    }


def duckstation_identity(
    selection: ImageSelection = LEGACY_SELECTION,
    *,
    directory: Path | None = None,
) -> dict[str, object]:
    """Observe installed Qt metadata without content, a display or firmware."""
    stdout, stderr, code = _metadata_output(
        ["/usr/bin/duckstation-qt", "-version"],
        role="duckstation",
        directory=directory,
        environment={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    return {
        "variant": "duckstation-qt",
        "executable": "/usr/bin/duckstation-qt",
        "reported_version": parse_duckstation_version(
            (stdout + b"\n" + stderr).decode("utf-8", errors="replace"), code
        ),
        "package_source": dict(DUCKSTATION_PACKAGE_SOURCE)
        if selection.release == "43.1"
        else None,
    }


def parse_xemu_version(output: str, exit_code: int) -> dict[str, object]:
    """Select unique early xemu records, ignoring unrelated bounded diagnostics.

    A failed SDL startup can print these records too. Only successful completion
    of the separate informational helper supplies this metadata observation.
    """
    require(exit_code == 0, "Actual xemu metadata helper failed")
    require(len(output) <= MAX_METADATA_BYTES, "Actual xemu metadata exceeds limit")
    fields = {}
    patterns = {
        "xemu_version": r"[0-9]+\.[0-9]+\.[0-9]+",
        "xemu_commit": r"[a-f0-9]{40}",
        "xemu_date": r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) "
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
        r"(?:[1-9]|[12][0-9]|3[01]) [0-9]{2}:[0-9]{2}:[0-9]{2} "
        r"(?:AM|PM) UTC [0-9]{4}",
    }
    for key, pattern in patterns.items():
        records = [
            line for line in output.splitlines() if line.lstrip().startswith(key)
        ]
        require(len(records) == 1, "Actual xemu metadata missing or ambiguous")
        match = re.fullmatch(key + ": (" + pattern + ")", records[0])
        if match is None:
            message = "Actual xemu metadata malformed"
            raise ProbeError(message)
        fields[key] = match[1]
    return {
        "argument": "-version",
        "exit_code": exit_code,
        "disposable_config": True,
        "version": fields["xemu_version"],
        "revision": fields["xemu_commit"],
        "date": fields["xemu_date"],
    }


def xemu_identity(
    directory: Path,
    selection: ImageSelection = LEGACY_SELECTION,
    *,
    native_desktop: Desktop | None = None,
) -> dict[str, object]:
    """Run stock metadata with a private config on the authenticated display.

    Native callers borrow the listener-validated display opened from the pinned
    root session receipt. Legacy callers retain their required cookie environment.
    Startup saves settings even in informational mode, so the owned temporary
    directory isolates the game's configuration. This function does not close the
    borrowed display.
    """
    if selection.display_backend == "stock-labwc":
        require(
            native_desktop is not None
            and native_desktop.display is not None
            and native_desktop.native_compositor is not None
            and native_desktop.native_compositor.valid(),
            "Authenticated native X11 listener required for xemu metadata",
        )
    else:
        require(
            os.environ.get("DISPLAY") and os.environ.get("XAUTHORITY"),
            "Authenticated native X11 required for xemu metadata",
        )
    with tempfile.TemporaryDirectory(
        prefix="xemu-metadata-", dir=directory
    ) as temporary:
        stdout, stderr, code = _metadata_output(
            [
                "/usr/bin/xemu",
                "-config_path",
                str(Path(temporary) / "xemu.toml"),
                "-version",
            ],
            role="xemu",
            directory=directory,
        )
        version = parse_xemu_version(
            (stdout + b"\n" + stderr).decode("utf-8", errors="replace"), code
        )
    return {
        "variant": "xemu",
        "executable": "/usr/bin/xemu",
        "reported_version": version,
        "package_source": dict(XEMU_PACKAGE_SOURCE)
        if selection.release == "43.1"
        else None,
    }


class SDL3GUID(ctypes.Structure):
    """SDL3 SDL_GUID, returned by value, not an SDL2 wrapper's guessed ABI."""

    _fields_: ClassVar["_StructureFields"] = [("data", ctypes.c_uint8 * 16)]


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


def sdl_mapping_bindings(mapping: str) -> dict[str, str]:
    """Extract unambiguous mapping fields without treating a GUID as SDL proof."""
    fields = mapping.split(",")
    require(len(fields) > SDL_MAPPING_PREFIX_FIELDS, "Stock SDL mapping malformed")
    bindings = {}
    for field in fields[2:]:
        key, separator, value = field.partition(":")
        if separator:
            require(key not in bindings, "Duplicate stock SDL mapping field")
            bindings[key] = value
    return bindings


def seed_xemu_hdd(userdata: Path, seed: Path) -> dict[str, object]:
    """Copy the protected stock seed into fresh owned Xbox state.

    Writable directories must belong to the app on the userdata filesystem.
    Existing HDD/EEPROM/config files are refused, never adopted from a home.
    """
    require(userdata.resolve() == userdata, "Disposable userdata is symlinked")
    root = os.open(userdata, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    directories: list[int] = []
    try:
        root_info = os.fstat(root)
        require(root_info.st_uid == os.getuid(), "Disposable userdata owner differs")
        for relative in ("saves/xbox", "system/configs/xemu", "system/cache"):
            parent = os.dup(root)
            try:
                for part in relative.split("/"):
                    with contextlib.suppress(FileExistsError):
                        os.mkdir(part, mode=0o700, dir_fd=parent)
                    child = os.open(
                        part,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                        dir_fd=parent,
                    )
                    os.close(parent)
                    parent = child
                    info = os.fstat(child)
                    require(
                        info.st_uid == os.getuid() and info.st_dev == root_info.st_dev,
                        "Xbox writable directory escaped owned userdata",
                    )
                directories.append(parent)
            finally:
                if parent not in directories:
                    os.close(parent)
        saves, configs, _ = directories
        for directory, name in (
            (saves, "xbox_hdd.qcow2"),
            (saves, "xemu_eeprom.bin"),
            (configs, "xemu.toml"),
        ):
            try:
                os.stat(name, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                continue
            message = "Xbox disposable state is not fresh"
            raise ProbeError(message)
        descriptor = os.open(seed, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as source:
            info = os.fstat(source.fileno())
            require(
                stat.S_ISREG(info.st_mode)
                and info.st_size == STOCK_XBOX_HDD_BYTES
                and info.st_uid == 0
                and not info.st_mode & 0o022
                and not os.access(seed, os.W_OK),
                "Stock Xbox HDD source is not protected",
            )
            destination = os.open(
                "xbox_hdd.qcow2",
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=saves,
            )
            with os.fdopen(destination, "w+b") as target:
                while chunk := source.read(65536):
                    target.write(chunk)
                target.flush()
                source.seek(0)
                target.seek(0)
                while chunk := source.read(65536):
                    require(
                        target.read(len(chunk)) == chunk,
                        "Stock Xbox HDD changed while copying",
                    )
                after = os.fstat(source.fileno())
                require(
                    not target.read(1)
                    and (info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                    == (after.st_size, after.st_mtime_ns, after.st_ctime_ns),
                    "Stock Xbox HDD changed while copying",
                )
                target_info = os.fstat(target.fileno())
            require(
                os.stat("xbox_hdd.qcow2", dir_fd=saves, follow_symlinks=False).st_ino
                == target_info.st_ino
                and target_info.st_uid == os.getuid(),
                "Disposable Xbox HDD identity changed",
            )
        require(
            userdata.stat().st_ino == root_info.st_ino,
            "Disposable userdata identity changed",
        )
        return {
            "status": "available",
            "route": "stock",
            "source_identity": str(seed),
            "source_readonly": True,
            "use_disposition": XEMU_HDD_USE,
            "owned_copy": True,
        }
    finally:
        for directory in directories:
            os.close(directory)
        os.close(root)


class Clock:
    """Production monotonic clock assembled by the native diagnostic entry point."""

    def now(self) -> float:
        """Return monotonic seconds for shared exit deadlines."""
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        """Sleep for a bounded observation interval in seconds."""
        time.sleep(seconds)


def rendered_content(path: Path) -> bool:
    """Reject blank/uninitialized output, never use pixel changes as an oracle.

    This predicate is used only with a live active emulator and loaded exact
    core. It does not identify gameplay, title screens or client video.
    """
    # Pillow is a stock runtime dependency, not required by media-only consumers.
    from PIL import Image  # noqa: PLC0415

    with Image.open(path) as image:
        image.load()
        width, height = image.size
        if width < MIN_RENDER_WIDTH or height < MIN_RENDER_HEIGHT:
            return False
        # Ignore side bezels and outer borders without cutting off a dark
        # game's HUD or terrain merely because its vertical center is black.
        center = image.crop((width // 4, height // 8, width * 3 // 4, height * 7 // 8))
        colors = center.convert("RGB").getcolors(maxcolors=16)
        return colors is None or len(colors) >= MIN_RENDER_COLORS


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


def _process_leader_stat(pid: int) -> tuple[str, int]:
    """Read bounded leader state/start ticks without treating Z as group death.

    This is only a post-chord fallback for a still-live pinned pidfd. The normal
    process_stat contract, including zombie rejection, remains unchanged.

    Args:
        pid: Exact PID already bound to the emulator's borrowed pidfd.

    Returns:
        The actual leader state and its procfs start ticks.

    Raises:
        OSError: If procfs metadata cannot be read.
        ProbeError: If metadata is oversized, malformed or names another PID.
    """
    with Path(f"/proc/{pid}/stat").open("rb") as stream:
        raw = stream.read(4097)
    require(
        len(raw) <= MAX_LEADER_STAT_BYTES, "Pinned emulator leader metadata oversized"
    )
    leader, separator, tail = raw.rpartition(b") ")
    fields = tail.split()
    require(
        separator
        and leader.startswith(f"{pid} (".encode("ascii"))
        and len(fields) >= PROC_STAT_REQUIRED_FIELDS
        and len(fields[0]) == 1
        and fields[0] in b"RSDZTtXxKWPI"
        and fields[1].isdigit()
        and fields[17].isdigit()
        and fields[19].isdigit(),
        "Pinned emulator leader metadata malformed or PID changed",
    )
    start = int(fields[19])
    require(
        start > 0 and int(fields[17]) > 0,
        "Pinned emulator leader start/thread metadata invalid",
    )
    return fields[0].decode("ascii"), start


def _launch_exception_observation(status: str) -> dict[str, object]:
    """Return a text-free startup diagnostic with no selected exception."""
    return {
        "status": status,
        "reason": None,
        "exception": None,
        "errno": None,
        "frames": [],
        "unknown_frames": False,
        "frames_truncated": False,
        "additional_exceptions": False,
    }


_STOCK_TRACEBACK_FRAMES: dict[bytes, tuple[str, int]] = {
    (
        b'  File "/usr/lib/python3.12/site-packages/configgen/emulatorlauncher.py", '
        b"line 660, in launch"
    ): ("stock-launch-main", 660),
    (
        b'  File "/usr/lib/python3.12/site-packages/configgen/generators/'
        b'duckstation/duckstationGenerator.py", line 436, in generate'
    ): ("stock-duckstation-controller-db", 436),
}
_STOCK_EXCEPTION_CATEGORIES = {
    name.encode("ascii"): name
    for name in (
        "PermissionError",
        "FileNotFoundError",
        "OSError",
        "ValueError",
        "RuntimeError",
        "TypeError",
        "KeyError",
    )
}


class _LaunchTraceback:
    """Reduce the traceback grammar without retaining private source or messages."""

    def __init__(self) -> None:
        """Initialize one isolated exception envelope's bounded public evidence."""
        self.frames: list[list[str | int]] = []
        self.unknown_frames: bool = False
        self.frames_truncated: bool = False
        self.saw_frame: bool = False
        self.category: str | None = None
        self.number: int | None = None

    def consume(self, line: bytes) -> str | None:
        """Return a fixed rejection reason, retaining only allowlisted metadata."""
        if self.category is not None:
            return "malformed-envelope" if line else None
        if re.fullmatch(rb'  File "[^"\r\n]+", line [1-9][0-9]*, in [^\r\n]+', line):
            self.saw_frame = True
            public = _STOCK_TRACEBACK_FRAMES.get(line)
            if public is None:
                self.unknown_frames = True
            elif len(self.frames) < MAX_EXCEPTION_FRAMES:
                self.frames.append(list(public))
            else:
                self.frames_truncated = True
            return None
        if line.startswith(b"    ") and self.saw_frame:
            # Python's source echoes and caret annotations are never retained.
            return None
        terminal = re.fullmatch(rb"([A-Za-z_][A-Za-z_0-9]*):[^\r\n]*", line)
        if terminal is None or not self.saw_frame:
            return "malformed-envelope"
        self.category = _STOCK_EXCEPTION_CATEGORIES.get(terminal[1])
        if self.category is None:
            return "unknown-exception"
        errno = re.match(rb"[A-Za-z_][A-Za-z_0-9]*: \[Errno (-?[0-9]{1,5})\] ", line)
        if errno is not None:
            candidate = int(errno[1])
            if 1 <= candidate <= MAX_ERRNO:
                self.number = candidate
        return None


def _reduce_launch_traceback(
    envelope: bytes, result: dict[str, object]
) -> dict[str, object]:
    """Validate one complete bounded traceback before publishing its metadata."""
    lines = envelope.split(b"\n")
    if len(lines) > MAX_EXCEPTION_LINES:
        result["reason"] = "oversized-envelope"
        return result
    if (
        any(
            line
            in (
                b"During handling of the above exception, another exception occurred:",
                b"The above exception was the direct cause of the following exception:",
            )
            for line in lines
        )
        or lines.count(b"Traceback (most recent call last):") > 1
    ):
        result.update(reason="additional-exceptions", additional_exceptions=True)
        return result
    result["reason"] = "malformed-envelope"
    if (
        not envelope.endswith(b"\n")
        or lines[0] != b"Traceback (most recent call last):"
    ):
        return result
    traceback = _LaunchTraceback()
    for line in lines[1:]:
        reason = traceback.consume(line)
        if reason is not None:
            result["reason"] = reason
            return result
    if traceback.category is not None:
        result.update(
            status="recognized",
            reason=None,
            exception=traceback.category,
            errno=traceback.number,
            frames=traceback.frames,
            unknown_frames=traceback.unknown_frames,
            frames_truncated=traceback.frames_truncated,
        )
    return result


def stock_launch_failure(output: bytes) -> dict[str, object]:
    """Reduce the first exact stock configgen exception logger envelope.

    Args:
        output: Complete bytes from the existing bounded private launcher reader.

    Returns:
        Fixed diagnostic fields only, never messages, source echoes or paths.
        Public frame roles match the pinned stock locations documented by the
        startup fixtures. Even exact log matches are untrusted observations,
        not authenticated provenance or launch/exit acceptance evidence.
    """
    timestamp = rb"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2},[0-9]{3}"
    header = re.compile(
        rb"^" + timestamp + rb" ERROR \(emulatorlauncher\.py:(?:662|668)\):"
        rb"launch configgen exception: \n",
        re.MULTILINE,
    )
    result = _launch_exception_observation("not-found")
    first = header.search(output)
    if first is None:
        return result
    result["status"] = "rejected"
    if header.search(output, first.end()) is not None:
        result.update(reason="additional-exceptions", additional_exceptions=True)
        return result
    # Only the selected logger record is bounded, not preceding unrelated output.
    next_record = re.compile(
        rb"^"
        + timestamp
        + rb" (?:DEBUG|INFO|WARNING|ERROR|CRITICAL) \([^\r\n]+\):[^\r\n ]+ ",
        re.MULTILINE,
    ).search(output, first.end())
    end = next_record.start() if next_record else len(output)
    if end - first.start() > MAX_EXCEPTION_BYTES:
        result["reason"] = "oversized-envelope"
        return result
    return _reduce_launch_traceback(output[first.end() : end], result)


def _startup_window(output: bytes, result: dict[str, object]) -> bytes:
    """Bound stderr scanning and discard any prefix cut through a private line."""
    start = max(0, len(output) - 65536)
    window = output[start:]
    cut_line = start > 0 and output[start - 1] != NEWLINE_BYTE
    result.update(
        bytes_scanned=len(window),
        truncated=start > 0,
        partial_line=cut_line or not window.endswith(b"\n"),
    )
    if cut_line:
        newline = window.find(b"\n")
        window = window[newline + 1 :] if newline != -1 else b""
    return window


def _reduce_startup_roles(
    window: bytes,
    patterns: Sequence[tuple[bytes, str]],
    result: dict[str, object],
) -> dict[str, object]:
    """Select one stock stderr record and retain ordered allowlisted roles only."""
    timestamp = rb"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2},[0-9]{3}"
    stderr_header = re.compile(
        timestamp + rb" ERROR \(emulatorlauncher\.py:596\):runCommand "
    )
    # Stock source filenames contain no closing parenthesis. Excluding it keeps
    # one envelope delimiter candidate, even in malformed private payload lines.
    logger_header = re.compile(
        timestamp + rb" (?:DEBUG|INFO|WARNING|ERROR|CRITICAL) \([^\r\n)]+\):[^\r\n ]+ "
    )
    roles: list[str] = []
    lines_scanned = 0
    in_stderr = False
    position = 0
    while position < len(window):
        newline = window.find(b"\n", position)
        if newline == -1:
            break
        line = window[position:newline]
        position = newline + 1
        if in_stderr:
            if logger_header.match(line) is not None:
                break
        else:
            header = stderr_header.match(line)
            if header is None:
                continue
            in_stderr = True
            line = line[header.end() :]
        if lines_scanned == MAX_STARTUP_LINES:
            result["truncated"] = True
            break
        lines_scanned += 1
        for pattern, role in patterns:
            if re.fullmatch(pattern, line) is not None:
                if role not in roles:
                    roles.append(role)
                break
    result.update(
        status="matched" if roles else "unmatched",
        roles=roles,
        lines_scanned=lines_scanned,
    )
    return result


def duckstation_startup_failure(output: bytes | None) -> dict[str, object]:
    """Reduce one bounded stock stderr record to fixed public failure roles.

    Args:
        output: Ephemeral bytes from the owned launcher reader, or None when
            unavailable. Only the latest 64 KiB and 256 complete selected
            payload lines are examined. A cut first line is discarded.

    Returns:
        Fixed roles, counts and availability/completeness flags, never captured
        values, text or hashes. Exact source-shaped matches remain untrusted
        observations, not authenticated causes or lifecycle acceptance. In
        particular, the required-SBI warning does not prove that boot stopped.
    """
    result: dict[str, object] = {
        "status": "unavailable" if output is None else "unmatched",
        "roles": [],
        "bytes_scanned": 0,
        "lines_scanned": 0,
        "truncated": False,
        "partial_line": False,
    }
    if output is None or not output:
        return result
    window = _startup_window(output, result)
    # fmt's {:10.4f} pads nonnegative seconds to a minimum width of ten.
    console_time = (
        rb"(?:\[(?:    [0-9]|   [1-9][0-9]|  [1-9][0-9]{2}| "
        rb"[1-9][0-9]{3}|[1-9][0-9]{4,})\.[0-9]{4}\] )?"
    )
    # These Error contents reach stderr only inside Host::CreateGPUDevice's
    # ERROR_LOG. More specific nested failures precede its generic envelope.
    graphics_errors = (
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"eglInitialize\(\) failed: [0-9]+ \(0x[0-9A-F]+\)"
            ),
            "duckstation-egl-initialize-failed",
        ),
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"eglGetDisplay\(\) failed: [0-9]+ \(0x[0-9A-F]+\)"
            ),
            "duckstation-egl-display-failed",
        ),
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"Loading GLAD EGL functions failed"
            ),
            "duckstation-glad-egl-load-failed",
        ),
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"Failed to load (?:GL|GLES) functions for GLAD"
            ),
            "duckstation-glad-gl-load-failed",
        ),
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"Failed to create any context versions"
            ),
            "duckstation-gl-context-versions-exhausted",
        ),
        (
            rb"CreateGPUDevice\): Failed to create GPU device: [^\r\n]*",
            "duckstation-gpu-device-create-failed",
        ),
        (
            rb"LoadEGL\): Failed to load EGL: [^\r\n]*",
            "duckstation-egl-load-failed",
        ),
        (
            rb"CreateDevice\): Failed to create any GL context",
            "duckstation-gl-context-create-failed",
        ),
        (
            (
                rb"CreateContext\): (?:eglChooseConfig\(\) failed: 0x[0-9a-f]+|"
                rb"eglBindAPI\(EGL_OPENGL(?:_ES)?_API\) failed|"
                rb"eglCreateContext\(\) failed: 0x[0-9a-f]+)"
            ),
            "duckstation-egl-context-attempt-failed",
        ),
        (
            rb"CreateContextAndSurface\): eglMakeCurrent\(\) failed: 0x[0-9A-F]+",
            "duckstation-egl-make-current-failed",
        ),
        (
            (
                rb"TryGetPlatformDisplay\): "
                rb"eglGetPlatformDisplayEXT\(\) failed: [0-9]+ \(0x[0-9A-F]+\)"
            ),
            "duckstation-egl-platform-display-failed",
        ),
    )
    # Our post-configgen wrapper can refuse before the stock binary executes.
    # Admit only its fixed public messages, never arbitrary VisualError text.
    # These observations diagnose refusal; they do not establish its native cause.
    wrapper_errors = (
        (
            b"Cannot authenticate to the current X11 display",
            "duckstation-wrapper-x11-authentication-failed",
        ),
        (
            b"Cannot initialize EGL on the current X11 display",
            "duckstation-wrapper-egl-initialize-failed",
        ),
        (
            b"EGL config enumeration failed",
            "duckstation-wrapper-egl-enumeration-failed",
        ),
        (
            b"EGL config count exceeds discovery bound",
            "duckstation-wrapper-egl-count-exceeded",
        ),
        (
            b"EGL config enumeration changed beyond its bound",
            "duckstation-wrapper-egl-enumeration-changed",
        ),
        (
            b"EGL config attribute unavailable",
            "duckstation-wrapper-egl-attribute-missing",
        ),
        (
            b"Cannot release the discovery EGL context",
            "duckstation-wrapper-egl-context-release-failed",
        ),
        (
            b"Chosen EGL config has no native X11 visual",
            "duckstation-wrapper-egl-visual-missing",
        ),
        (
            b"Chosen EGL visual is not valid on the current X11 screen",
            "duckstation-wrapper-x11-visual-invalid",
        ),
        (
            b"No supported DuckStation EGL context/config for this X11 session",
            "duckstation-wrapper-egl-context-unavailable",
        ),
        (
            b"Cannot load or query live EGL/X11 for automatic visual discovery",
            "duckstation-wrapper-discovery-unavailable",
        ),
        (
            b"Discovery returned an invalid native X11 visual",
            "duckstation-wrapper-discovery-result-invalid",
        ),
    )
    patterns = (
        (
            rb"qt\.qpa\.xcb: could not connect to display [^\r\n]*",
            "qt-xcb-display-connect-failed",
        ),
        (
            (
                rb'qt\.qpa\.plugin: Could not load the Qt platform plugin "[^"\r\n]*" '
                rb'in "[^"\r\n]*" even though it was found\.'
            ),
            "qt-platform-plugin-load-failed",
        ),
        (
            (
                rb"This application failed to start because no Qt platform plugin "
                rb"could be initialized\. Reinstalling the application "
                rb"may fix this problem\."
            ),
            "qt-platform-initialization-failed",
        ),
        (
            console_time
            + (
                rb"(\x1b\[1;31m)?E\(CreateGPU\): "
                rb"Failed to create fallback software renderer\.(?(1)\x1b\[0m)"
            ),
            "duckstation-software-renderer-create-failed",
        ),
        (
            console_time
            + (
                rb"(\x1b\[1;33m)?W\(CheckForSBIFile\): "
                # Check the delimiter separately to avoid quadratic backtracking
                # through private fields containing many opening parentheses.
                rb"SBI file missing but required for (?=[^\r\n]+ \()"
                rb"[^\r\n]+\)(?(1)\x1b\[0m)"
            ),
            "duckstation-required-sbi-missing",
        ),
        *(
            (
                console_time + rb"(\x1b\[1;31m)?E\(" + message + rb"(?(1)\x1b\[0m)",
                role,
            )
            for message, role in graphics_errors
        ),
        (
            rb"\*{15} Unhandled SIGSEGV at (?:0x[0-9a-f]+|\(nil\)) \*{15}",
            "duckstation-crash-handler-sigsegv",
        ),
        (
            rb"\*{15} Unhandled SIGBUS at (?:0x[0-9a-f]+|\(nil\)) \*{15}",
            "duckstation-crash-handler-sigbus",
        ),
        (
            rb"Aborting application\.",
            "duckstation-crash-handler-aborting",
        ),
        *(
            (
                rb"DuckStation compatibility wrapper: OpenGL launch refused: "
                + re.escape(message)
                + rb"\. No uncorrected or renderer fallback was attempted\.",
                role,
            )
            for message, role in wrapper_errors
        ),
        (
            (
                rb"DuckStation compatibility wrapper: launch refused\. "
                rb"Cannot read final generated GPU/Renderer or exec the absolute "
                rb"stock emulator\. No fallback was attempted\."
            ),
            "duckstation-wrapper-launch-refused",
        ),
    )
    return _reduce_startup_roles(window, patterns, result)


def _legacy_helper_access_mode(
    pid: int, descriptor: str, expected: tuple[int, int, int]
) -> str:
    """Refuse reuse between one already-matched descriptor and its fdinfo."""
    with Path(f"/proc/{pid}/fdinfo/{descriptor}").open("rb") as stream:
        data = stream.read(MAX_DAEMON_FDINFO_BYTES + 1)
    if len(data) > MAX_DAEMON_FDINFO_BYTES:
        raise OverflowError
    (flags,) = [
        int(line.split()[1], 8)
        for line in data.splitlines()
        if line.startswith(b"flags:")
    ]
    # DirEntry caches stat results; repeat the proc link stat after fdinfo.
    if node_identity(Path(f"/proc/{pid}/fd/{descriptor}").stat()) != expected:
        raise ProcessLookupError
    return {
        os.O_RDONLY: "read-only",
        os.O_WRONLY: "write-only",
        os.O_RDWR: "read-write",
        os.O_PATH: "path-only",
    }[flags & (os.O_PATH | os.O_ACCMODE)]


def _legacy_daemon_reader_facts(
    pid: int,
    start: int,
    pidfd: int,
    helper_node: Path,
    helper_sysname: str | None,
) -> dict[str, object]:
    """Read one bounded metadata snapshot with unchanged process/node identity."""
    if not live(pidfd) or process_stat(pid)[1] != start:
        raise ProcessLookupError
    target = helper_node.lstat()
    if stat.S_ISLNK(target.st_mode):
        raise ValueError
    expected = node_identity(target)
    modes: set[str] = set()
    namespaces = {
        name: node_identity(Path(f"/proc/{pid}/ns/{name}").stat())
        for name in ("net", "mnt")
    }
    control_before = legacy_hotkey_metadata.control(pid)
    sockets: dict[int, tuple[int, int, int]] = {}
    count = 0
    with os.scandir(f"/proc/{pid}/fd") as entries:
        for entry in entries:
            count += 1
            if count > MAX_DAEMON_READER_FDS:
                raise OverflowError
            if not entry.name.isdecimal():
                raise ValueError
            info = entry.stat()
            if stat.S_ISSOCK(info.st_mode):
                sockets[int(entry.name)] = node_identity(info)
            if node_identity(info) != expected:
                continue
            modes.add(_legacy_helper_access_mode(pid, entry.name, expected))
    netlink = legacy_hotkey_metadata.netlink(pid, sockets)
    helper = legacy_hotkey_metadata.helper(pid, helper_node, helper_sysname)
    control_after = legacy_hotkey_metadata.control(pid)
    if control_before != control_after:
        control_after = {"status": "unknown", "failure": "Changed"}
    if (
        not live(pidfd)
        or process_stat(pid)[1] != start
        or node_identity(helper_node.lstat()) != expected
        or namespaces
        != {
            name: node_identity(Path(f"/proc/{pid}/ns/{name}").stat())
            for name in ("net", "mnt")
        }
    ):
        raise ProcessLookupError
    return {
        "status": "complete",
        "examined_descriptors": count,
        "matching_access_modes": sorted(modes),
        "readable_helper_descriptor": bool(modes & {"read-only", "read-write"}),
        "netlink": netlink,
        "udev_control": control_after,
        "helper_operands": helper,
    }


def observe_legacy_daemon_reader(
    pid: int,
    start: int,
    pidfd: int,
    helper_node: Path,
    *,
    helper_sysname: str | None = None,
) -> dict[str, object]:
    """Sample the already pinned daemon's helper-node FD metadata, never input.

    This instant cannot prove earlier subscription or effective daemon mapping.
    Missing, changed or overflowing observations remain unknown, not no-reader.
    """
    result: dict[str, object] = {
        "status": "partial",
        "daemon": {"pid": pid, "start": start},
        "readable_helper_descriptor": None,
        "started_monotonic": time.monotonic(),
    }
    try:
        result.update(
            _legacy_daemon_reader_facts(pid, start, pidfd, helper_node, helper_sysname)
        )
    except (OSError, ValueError, OverflowError, KeyError) as error:
        result["failure"] = {
            "kind": type(error).__name__,
            "errno": error.errno if isinstance(error, OSError) else None,
        }
    result["completed_monotonic"] = time.monotonic()
    return result


class EmulatorProbe:
    """Own one stock launch, its synthetic pad and its pinned evidence lifecycle.

    Media roots and selection inputs are supplied by the inspected coordinator.
    Construction has no native side effects; ``close`` releases only resources
    this instance created, including after partial startup.
    """

    def __init__(  # noqa: PLR0913, PLR0915 - preserve independently configured native fixture inputs and owned observer state.
        self,
        directory: Path,
        control: str = "none",
        *,
        roms_view: Path = ROMS,
        catalog_path: Path = CATALOG,
        reproduction: Path = Path("/home/retro") / NATIVE_REPLAY_RECORD,
        reproduce_required: bool = False,
        case: str = "nes-fceumm",
        image_selection: ImageSelection = LEGACY_SELECTION,
        mrboom_display: str = "wayland",
    ) -> None:
        """Configure an owned attempt without importing stock native libraries."""
        require(control in CONTROLS, "Unknown emulator negative control")
        self.directory: Path
        self.control: str
        self.directory, self.control = directory, control
        self.case: EmulatorCase = emulator_case(case)
        self.stock: StockContract = StockContract(image_selection)
        require(
            mrboom_display in ("wayland", "x11"), "Unknown MrBoom display selection"
        )
        require(
            self.case.system == "mrboom" or mrboom_display == "wayland",
            "MrBoom display selection cannot change another system",
        )
        self.mrboom_display: str = mrboom_display
        if self.case.backend == "libretro":
            self.core_path: Path = Path(self.case.core_path)
            self.info_path: Path = Path(self.case.info_path)
        self.roms_view: Path
        self.catalog_path: Path
        self.reproduction: Path
        self.roms_view, self.catalog_path, self.reproduction = (
            roms_view,
            catalog_path,
            reproduction,
        )
        self.reproduce_required: bool = reproduce_required
        self.pad: NativePad | native_gamepad.SessionPad | None = None
        self.sdl: SDLAPI | None = None
        self.evdev: EvdevAPI
        self.definition: GamepadDefinition
        self.joystick: object | None = None
        self.pad_node: str
        self.pad_device: int
        self.pad_index: int
        self.pad_source: dict[str, object]
        self.guid: str
        self.bios_files: dict[str, tuple[str, str]]
        self.xemu_topology: dict[str, object] | None = None
        self.launcher: subprocess.Popen[bytes] | SourceLogLauncher | None = None
        self.launcher_output: PrivateOutput | None = None
        self.launcher_start: int | None = None
        self.emulator_termination: str | None = None
        self.termination_observed: bool = False
        self.emulator_fd: int | None = None
        self.duckstation_log_fd: int | None = None
        self.emulator_identity: ProcessIdentity | None = None
        self.emulator_pinned_at: float | None = None
        self.final_fd: int | None = None
        self.final_identity: tuple[int, int, str, str, int] | None = None
        self.final_event_fd: int | None = None
        self.final_event_identity: tuple[int, int, int] | None = None
        self.legacy_context_reader: Callable[[], object] | None = None
        self.legacy_default_context: dict[str, object] | None = None
        self.legacy_reset_receipt: dict[str, object] | None = None
        self.desktop: Desktop | None = None
        self.original_x11_window: int | None = None
        self.native_compositor: OwnedProcess | None = None
        self.selection: MediaSelection
        self.profile_mapping: str | None = None
        self.profile_seeded: bool = False
        self.forced: bool = False
        self.captures: dict[str, dict[str, object]] = {}
        self.integrity: Probe = Probe()
        self.process_observation_failure: dict[str, object] | None = None
        self.boundary: str = "startup"
        self.native_state: dict[str, object] | None = None
        self.xenia_phase: str = "fresh"
        self.xenia_sessions: list[dict[str, object]] = []
        self.result: dict[str, object] = {
            "schema": 1,
            "status": "failed",
            "case": self.case.identifier,
            "system": self.case.system,
            "backend": self.case.backend,
            "core": self.case.core,
            "assertions": ASSERTIONS,
            "negative_control": control,
            "renderer_requested": self.case.renderer or None,
            "image_selection": image_selection.record(),
            "native_device_consumption": {"status": "untested"},
            "errors": [],
            "captures": [],
        }

    def pinned_emulator(self) -> ProcessIdentity:
        """Require a process identity previously bound to the owned pidfd."""
        if self.emulator_identity is None:
            message = "Pinned emulator identity missing"
            raise ProbeError(message)
        return self.emulator_identity

    def emulator_descriptor(self) -> int:
        """Borrow the owned pidfd, refusing an unpinned process."""
        if self.emulator_fd is None:
            message = "Pinned emulator descriptor missing"
            raise ProbeError(message)
        return self.emulator_fd

    def active_launcher(self) -> subprocess.Popen[bytes] | SourceLogLauncher:
        """Borrow the launcher created by this attempt, never find one by name."""
        if self.launcher is None:
            message = "Owned launcher missing"
            raise ProbeError(message)
        return self.launcher

    def active_sdl(self) -> SDLAPI:
        """Require stock SDL initialization before observing controller state."""
        if self.sdl is None:
            message = "Stock SDL observer missing"
            raise ProbeError(message)
        return self.sdl

    def active_pad(self) -> NativePad | native_gamepad.SessionPad:
        """Require the suite-owned uinput handle before writing events."""
        if self.pad is None:
            message = "Owned native gamepad missing"
            raise ProbeError(message)
        return self.pad

    def active_desktop(self) -> Desktop:
        """Borrow the authenticated display opened for this launch."""
        if self.desktop is None:
            message = "Owned authenticated display missing"
            raise ProbeError(message)
        return self.desktop

    def retain_boundary(self, name: str) -> None:
        """Publish one private incomplete observation before final-report cleanup.

        Fixed exclusive names bound retention even if native code exits without
        unwinding Python. These snapshots cannot satisfy the final assertion.
        """
        if name not in (
            "before-chord",
            "chord-pressed",
            "chord-released",
            "launcher-exit",
            "failure",
            "cleanup-start",
            "cleanup-returned",
        ):
            message = "Unknown emulator evidence boundary"
            raise ValueError(message)
        previous = self.boundary
        if name in ("failure", "cleanup-start") and self.launcher is not None:
            self.observe_launch_failure(self.active_launcher().poll())
            self.observe_startup_failure()
        self.boundary = name
        value: dict[str, object] = {
            "schema": 1,
            "status": "incomplete",
            "boundary": name,
            "case": self.case.identifier,
            "system": self.case.system,
            "backend": self.case.backend,
            "core": self.case.core,
            "assertions": ASSERTIONS,
            "previous_boundary": previous,
            "observed": time.monotonic(),
            "clock": clock_record(),
            "probe": {"pid": os.getpid(), "start": process_stat(os.getpid())[1]},
            "launcher": (
                {
                    "pid": self.active_launcher().pid,
                    "start": self.launcher_start,
                    "code": self.active_launcher().poll(),
                }
                if self.launcher is not None
                else None
            ),
            "emulator": (
                {
                    "pid": self.pinned_emulator().pid,
                    "start": self.pinned_emulator().start,
                    "live": (
                        live(self.emulator_descriptor())
                        if self.emulator_fd is not None
                        else None
                    ),
                }
                if self.emulator_identity is not None
                else None
            ),
            "private_output": (
                self.launcher_output.observation()
                if self.launcher_output is not None
                else None
            ),
            "observations": {
                key: self.result[key]
                for key in (
                    "media",
                    "profile",
                    "backend_identity",
                    "native_device_consumption",
                    "chord",
                    "termination_observation",
                    "launch_failure_diagnostic",
                    "startup_failure_diagnostic",
                    "xenia_candidate_observations",
                    "xenia_startup_timing",
                    "first_use",
                    "first_use_operation",
                    "readiness_observation",
                    "legacy_mapper_before_chord",
                    "legacy_reset_helper",
                    "failure_observation",
                    "original_failure",
                    "cleanup",
                )
                if key in self.result
            },
            "captures": list(self.captures.values()),
        }
        artifact = "emulator-" + name
        if self.case.backend == "xenia-canary":
            artifact = "xenia-" + self.xenia_phase + "-" + artifact
        publish_json(self.directory / (artifact + ".json"), value)

    def permission(self) -> None:
        """Require the coordinator lease before generating input."""
        input_permitted()

    def wait_permission(self) -> None:
        """Wait at most 120 seconds for native authorization."""
        deadline = time.monotonic() + 120
        while True:
            try:
                self.permission()
            except InterruptedError as error:
                if time.monotonic() >= deadline:
                    message = "Native inspection permission deadline expired"
                    raise DiagnosticError(message) from error
                time.sleep(0.05)
            else:
                return

    def select(self) -> bool:
        """Select only after host effective-mount validation has opened the lease."""
        stock = load_catalog(self.catalog_path, selection=self.stock.selection)
        system = stock.system(self.case.system)
        require(
            (self.case.backend, self.case.core) in system.backends,
            "Stock system/core declaration missing",
        )
        shipped = (
            select_stock_mrboom(self.roms_view)
            if self.case.system == "mrboom"
            else None
        )
        reproduction = self.reproduction
        if self.reproduce_required or reproduction.exists():
            self.selection = read_selection(
                reproduction,
                self.roms_view,
                catalog_path=self.catalog_path,
                image_selection=self.stock.selection,
            )
            require(
                self.selection.system == self.case.system,
                "Reproduction system does not match case",
            )
        elif shipped is not None:
            self.selection = shipped
        else:
            eligible = inspect_media(system, self.roms_view)
            if not eligible.candidates:
                self.result.update(
                    status="skipped-no-media",
                    reason="Skipped: no compatible mounted media",
                    native_device_consumption={
                        "status": "untested",
                        "reason": "Skipped: no compatible mounted media",
                    },
                )
                return False
            self.selection = select_media(eligible, secrets.randbelow)
        if shipped is not None:
            require(
                (
                    self.selection.system,
                    self.selection.entry,
                    self.selection.members,
                )
                == (shipped.system, shipped.entry, shipped.members),
                "Selected MrBoom marker differs from shipped stock content",
            )
        write_selection(self.directory / "selection.json", self.selection)
        self.result["media"] = {
            "identity": self.selection.identity,
            "route": "existing-readonly-mounted-private-media",
            "catalog_id": stock.catalog_id,
            "private_record": "selection.json",
        }
        if shipped is not None:
            _record(self.result["media"]).update(
                origin="stock-datainit",
                stock_path=MRBOOM_CONTENT,
                entry=shipped.entry,
                route="stock-datainit-initialized-content",
            )
        return True

    def create_pad_source(
        self, *, evdev: EvdevAPI, definition: GamepadDefinition
    ) -> dict[str, object]:
        """Acquire one fixed source from the selected input owner."""
        if not self.stock.legacy:
            response = native_request({"command": "suite-pad", "operation": "create"})
            self.pad = native_gamepad.SessionPad(request=native_request)
            require(
                all(
                    _record(response.get("definition")).get(key) == value
                    for key, value in definition.items()
                ),
                "Root-owned suite definition differs from packaged asset",
            )
            return _record(response["source"])
        events = {
            evdev.ecodes.EV_KEY: definition["buttons"],
            evdev.ecodes.EV_ABS: [
                (code, evdev.AbsInfo(0, -32768, 32767, 0, 0, 0))
                for code in definition["axes"]
            ]
            + [(code, evdev.AbsInfo(0, -1, 1, 0, 0, 0)) for code in definition["hat"]],
        }
        pad = evdev.UInput(
            events=events,
            name=definition["name"],
            bustype=definition["bus"],
            vendor=definition["vendor"],
            product=definition["product"],
            version=definition["version"],
        )
        self.pad = pad
        # Preserve the stock binding's creator ioctl and error behavior.
        sysname = evdev._uinput.get_sysname(pad.fd)  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        source = wait_for(
            "suite native gamepad forwarding",
            lambda: next(
                (
                    source
                    for source in _records(self.integrity.status().get("sources", []))
                    if source["sysname"] == sysname
                    and source["source_pid"] == os.getpid()
                ),
                None,
            ),
        )
        if source is None:
            message = "Suite native gamepad forwarding missing"
            raise ProbeError(message)
        return source

    def create_pad(self) -> list[str]:
        """Discover actual SDL identity and qualify each suite control before launch."""
        evdev = _stock_evdev()
        definition = _gamepad_definition(RUNTIME_ROOT / "suite-gamepad.json")
        self.definition = definition
        self.evdev = evdev
        source = self.create_pad_source(evdev=evdev, definition=definition)
        sysname = _text(source["sysname"])
        self.pad_source = source
        self.pad_node = _text(source["node"])
        self.pad_device = Path(self.pad_node).stat().st_rdev
        observation: dict[str, object] = {
            "source_pid": source["source_pid"],
            "source_sysname": sysname,
            "event_device": [os.major(self.pad_device), os.minor(self.pad_device)],
            "before": gamepad_device_observation(Path(self.pad_node), self.pad_device),
            "initialization": "not-run",
            "publication": {
                "properties": source.get("udev_properties"),
                "classifier_path": source.get("udev_classifier_path"),
            },
        }
        self.result["pad_discovery"] = observation
        require(
            _record(source.get("udev_properties", {})).get("ID_INPUT_JOYSTICK") == "1",
            "Suite gamepad lacks stock classifier publication",
        )
        guid, actual_name, counts = self.discover_sdl_pad(definition, observation)
        sdl = self.active_sdl()
        qualified = self.qualify_controls()
        # Only suite data enters this disposable home. Never read a production profile.
        mapping = (
            (RUNTIME_ROOT / "suite-es-input.cfg")
            .read_text(encoding="utf-8")
            .replace("{guid}", guid)
        )
        require(not PROFILE.is_symlink(), "Disposable ES profile is a symlink")
        PROFILE.parent.mkdir(parents=True, exist_ok=True)
        PROFILE.write_text(mapping, encoding="utf-8")
        self.profile_seeded = True
        self.profile_mapping = mapping
        self.result["profile"] = {
            "mapping": self.profile_mapping,
            "definition": str(RUNTIME_ROOT / "suite-gamepad.json"),
            "template": str(RUNTIME_ROOT / "suite-es-input.cfg"),
            "guid": guid,
            "name": actual_name,
            "sdl_index": self.pad_index,
            "counts": counts,
            "qualified_controls": qualified,
            "source": source,
            "event_device": [os.major(self.pad_device), os.minor(self.pad_device)],
            "stock_controller_config_consumed": False,
        }
        # Close only SDL's reader, leaving the suite-owned UInput alive for configgen.
        sdl.SDL_JoystickClose(self.joystick)
        self.joystick = None
        sdl.SDL_QuitSubSystem(sdl.SDL_INIT_JOYSTICK)
        return [
            "-p1index",
            str(self.pad_index),
            "-p1guid",
            guid,
            "-p1name",
            actual_name,
            "-p1devicepath",
            self.pad_node,
            "-p1nbbuttons",
            str(counts[0]),
            "-p1nbaxes",
            str(counts[1]),
            "-p1nbhats",
            str(counts[2]),
        ]

    def discover_sdl_pad(
        self, definition: GamepadDefinition, observation: dict[str, object]
    ) -> tuple[str, str, list[int]]:
        """Pin native library provenance and the owned pad's actual SDL identity."""
        self.sdl = _stock_sdl()
        sdl = self.sdl
        version = sdl.SDL_version()
        sdl.SDL_GetVersion(ctypes.byref(version))
        observation["sdl_version"] = [version.major, version.minor, version.patch]
        observation["sdl_object"] = loaded_object_observation(
            sdl.SDL_InitSubSystem, Path(self.stock.sdl2)
        )
        require(
            _record(observation["sdl_object"])["status"] == "mapped",
            "Loaded SDL does not match the stock inventory path",
        )
        library = ctypes.CDLL(self.stock.sdl2, mode=os.RTLD_NOLOAD | os.RTLD_NOW)
        mode = SDLDiscoveryMode(library)
        observation["discovery_mode"] = mode.observed
        discovery = SDLGamepadDiscovery(sdl, self.pad_device)
        observation["sdl"] = discovery.evidence
        try:
            initialized = sdl.SDL_InitSubSystem(sdl.SDL_INIT_JOYSTICK) == 0
            observation["initialization"] = "passed" if initialized else "failed"
            observation["initialization_error_present"] = bool(sdl.SDL_GetError())
            try:
                udev = ctypes.CDLL("libudev.so.1", mode=os.RTLD_NOLOAD | os.RTLD_NOW)
                observation["udev_object"] = loaded_object_observation(
                    udev.udev_new, Path("/lib/libudev.so.1.6.3")
                )
            except OSError:
                observation["udev_object"] = {"status": "not-loaded"}
            require(initialized, "Stock SDL joystick initialization failed")
            require(
                mode.observed == {"udev_selected": True},
                "Actual SDL libudev discovery mode not established",
            )
            require(
                _record(observation["udev_object"])["status"] == "mapped",
                "Loaded libudev does not match the stock inventory path",
            )
            self.pad_index = (
                _integer(wait_for("actual stock SDL gamepad discovery", discovery.poll))
                - 1
            )
        finally:
            mode.close()
            observation["after"] = gamepad_device_observation(
                Path(self.pad_node), self.pad_device
            )
        self.joystick = sdl.SDL_JoystickOpen(self.pad_index)
        require(self.joystick, "Stock SDL cannot open suite gamepad")
        actual_name = os.fsdecode(sdl.SDL_JoystickName(self.joystick))
        require(
            actual_name == definition["name"], "Discovered SDL gamepad name differs"
        )
        counts = [
            sdl.SDL_JoystickNumButtons(self.joystick),
            sdl.SDL_JoystickNumAxes(self.joystick),
            sdl.SDL_JoystickNumHats(self.joystick),
        ]
        require(
            counts == definition["expected_sdl_counts"],
            "Discovered SDL control counts differ",
        )
        buffer = ctypes.create_string_buffer(33)
        sdl.SDL_JoystickGetGUIDString(
            sdl.SDL_JoystickGetGUID(self.joystick), buffer, 33
        )
        guid = buffer.value.decode("ascii")
        require(
            len(guid) == SDL_GUID_LENGTH and int(guid, 16) != 0,
            "Actual SDL GUID is unavailable",
        )
        self.guid = guid
        return guid, actual_name, counts

    def qualify_controls(self) -> list[list[str | int]]:
        """Prove each owned uinput control reaches SDL and returns to neutral.

        Each press has a finally-release independent of lease validity. These
        observations qualify the suite device, not physical client forwarding.
        """
        definition, evdev = self.definition, self.evdev
        qualified: list[list[str | int]] = []
        for index, code in enumerate(definition["buttons"]):
            self.permission()
            self.active_pad().write(evdev.ecodes.EV_KEY, code, 1)
            self.active_pad().syn()
            try:
                wait_for(
                    "actual SDL button identity", partial(self.sdl_button, index, 1), 3
                )
                qualified.append(["button", code, index])
            finally:
                self.active_pad().write(evdev.ecodes.EV_KEY, code, 0)
                self.active_pad().syn()
            wait_for("SDL neutral release", partial(self.sdl_button, index, 0), 3)
        for index, code in enumerate(definition["axes"]):
            self.permission()
            self.active_pad().write(evdev.ecodes.EV_ABS, code, -24000)
            self.active_pad().syn()
            try:
                wait_for("actual SDL axis identity", partial(self.sdl_axis, index), 3)
                qualified.append(["axis", code, index])
            finally:
                self.active_pad().write(evdev.ecodes.EV_ABS, code, 0)
                self.active_pad().syn()
            wait_for("SDL neutral axis", partial(self.sdl_axis, index, neutral=True), 3)
        for code, value, expected in ((16, 1, 2), (16, -1, 8), (17, -1, 1), (17, 1, 4)):
            self.permission()
            self.active_pad().write(evdev.ecodes.EV_ABS, code, value)
            self.active_pad().syn()
            try:
                wait_for("actual SDL hat identity", partial(self.sdl_hat, expected), 3)
                qualified.append(["hat", code, expected])
            finally:
                self.active_pad().write(evdev.ecodes.EV_ABS, code, 0)
                self.active_pad().syn()
            wait_for("SDL neutral hat", partial(self.sdl_hat, 0), 3)
        return qualified

    def sdl_button(self, index: int, value: int) -> bool:
        """Observe one qualified SDL button."""
        self.active_sdl().SDL_JoystickUpdate()
        return self.active_sdl().SDL_JoystickGetButton(self.joystick, index) == value

    def sdl_axis(self, index: int, *, neutral: bool = False) -> bool:
        """Observe the suite axis at neutral or its qualification threshold."""
        self.active_sdl().SDL_JoystickUpdate()
        value = self.active_sdl().SDL_JoystickGetAxis(self.joystick, index)
        return value == 0 if neutral else value < SDL_AXIS_QUALIFICATION_THRESHOLD

    def sdl_hat(self, value: int) -> bool:
        """Observe the suite hat bit mask."""
        self.active_sdl().SDL_JoystickUpdate()
        return self.active_sdl().SDL_JoystickGetHat(self.joystick, 0) == value

    def xemu_settings(self) -> dict[str, object]:
        """Read bounded stock-generated TOML, never retain its private disc path."""
        descriptor = os.open(XEMU_CONFIG, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as stream:
            require(
                stat.S_ISREG(os.fstat(stream.fileno()).st_mode),
                "Stock xemu TOML is not a regular file",
            )
            raw = stream.read(65537)
        require(len(raw) <= MAX_METADATA_BYTES, "Stock xemu TOML exceeds limit")
        return _record(tomllib.loads(raw.decode("utf-8")))

    def xemu_disc(self) -> Path:
        """Follow the selected disc through stock's ordinary ISO/squashfs route.

        For squashfs, require an actual read-only mount backed by that selected
        archive. Never mount, unpack, search another library or export paths.
        """
        files = object_record(
            object_record(self.xemu_settings().get("sys")).get("files")
        )
        dvd = files.get("dvd_path")
        if not isinstance(dvd, str):
            message = "Stock xemu selected disc missing"
            raise ProbeError(message)
        selected = Path("/userdata/roms") / self.selection.entry
        disc = Path(dvd)
        if selected.suffix.lower() == ".iso":
            require(disc == selected, "Stock xemu selected disc differs")
        else:
            require(
                selected.suffix.lower() == ".squashfs",
                "Unsupported stock xemu disc format",
            )
            mount = Path("/var/run/squashfs") / selected.stem
            require(
                disc.resolve().is_relative_to(mount)
                and os.statvfs(disc).f_flag & os.ST_RDONLY,
                "Stock squashfs disc escaped its read-only mount",
            )
            with Path("/proc/self/mountinfo").open(encoding="utf-8") as stream:
                raw = stream.read(1024 * 1024 + 1)
            require(len(raw) <= MAX_PROCFS_BYTES, "Mount observations exceed limit")
            matches = []
            for line in raw.splitlines():
                fields = line.split()
                separator = fields.index("-")
                mount_path = re.sub(
                    r"\\(040|011|012|134)",
                    lambda match: chr(int(match[1], 8)),
                    fields[4],
                )
                if mount_path == str(mount) and fields[separator + 1] == "squashfs":
                    matches.append(fields[separator + 2])
            require(
                len(matches) == 1 and re.fullmatch(r"/dev/loop[0-9]+", matches[0]),
                "Selected stock squashfs backing is not established",
            )
            backing = (
                Path("/sys/class/block") / Path(matches[0]).name / "loop/backing_file"
            )
            backing_path = Path(
                "/" + backing.read_text(encoding="utf-8").strip().lstrip("/")
            )
            backing_info, selected_info = backing_path.stat(), selected.stat()
            require(
                (backing_info.st_dev, backing_info.st_ino)
                == (selected_info.st_dev, selected_info.st_ino),
                "Stock squashfs is not backed by the selected archive",
            )
        require(
            stat.S_ISREG(disc.stat().st_mode), "Stock xemu disc is not a regular file"
        )
        return disc

    def xemu_prerequisites(self) -> None:
        """Keep external firmware read-only and seed only the inspected owned home."""
        self.result["prerequisites"] = {
            key: {"status": "missing"} for key in ("mcpx", "bios", "hdd")
        }
        for key, path in (
            ("mcpx", XEMU_FILES["bootrom_path"]),
            ("bios", XEMU_FILES["flashrom_path"]),
        ):
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(stream.fileno())
                require(
                    stat.S_ISREG(info.st_mode) and info.st_size > 0,
                    "Xbox firmware is not a nonempty regular file",
                )
                require(
                    os.fstatvfs(stream.fileno()).f_flag & os.ST_RDONLY,
                    "Xbox firmware input is not read-only mounted",
                )
                _record(self.result["prerequisites"])[key] = {
                    "status": "available",
                    "identity": str(path),
                    "readonly": True,
                    "path": path,
                }
        userdata = Path("/home/retro/userdata")
        require(
            Path("/userdata").resolve() == userdata,
            "Xbox userdata is not the inspected disposable home",
        )
        self.permission()
        _record(self.result["prerequisites"])["hdd"] = seed_xemu_hdd(
            userdata, Path(XEMU_HDD)
        )
        self.result["disposable_state"] = {
            "identity_verified": True,
            "production_state_copied": False,
            "hdd": XEMU_FILES["hdd_path"],
            "eeprom": XEMU_FILES["eeprom_path"],
            "config": str(XEMU_CONFIG),
            "saves": "/userdata/saves/xbox",
            "cache": "/userdata/system/cache",
        }
        if not self.stock.legacy:
            configuration = userdata / "system/batocera.conf"
            with configuration.open("a", encoding="utf-8") as stream:
                stream.write("\nxbox.xemu_bootanim=true\n")

    def xemu_consumption(self) -> bool:
        """Bind mapped SDL3, suite-pad FD and stock TOML/environment to this case."""
        pid = self.pinned_emulator().pid
        opened = _opened_input_devices(pid)
        pad = (os.major(self.pad_device), os.minor(self.pad_device))
        if pad not in opened:
            return False
        library_info = Path(self.stock.sdl3).stat()
        with Path(f"/proc/{pid}/maps").open("rb") as stream:
            maps = stream.read(1024 * 1024 + 1)
        require(len(maps) <= MAX_PROCFS_BYTES, "xemu memory map exceeds limit")
        mapped = False
        for line in maps.splitlines():
            fields = line.split(maxsplit=5)
            if len(fields) < PROC_MAP_REQUIRED_FIELDS:
                continue
            major, minor = (int(value, 16) for value in fields[3].split(b":"))
            if (
                b"x" in fields[1]
                and int(fields[4]) == library_info.st_ino
                and os.makedev(major, minor) == library_info.st_dev
            ):
                mapped = True
        require(mapped, "Actual xemu consumer did not map stock SDL3")
        environment: dict[bytes, str] = {
            key: value.decode("utf-8")
            for key, value in _process_environment(
                pid,
                (b"SDL_GAMECONTROLLERCONFIG", b"XDG_CONFIG_HOME", b"LC_NUMERIC"),
            ).items()
        }
        require(
            environment.get(b"XDG_CONFIG_HOME") == "/userdata/system/configs"
            and environment.get(b"LC_NUMERIC") == "C",
            "Actual xemu stock environment differs",
        )
        mapping = environment.get(b"SDL_GAMECONTROLLERCONFIG", "")
        rows = [row for row in mapping.splitlines() if row.startswith(self.guid + ",")]
        require(len(rows) == 1, "Actual xemu suite SDL mapping missing")
        bindings = sdl_mapping_bindings(rows[0])
        profile = _suite_profile()
        for sdl_name, es_name in (
            ("a", "b"),
            ("b", "a"),
            ("start", "start"),
            ("back", "select"),
        ):
            button = _profile_button(profile, es_name)
            require(
                bindings.get(sdl_name) == "b" + button,
                "xemu stock mapping did not consume suite buttons",
            )
        require(
            bindings.get("leftx") == "a0"
            and bindings.get("lefty") == "a1"
            and bindings.get("dpup") == "h0.1",
            "xemu stock mapping did not consume suite axes/hat",
        )
        if self.xemu_topology is None:
            self.xemu_topology = sdl3_gamepad(
                device=self.pad_device,
                mapping=mapping,
                name=self.definition["name"],
                library_path=self.stock.sdl3,
            )
        guid = self.xemu_topology["guid"]
        config = self.xemu_settings()
        files = object_record(object_record(config.get("sys")).get("files"))
        for key, expected in XEMU_FILES.items():
            require(
                files.get(key) == expected, "Stock xemu writable/firmware route differs"
            )
        if not self.stock.legacy:
            require(
                object_record(config.get("general")).get("skip_boot_anim") is True,
                "Stock xemu owned fast-boot fixture was not generated",
            )
        self.xemu_disc()
        bindings_config = object_record(
            object_record(config.get("input")).get("bindings")
        )
        require(
            bindings_config.get("port1") == guid,
            "Stock xemu port binding does not match actual SDL3 GUID",
        )
        hotkeys = self.stock_context()
        expected_context = (
            _stock_xemu_generator().XemuGenerator().getHotkeysContext()
            if self.stock.legacy
            else self.stock.hotkey_context("xemu")
        )
        _validate_exit_context(
            hotkeys, expected_context, self.case.backend, numeric=not self.stock.legacy
        )
        require(
            any(source["name"] == "evmapy" for source in self.shortcut_sources()),
            "Stock launcher evmapy was not forwarded",
        )
        _record(self.result["profile"])["stock_controller_config_consumed"] = True
        configured_files: dict[str, object] = {
            **XEMU_FILES,
            "dvd_identity": self.selection.identity,
        }
        self.result["native_device_consumption"] = {
            "status": "passed",
            "input_source": "SDL3",
            "pad_device": list(pad),
            "opened_devices": [list(device) for device in sorted(opened)],
            "sdl_object": {
                "status": "mapped",
                "inventory_path": self.stock.sdl3,
            },
            "consumer_topology": self.xemu_topology,
            "environment": {
                "sdl_mapping_guid": guid,
                "suite_mapping_consumed": True,
                "XDG_CONFIG_HOME": environment[b"XDG_CONFIG_HOME"],
                "LC_NUMERIC": environment[b"LC_NUMERIC"],
            },
            "generated_mapping": {"input.bindings.port1": guid},
            "stock_exit_context": "xemu",
            "config_path": str(XEMU_CONFIG),
            "configured_files": configured_files,
        }
        self.record_native_final_route(require_discovery=True)
        if not self.stock.legacy:
            _record(self.result["native_device_consumption"])["boot_fixture"] = {
                "setting": "xbox.xemu_bootanim",
                "generated_skip_boot_anim": True,
                "scope": "private disposable userdata only",
            }
        return True

    def duckstation_firmware(self) -> None:
        """Observe stock-recognized operator BIOS files, not boot compatibility."""
        if self.stock.legacy:
            generator = _stock_duckstation_generator()
            found = generator.find_bios(generator.bios_lists)
        else:
            module = importlib.import_module("batocera_launch.emulators.duckstation")
            if not isinstance(module, V44DuckstationFirmwareAPI):
                msg = "Stock firmware API missing"
                raise ProbeError(msg)
            # The inspected stock module exposes only this private finder.
            found = module._find_bios()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        self.result["prerequisites"] = {
            "bios": {"status": "missing" if not found else "available"}
        }
        require(found, "Eligible disc requires operator PS1 BIOS")
        self.bios_files = {}
        for region, name in found.items():
            path = Path("/userdata/bios") / name
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as stream:
                require(
                    stat.S_ISREG(os.fstat(stream.fileno()).st_mode),
                    "BIOS is not a regular file",
                )
                self.bios_files[region] = (
                    name,
                    str(path),
                )
        identities = sorted(
            (region, value[1]) for region, value in self.bios_files.items()
        )
        _record(_record(self.result["prerequisites"])["bios"]).update(
            identity=identities,
            stock_configured_route=False,
        )

    def prepare_duckstation_renderer(self) -> None:
        """Seed the undecorated PSX fixture and private observation in owned state."""
        configuration = Path("/userdata/system/batocera.conf")
        with configuration.open("a", encoding="utf-8") as stream:
            # Match the supported PSX setting used by the working beta profile.
            # Default bezels insert MangoHUD into stock configgen's command.
            # This fixture tests the emulator/shortcut, not that extra interposer;
            # runtime/user defaults and the wrapper's final environment stay intact.
            stream.write("\npsx.bezel=none\n")
            if not self.stock.legacy:
                # Qualify guest output, not the firmware's startup animation.
                # This stock option changes only this disposable test home.
                stream.write("\npsx.duckstation_PatchFastBoot=true\n")
            stream.write("\npsx.duckstation_gfxbackend=" + self.case.renderer + "\n")
        DUCKSTATION_SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        settings: configparser.ConfigParser = CasePreservingConfigParser(
            interpolation=None
        )
        if DUCKSTATION_SETTINGS.exists():
            settings = self.duckstation_settings()
        settings["Logging"] = {
            "LogToFile": "true",
            "LogToConsole": "true",
            "LogLevel": "Info",
            "LogFilter": "",
        }
        with DUCKSTATION_SETTINGS.open("w", encoding="utf-8") as stream:
            settings.write(stream)
        log = DUCKSTATION_SETTINGS.parent / "duckstation.log"
        if log.exists() or log.is_symlink():
            message = "Unexpected prior DuckStation log in disposable state"
            raise ProbeError(message)

    def validate_duckstation_fixture(self) -> None:
        """Require selected renderer and the owned native fast-boot fixture."""
        generated = self.duckstation_settings()
        selected = generated.get("GPU", "Renderer", fallback="")
        if not self.stock.legacy:
            fast_boot = generated.get("BIOS", "PatchFastBoot", fallback="") == "true"
            require(fast_boot, "DuckStation fixture fast-boot setting not generated")
            bios = _record(_record(self.result["prerequisites"])["bios"])
            bios["fast_boot"] = fast_boot
        if selected != self.case.renderer:
            message = "Generated DuckStation renderer differs from selected variant"
            raise ProbeError(message)

    def _duckstation_log_writer(self, pid: int, info: os.stat_result) -> bool:
        """Distinguish an actual writable log descriptor from this observer."""
        opened = False
        for item in Path(f"/proc/{pid}/fd").iterdir():
            try:
                other = item.stat()
                if (other.st_dev, other.st_ino) != (info.st_dev, info.st_ino):
                    continue
                fields = (
                    Path(f"/proc/{pid}/fdinfo/{item.name}")
                    .read_text(encoding="ascii")
                    .splitlines()
                )
                flags = next(
                    (row.split()[1] for row in fields if row.startswith("flags:")),
                    None,
                )
                require(flags is not None, "DuckStation log writer flags unavailable")
                if flags is not None and int(flags, 8) & os.O_ACCMODE != os.O_RDONLY:
                    opened = True
            except FileNotFoundError:
                continue
        return opened

    def duckstation_renderer(self) -> bool:
        """Bind the private log inode while alive.

        Buffered renderer records are deliberately not required at this barrier.
        """
        self.validate_duckstation_fixture()
        pinned = self.emulator_identity
        if pinned is None:
            message = "Pinned DuckStation process missing"
            raise ProbeError(message)
        require(
            live(self.emulator_descriptor())
            and process_stat(pinned.pid)[1] == pinned.start,
            "Original DuckStation writer identity unavailable",
        )
        if self.duckstation_log_fd is not None:
            return True
        path = DUCKSTATION_SETTINGS.parent / "duckstation.log"
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return False
        try:
            info = os.fstat(descriptor)
            if not (
                stat.S_ISREG(info.st_mode)
                and info.st_nlink == 1
                and info.st_dev == DUCKSTATION_SETTINGS.parent.stat().st_dev
                and info.st_uid == os.getuid()
            ):
                message = "Unsafe DuckStation backend log"
                raise ProbeError(message)
            opened = self._duckstation_log_writer(pinned.pid, info)
            require(
                live(self.emulator_descriptor())
                and process_stat(pinned.pid)[1] == pinned.start,
                "DuckStation writer changed during descriptor acquisition",
            )
            if not opened:
                return False
            self.duckstation_log_fd = descriptor
            descriptor = -1
        finally:
            if descriptor != -1:
                os.close(descriptor)
        return True

    def _natural_duckstation_settlement(
        self,
        *,
        launcher: SourceLogLauncher,
        first: dict[str, object],
        deadline: float | None,
        poll: float,
    ) -> dict[str, object] | None:
        """Join only the original reaper, with no signals or new exit budget."""
        if deadline is None or time.monotonic() >= deadline:
            return None
        proof = first
        while True:
            if self._admit_duckstation_exit_sample(launcher, proof):
                self.permission()
                return proof if time.monotonic() < deadline else None
            if not self._await_duckstation_exit_sample(proof):
                break
            self.permission()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            # After EOF only the original Popen can report the reaper's exit.
            # Reopening its numeric PID can race with the original child dying.
            watch = [] if proof.get("report_eof") is True else [launcher.channel]
            select.select(watch, [], [], min(poll, remaining))
            if time.monotonic() >= deadline:
                break
            proof = launcher.observation()
        return None

    def _admit_duckstation_exit_sample(
        self, launcher: SourceLogLauncher, proof: dict[str, object]
    ) -> bool:
        evidence = (
            self.duckstation_source_exit_evidence(launcher)
            if self.stock.legacy and proof.get("status") == "abnormal-descendant"
            else None
        )
        return source_log_exit_admitted(
            proof, mapper_exit=evidence, emulator_pid=self.pinned_emulator().pid
        )

    def _await_duckstation_exit_sample(self, proof: dict[str, object]) -> bool:
        status = proof.get("status")
        return status in ("unsettled", "terminal-pending") or (
            self.stock.legacy
            and status == "abnormal-descendant"
            and (
                proof.get("report_eof") is not True
                or _record(proof["supervisor"]).get("code") is None
            )
        )

    def _publish_duckstation_source_log(self, descriptor: int, payload: bytes) -> None:
        """Retain the pinned bytes and timeline in the existing private receipt."""
        pinned = self.pinned_emulator()
        publication = {
            "schema": 1,
            "pid": pinned.pid,
            "start": pinned.start,
            "stdout_base64": base64.b64encode(payload[:65536]).decode("ascii"),
            "sample_bytes": min(len(payload), 65536),
            "sample_truncated": os.fstat(descriptor).st_size > MAX_METADATA_BYTES,
            "settlement": self.result["source_log_settlement"],
        }
        if isinstance(self.launcher, SourceLogLauncher):
            evidence = self.duckstation_source_exit_evidence(self.launcher)
            if evidence:
                publication["source_log_exit_evidence"] = evidence
        publish_json(
            self.directory / "duckstation-source-log-private.json", publication
        )

    def duckstation_source_exit_evidence(
        self, launcher: SourceLogLauncher
    ) -> dict[str, object]:
        """Join an observed mapper to its wait without classifying the exit."""
        evidence = launcher.exit_evidence()
        mapper = self.result.get("legacy_mapper_before_chord")
        if evidence and isinstance(mapper, dict):
            evidence["legacy_mapper_before_chord"] = mapper
            chord = self.result.get("chord")
            if (
                isinstance(chord, dict)
                and chord.get("pressed") is True
                and chord.get("released") is True
            ):
                evidence["chord_started_ns"] = chord.get("started_ns")
            reaps = evidence.get("abnormal_reaps")
            if isinstance(reaps, list) and mapper.get("status") == "observed":
                evidence["legacy_mapper_wait_match"] = any(
                    isinstance(reap, dict)
                    and reap["pid"] == mapper["pid"]
                    and reap["start"] == mapper["start"]
                    for reap in reaps
                )
        return evidence

    def _duckstation_source_boundary(
        self, descriptor: int, *, allow_forced: bool = False
    ) -> tuple[SourceLogLauncher, tuple[ProcessIdentity, int], dict[str, object]]:
        """Verify the original launcher, writer mount and pinned log descriptor."""
        containment = validate_duckstation_logs(
            DUCKSTATION_SETTINGS.parent,
            expected_mount=_record(self.result["source_log_containment"]),
        )
        launcher = self.active_launcher()
        if (
            not isinstance(launcher, SourceLogLauncher)
            or launcher.identity is None
            or launcher.pidfd is None
            or (self.forced and not allow_forced)
        ):
            message = "Original source-log lifecycle boundary missing"
            raise ProbeError(message)
        fdinfo = Path(f"/proc/self/fdinfo/{descriptor}").read_text(encoding="ascii")
        require(
            f"mnt_id:\t{containment['mount_id']}" in fdinfo.splitlines(),
            "Pinned DuckStation log is outside the original bounded mount",
        )
        return launcher, (launcher.identity, launcher.pidfd), containment

    def _publish_duckstation_log_after_error(
        self, descriptor: int, payload: bytes, error: Exception
    ) -> None:
        """Keep a publication failure secondary to the original collection error."""
        try:
            self._publish_duckstation_source_log(descriptor, payload)
        except (
            OSError,
            RuntimeError,
            ValueError,
            LookupError,
            TypeError,
        ) as publication_error:
            error.add_note(
                "Private DuckStation source-log publication failed: "
                f"{type(publication_error).__name__}, "
                f"errno={getattr(publication_error, 'errno', None)}"
            )

    def _retain_refused_duckstation_log(
        self, descriptor: int, unsettled: dict[str, object]
    ) -> None:
        """Recheck containment and retain the partial bytes without waiting for EOF."""
        payload = b""
        try:
            payload = os.pread(descriptor, 65536, 0)
            _, _, containment = self._duckstation_source_boundary(
                descriptor, allow_forced=True
            )
            unsettled["partial_containment"] = containment
        except (OSError, RuntimeError, ValueError, LookupError, TypeError) as error:
            unsettled["partial_failure"] = {
                "operation": "recheck-source-log",
                "class": type(error).__name__,
                "errno": getattr(error, "errno", None),
            }
            self._publish_duckstation_log_after_error(descriptor, payload, error)
            raise
        self._publish_duckstation_source_log(descriptor, payload)

    def finalize_duckstation_renderer(
        self, *, deadline: float | None = None, poll: float = ExitBudgets().poll
    ) -> None:
        """Retain a checked partial sample or require timely terminal settlement."""
        descriptor = self.duckstation_log_fd
        pinned = self.emulator_identity
        if pinned is None:
            message = "Pinned DuckStation process missing"
            raise ProbeError(message)
        if descriptor is None:
            message = "Pinned DuckStation backend log missing"
            raise ProbeError(message)
        termination = _record(self.result.get("termination_observation", {}))
        first = _record(termination.get("source_log_supervision", {}))
        failed: dict[str, object] = {
            "status": "failed",
            "writer_settled": False,
            "read_eof": False,
            "exit_deadline": deadline,
            "initial_supervision": termination.get("source_log_supervision"),
        }
        self.result["source_log_settlement"] = failed
        if deadline is None and (
            (self.control == "pre-chord-death" and self.forced)
            or isinstance(self.result.get("expected_refusal"), dict)
        ):
            self._retain_refused_duckstation_log(descriptor, failed)
            return
        payload = b""
        try:
            # Retain the original inode even if quota/path acquisition fails later.
            payload = os.pread(descriptor, 65536, 0)
            launcher, writer, mount = self._duckstation_source_boundary(descriptor)
            proof = self._natural_duckstation_settlement(
                launcher=launcher, first=first, deadline=deadline, poll=poll
            )
            if proof is not None:
                failed["supervision"] = proof
            payload, settlement = settled_source_log(
                descriptor=descriptor,
                directory=DUCKSTATION_SETTINGS.parent,
                writers=((pinned, self.emulator_descriptor()), writer),
                supervisor=proof or {},
                mapper_exit=(
                    self.duckstation_source_exit_evidence(launcher)
                    if self.stock.legacy
                    else None
                ),
            )
            validate_duckstation_logs(
                DUCKSTATION_SETTINGS.parent,
                expected_mount=_record(self.result["source_log_containment"]),
            )
            if proof is not None:
                self.permission()
            completed = time.monotonic()
            if proof is None:
                del settlement["supervision"]
            if deadline is not None and completed >= deadline:
                settlement.update(status="failed", read_eof=False, late=True)
            self.result["source_log_settlement"] = {
                **failed,
                **mount,
                **settlement,
                "completed_monotonic": completed,
            }
            require(
                settlement["status"] == "passed",
                "DuckStation source-log writer did not settle",
            )
        except (OSError, RuntimeError, ValueError, LookupError, TypeError) as error:
            self._publish_duckstation_log_after_error(descriptor, payload, error)
            raise
        self._publish_duckstation_source_log(descriptor, payload)
        self._admit_duckstation_renderer(payload, pinned)

    def _admit_duckstation_renderer(
        self, payload: bytes, pinned: ProcessIdentity
    ) -> None:
        """Require actual backend activation in the original settled log."""
        selected = self.case.renderer
        mode = active_backend(payload)
        if mode is None:
            message = "Actual DuckStation active backend evidence missing"
            raise ProbeError(message)
        if mode not in (
            ("OpenGL", "OpenGLES") if selected == "OpenGL" else ("Vulkan",)
        ):
            message = "Actual DuckStation active backend differs from variant"
            raise ProbeError(message)
        self.result["renderer"] = {
            "selected": selected,
            "active": mode,
            "activation": "pinned-open-file-device-context-hw-framebuffer",
            "pid": pinned.pid,
            "start": pinned.start,
            "visual_argument": self.result.get("qt_visual"),
            "discovery": (
                "live-egl-x11"
                if selected == "OpenGL" and self.result.get("qt_platform") != "wayland"
                else "not-run"
            ),
            "qt_platform": self.result.get("qt_platform", "xcb"),
            "qt_platform_plugin": self.result.get("qt_platform_plugin"),
        }

    def duckstation_settings(self) -> configparser.ConfigParser:
        """Read only stock-generated settings in this owned disposable home."""
        if DUCKSTATION_SETTINGS.is_symlink():
            message = "DuckStation settings is a symlink"
            raise ProbeError(message)
        config = CasePreservingConfigParser(interpolation=None)
        with DUCKSTATION_SETTINGS.open(encoding="utf-8") as stream:
            config.read_file(stream)
        return config

    def legacy_xenia_window(self) -> dict[str, object] | None:
        """Read and retain only the original live owned Xenia render window."""
        process = OwnedProcess(self.pinned_emulator().pid)
        try:
            window = self.active_desktop().menu_window(process)
        finally:
            process.close()
        if window is not None:
            window_id = _integer(window["window"])
            require(
                self.original_x11_window in (None, window_id),
                "Original Xenia render window changed",
            )
            self.original_x11_window = window_id
        return window

    def selected_disc_access(self, backend_display: dict[str, object]) -> bool:
        """Observe the selected regular disc inode through the pinned process."""
        selected = set()
        if self.case.backend == "xemu":
            disc = self.xemu_disc()
            backend_display["disc_format"] = {
                **inspect_xiso(disc),
                "media_identity": self.selection.identity,
            }
            info = disc.stat()
            selected.add((info.st_dev, info.st_ino))
        else:
            for member in self.selection.members:
                if Path(member.relative_path).suffix.lower() in (
                    ".cue",
                    ".toc",
                    ".ccd",
                    ".m3u",
                ):
                    continue
                if self.case.backend == "duckstation":
                    # A replacement at the same path is not the selected inode.
                    device, inode, _, _ = member.identity
                else:
                    info = (self.roms_view / member.relative_path).stat()
                    device, inode = info.st_dev, info.st_ino
                selected.add((device, inode))
        disc_open = False
        for path in Path(f"/proc/{self.pinned_emulator().pid}/fd").iterdir():
            try:
                info = path.stat()
                if (
                    stat.S_ISREG(info.st_mode)
                    and (info.st_dev, info.st_ino) in selected
                ):
                    disc_open = True
            except FileNotFoundError:
                continue
        if disc_open and "media_consumption" not in self.result:
            write_selection(self.directory / "observed-selection.json", self.selection)
            self.result["media_consumption"] = {
                "identity": self.selection.identity,
                "actor": {
                    "pid": self.pinned_emulator().pid,
                    "start": self.pinned_emulator().start,
                },
                "method": "original-actor-open-member-device-inode",
            }
        return disc_open

    def standalone_output(self) -> bool:
        """Combine selected-disc access and backend render-window observations."""
        backend_display: dict[str, object] = {}
        disc_open = self.selected_disc_access(backend_display)
        native_xemu = not self.stock.legacy and self.case.backend == "xemu"
        if not self.stock.legacy and self.case.backend in ("duckstation", "xemu"):
            observe_display = (
                self.xemu_display if native_xemu else self.duckstation_display
            )
            render = observe_display(self.pinned_emulator()) is not None
            backend_display.update(_record(self.result.get("backend_display", {})))
        else:
            xemu_version = (
                _text(
                    _record(
                        _record(self.result["backend_identity"])["reported_version"]
                    )["version"]
                )
                if self.case.backend == "xemu"
                else None
            )
            render = self.active_desktop().render_window(
                pid=self.pinned_emulator().pid,
                application=self.case.backend,
                xemu_version=xemu_version,
            )
            if self.stock.legacy and self.case.backend == "xenia-canary" and render:
                window = self.legacy_xenia_window()
                if window is None:
                    return False
                backend_display["window"] = window
                backend_display["protocol"] = "x11"
        backend_display["selected_disc_open"] = disc_open
        backend_display["render_window"] = render
        if not native_xemu:
            backend_display["non_dialog"] = render
        self.result["backend_display"] = backend_display
        return disc_open and bool(render)

    def duckstation_consumption(self) -> bool:
        """Bind the effective SDL mapping to the actual opened suite pad.

        A single observed joystick removes SDL player reassignment ambiguity.
        The configured index is labeled as such, not independently logged state.
        No RetroArch input drivers or final-keyboard FD are required by Qt.
        """
        pyudev = _stock_udev()
        context = pyudev.Context()
        opened = set()
        joysticks = set()
        for path in Path(f"/proc/{self.pinned_emulator().pid}/fd").iterdir():
            try:
                info = path.stat()
                if (
                    stat.S_ISCHR(info.st_mode)
                    and os.major(info.st_rdev) == LINUX_INPUT_MAJOR
                ):
                    device = (os.major(info.st_rdev), os.minor(info.st_rdev))
                    opened.add(device)
                    node = pyudev.Devices.from_device_number(
                        context, "char", info.st_rdev
                    )
                    if node.properties.get("ID_INPUT_JOYSTICK") == "1":
                        joysticks.add(device)
            except FileNotFoundError:
                continue
        pad = (os.major(self.pad_device), os.minor(self.pad_device))
        if pad not in opened:
            return False
        discovered = _record(
            _record(_record(self.result["pad_discovery"])["sdl"])["latest"]
        )["joysticks"]
        require(
            discovered == 1 and self.pad_index == 0 and joysticks == {pad},
            "DuckStation suite-pad topology is ambiguous",
        )
        environment = _process_environment(
            self.pinned_emulator().pid,
            (b"SDL_GAMECONTROLLERCONFIG", b"SDL_JOYSTICK_HIDAPI", b"XDG_CONFIG_HOME"),
        )
        require(
            environment.get(b"SDL_JOYSTICK_HIDAPI") == b"0"
            and environment.get(b"XDG_CONFIG_HOME") == b"/userdata/system/configs",
            "Actual DuckStation stock environment differs",
        )
        mappings = [
            row.split(b",")
            for row in environment.get(b"SDL_GAMECONTROLLERCONFIG", b"").splitlines()
            if row.startswith(self.guid.encode("ascii") + b",")
        ]
        require(len(mappings) == 1, "Actual DuckStation suite SDL mapping missing")
        row = mappings[0]
        require(
            len(row) > SDL_MAPPING_PREFIX_FIELDS
            and row[1] == self.definition["name"].encode("utf-8"),
            "Actual SDL mapping name differs",
        )
        bindings = dict(field.split(b":", 1) for field in row[2:] if b":" in field)
        profile = _suite_profile()
        for sdl_name, es_name in (
            (b"a", "b"),
            (b"b", "a"),
            (b"start", "start"),
            (b"back", "select"),
        ):
            button = _profile_button(profile, es_name)
            require(
                bindings.get(sdl_name) == ("b" + button).encode("ascii"),
                "Actual SDL environment did not consume suite buttons",
            )
        require(
            bindings.get(b"leftx") == b"a0"
            and bindings.get(b"lefty") == b"a1"
            and bindings.get(b"dpup") == b"h0.1",
            "Actual SDL environment did not consume suite axes/hat",
        )
        config = self.duckstation_settings()
        expected = {
            "InputSources.SDL": "true",
            "InputSources.Evdev": "false",
            "InputSources.XInput": "false",
            "InputSources.RawInput": "false",
            "Pad1.Type": "DigitalController",
            "Pad1.Start": "SDL-0/Start",
            "Pad1.Cross": "SDL-0/A",
        }
        for key, value in expected.items():
            section, option = key.split(".", 1)
            require(
                config.get(section, option, fallback=None) == value,
                "Stock DuckStation suite mapping differs",
            )
        require(
            config.get("BIOS", "SearchDirectory", fallback=None) == "/userdata/bios",
            "Stock DuckStation firmware route differs",
        )
        for region in ("NTSCU", "PAL", "NTSCJ"):
            bios = self.bios_files.get("Uni", self.bios_files.get(region))
            if bios is not None:
                require(
                    config.get("BIOS", "Path" + region, fallback=None) == bios[0],
                    "Stock DuckStation firmware selection differs",
                )
        _record(_record(self.result["prerequisites"])["bios"])[
            "stock_configured_route"
        ] = True
        hotkeys = self.stock_context()
        expected_context = (
            _stock_duckstation_generator().DuckstationGenerator().getHotkeysContext()
            if self.stock.legacy
            else self.stock.hotkey_context("duckstation")
        )
        _validate_exit_context(
            hotkeys, expected_context, self.case.backend, numeric=not self.stock.legacy
        )
        require(
            any(source["name"] == "evmapy" for source in self.shortcut_sources()),
            "Stock launcher evmapy was not forwarded",
        )
        _record(self.result["profile"])["stock_controller_config_consumed"] = True
        self.result["native_device_consumption"] = {
            "status": "passed",
            "input_source": "SDL",
            "pad_device": list(pad),
            "opened_devices": [list(device) for device in sorted(opened)],
            "generated_mapping": expected,
            "stock_exit_context": hotkeys["name"],
            "environment": {
                "sdl_mapping_guid": self.guid,
                "suite_mapping_consumed": True,
                "SDL_JOYSTICK_HIDAPI": "0",
                "XDG_CONFIG_HOME": "/userdata/system/configs",
            },
            "consumer_topology": {
                "discovered_joysticks": discovered,
                "opened_joysticks": [list(pad)],
                "configured_player_index": self.pad_index,
                "index_basis": "single-observed-suite-pad",
            },
        }
        self.record_native_final_route(require_discovery=True)
        return True

    def xenia_consumption(self) -> bool:
        """Bind stock SDL policy and prefix-owned Winebus readers, not guest input."""
        pinned = self.pinned_emulator()
        environment = xenia_process.process_environment(pinned.pid)
        require(
            environment.get("WINEPREFIX") == str(xenia_process.PREFIX)
            and environment.get("WINEARCH") == "win64"
            and environment.get("SDL_JOYSTICK_HIDAPI") == "0",
            "Actual selected Xenia Wine environment differs",
        )
        mappings = [
            row.split(",")
            for row in environment.get("SDL_GAMECONTROLLERCONFIG", "").splitlines()
            if row.startswith(self.guid + ",")
        ]
        require(len(mappings) == 1, "Generated Xenia suite SDL mapping missing")
        bindings = dict(
            field.split(":", 1) for field in mappings[0][2:] if ":" in field
        )
        for key, value in (
            ("a", "b0"),
            ("b", "b1"),
            ("start", "b7"),
            ("back", "b6"),
            ("leftx", "a0"),
            ("lefty", "a1"),
            ("dpup", "h0.1"),
        ):
            require(
                bindings.get(key) == value, "Generated Xenia suite SDL binding differs"
            )
        with (xenia_process.PREFIX / "xenia-canary/xenia-canary.config.toml").open(
            "rb"
        ) as stream:
            payload = stream.read(MAX_METADATA_BYTES + 1)
        require(
            len(payload) <= MAX_METADATA_BYTES, "Xenia generated settings exceed bound"
        )
        generated = tomllib.loads(payload.decode("utf-8"))
        require(
            _record(generated.get("HID")).get("hid") == "sdl",
            "Generated Xenia HID differs",
        )
        processes = xenia_process.prefix_processes()
        opened: set[tuple[int, int]] = set()
        readers = []
        expected = (os.major(self.pad_device), os.minor(self.pad_device))
        for pid in processes:
            try:
                devices = _opened_input_devices(pid)
            except (FileNotFoundError, ProcessLookupError):
                continue
            opened.update(devices)
            if expected in devices:
                readers.append({"pid": pid, "start": process_stat(pid)[1]})
        if expected not in opened:
            return False
        _validate_exit_context(
            observed=self.stock_context(),
            expected=self.stock.hotkey_context(self.case.backend),
            backend=self.case.backend,
            numeric=not self.stock.legacy,
        )
        window = self.active_desktop().cardinal(
            self.active_desktop().root, "_NET_ACTIVE_WINDOW"
        )
        if window and self.original_x11_window is None:
            self.original_x11_window = window
        self.result["display_protocol"] = "x11"
        self.result["native_device_consumption"] = {
            "status": "passed",
            "input_source": "stock-Winebus-Windows-SDL",
            "pad_device": list(expected),
            "opened_devices": [list(item) for item in sorted(opened)],
            "prefix_pad_readers": readers,
            "stock_exit_context": "xenia",
            "environment": {
                "sdl_mapping_guid": self.guid,
                "suite_mapping_consumed": True,
                "SDL_JOYSTICK_HIDAPI": "0",
                "WINEARCH": "win64",
                "WINEPREFIX": str(xenia_process.PREFIX),
            },
            "windows_samples": "not-yet-observed",
            "guest_response": "pending-visual-review",
        }
        _record(self.result["profile"])["stock_controller_config_consumed"] = True
        self.record_native_final_route(require_discovery=True)
        if self.stock.legacy:
            final_device = self.pin_final(self.input_status())
            final = self.final_identity
            require(final is not None, "Legacy Xenia final source is not pinned")
            if final is None:
                message = "Legacy Xenia final identity is missing"
                raise ProbeError(message)
            consumption = _record(self.result["native_device_consumption"])
            consumption["final_device"] = [
                os.major(final_device),
                os.minor(final_device),
            ]
            consumption["final_source"] = {
                "pid": final[0],
                "start": final[1],
                "pinned_live": True,
            }
        return True

    def xenia_wait(self, seconds: float) -> None:
        """Observe the same guest and lease during a finite sampling interval."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.permission()
            require(
                live(self.emulator_descriptor()), "Xenia died during guest observation"
            )
            time.sleep(min(0.05, max(0, end - time.monotonic())))

    def xenia_live_environment(self) -> dict[str, str]:
        """Observe warm readiness and inherited stock/NVIDIA policy before input."""
        environment = xenia.observer_environment(self.pinned_emulator().pid)
        readiness = checked_readiness(
            prefix=xenia_process.PREFIX,
            wine=Path(self.stock.wine),
            environment=environment,
            directory=self.directory,
            label=f"{self.xenia_phase}-warm",
        )
        require(readiness == "ready", "Actual warm Xenia prefix readiness refused")
        self.result["warm_readiness"] = {
            "status": readiness,
            "guest_live": live(self.emulator_descriptor()),
        }
        libraries = xenia.gpu_libraries(self.pinned_emulator().pid)
        require(
            environment.get("LD_LIBRARY_PATH")
            == "/usr/lib:/lib32:/usr/wine/wine-proton/lib/wine"
            and any(
                token.endswith("/injected-cuda/$LIB/libcuda.so.1")
                for token in environment.get("LD_PRELOAD", "").split(":")
            ),
            "Xenia stock Wine lookup or injected CUDA preload differs",
        )
        self.result["gpu_libraries"] = {
            **libraries,
            "pid": self.pinned_emulator().pid,
            "start": self.pinned_emulator().start,
            "stock_library_path_replaced": True,
            "cuda_preload": True,
        }
        return environment

    def xenia_input_sequence(self) -> None:
        """Apply the defined held A/left-X and Start sequence with neutral releases."""
        self.xenia_wait(0.25)
        self.active_pad().write(
            self.evdev.ecodes.EV_KEY, self.definition["buttons"][0], 1
        )
        self.active_pad().write(
            self.evdev.ecodes.EV_ABS, self.definition["axes"][0], -24000
        )
        self.active_pad().syn()
        try:
            self.xenia_wait(0.75)
        finally:
            self.release_input()
        self.xenia_wait(0.5)
        self.active_pad().write(
            self.evdev.ecodes.EV_KEY, self.definition["start_code"], 1
        )
        self.active_pad().syn()
        try:
            self.xenia_wait(0.25)
        finally:
            self.release_input()
        self.xenia_wait(2)

    def finish_windows_observer(
        self,
        *,
        observer: subprocess.Popen[bytes],
        output: PrivateOutput,
        errors: PrivateOutput,
        complete_payload: bytes | None,
    ) -> None:
        """Stop the Windows observer, retain original output, then close readers."""
        try:
            if observer.poll() is None:
                os.killpg(observer.pid, signal.SIGTERM)
                try:
                    observer.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(observer.pid, signal.SIGKILL)
                    observer.wait(timeout=2)
        finally:
            try:
                sampled, state = output.snapshot_original()
                retained = complete_payload if complete_payload is not None else sampled
                error_bytes, error_state = errors.snapshot_original()
                publish_json(
                    self.directory
                    / ("xenia-" + self.xenia_phase + "-windows-observer.json"),
                    {
                        "schema": 1,
                        "returncode": observer.returncode,
                        "output_state": state,
                        "bytes": len(retained),
                        "truncated": (
                            complete_payload is None and state["truncated"] is True
                        )
                        or len(retained) > xenia.MAX_BYTES,
                        "stdout_base64": base64.b64encode(
                            retained[: xenia.MAX_BYTES]
                        ).decode("ascii"),
                        "stderr_state": error_state,
                        "stderr_bytes": len(error_bytes),
                        "stderr_base64": base64.b64encode(error_bytes).decode("ascii"),
                        "stdout_eof": state["eof"] is True,
                        "stderr_eof": error_state["eof"] is True,
                        "exit_observed": observer.returncode is not None,
                    },
                )
            finally:
                try:
                    output.close()
                finally:
                    errors.close()

    def xenia_guest_input(self) -> None:
        """Sample real Windows input and retain independent before/action captures.

        Captures need a separate title/response review. Pixel differences never
        become input or guest-success evidence by themselves.
        """
        self.xenia_wait(15)
        self.checkpoint("xenia-" + self.xenia_phase + "-before-input")
        environment = self.xenia_live_environment()
        output, stdout_writer = PrivateOutput.open_pipe()
        try:
            errors, stderr_writer = PrivateOutput.open_pipe()
        except BaseException:
            os.close(stdout_writer)
            output.close()
            raise
        try:
            observer = subprocess.Popen(  # noqa: S603 - exact installed diagnostic asset under stock Wine.
                [self.stock.wine, str(xenia.OBSERVER), "--duration-ms", "10000"],
                env=environment,
                stdout=stdout_writer,
                stderr=stderr_writer,
                start_new_session=True,
            )
        except BaseException:
            output.close()
            errors.close()
            raise
        finally:
            os.close(stdout_writer)
            os.close(stderr_writer)
        complete_payload: bytes | None = None
        try:

            def discovered() -> bool:
                self.permission()
                payload, _state = output.snapshot_available()
                records = xenia.observer_records(payload or b"", complete=False)
                return any(row.get("event") == "state" for row in records)

            wait_for("real Windows controller discovery", discovered, 5)
            self.xenia_input_sequence()
            self.checkpoint("xenia-" + self.xenia_phase + "-after-input")
            observer.wait(timeout=10)
            output_deadline = time.monotonic() + 1
            complete_payload = output.read_complete(timeout=1)
            remaining = output_deadline - time.monotonic()
            complete_errors = (
                errors.read_complete(timeout=remaining) if remaining > 0 else None
            )
            require(
                complete_payload is not None and complete_errors is not None,
                "Windows observer output incomplete",
            )
            self.result["windows_observer"] = xenia.observed_input(
                complete_payload or b"", observer.returncode
            )
            _record(self.result["native_device_consumption"])["windows_samples"] = (
                "raw-and-mapped-press-axis-release"
            )
            self.result["guest_response"] = {
                "status": "pending-visual-review",
                "actions": [
                    "A-plus-left-X",
                    "neutral-release",
                    "Start",
                    "neutral-release",
                ],
                "before": "xenia-" + self.xenia_phase + "-before-input.png",
                "after": "xenia-" + self.xenia_phase + "-after-input.png",
                "physical_client": "not-tested",
            }
        finally:
            try:
                self.release_input()
            finally:
                self.finish_windows_observer(
                    observer=observer,
                    output=output,
                    errors=errors,
                    complete_payload=complete_payload,
                )

    def _validate_launch_selection(self) -> None:
        """Revalidate the selected media immediately before the stock launch."""
        verified = read_selection(
            self.directory / "selection.json",
            self.roms_view,
            catalog_path=self.catalog_path,
            image_selection=self.stock.selection,
        )
        if self.case.system == "mrboom":
            shipped = select_stock_mrboom(self.roms_view)
            require(
                (verified.system, verified.entry, verified.members)
                == (shipped.system, shipped.entry, shipped.members),
                "Shipped MrBoom content changed before stock launch",
            )
        require(
            verified == self.selection,
            "Selected media identity changed before stock launch",
        )

    def _validate_source_log_before_launch(self) -> None:
        """Recheck the private bounded writer mount before stock creation."""
        validate_duckstation_logs(
            DUCKSTATION_SETTINGS.parent,
            expected_mount=_record(self.result["source_log_containment"]),
        )

    def _launcher_configuration(self) -> tuple[list[str], dict[str, str] | None]:
        """Apply only the selected backend's existing launcher configuration."""
        environment = None
        prefix = [self.stock.launcher]
        if self.case.backend == "xenia-canary":
            prefix = xenia_install.launcher_prefix(
                installed=PROFILE.parent / xenia_install.OVERRIDE_NAME,
                asset=xenia_install.command_asset(RUNTIME_ROOT, self.stock.selection),
                selection=self.stock.selection,
                emulator=self.case.backend,
                core=self.case.core,
            )
        if self.case.backend == "duckstation":
            environment = launcher_environment(
                PROFILE.parent / OVERRIDE_NAME,
                command_asset(RUNTIME_ROOT, self.stock.selection),
                os.environ,
                selection=self.stock.selection,
            )
            self._validate_source_log_before_launch()
        elif self.case.system == "mrboom" and self.mrboom_display == "x11":
            # Disposable MrBoom-only stock setting chooses RetroArch's context;
            # SDL_VIDEODRIVER alone only configures a context already using SDL.
            with Path("/userdata/system/batocera.conf").open(
                "a", encoding="utf-8"
            ) as configuration:
                configuration.write("\nmrboom.retroarch.video_context_driver=gl_sdl\n")
            environment = {**os.environ, "SDL_VIDEODRIVER": "x11"}
        return prefix, environment

    def launch(self, arguments: Sequence[str]) -> None:
        """Start the owned stock launcher after validating media identity."""
        self.permission()
        self._validate_launch_selection()
        if self.stock.legacy and (
            self.case.system == "mrboom" or self.case.backend == "xenia-canary"
        ):
            self.prepare_legacy_default_context()
        prefix, environment = self._launcher_configuration()
        lookup_control = self.control == "launcher-error"
        launcher_clock = None
        if lookup_control:
            require(
                self.case.backend == "libretro",
                "Stock lookup control requires libretro",
            )
            launcher_clock = clock_record()
            self.boundary = "stock-launcher"
        emulator = STOCK_UNKNOWN_EMULATOR if lookup_control else self.case.backend
        # Start the sole bounded consumer before the launcher can emit or exit.
        require(
            self.launcher is None or self.launcher.poll() is not None,
            "Prior owned stock launcher is still running",
        )
        self.launcher = None
        self.launcher_start = None
        self.launcher_output, writer = PrivateOutput.open_pipe()
        started = time.monotonic()
        operation: dict[str, object] = {
            "status": "entered",
            "started_monotonic": started,
            "output_observation": "ready-before-creation",
            "role": "stock-launcher",
        }
        if lookup_control:
            operation["clock"] = launcher_clock
            operation["request"] = {
                "path": prefix[0],
                "system": self.case.system,
                "emulator": emulator,
                "core": self.case.core,
                "selection_identity": self.selection.identity,
            }
        self.result["launcher_operation"] = operation
        try:
            name = (
                "xenia-" + self.xenia_phase + "-stock-launcher-operation.json"
                if self.case.backend == "xenia-canary"
                else "stock-launcher-operation.json"
            )
            publish_json(self.directory / name, operation)
            command = [
                *prefix,
                "-system",
                self.case.system,
                "-rom",
                str(LAUNCH_ROMS / self.selection.entry),
                "-emulator",
                emulator,
                "-core",
                self.case.core,
                *arguments,
            ]
            if self.case.backend == "duckstation":
                self.launcher = SourceLogLauncher.start(
                    command=command, stdout=writer, env=environment
                )
            else:
                self.launcher = subprocess.Popen(  # noqa: S603 - stock launcher, validated media argv.
                    command, stdout=writer, stderr=subprocess.STDOUT, env=environment
                )
        finally:
            os.close(writer)
        if isinstance(self.launcher, SourceLogLauncher):
            operation["supervisor"] = {
                "pid": self.launcher.owner.pid,
                "start": self.launcher.owner_start,
            }
            self._observe_source_log_launcher()
            if self.desktop is None:
                self.open_desktop()
            return
        self._record_direct_launcher(
            launcher=self.launcher, operation=operation, lookup_control=lookup_control
        )
        if lookup_control:
            self.result["intentional_fault"] = {
                "control": self.control,
                "boundary": "stock-launcher",
                "applied": True,
                "emulator": emulator,
                "core": self.case.core,
                "launcher": {"pid": self.launcher.pid, "start": self.launcher_start},
            }
            self._wait_for_stock_lookup_refusal(started)
        if (
            self.stock.legacy or self.case.backend != "libretro"
        ) and self.desktop is None:
            self.open_desktop()

    def _record_direct_launcher(
        self,
        *,
        launcher: subprocess.Popen[bytes],
        operation: dict[str, object],
        lookup_control: bool,
    ) -> None:
        """Bind an early refusal even if the owned, unreaped child is a zombie."""
        operation["pid"] = launcher.pid
        try:
            self.launcher_start = (
                unreaped_child_identity(launcher)[1]
                if lookup_control
                else process_stat(launcher.pid)[1]
            )
        except (ProcessLookupError, FileNotFoundError):
            operation["process_coverage"] = "missed"
        except OSError as error:
            operation["process_coverage"] = "unavailable"
            operation["observation_error"] = {
                "class": type(error).__name__,
                "errno": error.errno,
            }
            raise
        else:
            operation.update(process_coverage="observed", start=self.launcher_start)
        operation["status"] = "returned"

    def _wait_for_stock_lookup_refusal(self, started: float) -> None:
        """Observe the owned launcher's natural lookup exit before cleanup."""
        launcher = self.active_launcher()
        output = self.launcher_output
        require(
            self.launcher_start is not None and self.launcher_start > 0,
            "Original stock lookup launcher identity unavailable",
        )
        if output is None:
            message = "Private stock lookup output unavailable"
            raise ProbeError(message)
        budgets = ExitBudgets()
        deadline = started + budgets.startup
        while time.monotonic() < deadline:
            self.permission()
            code = launcher.poll()
            if code is not None:
                remaining = deadline - time.monotonic()
                complete = (
                    output.read_complete(timeout=remaining) if remaining > 0 else None
                )
                if (
                    complete is not None
                    and time.monotonic() < deadline
                    and self.stock.rejects_unknown_emulator(complete, code)
                ):
                    self.retain_launcher_output()
                    self.retain_boundary("launcher-exit")
                    if time.monotonic() >= deadline:
                        break
                    raise TransitionError(STOCK_LOOKUP_REFUSAL)
                message = "Original launcher did not prove the stock lookup refusal"
                raise TransitionError(message)
            self.pin_emulator()
            if self.emulator_identity is not None:
                message = "Unexpected emulator launched during stock lookup control"
                raise TransitionError(message)
            time.sleep(max(0, min(budgets.poll, deadline - time.monotonic())))
        message = "Stock lookup launcher deadline expired"
        raise TransitionError(message)

    def _observe_source_log_launcher(self) -> dict[str, object]:
        """Bind only the original stock child reported on the private channel."""
        launcher = self.active_launcher()
        if not isinstance(launcher, SourceLogLauncher):
            message = "DuckStation stock launch supervisor missing"
            raise ProbeError(message)
        proof = launcher.observation()
        if not self.termination_observed:
            self.result["source_log_supervision"] = proof
        errno = proof["errno"]
        if isinstance(errno, int):
            message = "DuckStation supervised stock launch failed"
            raise OSError(errno, message)
        if launcher.identity is not None and self.launcher_start is None:
            self.launcher_start = launcher.identity.start
            operation = _record(self.result["launcher_operation"])
            operation.update(
                pid=launcher.pid,
                start=launcher.identity.start,
                process_coverage="observed",
                status="returned",
            )
        return proof

    def validate_emulator_command(self, path: Path) -> None:
        """Require stock backend argv before accepting a candidate child process."""
        payload = (path / "cmdline").read_bytes()
        if not payload and self.case.backend == "duckstation":
            message = "Process arguments not yet observable"
            raise ArgumentsPendingError(message)
        command = payload.split(b"\0")
        if self.case.backend == "libretro":
            require(
                b"-L" in command
                and command.count(b"-L") == 1
                and command.index(b"-L") + 1 < len(command)
                and command[command.index(b"-L") + 1] == os.fsencode(self.core_path),
                "Actual emulator core command differs",
            )
        elif self.case.backend == "xemu":
            require(
                command[1:] == [b"-config_path", os.fsencode(XEMU_CONFIG), b""],
                "Actual xemu stock command differs",
            )
        elif self.case.backend == "xenia-canary":
            require(
                xenia_install.selected_canary_command(
                    [os.fsdecode(item) for item in command if item],
                    str(LAUNCH_ROMS / self.selection.entry),
                    selection=self.stock.selection,
                ),
                "Actual selected Xenia PE/guest command differs",
            )
        else:
            arguments = command[1:]
            visual = None
            if arguments[:1] == [b"-visual"]:
                require(
                    self.case.renderer == "OpenGL"
                    and len(arguments) == DUCKSTATION_VISUAL_ARGUMENT_FIELDS
                    and re.fullmatch(rb"0x[0-9a-f]+", arguments[1])
                    and 0 < int(arguments[1], 16) <= MAX_X11_VISUAL,
                    "Actual DuckStation Qt visual argument differs",
                )
                visual = arguments[1].decode("ascii")
                arguments = arguments[2:]
            require(
                arguments[:3] == [b"-batch", b"-nogui", b"--"]
                and len(arguments) == DUCKSTATION_ARGUMENT_FIELDS
                and arguments[3] == os.fsencode(LAUNCH_ROMS / self.selection.entry)
                and arguments[4] == b""
                and (visual is not None)
                == (self.case.renderer == "OpenGL" and self.stock.legacy),
                "Actual DuckStation stock command differs",
            )
            self.result["qt_visual"] = visual

    def duckstation_display(self, pinned: ProcessIdentity) -> int | None:
        """Require the pinned client's actual Qt platform plugin and active surface."""
        environment = _process_environment(pinned.pid, (b"QT_QPA_PLATFORM",))
        require(
            environment.get(b"QT_QPA_PLATFORM") == b"wayland",
            "Stock native DuckStation Qt platform differs",
        )
        plugin = "/usr/lib/qt6/plugins/platforms/libqwayland.so"
        with Path(f"/proc/{pinned.pid}/maps").open(encoding="utf-8") as stream:
            mapped = {line.rstrip().split()[-1] for line in stream if "/" in line}
        if plugin not in mapped:
            return None
        require(
            "/usr/lib/qt6/plugins/platforms/libqxcb.so" not in mapped,
            "DuckStation loaded conflicting Qt platforms",
        )
        self.result.update(qt_platform="wayland", qt_platform_plugin=plugin)
        self.result["display_protocol"] = "wayland"
        windows = self.native_windows(active=True)
        self.result["backend_display"] = {
            "protocol": "wayland",
            "qt_platform": "wayland",
            "qt_platform_plugin": plugin,
            "active_toplevel_count": len(windows),
            "pid_window_join": "not provided by foreign-toplevel protocol",
        }
        return pinned.pid if len(windows) == 1 else None

    def xemu_display(self, pinned: ProcessIdentity) -> int | None:
        """Corroborate a pinned stock actor with exact native surface state.

        Foreign-toplevel cannot join a surface to a PID or expose modal/transient
        ancestry. The actor and authenticated compositor remain independently
        pinned; no X11/nonmodal assertion is inferred from the native title.
        """
        compositor = self.native_compositor
        if compositor is None:
            message = "Authenticated native xemu compositor pin missing"
            raise ProbeError(message)
        require(
            compositor.valid()
            and self.active_desktop().native_compositor is compositor,
            "Authenticated native xemu compositor pin missing or changed",
        )
        actor = OwnedProcess(pinned.pid)
        try:
            require(
                actor.start == pinned.start
                and actor.valid()
                and self.pinned_emulator() == pinned,
                "Pinned native xemu actor changed before observation",
            )
            version = _text(
                _record(_record(self.result["backend_identity"])["reported_version"])[
                    "version"
                ]
            )
            require(
                re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) is not None,
                "Observed native xemu version missing",
            )
            windows = self.native_windows(active=False)
            active = self.native_windows(active=True)
            fullscreen = self.native_windows(active=True, fullscreen=True)
            require(
                actor.valid()
                and self.pinned_emulator() == pinned
                and compositor.valid(),
                "Pinned native xemu actor or compositor changed during observation",
            )
            expected = ["app.xemu.xemu: xemu | v" + version]
            ready = windows == active == fullscreen == expected
            self.result["display_protocol"] = "wayland"
            self.result["backend_display"] = {
                "protocol": "wayland",
                "app_id": "app.xemu.xemu",
                "title": "xemu | v" + version if ready else None,
                "toplevel_count": len(windows),
                "active_toplevel_count": len(active),
                "fullscreen_toplevel_count": len(fullscreen),
                "unique_active_fullscreen": ready,
                "actor": {"pid": actor.pid, "start": actor.start},
                "actor_unchanged": True,
                "compositor": {"pid": compositor.pid, "start": compositor.start},
                "listener_authentication": "SO_PEERCRED-owned-compositor-listener",
                "pid_window_join": "not provided by foreign-toplevel protocol",
                "modal_transient_ancestry": "not provided by foreign-toplevel protocol",
            }
            return pinned.pid if ready else None
        finally:
            actor.close()

    def xenia_first_use(self) -> None:
        """Run the owned helper with early bounded readers inside its ten seconds."""
        argv = [self.stock.wine, str(xenia.FIRST_USE)]
        environment = xenia.observer_environment(self.pinned_emulator().pid)
        started = time.monotonic()
        deadline = started + 10
        operation: dict[str, object] = {
            "requested_argv": argv,
            "timeout_seconds": 10,
            "started_monotonic": started,
            "deadline_monotonic": deadline,
            "status": "attempted",
            "process_coverage": "not-observed",
        }
        self.result["first_use_operation"] = operation
        command = _XeniaFirstUseCommand(
            argv=argv,
            environment=environment,
            directory=self.directory,
            operation=operation,
        )
        child, payload = command.run(deadline)
        require(
            len(payload) <= MAX_FIRST_USE_BYTES,
            "Xenia first-use response exceeds bound",
        )
        observation = _record(json.loads(payload))
        self.result["first_use"] = observation
        require(
            child.returncode == 0
            and observation
            == {
                "schema": 1,
                "event": "first_use",
                "status": "passed",
                "action": "decline-quickstart-browser",
                "guest_input": False,
            },
            "Exact owned Xenia first-use disclaimer was not declined",
        )

    def record_backend_identity(self) -> None:
        """Publish stock binary and core identities only after process pinning."""
        previous_boundary = self.boundary
        self.boundary = "backend-metadata"
        if self.case.backend == "libretro":
            self.result["backend_identity"] = {
                "executable": self.case.executable,
                "core_path": str(self.core_path),
                "core": self.case.core,
                "core_info": str(self.info_path),
                **backend_versions(self.case, directory=self.directory),
            }
        elif self.case.backend == "duckstation":
            self.result["backend_identity"] = duckstation_identity(
                self.stock.selection,
                directory=self.directory,
            )
        elif self.case.backend == "xenia-canary":
            require(
                filecmp.cmp(self.case.executable, xenia_process.CANARY, shallow=False),
                "Copied Xenia PE differs from stock",
            )
            self.result["backend_identity"] = {
                "variant": "xenia-canary",
                "executable": self.case.executable,
                "wine": self.stock.wine,
                "wine_loader": self.stock.wine_preloader,
                "wine_server_parented": process_stat(self.pinned_emulator().pid)[0]
                == 1,
                "copied_pe_matches_stock": True,
                "stock_source": self.stock.emulator_sources(self.case.backend),
            }
            if self.stock.legacy:
                pinned = self.pinned_emulator()
                backend = _record(self.result["backend_identity"])
                backend["process"] = {
                    "pid": pinned.pid,
                    "start": pinned.start,
                    "parent": process_stat(pinned.pid)[0],
                    "uid": os.getuid(),
                    "prefix": xenia_process.process_environment(pinned.pid).get(
                        "WINEPREFIX"
                    ),
                    "argv": command_line(pinned.pid),
                }
        self.boundary = previous_boundary

    def _pin_emulator_descriptor(
        self, path: Path, pid: int, parent: int, start: int
    ) -> None:
        """Transfer one verified emulator pidfd, closing it on admission failure."""
        fd = os.pidfd_open(pid)
        try:
            require(
                live(fd) and process_stat(pid) == (parent, start),
                "Emulator identity raced pinning",
            )
            self.validate_emulator_command(path)
            require(
                xenia_process.selected_process(
                    pid,
                    str(LAUNCH_ROMS / self.selection.entry),
                    selection=self.stock.selection,
                )
                if self.case.backend == "xenia-canary"
                else (path / "exe").resolve() == Path(self.case.executable).resolve(),
                "Actual emulator executable, prefix or selected PE differs",
            )
            if self.case.backend == "xenia-canary":
                require(
                    self.emulator_pinned_at is None,
                    "Original Xenia emulator was already pinned",
                )
                # Identity collection and first-use work consume rendering time.
                self.emulator_pinned_at = time.monotonic()
            self.emulator_fd = fd
            self.emulator_identity = ProcessIdentity(pid, start)
            if self.case.backend == "duckstation":
                self._retain_duckstation_actor(pid=pid, parent=parent, descriptor=fd)
            self.record_backend_identity()
        except BaseException:
            if self.case.backend == "xenia-canary":
                self._record_xenia_candidate(path, "descriptor-failure")
            if self.emulator_fd != fd:
                os.close(fd)
            raise

    def _retain_duckstation_actor(
        self, *, pid: int, parent: int, descriptor: int
    ) -> None:
        """Bind the provider receipt to the same live stock launcher pidfd."""
        launcher = self.active_launcher()
        if (
            not isinstance(launcher, SourceLogLauncher)
            or launcher.identity is None
            or launcher.pidfd is None
            or not live(launcher.pidfd)
            or process_stat(launcher.pid)
            != (launcher.owner.pid, launcher.identity.start)
            or parent != launcher.pid
        ):
            message = "DuckStation emulator lacks original stock launcher ancestry"
            raise ProbeError(message)
        provider_actor = actor_receipt(
            pid=pid,
            launcher=launcher.pid,
            media=str(LAUNCH_ROMS / self.selection.entry),
            media_identity=self.selection.identity,
            renderer=self.case.renderer,
            legacy=self.stock.legacy,
        )
        require(
            live(launcher.pidfd) and live(descriptor),
            "DuckStation actor changed during provider attribution",
        )
        publish_json(self.directory / "duckstation-provider-actor.json", provider_actor)

    def _record_xenia_candidate(self, path: Path, stage: str) -> None:
        """Retain bounded predicate resamples, never alternate admission authority."""
        observation: dict[str, object] = {
            "pid": int(path.name),
            "stage": stage,
            "observed": time.monotonic(),
        }
        checks: dict[str, Callable[[], bool]] = {
            "selected_command": lambda: xenia_install.selected_canary_command(
                command_line(int(path.name)),
                str(LAUNCH_ROMS / self.selection.entry),
                selection=self.stock.selection,
            ),
            "application_uid": lambda: path.stat().st_uid == os.getuid(),
            "wine64_preloader": lambda: (path / "exe").samefile(
                self.stock.wine_preloader
            ),
            "owned_prefix": lambda: (
                xenia_process.process_environment(int(path.name)).get("WINEPREFIX")
                == str(xenia_process.PREFIX)
            ),
        }
        for name, read in checks.items():
            try:
                observation[name] = read()
            except (OSError, ValueError) as error:
                observation[name] = {
                    "error": type(error).__name__,
                    "errno": error.errno if isinstance(error, OSError) else None,
                }
        rows = _records(self.result.get("xenia_candidate_observations", []))
        self.result["xenia_candidate_observations"] = [
            *rows[-(MAX_XENIA_CANDIDATE_OBSERVATIONS - 1) :],
            observation,
        ]

    def selected_process_candidate(self, path: Path) -> bool:
        """Match the selected guest or stock ELF before pinning its launcher route."""
        if self.case.backend == "xenia-canary":
            # Unrelated processes need no executable/environment inspection.
            with (path / "cmdline").open("rb") as stream:
                payload = stream.read(MAX_PROCFS_BYTES + 1)
            require(len(payload) <= MAX_PROCFS_BYTES, "Process command exceeds bound")
            command = [os.fsdecode(item) for item in payload.split(b"\0") if item]
            rom = str(LAUNCH_ROMS / self.selection.entry)
            if not xenia_install.selected_canary_command(
                command, rom, selection=self.stock.selection
            ):
                return False
            # Stock env/nice and bin/wine can expose the selected PE/ROM argv
            # before Wine creates its final actor. They are launch stages, not
            # emulator candidates; descriptor admission repeats this full check.
            try:
                selected = xenia_process.selected_process(
                    int(path.name), rom, selection=self.stock.selection
                )
            except (OSError, ValueError):
                self._record_xenia_candidate(path, "candidate-error")
                raise
            if not selected:
                self._record_xenia_candidate(path, "candidate-rejected")
            return selected
        if (path / "comm").read_text(encoding="utf-8").strip() != Path(
            self.case.executable
        ).name:
            return False
        if self.case.backend == "duckstation":
            return self._duckstation_candidate(path)
        return True

    def _duckstation_candidate(self, path: Path) -> bool:
        """Match argv and executable on one live discovery candidate."""
        candidate = OwnedProcess(int(path.name))
        try:
            try:
                command = command_line(candidate.pid)
            except ValueError as error:
                if candidate.valid():
                    raise
                raise ProcessLookupError(candidate.pid) from error
            # Stock's simultaneous -version child is metadata, not the game.
            return (
                command[-4:]
                == ["-batch", "-nogui", "--", str(LAUNCH_ROMS / self.selection.entry)]
                and (path / "exe").resolve() == Path(self.case.executable)
                and candidate.valid()
            )
        finally:
            candidate.close()

    def pin_emulator(self) -> None:
        """Pin the stock ELF child with expected command and start ticks."""
        if self.emulator_fd is not None or (
            isinstance(self.launcher, SourceLogLauncher) and self.launcher_start is None
        ):
            return
        if self.case.backend == "xenia-canary":
            self.result["xenia_processes"] = xenia.process_observations(
                str(LAUNCH_ROMS / self.selection.entry), selection=self.stock.selection
            )
        for path in Path("/proc").iterdir():
            if not path.name.isdecimal():
                continue
            try:
                pid = int(path.name)
                if not self.selected_process_candidate(path):
                    continue
                parent, start = process_stat(pid)
                if parent != self.active_launcher().pid and not (
                    self.case.backend == "xenia-canary"
                    and not self.stock.legacy
                    and parent == 1
                    and self.launcher_start is not None
                    and start >= self.launcher_start
                ):
                    continue
                self._pin_emulator_descriptor(path, pid, parent, start)
            except ArgumentsPendingError:
                # Do not select another actor from this incomplete discovery pass.
                return
            except (FileNotFoundError, ProcessLookupError):
                continue
            else:
                return

    def record_process_failure(
        self,
        role: str,
        pid: int,
        expected_start: int | None,
        descriptor: int | None,
        error: OSError | ProbeError,
    ) -> None:
        """Attribute a failed process read without retaining exception or comm text.

        These best-effort numeric/state samples diagnose a failed observation.
        They neither replace the original error nor authorize an exit result.

        Args:
            role: Fixed emulator or final-source attribution.
            pid: Numeric process whose operation raised.
            expected_start: Previously pinned procfs start ticks, when available.
            descriptor: Borrowed pidfd for that original process, when pinned.
            error: Original failure, retaining numeric errno only for OS errors.
        """
        pidfd_live = None
        if descriptor is not None:
            with contextlib.suppress(OSError, ValueError):
                pidfd_live = live(descriptor)
        state = "unavailable"
        current_start = None
        try:
            with Path(f"/proc/{pid}/stat").open(encoding="utf-8") as stream:
                value = stream.read(4097)
            if len(value) <= MAX_LEADER_STAT_BYTES:
                fields = value[value.rindex(")") + 2 :].split()
                if len(fields[0]) == 1 and fields[0] in "RSDZTtXxKWPI":
                    state = fields[0]
                else:
                    state = "unknown"
                current_start = int(fields[19])
        except (OSError, ValueError, IndexError):
            pass
        self.process_observation_failure = {
            "role": role,
            "pid": pid,
            "expected_start": expected_start,
            "pidfd_live": pidfd_live,
            "proc_state": state,
            "current_start": current_start,
            "errno": error.errno if isinstance(error, OSError) else None,
        }

    def input_status(self) -> dict[str, object] | None:
        """Read the selected final route without treating native input as XTEST."""
        path = Path("/run/gow-full-x86-input-transport.json")
        if self.stock.legacy:
            return transport_ready(path)
        status = native_status(path)
        if status is not None:
            return {**status, "final": _records(status["sources"])[0]}
        return None

    def stock_context(self) -> dict[str, object]:
        """Read actual service context, never grant the app access to root state."""
        if self.stock.legacy:
            return _hotkeys(LEGACY_CONTEXT)
        self.native_state = native_request({"command": "stock-state"})
        self.result["stock_context_observation"] = {
            "live": self.native_state.get("context"),
            "persisted": self.native_state.get("persisted_context"),
            "default_context_reset": self.native_state.get("default_context_reset"),
            "hook_observed": bool(self.native_state.get("hook")),
            "emulator_pinned": self.native_state.get("emulator") is not None,
            "launcher_pinned": self.native_state.get("launcher") is not None,
        }
        return _record(self.native_state["context"])

    def shortcut_sources(self) -> list[dict[str, object]]:
        """Observe the selected ordinary stock generation, not API injection."""
        if self.stock.legacy:
            return _stock_sources(self.integrity)
        state = self.native_state
        if state is None:
            state = native_request({"command": "stock-state"})
            self.native_state = state
        shortcut = _record(state["shortcut"])
        source = shortcut.get("source")
        return [_record(source)] if source is not None else []

    def pin_final(self, ready: dict[str, object] | None) -> int:
        """Keep the approved stock final source alive and identical across the case."""
        if ready is None or ready["app_uid"] != os.getuid():
            message = "Owned native transport is not ready"
            raise ProbeError(message)
        final = _record(ready["final"])
        pid = _integer(final["source_pid"])
        if self.stock.legacy:
            approved = ready["approved_process_ids"]
            if not isinstance(approved, list):
                message = "Approved native process list malformed"
                raise ProbeError(message)
            require(
                pid in approved,
                "Final source is not an approved app descendant",
            )
        node = Path(_text(final["node"])).stat()
        require(
            stat.S_ISCHR(node.st_mode) and os.major(node.st_rdev) == LINUX_INPUT_MAJOR,
            "Final event node identity invalid",
        )
        try:
            identity = (
                pid,
                process_stat(pid)[1],
                _text(final["sysname"]),
                _text(final["node"]),
                node.st_rdev,
            )
            if self.final_fd is None:
                self.final_fd = os.pidfd_open(pid)
                self.final_identity = identity
            require(
                live(self.final_fd)
                and identity == self.final_identity
                and process_stat(pid)[1] == identity[1],
                "Pinned final source changed or died",
            )
        except OSError as error:
            self.record_process_failure(
                "final-source",
                pid,
                self.final_identity[1] if self.final_identity is not None else None,
                self.final_fd,
                error,
            )
            raise
        return node.st_rdev

    def legacy_final_reader(self) -> int:
        """Retain an evdev reader separately from the final creator's pidfd."""
        require(self.stock.legacy, "Legacy final reader requested for a native image")
        self.pin_final(self.input_status())
        identity = self.final_identity
        require(identity is not None, "Legacy final process is not pinned")
        if identity is None:
            message = "Legacy final process identity is missing"
            raise ProbeError(message)
        path = Path(identity[3])
        before = path.lstat()
        require(
            stat.S_ISCHR(before.st_mode) and before.st_rdev == identity[4],
            "Legacy final event node changed",
        )
        if self.final_event_fd is None:
            descriptor = os.open(
                path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            try:
                require(
                    node_identity(os.fstat(descriptor)) == node_identity(before),
                    "Legacy final event node changed during open",
                )
            except BaseException:
                os.close(descriptor)
                raise
            self.final_event_fd = descriptor
            self.final_event_identity = node_identity(before)
        require(
            node_identity(before) == self.final_event_identity
            and node_identity(os.fstat(self.final_event_fd))
            == self.final_event_identity,
            "Legacy retained final event identity changed",
        )
        return self.final_event_fd

    def prepare_legacy_default_context(self) -> None:
        """Capture unchanged43 default files without claiming live daemon state."""
        require(
            self.stock.legacy and not LEGACY_CONTEXT.exists(),
            "Legacy launch did not begin with the stock default context",
        )
        namespace = runpy.run_path(str(HOTKEYGEN))
        reader = namespace.get("get_context")
        require(callable(reader), "Stock43 effective context reader is unavailable")
        if not callable(reader):
            message = "Stock43 effective context reader is missing"
            raise ProbeError(message)
        self.legacy_context_reader = reader
        context = _record(reader())
        require(
            isinstance(context.get("name"), str)
            and bool(context["name"])
            and _record(context.get("keys")).get("menu") in (57, [57]),
            "Stock43 default context does not map menu to SPACE",
        )
        self.legacy_default_context = context
        self.legacy_reset_receipt = None
        self.result["legacy_default_context"] = context

    @contextlib.contextmanager
    def legacy_reset_sender(
        self, argv: Sequence[str]
    ) -> Iterator[tuple[subprocess.Popen[bytes], OwnedProcess, dict[str, object]]]:
        """Pin one unchanged stock reset child and close it on every outcome."""
        helper = subprocess.Popen(  # noqa: S603 - Unchanged stock helper and fixed action admitted by the caller.
            argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        pin: OwnedProcess | None = None
        receipt: dict[str, object] = {
            "status": "failed",
            "pid": helper.pid,
            "requested_argv": list(argv),
            "expected_parent": os.getpid(),
            "expected_uid": os.getuid(),
            "expected_executable": sys.executable,
            "terminated_for_cleanup": False,
        }
        self.result["legacy_reset_helper"] = receipt
        try:
            pin = OwnedProcess(helper.pid)
            receipt.update(process_receipt(pin))
            receipt["uid"] = Path(f"/proc/{pin.pid}").stat().st_uid
            receipt["executable"] = str(
                Path(f"/proc/{pin.pid}/exe").resolve(strict=True)
            )
            with Path(f"/proc/{pin.pid}/cmdline").open("rb") as stream:
                command = stream.read(MAX_RESET_HELPER_ARGV_BYTES + 1)
            require(
                len(command) <= MAX_RESET_HELPER_ARGV_BYTES,
                "Stock reset helper argv exceeds bound",
            )
            receipt["observed_argv"] = [
                item.decode("utf-8") for item in command.rstrip(b"\0").split(b"\0")
            ]
            receipt["returncode_before_identity_check"] = helper.poll()
            require(
                pin.parent == os.getpid()
                and receipt["uid"] == os.getuid()
                and Path(f"/proc/{pin.pid}/exe").samefile(sys.executable),
                "Stock reset helper is not this app's original child",
            )
            yield helper, pin, receipt
        finally:
            if helper.poll() is None:
                receipt["terminated_for_cleanup"] = True
                if pin is not None:
                    pin.send(signal.SIGTERM)
                else:
                    helper.terminate()
                try:
                    helper.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    if pin is not None:
                        pin.send(signal.SIGKILL)
                    else:
                        helper.kill()
                    helper.wait(timeout=1)
            receipt["returncode"] = helper.poll()
            if pin is not None:
                pin.close()

    def sample_legacy_default_reader(
        self,
        partial: dict[str, object],
        helper: subprocess.Popen[bytes],
        pin: OwnedProcess,
        deadline: float,
    ) -> None:
        """Retain at most three instant snapshots inside the original challenge."""
        for row in self.shortcut_sources():
            if row.get("source_pid") == pin.pid:
                partial["observed_helper_source"] = row
                require(
                    row.get("name") == "virtual keyboard"
                    and row.get("role") == "shortcut"
                    and (
                        partial["helper_source"] is None
                        or row == partial["helper_source"]
                    ),
                    "Stock reset helper source changed identity",
                )
                partial["helper_source"] = row
        samples = _records(partial["daemon_reader_samples"])
        source, final = partial["helper_source"], self.final_identity
        if not isinstance(source, dict):
            return
        if not samples:
            reason = "first-helper-source"
        elif helper.poll() is not None and len(samples) == 1:
            reason = "helper-return"
        elif time.monotonic() >= deadline and len(samples) < MAX_DAEMON_READER_SAMPLES:
            reason = "deadline"
        else:
            return
        sample: dict[str, object] = {
            "reason": reason,
            "status": "partial",
            "readable_helper_descriptor": None,
        }
        if final is not None and self.final_fd is not None:
            sample.update(
                observe_legacy_daemon_reader(
                    final[0],
                    final[1],
                    self.final_fd,
                    Path(_text(source["node"])),
                    helper_sysname=_text(source["sysname"]),
                )
            )
        samples.append(sample)
        partial["daemon_reader_samples"] = samples

    def legacy_live_default_check(self) -> dict[str, object]:
        """After original return, observe live stock menu-to-SPACE on SAME final."""
        baseline = self.legacy_default_context
        reader = self.legacy_context_reader
        require(
            self.stock.legacy and baseline is not None and reader is not None,
            "Legacy default-context baseline is missing",
        )
        if baseline is None or reader is None:
            message = "Legacy default-context baseline is unavailable"
            raise ProbeError(message)
        require(
            self.result.get("display_protocol") == "x11"
            and self.desktop is not None
            and self.original_x11_window is not None
            and self.desktop.cardinal(self.original_x11_window, "_NET_WM_PID") is None,
            "Live default-context check requires original window disappearance",
        )
        window_gone = time.monotonic()
        self.require_original_emulator()
        require(
            not live(self.emulator_descriptor()),
            "Live default-context check cannot precede original emulator exit",
        )
        emulator_gone = time.monotonic()
        require(
            self.active_launcher().poll() == 0,
            "Live default-context check cannot precede original stock return",
        )
        returned = time.monotonic()
        require(
            not LEGACY_CONTEXT.exists() and _record(reader()) == baseline,
            "Original stock launcher did not restore the full default mapping",
        )
        descriptor = self.legacy_final_reader()
        final = self.final_identity
        pending, removed = drain_input_events(descriptor)
        require(
            not pending
            and not removed
            and not read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96),
            "Live default-context check requires the neutral original final",
        )
        # The stock env shebang has a second exec before Python. Start its
        # unchanged script with this already-selected stock interpreter so the
        # immediate executable guard cannot observe that intermediate process.
        argv = [sys.executable, str(HOTKEYGEN), "--send", "menu"]
        started = time.monotonic()
        events: list[list[int]] = []
        expected = [[1, 57, 1], [1, 57, 0]]
        partial: dict[str, object] = {
            "status": "incomplete",
            "started_monotonic": started,
            "deadline_monotonic": started + 2,
            "original_window_absent_observed_monotonic": window_gone,
            "original_emulator_dead_observed_monotonic": emulator_gone,
            "original_return_observed_monotonic": returned,
            "device_before": list(final) if final is not None else None,
            "expected_events": expected,
            "events": events,
            "daemon_reader_samples": [],
            "helper_source": None,
        }
        self.result["legacy_live_default_observation"] = partial
        with self.legacy_reset_sender(argv) as (helper, pin, helper_receipt):
            deadline = started + 2
            while True:
                self.permission()
                self.sample_legacy_default_reader(partial, helper, pin, deadline)
                batch, removed = drain_input_events(descriptor)
                events.extend(batch)
                code = helper.poll()
                partial.update(
                    last_observed_monotonic=time.monotonic(),
                    final_removed=removed,
                    helper_returncode=code,
                )
                require(
                    not removed and events == expected[: len(events)],
                    "Live default-context check emitted unexpected final events",
                )
                require(
                    code in (None, 0), "Unchanged stock reset helper did not return0"
                )
                if (
                    code == 0
                    and events == expected
                    and partial["helper_source"] is not None
                ):
                    break
                require(
                    time.monotonic() < deadline,
                    "Live default-context check did not complete within its bound",
                )
                time.sleep(0.01)
            time.sleep(0.05)
            extra, removed = drain_input_events(descriptor)
            partial.update(extra_events=extra, final_removed=removed)
            self.pin_final(self.input_status())
            require(
                not extra
                and not removed
                and not read_ioctl_bits(
                    descriptor=descriptor, request=0x80604518, size=96
                )
                and self.final_identity == final
                and not LEGACY_CONTEXT.exists()
                and _record(reader()) == baseline,
                "Live default-context check lost exact release or unchanged defaults",
            )
            partial["status"] = helper_receipt["status"] = "passed"
            receipt: dict[str, object] = {
                "status": "passed",
                "kind": "live default-context check",
                "post_original_launcher_return": True,
                "emulator": asdict(self.pinned_emulator()),
                "launcher": {
                    "pid": self.active_launcher().pid,
                    "start": self.launcher_start,
                    "code": self.active_launcher().poll(),
                },
                "window": self.original_x11_window,
                "observer": {"pid": os.getpid(), "uid": os.getuid()},
                "original_window_absent_observed_monotonic": window_gone,
                "original_emulator_dead_observed_monotonic": emulator_gone,
                "original_return_observed_monotonic": returned,
                "started_monotonic": started,
                "completed_monotonic": time.monotonic(),
                "baseline_context": baseline,
                "reset_context": _record(reader()),
                "device_before": list(final) if final is not None else None,
                "device_after": list(self.final_identity)
                if self.final_identity is not None
                else None,
                "event_reader": {
                    "fd": descriptor,
                    "node_identity": list(node_identity(os.fstat(descriptor))),
                },
                "helper": {**helper_receipt, "returncode": helper.returncode},
                "helper_source": partial["helper_source"],
                "injection_kind": "stock43-helper-virtual-keyboard",
                "events": events,
                "neutral": True,
                "service_retired": False,
                "not_gameplay_or_physical_forwarding_proof": True,
            }
        return receipt

    def retroarch_mapping(self) -> tuple[dict[str, str], dict[str, str]]:
        """Validate actual stock-generated suite bindings and native input drivers."""
        config = {}
        for line in (
            Path("/userdata/system/configs/retroarch/retroarchcustom.cfg")
            .read_text(encoding="utf-8")
            .splitlines()
        ):
            key, separator, value = line.partition("=")
            if separator:
                config[key.strip()] = value.strip().strip('"')
        require(
            config.get("input_driver") == "udev"
            and config.get("input_joypad_driver") == "udev",
            "Actual RetroArch input backend is not native udev",
        )
        profile = _suite_profile()
        expected_mapping = {}
        for name in ("b", "a", "start", "select"):
            expected_mapping[f"input_player1_{name}_btn"] = _profile_button(
                profile, name
            )
        for key, value in expected_mapping.items():
            require(
                config.get(key) == value,
                "Stock configgen did not consume suite button mapping",
            )
        require(
            config.get("input_player1_up_btn") == "h0up",
            "Stock configgen did not consume suite hat mapping",
        )
        require(
            config.get("input_player1_l_x_minus_axis") == "-0",
            "Stock configgen did not consume suite axis mapping",
        )
        require(
            config.get("input_player1_joypad_index") == str(self.pad_index),
            "Stock configgen selected wrong native pad",
        )
        return config, expected_mapping

    def native_consumption(self) -> bool:
        """Require generated mapping, stock context, udev and opened device nodes."""
        ready = self.input_status()
        final_device = self.pin_final(ready)
        if self.case.backend == "duckstation":
            return self.duckstation_consumption()
        if self.case.backend == "xemu":
            return self.xemu_consumption()
        if self.case.backend == "xenia-canary":
            return self.xenia_consumption()
        pyudev = _stock_udev()
        device = pyudev.Devices.from_device_number(
            pyudev.Context(), "char", final_device
        )
        classification = {
            key: value
            for key, value in device.properties.items()
            if key.startswith("ID_INPUT")
        }
        require(
            classification.get("ID_INPUT_KEYBOARD") == "1",
            "Final device is not classified as keyboard",
        )
        opened = [
            list(device) for device in _opened_input_devices(self.pinned_emulator().pid)
        ]
        expected_final = [os.major(final_device), os.minor(final_device)]
        expected_pad = [os.major(self.pad_device), os.minor(self.pad_device)]
        if expected_pad not in opened or (
            self.stock.legacy and expected_final not in opened
        ):
            return False
        config, expected_mapping = self.retroarch_mapping()
        context = self.stock_context()
        expected = (
            _stock_libretro_generator().LibretroGenerator().getHotkeysContext()
            if self.stock.legacy
            else self.stock.hotkey_context("libretro")
        )
        _validate_exit_context(
            context, expected, self.case.backend, numeric=not self.stock.legacy
        )
        require(
            any(source["name"] == "evmapy" for source in self.shortcut_sources()),
            "Stock launcher evmapy was not forwarded",
        )
        _record(self.result["profile"])["stock_controller_config_consumed"] = True
        final_identity = self.final_identity
        if final_identity is None:
            message = "Pinned final source identity missing"
            raise ProbeError(message)
        self.result["native_device_consumption"] = {
            "status": "passed",
            "input_driver": config["input_driver"],
            "input_joypad_driver": config["input_joypad_driver"],
            "final_udev": classification,
            "final_device": expected_final,
            "pad_device": expected_pad,
            "opened_devices": opened,
            "final_source": {
                "pid": final_identity[0],
                "start": final_identity[1],
                "pinned_live": True,
            },
            "generated_mapping": expected_mapping,
            "stock_exit_context": context["name"],
        }
        if not self.stock.legacy:
            self.record_native_final_route(
                require_discovery=self.case.system == "mrboom"
            )
        return True

    def record_native_final_route(self, *, require_discovery: bool) -> None:
        """Observe the same final and production discovery, never register a target."""
        if self.stock.legacy:
            return
        state = self.native_state
        final = self.final_identity
        if state is None or final is None:
            message = "Independent native final keyboard observation missing"
            raise ProbeError(message)
        consumption = _record(self.result["native_device_consumption"])
        devt = _integer(_record(state["device"])["devt"])
        consumption.update(
            display_protocol=self.result.get("display_protocol"),
            final_device=[os.major(devt), os.minor(devt)],
            final_source={"pid": final[0], "start": final[1], "pinned_live": True},
            final_route={
                "route": "stock-final-keyboard-to-LabWC-libinput",
                "device": state["device"],
                "admission": state["admission"],
            },
        )
        if require_discovery:
            self.observe_production_emulator()

    def observe_production_emulator(self) -> None:
        """Require ordinary lifecycle tick to have independently selected this actor."""
        process = OwnedProcess(self.pinned_emulator().pid)
        try:
            expected = {
                **process_receipt(process),
                "argv": command_line(process.pid),
            }

            def discovered() -> bool:
                self.permission()
                require(process.valid(), "Emulator died before production discovery")
                state = native_request({"command": "stock-state"})
                require(
                    state.get("pin_refusal") is None,
                    "Production stock lifecycle refused emulator discovery",
                )
                observed = state.get("emulator")
                if observed is None:
                    return False
                require(
                    observed == expected,
                    "Production lifecycle discovered a different emulator",
                )
                return True

            wait_for("ordinary production emulator discovery", discovered, 3)
            consumption = _record(self.result["native_device_consumption"])
            consumption["production_discovery"] = {
                "status": "passed",
                "diagnostic_registration": False,
                "emulator": expected,
            }
        finally:
            process.close()

    def observe_launch_failure(self, launcher_code: int | None) -> None:
        """Snapshot optional pre-chord diagnostics once, before reader cleanup.

        No emulator identity is needed. Unavailable or unrecognized logs cannot
        change acceptance, and later observations cannot replace this snapshot
        after the existing private reader clears its bytes.
        """
        if (
            launcher_code is None
            or "chord" in self.result
            or "launch_failure_diagnostic" in self.result
            or self.launcher_output is None
        ):
            return
        output = self.launcher_output.read_complete(timeout=0.25)
        self.result["launch_failure_diagnostic"] = {
            "launcher_code": launcher_code,
            "private_output": self.launcher_output.observation(),
            "exception_observation": (
                stock_launch_failure(output)
                if output is not None
                else _launch_exception_observation("stream-unavailable")
            ),
        }

    def observe_startup_failure(self) -> None:
        """Freeze DuckStation's optional pre-chord diagnostic after known failure.

        A dead pinned pidfd or a completed owned launcher permits one 250 ms
        settle through the existing reader. Ordinary live startup never waits.
        Completed launchers share the existing exception diagnostic's settle.
        Snapshot bytes are reduced and discarded even without EOF; subsequent
        output and reader cleanup cannot replace this observation.
        """
        if (
            self.case.backend != "duckstation"
            or "chord" in self.result
            or "startup_failure_diagnostic" in self.result
            or self.launcher is None
            or self.launcher_output is None
        ):
            return
        # These optional probes cannot turn unavailable metadata into death or
        # mask an error from the actual lifecycle's process/identity checks.
        launcher_code = None
        with contextlib.suppress(OSError):
            launcher_code = self.active_launcher().poll()
        if launcher_code is None:
            if self.emulator_identity is None or self.emulator_fd is None:
                return
            try:
                if not select.select([self.emulator_fd], [], [], 0)[0]:
                    return
            except (OSError, ValueError):
                return
        try:
            if launcher_code is None:
                self.launcher_output.read_complete(timeout=0.25)
            else:
                self.observe_launch_failure(launcher_code)
        finally:
            output, state = self.launcher_output.snapshot_available()
            self.result["startup_failure_diagnostic"] = {
                "launcher_code": launcher_code,
                "private_output": state,
                "log_observation": duckstation_startup_failure(output),
            }

    def observe_termination(
        self, launcher_code: int | None, *, supervision: dict[str, object] | None = None
    ) -> None:
        """Freeze the first original exits before reading optional console output."""
        if (
            self.termination_observed
            or launcher_code is None
            or self.emulator_identity is None
            or live(self.emulator_descriptor())
        ):
            return
        if self.launcher_output is None:
            message = "Private launcher output missing"
            raise ProbeError(message)
        self.termination_observed = True
        termination: dict[str, object] = {
            "mechanism": "pidfd-and-stock-launcher",
            "launcher": {
                "pid": self.active_launcher().pid,
                "start": self.launcher_start,
                "code": launcher_code,
            },
            "emulator": {
                "pid": self.pinned_emulator().pid,
                "start": self.pinned_emulator().start,
                "live": False,
            },
            "launcher_source": self.stock.launcher_source,
        }
        if supervision is not None:
            termination.update(
                observed_monotonic=time.monotonic(),
                source_log_supervision=supervision,
            )
            self.result["termination_observation"] = termination
        output = self.launcher_output.read_complete(timeout=0.25)
        classification: dict[str, object] = {
            "status": "stream-unavailable",
            "reason": None,
        }
        if output is not None:
            decision = stock_termination(
                output,
                selection=self.stock.selection,
                legacy_final_event=(
                    Path(self.final_identity[3]).name
                    if self.stock.legacy and self.final_identity is not None
                    else None
                ),
            )
            self.emulator_termination = decision.kind
            classification = {
                "status": "classified" if decision.kind is not None else "rejected",
                "reason": decision.reason,
            }
            if decision.warnings:
                classification["warnings"] = list(decision.warnings)
            if decision.logging_error is not None:
                classification["logging_error"] = asdict(decision.logging_error)
        termination.update(
            kind=self.emulator_termination or "unavailable",
            classification=classification,
            private_output=self.launcher_output.observation(),
            complete=self.emulator_termination is not None,
        )
        self.result["termination_observation"] = termination
        self.retain_boundary("launcher-exit")

    def observe_pinned_lifetime(self, pinned: ProcessIdentity) -> bool:
        """Keep pidfd and start identity authoritative through main-thread exit."""
        try:
            try:
                start = process_stat(pinned.pid)[1]
            except ProcessLookupError:
                chord = _record(self.result.get("chord", {}))
                if (
                    chord.get("pressed") is not True
                    or chord.get("released") is not True
                    or not live(self.emulator_descriptor())
                ):
                    raise
                # A completed chord can end the main thread before workers.
                # Only Z metadata for this same pinned identity may wait on a
                # still-live thread-group pidfd.
                state, start = _process_leader_stat(pinned.pid)
                if state != "Z":
                    raise
            require(
                start == pinned.start,
                "Pinned emulator start identity changed",
            )
            alive = live(self.emulator_descriptor())
        except (FileNotFoundError, ProcessLookupError) as error:
            # Missing metadata proves death only for an ended pinned pidfd.
            # A live thread group still fails closed.
            if not live(self.emulator_descriptor()):
                alive = False
            else:
                self.record_process_failure(
                    "emulator", pinned.pid, pinned.start, self.emulator_fd, error
                )
                raise
        except (OSError, ProbeError) as error:
            self.record_process_failure(
                "emulator", pinned.pid, pinned.start, self.emulator_fd, error
            )
            raise
        return alive

    def _launch_rendered_content(self) -> bool:
        """Sample pixels only when an existing checkpoint does not supply proof."""
        checkpoint = (
            "xenia-cold-emulator-before-exit"
            if self.case.backend == "xenia-canary" and self.xenia_phase == "cold"
            else "emulator-before-exit"
        )
        if checkpoint in self.captures:
            return True
        candidate = self.directory / "render-sample.png"
        self.capture_image(candidate)
        try:
            return rendered_content(candidate)
        finally:
            candidate.unlink()

    def _first_use_at_owned_window(
        self, pinned: ProcessIdentity, active: int | None
    ) -> None:
        """Join the guest's initialized Wine connection before opening a client."""
        if (
            self.case.backend == "xenia-canary"
            and self.xenia_phase == "fresh"
            and active == pinned.pid
            and "first_use_operation" not in self.result
        ):
            # A pinned Wine preloader can precede server initialization. An
            # owned X11 window (including the disclaimer itself) proves the
            # guest has connected before the helper opens its own Wine client.
            self.xenia_first_use()

    def observe_launch_output(
        self, pinned: ProcessIdentity, active: int | None, *, ready: bool
    ) -> tuple[bool, bool, int | None]:
        """Require backend, native-device and window evidence before pixel proof."""
        self._first_use_at_owned_window(pinned, active)
        content = False
        if self.case.backend == "libretro":
            core_loaded = any(
                line.rstrip().endswith(" " + str(self.core_path))
                for line in Path(f"/proc/{pinned.pid}/maps")
                .read_text(encoding="utf-8")
                .splitlines()
            )
        else:
            core_loaded = self.standalone_output()
            if self.case.backend == "duckstation":
                core_loaded = self.duckstation_renderer() and core_loaded
        if core_loaded and active == pinned.pid and ready and self.native_consumption():
            content = self._launch_rendered_content()
        if (
            self.control == "early-native-exit"
            and content
            and "chord" not in self.result
        ):
            # Native shortcut input deliberately precedes the no-exit barrier.
            # It is a failing control, not guest self-exit qualification.
            self.guide_start()
            self.result["intentional_fault"] = {
                "control": self.control,
                "boundary": "before-no-exit-barrier",
                "applied": True,
                "pid": pinned.pid,
                "start": pinned.start,
            }
        if self.control == "pre-chord-death" and core_loaded:
            self.forced = True
            signal.pidfd_send_signal(self.emulator_descriptor(), signal.SIGTERM)
            self.result["intentional_fault"] = {
                "control": self.control,
                "boundary": "before-chord",
                "applied": True,
                "pid": pinned.pid,
                "start": pinned.start,
            }
        if self.control == "withhold-readiness":
            if content and active == pinned.pid and ready and core_loaded:
                self.result["intentional_fault"] = {
                    "control": self.control,
                    "boundary": "readiness",
                    "applied": True,
                    "actual_content": True,
                    "actual_active": pinned.pid,
                    "pid": pinned.pid,
                    "start": pinned.start,
                }
            content = False
        if self.control == "wrong-window":
            if content and active == pinned.pid and ready and core_loaded:
                self.result["intentional_fault"] = {
                    "control": self.control,
                    "boundary": "active-window",
                    "applied": True,
                    "actual_content": True,
                    "actual_active": pinned.pid,
                    "pid": pinned.pid,
                    "start": pinned.start,
                }
            active = None
        return core_loaded, content, active

    def open_desktop(self) -> None:
        """Retain the authenticated native listener with its X11 connection."""
        if self.stock.legacy:
            self.desktop = Desktop()
            return
        status = native_status(Path("/run/gow-full-x86-input-transport.json"))
        if status is None:
            message = "Native compositor receipt missing"
            raise ProbeError(message)
        compositor = OwnedProcess(_integer(status["compositor_pid"]))
        try:
            require(
                compositor.start == status["compositor_start"],
                "Native compositor identity changed before X11 connection",
            )
            self.desktop = Desktop(native_compositor=compositor)
        except BaseException:
            compositor.close()
            raise
        self.native_compositor = compositor

    def native_windows(self, *, active: bool, fullscreen: bool = False) -> list[str]:
        """Read real stock toplevels; protocol metadata does not provide a PID join."""
        app_id = {
            "duckstation": "duckstation-qt",
            "libretro": "com.libretro.RetroArch",
            "xemu": "app.xemu.xemu",
        }[self.case.backend]
        command = [
            "/usr/bin/wlrctl",
            "toplevel",
            "list",
            "app_id:" + app_id,
        ]
        if active:
            command.append("state:active")
        if fullscreen:
            command.append("state:fullscreen")
        result = subprocess.run(  # noqa: S603 - fixed stock query and closed filter only.
            command,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        require(
            result.returncode == 0 and not result.stderr,
            "Stock native toplevel observation failed",
        )
        lines = result.stdout.splitlines()
        require(
            all(line.startswith(app_id + ": ") for line in lines),
            "Stock native toplevel filter returned another application",
        )
        return lines

    def live_gl_context(self) -> str | None:
        """Reduce only actually available live stock output to one GL route."""
        if self.launcher_output is None:
            message = "Stock emulator output observer missing"
            raise ProbeError(message)
        output, _ = self.launcher_output.snapshot_available()
        if output is None:
            return None
        contexts: set[bytes] = set(
            re.findall(rb'\[GL(?:Core)?\] Found GL context: "([^"]+)"', output)
        )
        if not contexts:
            return None
        require(len(contexts) == 1, "Stock emulator reports ambiguous GL contexts")
        context = next(iter(contexts)).decode("ascii")
        require(
            context in ("wayland", "gl_sdl"),
            "Stock emulator GL context is outside the observed supported routes",
        )
        return context

    def x11_stock_display(
        self, pinned: ProcessIdentity, mode: ProducerMode, context: str | None
    ) -> int | None:
        """Join the original authenticated X11 stock window and selected geometry."""
        if self.desktop is None:
            self.open_desktop()
        if self.stock.legacy:
            require(
                self.active_desktop().dimensions() == (mode.width, mode.height),
                "Actual X11 display geometry differs from the producer",
            )
        process = OwnedProcess(pinned.pid)
        try:
            window = self.active_desktop().menu_window(process)
        finally:
            process.close()
        title = None
        if window is not None:
            raw_title = self.active_desktop().window_title(_integer(window["window"]))
            if isinstance(raw_title, bytes):
                title = raw_title.decode("utf-8")
        self.result["backend_display"] = {
            "protocol": "x11",
            "observed_gl_context": context,
            "window": window,
            "title": title,
            "width": mode.width,
            "height": mode.height,
        }
        # Stock SDL may retain its generic RetroArch title. Core/content
        # identity and the exact owned window are established independently.
        if self.case.system == "mrboom" and not title:
            return None
        if window is not None and self.original_x11_window is None:
            # Fresh readiness may disappear before the pinned process exits.
            # Completion must still query the originally authenticated window.
            self.original_x11_window = _integer(window["window"])
        return pinned.pid if window is not None else None

    def native_display(self, pinned: ProcessIdentity) -> int | None:
        """Corroborate real backend, pinned core and active stock application."""
        context = None
        protocol = "x11"
        if not self.stock.legacy:
            context = self.live_gl_context()
            if context is None:
                return None
            protocol = "wayland" if context == "wayland" else "x11"
        # Stock43 runCommand logs child output only after communicate returns.
        # Its authenticated live window admits readiness; actual GL-context proof
        # is required separately after unforced original-launcher completion.
        if self.case.system == "mrboom":
            require(
                protocol == self.mrboom_display,
                "Actual stock MrBoom backend differs from selected consumer route",
            )
        self.result["display_protocol"] = protocol
        mode = (
            ProducerMode.from_environment(os.environ)
            if self.stock.legacy
            else load_producer_mode(Path(os.environ["GOW_SESSION_MODE_FILE"]))
        )
        command = [
            os.fsdecode(item)
            for item in Path(f"/proc/{pinned.pid}/cmdline").read_bytes().split(b"\0")
            if item
        ]
        timing = inspect_retroarch_timing(
            argv=command,
            producer_refresh=mode.refresh,
            generated_config=Path(
                "/userdata/system/configs/retroarch/retroarchcustom.cfg"
            ),
            resolved_configfile=None,
            cwd=Path(f"/proc/{pinned.pid}/cwd").resolve(strict=True),
        )
        self.result["session_timing"] = {
            "producer": asdict(mode),
            "inspection": {
                "generated_config_selected": timing.generated_config_selected,
                "config_files": [str(path) for path in timing.config_files],
                "configured_refresh": str(timing.configured_refresh),
                "refresh_source": str(timing.refresh_source),
                "agrees": timing.agrees,
                "problems": list(timing.problems),
            },
        }
        require(
            timing.agrees, "Selected MrBoom refresh differs from its fresh producer"
        )
        if protocol == "x11":
            return self.x11_stock_display(pinned, mode, context)
        windows = self.native_windows(active=True)
        self.result["backend_display"] = {
            "protocol": protocol,
            "observed_gl_context": context,
            "active_toplevel": windows[0] if len(windows) == 1 else None,
            "pid_window_join": "not provided by foreign-toplevel protocol",
            "width": mode.width,
            "height": mode.height,
        }
        if self.case.system == "mrboom" and (
            len(windows) != 1 or "Mr.Boom" not in windows[0]
        ):
            return None
        return pinned.pid if len(windows) == 1 else None

    def complete_legacy_mrboom_display(self, transition: dict[str, object]) -> None:
        """Validate buffered GL evidence only after genuine stock completion.

        This annotates the retained live-window observation with the actual
        context reported after exit, never a requested configuration value.
        Missing, truncated, ambiguous or unsupported output refuses success.
        """
        interaction = _record(transition.get("interaction"))
        require(
            transition.get("same_emulator_exited") is True
            and transition.get("launcher_code") == 0
            and transition.get("forced_teardown") is False
            and interaction.get("window_absent") is True
            and self.active_launcher().poll() == 0
            and not self.forced,
            "Buffered MrBoom context preceded original stock completion",
        )
        if self.launcher_output is None:
            message = "Stock emulator output observer missing"
            raise ProbeError(message)
        output = self.launcher_output.read_complete(timeout=0.25)
        if output is None:
            message = "Buffered MrBoom output is incomplete"
            raise ProbeError(message)
        contexts = set(
            re.findall(rb'\[GL(?:Core)?\] Found GL context: "([^"]+)"', output)
        )
        require(
            contexts == {b"gl_sdl"},
            "Buffered MrBoom GL context differs from the selected X11 route",
        )
        display = _record(transition.get("stock_launch_display"))
        display["observed_gl_context"] = "gl_sdl"
        display["gl_context_observation"] = "after-original-launcher-exit"

    def capture_image(self, path: Path) -> dict[str, object]:
        """Use the selected real compositor capture and its immutable geometry."""
        if self.stock.legacy:
            return capture_checkpoint(path)
        mode = load_producer_mode(Path(os.environ["GOW_SESSION_MODE_FILE"]))
        return capture_native(path, mode)

    def _launcher_code(self, supervision: dict[str, object] | None) -> int | None:
        """Read the unmodified stock status independently of descendant settlement."""
        if supervision is None:
            return self.active_launcher().poll()
        code = _record(supervision["launcher"]).get("code")
        launcher_code = code if type(code) is int else None
        if supervision["status"] in ("lost", "malformed") and launcher_code is None:
            message = "DuckStation stock launch supervisor evidence lost"
            raise ProbeError(message)
        return launcher_code

    def observe(self) -> Observation:
        """Sample pinned process, native consumption and render assertions."""
        supervision = (
            self._observe_source_log_launcher()
            if isinstance(self.launcher, SourceLogLauncher)
            else None
        )
        self.pin_emulator()
        pinned = self.emulator_identity
        alive = self.emulator_fd is not None and live(self.emulator_descriptor())
        launcher_code = self._launcher_code(supervision)
        self.observe_launch_failure(launcher_code)
        self.observe_startup_failure()
        self.observe_termination(launcher_code, supervision=supervision)
        observing_launch = "chord" not in self.result
        active = (
            self.desktop.active_pid()
            if observing_launch and self.desktop is not None
            else None
        )
        core_loaded = False
        content = False
        transport = self.input_status()
        ready = transport is not None
        if self.final_fd is not None:
            self.pin_final(transport)
        if alive:
            pinned = self.pinned_emulator()
            alive = self.observe_pinned_lifetime(pinned)
            if (
                alive
                and observing_launch
                and self.case.backend == "libretro"
                and (not self.stock.legacy or self.case.system == "mrboom")
            ):
                active = self.native_display(pinned)
            elif alive and not self.stock.legacy and self.case.backend == "duckstation":
                active = self.duckstation_display(pinned)
            elif (
                alive
                and not self.stock.legacy
                and self.case.backend == "xemu"
                and observing_launch
            ):
                active = self.xemu_display(pinned)
        # Standalone render/config/device state may disappear before process exit.
        if alive and pinned is not None and observing_launch:
            core_loaded, content, active = self.observe_launch_output(
                pinned, active, ready=ready
            )
        observation = Observation(
            pinned,
            bool(alive),
            launcher_code,
            active,
            core_loaded,
            content,
            ready,
            self.forced,
            emulator_termination=self.emulator_termination,
            emulator_pinned_at=self.emulator_pinned_at,
            backend_display=(
                _optional_record(self.result.get("backend_display"))
                if observing_launch
                and (
                    self.case.backend != "libretro"
                    or not self.stock.legacy
                    or self.case.system == "mrboom"
                )
                else None
            ),
        )
        self.result["readiness_observation"] = {
            "observed_monotonic": time.monotonic(),
            **asdict(observation),
        }
        return observation

    def checkpoint(self, name: str) -> dict[str, object]:
        """Capture one barrier, requiring nonblank pre-exit pixels."""
        if (
            self.case.backend == "xenia-canary"
            and self.xenia_phase == "cold"
            and name == "emulator-before-exit"
        ):
            name = "xenia-cold-emulator-before-exit"
        if name not in self.captures:
            path = self.directory / (name + ".png")
            capture = self.capture_image(path)
            if name in (
                "emulator-before-exit",
                "xenia-cold-emulator-before-exit",
                "mrboom-title",
            ) and not rendered_content(path):
                message = "Emulator output became blank at exit barrier"
                if name == "mrboom-title":
                    raise ProbeError(message)
                # X11 publishes without overwriting. Leave the checkpoint
                # name free for another capture after readiness returns.
                path.unlink()
                raise BlankCheckpointError
            self.captures[name] = capture
            if (
                name == "mrboom-title"
                and os.environ.get("GOW_PARENT_INPUT_CHECKPOINT") == "1"
            ):
                self.parent_input_checkpoint()
        return self.captures[name]

    def parent_input_checkpoint(self) -> None:
        """Pause only the explicit owned input regression at its real title frame.

        The normal native qualifier never enables this rendezvous. The test
        briefly gives an independently owned receiver focus while this original
        stock emulator, controller, shortcut generation and final stay alive.
        Existing menu/exit and launcher deadlines start after focus is returned.
        """
        require(
            self.case.system == "mrboom" and not self.stock.legacy,
            "Parent input checkpoint requires the stock native MrBoom case",
        )
        root = Path("/shared")
        pinned = self.pinned_emulator()
        publish_json(
            root / "stock-checkpoint.json",
            {
                "schema": 1,
                "pid": pinned.pid,
                "start": pinned.start,
                "probe_pid": os.getpid(),
                "final": self.final_identity,
                "pad_device": self.pad_device,
                "status": "waiting",
            },
        )
        held_control = os.environ.get("GOW_PARENT_INPUT_HOLD_SOURCE") == "1"
        guide_held = False
        deadline = time.monotonic() + (45 if held_control else 20)
        while not (root / "stock-continue").exists():
            self.permission()
            self.require_original_emulator()
            require(
                live(self.emulator_descriptor()),
                "Original emulator exited at parent checkpoint",
            )
            require(
                time.monotonic() < deadline, "Parent input checkpoint deadline expired"
            )
            if held_control and not guide_held and (root / "hold-guide").exists():
                self.active_pad().write(
                    self.evdev.ecodes.EV_KEY,
                    self.definition["guide_code"],
                    1,
                )
                # Stock evmapy has no Guide-only action. Hold its real menu
                # chord so owner loss must release actual final keys.
                self.active_pad().write(
                    self.evdev.ecodes.EV_KEY,
                    self.definition["buttons"][0],
                    1,
                )
                self.active_pad().syn()
                guide_held = True
                publish_json(
                    root / "guide-held.json",
                    {
                        "schema": 1,
                        "probe_pid": os.getpid(),
                        "guide_code": self.definition["guide_code"],
                        "release_sent": False,
                    },
                )
            time.sleep(0.01)
        self.result["parent_input_checkpoint"] = {
            "status": "passed",
            "original_emulator_live": live(self.emulator_descriptor()),
            "pid": pinned.pid,
            "start": pinned.start,
        }

    def _legacy_menu_modifier_seconds(self) -> float:
        """Use the original RetroArch actor's selected hotkey block policy."""
        pinned = self.pinned_emulator()
        proc = Path(f"/proc/{pinned.pid}")
        require(
            self.observe_pinned_lifetime(pinned)
            and (proc / "exe").samefile(self.case.executable),
            "Pinned MrBoom emulator changed before its menu chord",
        )
        frames = inspect_retroarch_hotkey_delay(
            argv=command_line(pinned.pid),
            cwd=(proc / "cwd").resolve(strict=True),
        )
        require(
            self.observe_pinned_lifetime(pinned),
            "Pinned MrBoom emulator exited before its menu chord",
        )
        # Like the maintained shortcut service, allow one tick for input phase.
        ticks = frames + 1
        available = (
            LEGACY_CHORD_SECONDS
            - LEGACY_CHORD_HOLD_SECONDS
            - LEGACY_CHORD_QUIET_SECONDS
        )
        require(
            ticks < available * MRBOOM_CORE_HZ,
            "Selected hotkey delay exceeds the original legacy chord bound",
        )
        return ticks / MRBOOM_CORE_HZ

    def legacy_press_chord(
        self, guide: int, button: int, *, modifier_seconds: float
    ) -> None:
        """Send an ordinary owned-pad chord and release it even on revocation."""
        pad = self.active_pad()
        try:
            pad.write(1, guide, 1)
            if modifier_seconds:
                pad.syn()
                time.sleep(modifier_seconds)
                self.permission()
            pad.write(1, button, 1)
            pad.syn()
            held_until = time.monotonic() + LEGACY_CHORD_HOLD_SECONDS
            while time.monotonic() < held_until:
                self.permission()
                time.sleep(0.025)
        finally:
            self.release_input()

    def legacy_stock_chord(self, action: str) -> dict[str, object]:
        """Observe ordinary43 Guide edges and exact output from the pinned final."""
        require(
            self.stock.legacy and action in ("menu", "exit"),
            "Unsupported legacy stock chord",
        )
        self.permission()
        descriptor = self.legacy_final_reader()
        identity = self.final_identity
        require(
            descriptor is not None and identity is not None,
            "Legacy stock chord has no pinned final reader",
        )
        if descriptor is None or identity is None:
            message = "Legacy final reader is missing"
            raise ProbeError(message)
        context = self.stock_context()
        declared = self.stock.hotkey_context(self.case.backend)
        configured = _record(context["keys"]).get(action)
        require(
            context.get("name") == declared.get("name")
            and configured == _record(declared["keys"]).get(action),
            "Legacy stock chord differs from the selected generator",
        )
        if self.integrity.evdev is None:
            self.integrity.evdev = importlib.import_module("evdev")
        numeric = self.integrity.context_actions({action: configured})[action]
        keys = numeric if isinstance(numeric, list) else [numeric]
        require(
            keys and all(type(key) is int for key in keys),
            "Legacy stock chord is not a key action",
        )
        pending, removed = drain_input_events(descriptor)
        require(
            not pending
            and not removed
            and not read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96),
            "Legacy final is not neutral before the stock chord",
        )
        modifier_seconds = (
            self._legacy_menu_modifier_seconds() if action == "menu" else 0
        )
        button = (
            self.definition["buttons"][0]
            if action == "menu"
            else self.definition["start_code"]
        )
        started = time.monotonic()
        self.legacy_press_chord(
            self.definition["guide_code"], button, modifier_seconds=modifier_seconds
        )
        expected = [[1, key, value] for value in (1, 0) for key in keys]
        raw: list[list[int]] = []
        deadline = started + LEGACY_CHORD_SECONDS
        while True:
            self.permission()
            batch, removed = drain_input_events(descriptor)
            raw.extend(batch)
            events = [event for event in raw if event[0] == 1]
            require(
                not removed
                and events == expected[: len(events)]
                and len(raw) <= MAX_LEGACY_CHORD_EVENTS,
                "Legacy stock chord emitted unexpected final events",
            )
            if events == expected:
                break
            require(time.monotonic() < deadline, "Legacy stock chord output timed out")
            time.sleep(0.01)
        time.sleep(LEGACY_CHORD_QUIET_SECONDS)
        batch, removed = drain_input_events(descriptor)
        raw.extend(batch)
        events = [event for event in raw if event[0] == 1]
        other = [event for event in raw if event[0] != 1]
        require(
            not removed
            and events == expected
            and not read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96)
            and all(
                action == "exit"
                and event[0] == LEGACY_EXIT_RELATIVE_EVENT
                and event[1] in (0, 1)
                and event[2] == LEGACY_EXIT_AXIS_VALUE
                for event in other
            ),
            "Legacy stock chord lacks exact-once release and neutral final state",
        )
        self.pin_final(self.input_status())
        require(self.final_identity == identity, "Legacy stock chord final changed")
        return {
            "status": "passed",
            "action": action,
            "route": "owned-uinput-stock-evmapy-adapter-stock-hotkeygen",
            "shortcut_api_used": False,
            "context": [
                context["name"],
                self.integrity.context_actions(_record(context["keys"])),
            ],
            "device": list(identity),
            "event_reader": {
                "fd": descriptor,
                "node_identity": list(node_identity(os.fstat(descriptor))),
            },
            "expected_keys": keys,
            "events": events,
            "non_key_events": other,
            "neutral": True,
            "started_monotonic": started,
            "completed_monotonic": time.monotonic(),
        }

    def stock_chord(self, action: str) -> dict[str, object]:
        """Require observed ordinary Guide edges at the unchanged final keyboard."""
        if self.stock.legacy:
            return self.legacy_stock_chord(action)
        receipt = native_request({"command": "stock-chord", "action": action})
        keys = receipt.get("expected_keys")
        require(
            isinstance(keys, list)
            and bool(keys)
            and all(type(key) is int for key in keys),
            "Stock chord final key declaration missing",
        )
        if not isinstance(keys, list):
            message = "Stock chord key record malformed"
            raise ProbeError(message)
        expected = [[1, key, value] for value in (1, 0) for key in keys]
        require(
            receipt.get("status") == "passed"
            and receipt.get("action") == action
            and receipt.get("shortcut_api_used") is False
            and receipt.get("neutral") is True
            and receipt.get("events") == expected
            and receipt.get("route")
            == "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
            "Ordinary controller chord lacks exact-once press/release/neutral proof",
        )
        return receipt

    def menu(self) -> bool:
        """Toggle real QuickMenu only through the ordinary Guide+B source route."""
        self.permission()
        require(
            self.case.system == "mrboom",
            "Stock menu interaction requires the selected MrBoom case",
        )
        receipt = self.stock_chord("menu")
        menus = self.result.setdefault("menu_chords", [])
        require(isinstance(menus, list), "Menu evidence record malformed")
        if isinstance(menus, list):
            menus.append(receipt)
        return True

    def require_original_emulator(self) -> None:
        """Refuse replacement processes before original-window disappearance proof."""
        for path in Path("/proc").iterdir():
            if not path.name.isdecimal():
                continue
            try:
                executable = (path / "exe").resolve(strict=True)
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
            if self.case.backend == "xenia-canary":
                try:
                    command = (
                        os.fsdecode((path / "cmdline").read_bytes())
                        .rstrip("\0")
                        .split("\0")
                    )
                except (FileNotFoundError, PermissionError, ProcessLookupError):
                    continue
                if not xenia_install.selected_canary_command(
                    command,
                    str(LAUNCH_ROMS / self.selection.entry),
                    selection=self.stock.selection,
                ):
                    continue
            elif executable != Path(self.case.executable):
                continue
            pinned = self.pinned_emulator()
            require(
                int(path.name) == pinned.pid,
                "A replacement emulator prevents original-window disappearance proof",
            )
            try:
                start = process_stat(int(path.name))[1]
            except (FileNotFoundError, ProcessLookupError):
                # The original can exit after its executable was resolved.
                continue
            require(
                start == pinned.start,
                "A replacement emulator prevents original-window disappearance proof",
            )

    def completion(self) -> MrBoomCompletion:
        """Observe disappearance and live default reset without manufacturing either."""
        self.permission()
        state = {} if self.stock.legacy else native_request({"command": "stock-state"})
        self.native_state = state
        protocol = self.result.get("display_protocol")
        if protocol == "wayland":
            absent = not self.native_windows(active=False)
        elif (
            protocol == "x11"
            and self.desktop is not None
            and self.original_x11_window is not None
        ):
            absent = (
                self.desktop.cardinal(self.original_x11_window, "_NET_WM_PID") is None
            )
        else:
            message = "Original emulator window identity missing at stock exit"
            raise ProbeError(message)
        self.require_original_emulator()
        if self.stock.legacy:
            if (
                absent
                and not live(self.emulator_descriptor())
                and self.active_launcher().poll() == 0
                and self.legacy_reset_receipt is None
            ):
                self.legacy_reset_receipt = self.legacy_live_default_check()
                self.result["legacy_stock_completion"] = self.legacy_reset_receipt
            return MrBoomCompletion(
                window_absent=absent,
                default_context_reset=self.legacy_reset_receipt is not None,
                hook_receipt=None,
            )
        receipt = state.get("receipt")
        if isinstance(receipt, dict) and receipt.get("event") == "gameStop":
            emulator = _record(receipt.get("emulator"))
            launcher = _record(receipt.get("launcher"))
            pinned = self.pinned_emulator()
            require(
                emulator.get("pid") == pinned.pid
                and emulator.get("start") == pinned.start
                and launcher.get("pid") == self.active_launcher().pid
                and launcher.get("start") == self.launcher_start
                and receipt.get("arguments")
                == [
                    "gameStop",
                    self.case.system,
                    self.case.backend,
                    self.case.core,
                    str(LAUNCH_ROMS / self.selection.entry),
                ],
                "Independent stock receipt does not belong to this exact launch",
            )
        return MrBoomCompletion(
            window_absent=absent,
            default_context_reset=state.get("default_context_reset") is True,
            hook_receipt=_record(receipt) if receipt is not None else None,
        )

    def observe_legacy_mapper_before_chord(self, launcher: SourceLogLauncher) -> None:
        """Identify the actual stock mapper without retaining its arguments."""
        observation: dict[str, object] = {"status": "unavailable"}
        self.result["legacy_mapper_before_chord"] = observation
        try:
            sources = [
                source.get("source_pid")
                for source in self.shortcut_sources()
                if source.get("name") == "evmapy" and source.get("role") == "shortcut"
            ]
            pid = sources[0] if len(sources) == 1 else None
            if type(pid) is not int or pid <= 0:
                return
            with contextlib.ExitStack() as owned:
                owner = OwnedProcess(launcher.owner.pid)
                owned.callback(owner.close)
                if owner.start != launcher.owner_start:
                    return
                mapper = OwnedProcess(pid, parent=owner)
                owned.callback(mapper.close)
                proc = Path(f"/proc/{pid}")
                script = Path("/usr/bin/evmapy").stat()
                executable = (proc / "exe").stat()
                python = Path("/usr/bin/python").stat()
                if (
                    command_line(pid) != ["/usr/bin/python", "/usr/bin/evmapy"]
                    or not os.path.samestat(
                        script, (proc / "root/usr/bin/evmapy").stat()
                    )
                    or not os.path.samestat(executable, python)
                    or not os.path.samestat(
                        (proc / "ns/pid").stat(), Path("/proc/self/ns/pid").stat()
                    )
                    or not mapper.valid()
                    or not owner.valid()
                    or process_stat(pid) != (owner.pid, mapper.start)
                ):
                    return
                observation.update(
                    status="observed",
                    pid=pid,
                    start=mapper.start,
                    executable=[executable.st_dev, executable.st_ino],
                    script=[script.st_dev, script.st_ino],
                )
        except (OSError, ValueError, ProbeError):
            # Supplemental only: unreadable or ambiguous identity is not a pass
            # and must not hold the actor or interfere with the stock chord.
            return

    def guide_start(self) -> bool:
        """Return true only after native Guide+Start press and release complete."""
        self.permission()
        if self.stock.legacy and isinstance(self.launcher, SourceLogLauncher):
            self.observe_legacy_mapper_before_chord(self.launcher)
        self.retain_boundary("before-chord")
        self.permission()
        require(
            live(self.emulator_descriptor()), "Emulator died at native chord boundary"
        )
        if self.control == "withhold-chord":
            self.result["intentional_fault"] = {
                "control": self.control,
                "boundary": "native-chord",
                "applied": True,
                "pressed": False,
                "released": False,
            }
            return False
        # The early-exit control tests the stock exit chord during startup,
        # not Canary's later guest-input observation and screenshot sequence.
        if self.case.backend == "xenia-canary" and self.control != "early-native-exit":
            self.xenia_guest_input()
        if (
            self.case.system == "mrboom"
            or self.case.backend == "xenia-canary"
            or (not self.stock.legacy and self.case.backend == "duckstation")
        ):
            receipt = self.stock_chord("exit")
            self.result["chord"] = {
                "route": receipt["route"],
                "pressed": True,
                "released": True,
                "ordinary_forwarding": receipt,
            }
            self.retain_boundary("chord-released")
            return True
        codes = [self.definition["guide_code"], self.definition["start_code"]]
        self.result["chord"] = {
            "route": (
                "owned-uinput-stock-evmapy-adapter-stock-hotkeygen"
                if self.stock.legacy
                else "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final"
            ),
            "pressed": False,
            "released": False,
        }
        if self.stock.legacy and isinstance(self.launcher, SourceLogLauncher):
            _record(self.result["chord"])["started_ns"] = time.monotonic_ns()
        for code in codes:
            self.active_pad().write(self.evdev.ecodes.EV_KEY, code, 1)
        self.active_pad().syn()
        _record(self.result["chord"])["pressed"] = True
        end = time.monotonic() + 0.25
        try:
            self.retain_boundary("chord-pressed")
            while time.monotonic() < end:
                self.permission()
                time.sleep(0.025)
        finally:
            self.release_input()
        _record(self.result["chord"])["released"] = True
        self.retain_boundary("chord-released")
        return True

    def release_input(self) -> None:
        """Release owned controls even when permission is revoked."""
        if self.pad is not None:
            for code in self.definition["buttons"]:
                self.active_pad().write(self.evdev.ecodes.EV_KEY, code, 0)
            for code in self.definition["axes"] + self.definition["hat"]:
                self.active_pad().write(self.evdev.ecodes.EV_ABS, code, 0)
            self.active_pad().syn()

    def retain_launcher_output(self, *, settled: bool = False) -> None:
        """Keep immutable pre-teardown bytes separate from final reader settlement."""
        if self.case.backend == "xenia-canary":
            name = "xenia-" + self.xenia_phase + "-launcher-private.json"
        elif (
            self.case.system == "mrboom"
            and self.result["status"] == "failed"
            and self.control != "launcher-error"
        ):
            name = "mrboom-launcher-private.json"
        else:
            name = "launcher-output-private.json"
        if settled:
            name = (
                "xenia-" + self.xenia_phase + "-launcher-settled-private.json"
                if self.case.backend == "xenia-canary"
                else "launcher-output-settled-private.json"
            )
        destination = self.directory / name
        if self.launcher_output is not None and not destination.exists():
            if settled:
                self.launcher_output.read_complete(timeout=0.25)
            retained, state = self.launcher_output.snapshot_original()
            publish_json(
                destination,
                {
                    "schema": 1,
                    "output_state": state,
                    "settlement_observation": settled,
                    "exit_observed": self.launcher is not None
                    and self.launcher.poll() is not None,
                    "stdout_eof": state["eof"],
                    "stderr_eof": state["eof"],
                    "stderr_merged": True,
                    "launcher": {
                        "pid": self.launcher.pid if self.launcher is not None else None,
                        "start": self.launcher_start,
                        "returncode": self.launcher.poll()
                        if self.launcher is not None
                        else None,
                    },
                    "bytes": len(retained),
                    "truncated": state["truncated"] is True
                    or len(retained) > MAX_METADATA_BYTES,
                    "stdout_base64": base64.b64encode(
                        retained[:MAX_METADATA_BYTES]
                    ).decode("ascii"),
                },
            )
            if settled:
                self.result["launcher_output_settlement"] = {
                    "exit_observed": self.launcher is not None
                    and self.launcher.poll() is not None,
                    "stdout_eof": state["eof"],
                    "stderr_eof": state["eof"],
                    "private_output": state,
                }
                require(
                    state["eof"] is True and state["read_failed"] is False,
                    "Required stock launcher output did not reach EOF",
                )

    def stock_completion_receipt(self) -> dict[str, object]:
        """Select synchronous43 return or independently dispatched44 completion."""
        completed = self.completion()
        receipt = completed.hook_receipt
        require(
            completed.window_absent
            and completed.default_context_reset
            and (
                receipt is None
                if self.stock.legacy
                else receipt is not None and receipt.get("status") == "passed"
            ),
            "Original window, default reset or selected stock completion incomplete",
        )
        return {
            "window_absent": completed.window_absent,
            "default_context_reset": completed.default_context_reset,
            "hook_receipt": receipt,
            "autonomous_launcher_exit": self.stock.legacy,
        }

    def run_xenia(self, arguments: Sequence[str]) -> None:
        """Require fresh and independently cold launches in this same owned prefix."""
        require(
            not xenia_process.PREFIX.exists(),
            "Xenia native fixture must begin with no prefix",
        )
        prefix_identity: tuple[int, int] | None = None
        self.result["xenia_sessions"] = self.xenia_sessions
        for phase in ("fresh", "cold"):
            preparation_started = time.monotonic()
            self.xenia_phase = phase
            self.launch(arguments)
            lifecycle = EmulatorLifecycle(
                runtime=self,
                clock=Clock(),
                budgets=ExitBudgets(preparation=60),
                preparation_started=preparation_started,
            )
            try:
                self.result["transition"] = lifecycle.run()
            finally:
                self.result["xenia_startup_timing"] = lifecycle.startup_timing
            self.result["stock_completion"] = self.stock_completion_receipt()
            info = xenia_process.PREFIX.stat()
            current_identity = (info.st_dev, info.st_ino)
            if prefix_identity is None:
                prefix_identity = current_identity
            require(
                current_identity == prefix_identity, "Xenia prefix identity changed"
            )
            display = _record(
                _record(self.result["transition"])["stock_launch_display"]
            )
            del display["exact_core_loaded"]
            display["exact_backend_loaded"] = True
            environment = {**os.environ, "WINEPREFIX": str(xenia_process.PREFIX)}
            server = subprocess.run(  # noqa: S603 - packaged stock Wine sibling, exact invocation-owned prefix, wait only.
                [str(Path(self.stock.wine).with_name("wineserver")), "-w"],
                env=environment,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
                check=False,
            )
            require(
                server.returncode == 0 and not xenia_process.prefix_processes(),
                "Xenia cold boundary has live prefix processes",
            )
            self.retain_launcher_output()
            self.xenia_sessions.append(
                {
                    "phase": phase,
                    "prefix_identity": list(current_identity),
                    "cold_after_exit": True,
                    "prefix_readiness": {
                        "before_launch": "absent" if phase == "fresh" else "ready",
                        "warm": _record(self.result["warm_readiness"])["status"],
                        "cold_after_exit": True,
                    },
                    **{
                        key: self.result[key]
                        for key in (
                            "transition",
                            "stock_completion",
                            "windows_observer",
                            "gpu_libraries",
                            "guest_response",
                            "native_device_consumption",
                            "termination_observation",
                            "chord",
                            *(
                                (
                                    "legacy_default_context",
                                    "legacy_stock_completion",
                                    "backend_identity",
                                )
                                if self.stock.legacy
                                else ()
                            ),
                        )
                    },
                }
            )
            if phase == "fresh":
                readiness = checked_readiness(
                    prefix=xenia_process.PREFIX,
                    wine=Path(self.stock.wine),
                    environment=os.environ,
                    directory=self.directory,
                    label="settled-cold",
                )
                require(
                    readiness == "ready",
                    "Cold initialized Xenia prefix not ready",
                )
                subprocess.run(  # noqa: S603 - same immutable stock server and owned-prefix wait, never termination.
                    [str(Path(self.stock.wine).with_name("wineserver")), "-w"],
                    env=environment,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=30,
                    check=True,
                )
                require(
                    not xenia_process.prefix_processes(),
                    "Readiness left live prefix processes",
                )
                failures: list[str] = []
                self.close_process_observers(failures)
                require(not failures, "Xenia first-session observer cleanup failed")
                if self.desktop is not None:
                    self.desktop.close()
                    self.desktop = None
                if self.native_compositor is not None:
                    self.native_compositor.close()
                    self.native_compositor = None
                self.emulator_identity = self.emulator_pinned_at = None
                self.emulator_termination = None
                self.termination_observed = False
                self.launcher_output = self.original_x11_window = None
                self.result.pop("chord", None)
        self.result["xenia_sessions"] = self.xenia_sessions
        self.result["captures"] = list(self.captures.values())
        require(
            self.control == "none",
            "Negative control unexpectedly reached a passing transition",
        )
        self.result["status"] = "passed"

    def retain_resolution_contract(self, deadline: float) -> None:
        """Retain required MrBoom mode evidence within its normal render budget."""
        self.result["resolution_contract"] = collect_resolution_contract(
            selection=self.stock.selection,
            directory=self.directory,
            deadline=deadline,
        )

    def _collect_resolution_then_launch(
        self, deadline: float, *, arguments: Sequence[str], clock: Clock
    ) -> None:
        """Use the same startup budget without aging the running v44 intro."""
        self.retain_resolution_contract(deadline)
        if clock.now() >= deadline:
            message = "Emulator transition deadline expired"
            raise TransitionError(message)
        self.launch(arguments)

    def _prepare_backend(self) -> None:
        """Admit backend prerequisites before creating the native controller."""
        if self.case.backend == "duckstation":
            self.duckstation_firmware()
            self.prepare_duckstation_renderer()
        elif self.case.backend == "xemu":
            self.xemu_prerequisites()
            if not self.stock.legacy:
                self.open_desktop()
            self.result["backend_identity"] = xemu_identity(
                directory=self.directory,
                selection=self.stock.selection,
                native_desktop=self.desktop,
            )

    def run_emulator_lifecycle(self, lifecycle: EmulatorLifecycle) -> None:
        """Keep stock completion before any DuckStation-only terminal wait."""
        transition = lifecycle.run()
        self.result["transition"] = transition
        if self.stock.legacy and self.case.system == "mrboom":
            self.complete_legacy_mrboom_display(transition)
        deadline = lifecycle.exit_deadline
        if self.case.backend == "duckstation":
            transition["exit_deadline"] = deadline
        if not self.stock.legacy and self.case.backend in ("duckstation", "xemu"):
            self.result["stock_completion"] = self.stock_completion_receipt()
        if self.case.backend == "duckstation":
            if deadline is None:
                message = "DuckStation exit deadline missing"
                raise ProbeError(message)
            self.finalize_duckstation_renderer(
                deadline=deadline, poll=lifecycle.budgets.poll
            )

    def run(self) -> None:
        """Execute stock launch and the observed shortcut-exit contract."""
        if self.case.backend == "duckstation":
            containment = contain_duckstation_logs(DUCKSTATION_SETTINGS.parent)
            publish_json(self.directory / "source-log-containment.json", containment)
            self.result["source_log_containment"] = containment
        self.wait_permission()
        package = "configgen" if self.stock.legacy else "batocera_launch"
        origin = importlib.util.find_spec(package)
        expected_package = Path(self.stock.package_root) / package
        require(
            origin is not None
            and origin.origin == str(expected_package / "__init__.py")
            and set(origin.submodule_search_locations or ()) == {str(expected_package)},
            "Selected stock launcher package origin differs",
        )
        paths = [
            Path(self.stock.launcher),
            Path(self.stock.launcher_source),
            *(Path(path) for path in self.case.inventory_paths(self.stock.selection)),
            *(Path(path) for path in self.stock.input_sources),
            Path("/usr/bin/udevadm"),
            Path(self.stock.sdl2),
            Path("/lib/libudev.so.1.6.3"),
            self.catalog_path,
        ]
        self.integrity.record_evidence(paths)
        self.boundary = "media-selection"
        if not self.select():
            return
        self.boundary = "emulator-startup"
        self._prepare_backend()
        arguments = self.create_pad()
        if self.case.backend == "xenia-canary":
            self.run_xenia(arguments)
            return
        clock = Clock()
        before_output = self.retain_resolution_contract
        if (
            self.case.system == "mrboom"
            and not self.stock.legacy
            and self.control == "none"
            and os.environ.get("GOW_PARENT_INPUT_CHECKPOINT") != "1"
        ):
            before_output = partial(
                self._collect_resolution_then_launch, arguments=arguments, clock=clock
            )
        else:
            self.launch(arguments)
        lifecycle = (
            MrBoomLifecycle(
                runtime=self,
                clock=clock,
                selection=self.stock.selection,
                before_output=before_output,
            )
            if self.case.system == "mrboom"
            else EmulatorLifecycle(
                runtime=self,
                clock=clock,
                budgets=ExitBudgets(),
            )
        )
        self.run_emulator_lifecycle(lifecycle)
        if self.case.backend != "libretro":
            display = _record(
                _record(self.result["transition"])["stock_launch_display"]
            )
            del display["exact_core_loaded"]
            display["exact_backend_loaded"] = True
            self.result.pop("backend_display", None)
        require(
            _record(self.result.get("chord", {})).get("pressed") is True
            and _record(self.result.get("chord", {})).get("released") is True,
            "Native Guide+Start press/release evidence missing",
        )
        require(
            self.control == "none",
            "Negative control unexpectedly reached a passing transition",
        )
        self.result["captures"] = list(self.captures.values())
        self.result["status"] = "passed"

    def stop_owned_processes(self, failures: list[str]) -> None:
        """Stop only the pinned emulator and this probe's launcher during teardown."""
        # Only teardown sends signals. Its use is explicit and cannot satisfy exit.
        if self.emulator_fd is not None and live(self.emulator_descriptor()):
            self.forced = True
            try:
                signal.pidfd_send_signal(self.emulator_descriptor(), signal.SIGTERM)
                if not select.select([self.emulator_fd], [], [], 3)[0]:
                    signal.pidfd_send_signal(self.emulator_descriptor(), signal.SIGKILL)
                if not select.select([self.emulator_fd], [], [], 2)[0]:
                    failures.append("Pinned emulator teardown timed out")
            except OSError:
                failures.append("Pinned emulator teardown failed")
        self._stop_launcher(failures)

    def _stop_launcher(self, failures: list[str]) -> None:
        """Stop the stock child or ask the test-only reaper to clean its scope."""
        child = self.launcher
        if isinstance(child, SourceLogLauncher):
            try:
                if not child.stop():
                    failures.append("Owned stock launch supervisor settlement failed")
            except OSError:
                failures.append("Owned stock launch supervisor teardown failed")
            return
        if child is not None and child.poll() is None:
            try:
                child.terminate()
                try:
                    child.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)
            except (OSError, subprocess.SubprocessError):
                failures.append("Owned launcher teardown failed")

    def _close_launcher_output(self, failures: list[str]) -> None:
        """Retain final launcher settlement before closing its private reader."""
        if self.launcher_output is not None:
            try:
                self.retain_launcher_output(settled=True)
            except (OSError, RuntimeError, ValueError, TypeError):
                failures.append("Private stock launcher settlement retention failed")
            try:
                self.launcher_output.close()
            except (OSError, RuntimeError):
                failures.append("Private stock launcher observation close failed")

    def close_process_observers(self, failures: list[str]) -> None:
        """Close private launcher bytes and owned process or log descriptors."""
        self._close_launcher_output(failures)
        for name, fd in (
            ("emulator_fd", self.emulator_fd),
            ("final_fd", self.final_fd),
            ("final_event_fd", self.final_event_fd),
            ("duckstation_log_fd", self.duckstation_log_fd),
        ):
            if fd is not None:
                try:
                    os.close(fd)
                    setattr(self, name, None)
                except OSError:
                    failures.append("Owned process descriptor close failed")
        if isinstance(self.launcher, SourceLogLauncher):
            evidence = self.duckstation_source_exit_evidence(self.launcher)
            if evidence:
                self.result["source_log_exit_evidence"] = evidence
            try:
                self.launcher.close()
            except OSError:
                failures.append("Stock launch supervisor observation close failed")
        if self.case.backend == "xenia-canary" and self.xenia_sessions and not failures:
            self.xenia_sessions[-1]["process_observers_closed"] = True

    def close_native_input(self, failures: list[str]) -> None:
        """Retire the SDL reader before destroying its owned uinput controller."""
        try:
            if self.joystick is not None:
                self.active_sdl().SDL_JoystickClose(self.joystick)
            if self.sdl is not None:
                self.active_sdl().SDL_QuitSubSystem(self.active_sdl().SDL_INIT_JOYSTICK)
        except (OSError, RuntimeError):
            failures.append("Owned SDL discovery close failed")
        try:
            if self.pad is not None:
                self.active_pad().close()
        except (OSError, RuntimeError):
            failures.append("Owned native gamepad close failed")

    def record_final_integrity(self, failures: list[str]) -> None:
        """Record unchanged suite profile and stock binaries after owned teardown."""
        try:
            if (
                self.profile_seeded
                and PROFILE.read_text(encoding="utf-8") != self.profile_mapping
            ):
                failures.append("Suite ES profile changed during case")
        except OSError:
            failures.append("Suite ES profile identity unavailable")
        try:
            self.integrity.record_final_stock()
            self.result["stock_integrity"] = self.integrity.result.get(
                "stock_integrity", {}
            )
        except (OSError, RuntimeError):
            failures.append("Stock input integrity changed or unavailable")

    def capture_legacy_xenia_failure(self) -> None:
        """Diagnose the original failed43 window before ordinary forced teardown."""
        path = self.directory / "emulator-failure.png"
        launcher = (
            (self.launcher.pid, self.launcher_start)
            if self.launcher is not None and self.launcher_start is not None
            else None
        )
        diagnostic: dict[str, object] = {
            "status": "invalid",
            "stage": "owner-before",
            "captures": {},
        }
        self.result["failure_capture_pair"] = diagnostic
        attempted = False
        try:
            pinned = self.pinned_emulator()
            require(
                self.original_x11_window is not None
                and live(self.emulator_descriptor()),
                "Original Xenia failure-capture identity unavailable",
            )
            window = self.legacy_xenia_window()
            require(
                window is not None and window["window"] == self.original_x11_window,
                "Original Xenia failure-capture window unavailable",
            )
            if self.original_x11_window is None:
                msg = "Original Xenia failure-capture identity unavailable"
                raise ProbeError(msg)
            attempted = True
            diagnostic = capture_checkpoint(
                path=path,
                selected=(pinned.pid, pinned.start, self.original_x11_window),
                launcher=launcher,
            )
            self.result["failure_capture_pair"] = diagnostic
            diagnostic["owner_stage"] = "after"
            after = self.legacy_xenia_window()
            valid = (
                live(self.emulator_descriptor())
                and after is not None
                and after["window"] == self.original_x11_window
            )
            diagnostic["owner_after"] = {"live_window": valid, "window": after}
            if not valid:
                diagnostic["status"] = (
                    "partial" if diagnostic.get("captures") else "invalid"
                )
            elif diagnostic.get("status") == "complete":
                diagnostic["stage"] = "complete"
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            diagnostic["status"] = (
                "partial" if diagnostic.get("captures") else "invalid"
            )
            diagnostic["error"] = {
                "class": type(error).__name__,
                "errno": getattr(error, "errno", None),
            }
        if not attempted:
            diagnostic["root_unjoined"] = True
            try:
                if launcher is None:
                    diagnostic["bootstrap"] = {"status": "unknown", "reason": "no-pin"}
                    diagnostic["captures"] = {"root": self.capture_image(path)}
                else:
                    root_capture = capture_checkpoint(path=path, launcher=launcher)
                    diagnostic["captures"] = root_capture.get("captures", {})
                    diagnostic["bootstrap"] = root_capture.get(
                        "bootstrap", {"status": "unknown", "reason": "no-receipt"}
                    )
                    if "error" in root_capture:
                        diagnostic["root_error"] = root_capture["error"]
            except (
                OSError,
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                diagnostic["root_error"] = {
                    "class": type(error).__name__,
                    "errno": getattr(error, "errno", None),
                }
        diagnostic.setdefault(
            "bootstrap", {"status": "unknown", "reason": "no-receipt"}
        )
        captures = _record(diagnostic.get("captures", {}))
        self.result["failure_capture"] = captures.get(
            "root", {"status": "unavailable", "checkpoint": "emulator-failure"}
        )
        try:
            publish_json(self.directory / "xenia-failure-captures.json", diagnostic)
        except OSError as error:
            diagnostic["publication_error"] = {"errno": error.errno}

    def _retain_partial_duckstation_log(self) -> None:
        """Retain pinned bytes without reopening the acceptance checkpoint."""
        if self.duckstation_log_fd is None or "source_log_settlement" in self.result:
            return
        with contextlib.suppress(
            OSError, RuntimeError, ValueError, LookupError, TypeError
        ):
            self.finalize_duckstation_renderer()

    def close(self) -> list[str]:
        """Close owned resources without counting forced teardown as exit."""
        failures = []
        try:
            self.release_input()
        except (OSError, RuntimeError):
            failures.append("Owned input release failed")
        if self.result["status"] == "failed":
            try:
                if self.stock.legacy and self.case.backend == "xenia-canary":
                    self.capture_legacy_xenia_failure()
                else:
                    self.result["failure_capture"] = self.capture_image(
                        self.directory / "emulator-failure.png"
                    )
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                self.result["failure_capture"] = {
                    "status": "unavailable",
                    "checkpoint": "emulator-failure",
                }
        try:
            self.retain_launcher_output()
        except (OSError, RuntimeError, ValueError, TypeError):
            failures.append("Private stock launcher retention failed")
        self._retain_partial_duckstation_log()
        self.stop_owned_processes(failures)
        self.close_process_observers(failures)
        try:
            if self.desktop is not None:
                self.desktop.close()
            if self.native_compositor is not None:
                self.native_compositor.close()
        except (OSError, RuntimeError):
            failures.append("Owned authenticated display close failed")
        self.close_native_input(failures)
        self.record_final_integrity(failures)
        self.result["captures"] = list(self.captures.values())
        self.result["cleanup"] = {
            "status": "failed" if failures else "passed",
            "errors": failures,
            "forced_emulator_teardown": self.forced,
        }
        if failures or self.forced:
            self.result["status"] = "failed"
        return failures


def _publish_result(probe: EmulatorProbe) -> bool:
    """Publish only selected fixed log fields and the final private-safe report."""
    try:
        publish_selected_log(
            probe.directory,
            [
                probe.case.identifier + ": " + _text(probe.result["status"]),
                *_strings(probe.result["errors"]),
            ],
        )
    except (OSError, ValueError, TypeError):
        probe.result["status"] = "failed"
        _strings(probe.result["errors"]).append("Selected emulator log unavailable")
    try:
        publish_json(probe.directory / "emulator-probe.json", probe.result)
    except (OSError, ValueError, TypeError):
        return False
    else:
        return True


def main() -> int:
    """Run in an inspected app session and publish private-safe evidence."""
    directory = Path(os.environ.get("GOW_NATIVE_RESULTS", ""))
    require(
        directory == Path("/home/retro/.native-evidence") and os.getuid() != 0,
        "Owned native evidence and app UID are required",
    )
    marker = Path("/home/retro/.native-owner").lstat()
    require(
        stat.S_ISREG(marker.st_mode)
        and marker.st_uid == 0
        and not marker.st_mode & 0o022,
        "Disposable native ownership marker missing",
    )
    control = os.environ.get("GOW_EMULATOR_NEGATIVE_CONTROL", "none")
    require(control in CONTROLS, "Unknown emulator negative control")
    probe = EmulatorProbe(
        directory,
        control,
        reproduce_required=os.environ.get("GOW_EMULATOR_REPRODUCE") == "1",
        case=os.environ.get("GOW_EMULATOR_CASE", "nes-fceumm"),
        image_selection=ImageSelection.load(RUNTIME_ROOT / "image-selection.json"),
        mrboom_display=os.environ.get("GOW_MRBOOM_DISPLAY", "wayland"),
    )

    def interrupted(_number: int, _frame: FrameType | None) -> None:
        message = "Owned emulator diagnostic interrupted"
        raise InterruptedError(message)

    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGALRM):
        signal.signal(signum, interrupted)
    signal.alarm(240)
    try:
        return execute_probe(probe)
    finally:
        signal.alarm(0)


def _probe_failure_category(error: Exception) -> str:
    """Classify an already retained failure without changing its precedence."""
    return (
        "os"
        if isinstance(error, OSError)
        else "subprocess"
        if isinstance(error, subprocess.SubprocessError)
        else "transition"
        if isinstance(error, TransitionError)
        else "probe"
        if isinstance(error, ProbeError)
        else "media"
        if isinstance(error, MediaError)
        else "python"
    )


def _retain_original_probe_failure(probe: EmulatorProbe, error: Exception) -> None:
    """Save the original refusal before attempting any failure publication."""
    failure: dict[str, object] = {
        "operation": probe.boundary,
        "class": type(error).__name__,
        "message": str(error)[:65536],
        "errno": error.errno if isinstance(error, OSError) else None,
    }
    probe.result["original_failure"] = failure
    if causes := input_lease_refusal_causes(error):
        failure["causes"] = causes
    if isinstance(error, MediaError) and error.code is not None:
        failure["code"] = error.code
        failure["mismatch_fields"] = list(error.mismatch_fields)
    notes: object = getattr(error, "__notes__", None)
    if isinstance(notes, list) and all(isinstance(note, str) for note in notes):
        failure["notes"] = notes


def execute_probe(probe: EmulatorProbe) -> int:
    """Execute and serialize a configured owned probe, including early refusals.

    The entry point admits disposable state before this boundary. Failed reports
    retain only fields actually reached; missing later session arrays stay absent.
    """
    directory, control = probe.directory, probe.control
    published = False

    def final_boundary(name: str) -> None:
        try:
            probe.retain_boundary(name)
        except (OSError, RuntimeError, ValueError, TypeError):
            _strings(probe.result["errors"]).append(
                "Causal boundary unavailable: " + name
            )
            probe.result["status"] = "failed"

    try:
        publish_json(
            directory / "startup.json",
            {"uid": os.getuid(), "gid": os.getgid(), "mode": "stock-emulator-exit"},
        )
        probe.run()
    except (
        OSError,
        RuntimeError,
        ValueError,
        ImportError,
        LookupError,
        TypeError,
        ET.ParseError,
        subprocess.SubprocessError,
    ) as error:
        _retain_original_probe_failure(probe, error)
        probe.result["errors"] = [
            "Native emulator observation failed",
            type(error).__name__,
        ]
        if isinstance(error, (TransitionError, ProbeError, MediaError)):
            _strings(probe.result["errors"]).append(str(error))
        probe.result["status"] = "failed"
        probe.result["failure_observation"] = {
            "boundary": probe.boundary,
            "category": _probe_failure_category(error),
            "errno": error.errno if isinstance(error, OSError) else None,
        }
        if probe.process_observation_failure is not None:
            _record(probe.result["failure_observation"])["process"] = (
                probe.process_observation_failure
            )
        final_boundary("failure")
        fault = probe.result.get("intentional_fault")
        expected = {
            "withhold-readiness": ("Emulator transition deadline expired",),
            "wrong-window": ("Emulator transition deadline expired",),
            "withhold-chord": (
                "MrBoom stock exit press/release incomplete"
                if probe.case.core == "mrboom"
                else "Native Guide+Start press/release incomplete",
            ),
            "pre-chord-death": (
                "Launcher exited before native chord",
                "Pinned emulator changed or died before chord",
            ),
            "early-native-exit": (
                "Launcher exited before native chord",
                "Pinned emulator changed or died before chord",
            ),
            "launcher-error": (STOCK_LOOKUP_REFUSAL,),
        }
        if (
            isinstance(error, TransitionError)
            and isinstance(fault, dict)
            and fault.get("applied") is True
            and fault.get("control") == control
            and str(error) in expected.get(control, ())
        ):
            probe.result["expected_refusal"] = {
                "control": control,
                "boundary": fault.get("boundary"),
                "condition": str(error),
                "status": "observed",
            }
    finally:
        final_boundary("cleanup-start")
        try:
            probe.close()
        except (OSError, RuntimeError, ValueError, LookupError, TypeError):
            probe.result["status"] = "failed"
            _strings(probe.result["errors"]).append(
                "Owned emulator cleanup did not complete"
            )
        else:
            final_boundary("cleanup-returned")
        published = _publish_result(probe)
    return (
        0
        if published and probe.result["status"] in ("passed", "skipped-no-media")
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
