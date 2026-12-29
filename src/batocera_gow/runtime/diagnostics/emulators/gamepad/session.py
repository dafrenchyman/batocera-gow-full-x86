"""Owned emulator gamepad operations."""

import ctypes
import os
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import batocera_gow.runtime.input.gamepad as input_gamepad
from batocera_gow.runtime.diagnostics.emulators.configuration import (
    PROFILE,
    SDL_AXIS_QUALIFICATION_THRESHOLD,
    SDL_GUID_LENGTH,
)
from batocera_gow.runtime.diagnostics.emulators.gamepad.api import (
    EvdevAPI,
    GamepadDefinition,
    stock_evdev,
    stock_sdl,
)
from batocera_gow.runtime.diagnostics.emulators.gamepad.assets import gamepad_definition
from batocera_gow.runtime.diagnostics.emulators.gamepad.discovery import (
    SDLDiscoveryMode,
    SDLGamepadDiscovery,
    gamepad_device_observation,
    loaded_object_observation,
)
from batocera_gow.runtime.diagnostics.emulators.records import (
    integer,
    record,
    records,
    text,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.diagnostics.input.receiver.polling import wait_for
from batocera_gow.runtime.input.shortcut.client import request as native_request
from batocera_gow.runtime.resources import RUNTIME_ROOT

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Gamepad:
    """Borrow the probe lifetime for gamepad operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def create_pad_source(
        self, *, evdev: EvdevAPI, definition: GamepadDefinition
    ) -> dict[str, object]:
        """Acquire one fixed source from the selected input owner."""
        if not self.probe.stock.legacy:
            response = native_request({"command": "suite-pad", "operation": "create"})
            self.probe.pad = input_gamepad.SessionPad(request=native_request)
            require(
                all(
                    record(response.get("definition")).get(key) == value
                    for key, value in definition.items()
                ),
                "Root-owned suite definition differs from packaged asset",
            )
            return record(response["source"])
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
        self.probe.pad = pad
        # Preserve the stock binding's creator ioctl and error behavior.
        sysname = evdev._uinput.get_sysname(pad.fd)  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        source = wait_for(
            "suite native gamepad forwarding",
            lambda: next(
                (
                    source
                    for source in records(
                        self.probe.integrity.status().get("sources", [])
                    )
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
        evdev = stock_evdev()
        definition = gamepad_definition(RUNTIME_ROOT / "suite-gamepad.json")
        self.probe.definition = definition
        self.probe.evdev = evdev
        source = self.create_pad_source(evdev=evdev, definition=definition)
        sysname = text(source["sysname"])
        self.probe.pad_source = source
        self.probe.pad_node = text(source["node"])
        self.probe.pad_device = Path(self.probe.pad_node).stat().st_rdev
        observation: dict[str, object] = {
            "source_pid": source["source_pid"],
            "source_sysname": sysname,
            "event_device": [
                os.major(self.probe.pad_device),
                os.minor(self.probe.pad_device),
            ],
            "before": gamepad_device_observation(
                Path(self.probe.pad_node), self.probe.pad_device
            ),
            "initialization": "not-run",
            "publication": {
                "properties": source.get("udev_properties"),
                "classifier_path": source.get("udev_classifier_path"),
            },
        }
        self.probe.result["pad_discovery"] = observation
        require(
            record(source.get("udev_properties", {})).get("ID_INPUT_JOYSTICK") == "1",
            "Suite gamepad lacks stock classifier publication",
        )
        guid, actual_name, counts = self.discover_sdl_pad(definition, observation)
        sdl = self.probe.active_sdl()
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
        self.probe.profile_seeded = True
        self.probe.profile_mapping = mapping
        self.probe.result["profile"] = {
            "mapping": self.probe.profile_mapping,
            "definition": str(RUNTIME_ROOT / "suite-gamepad.json"),
            "template": str(RUNTIME_ROOT / "suite-es-input.cfg"),
            "guid": guid,
            "name": actual_name,
            "sdl_index": self.probe.pad_index,
            "counts": counts,
            "qualified_controls": qualified,
            "source": source,
            "event_device": [
                os.major(self.probe.pad_device),
                os.minor(self.probe.pad_device),
            ],
            "stock_controller_config_consumed": False,
        }
        # Close only SDL's reader, leaving the suite-owned UInput alive for configgen.
        sdl.SDL_JoystickClose(self.probe.joystick)
        self.probe.joystick = None
        sdl.SDL_QuitSubSystem(sdl.SDL_INIT_JOYSTICK)
        return [
            "-p1index",
            str(self.probe.pad_index),
            "-p1guid",
            guid,
            "-p1name",
            actual_name,
            "-p1devicepath",
            self.probe.pad_node,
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
        self.probe.sdl = stock_sdl()
        sdl = self.probe.sdl
        version = sdl.SDL_version()
        sdl.SDL_GetVersion(ctypes.byref(version))
        observation["sdl_version"] = [version.major, version.minor, version.patch]
        observation["sdl_object"] = loaded_object_observation(
            sdl.SDL_InitSubSystem, Path(self.probe.stock.sdl2)
        )
        require(
            record(observation["sdl_object"])["status"] == "mapped",
            "Loaded SDL does not match the stock inventory path",
        )
        library = ctypes.CDLL(self.probe.stock.sdl2, mode=os.RTLD_NOLOAD | os.RTLD_NOW)
        mode = SDLDiscoveryMode(library)
        observation["discovery_mode"] = mode.observed
        discovery = SDLGamepadDiscovery(sdl, self.probe.pad_device)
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
                record(observation["udev_object"])["status"] == "mapped",
                "Loaded libudev does not match the stock inventory path",
            )
            self.probe.pad_index = (
                integer(wait_for("actual stock SDL gamepad discovery", discovery.poll))
                - 1
            )
        finally:
            mode.close()
            observation["after"] = gamepad_device_observation(
                Path(self.probe.pad_node), self.probe.pad_device
            )
        self.probe.joystick = sdl.SDL_JoystickOpen(self.probe.pad_index)
        require(self.probe.joystick, "Stock SDL cannot open suite gamepad")
        actual_name = os.fsdecode(sdl.SDL_JoystickName(self.probe.joystick))
        require(
            actual_name == definition["name"], "Discovered SDL gamepad name differs"
        )
        counts = [
            sdl.SDL_JoystickNumButtons(self.probe.joystick),
            sdl.SDL_JoystickNumAxes(self.probe.joystick),
            sdl.SDL_JoystickNumHats(self.probe.joystick),
        ]
        require(
            counts == definition["expected_sdl_counts"],
            "Discovered SDL control counts differ",
        )
        buffer = ctypes.create_string_buffer(33)
        sdl.SDL_JoystickGetGUIDString(
            sdl.SDL_JoystickGetGUID(self.probe.joystick), buffer, 33
        )
        guid = buffer.value.decode("ascii")
        require(
            len(guid) == SDL_GUID_LENGTH and int(guid, 16) != 0,
            "Actual SDL GUID is unavailable",
        )
        self.probe.guid = guid
        return guid, actual_name, counts

    def qualify_controls(self) -> list[list[str | int]]:
        """Prove each owned uinput control reaches SDL and returns to neutral.

        Each press has a finally-release independent of lease validity. These
        observations qualify the suite device, not physical client forwarding.
        """
        definition, evdev = self.probe.definition, self.probe.evdev
        qualified: list[list[str | int]] = []
        for index, code in enumerate(definition["buttons"]):
            self.probe.permission()
            self.probe.active_pad().write(evdev.ecodes.EV_KEY, code, 1)
            self.probe.active_pad().syn()
            try:
                wait_for(
                    "actual SDL button identity", partial(self.sdl_button, index, 1), 3
                )
                qualified.append(["button", code, index])
            finally:
                self.probe.active_pad().write(evdev.ecodes.EV_KEY, code, 0)
                self.probe.active_pad().syn()
            wait_for("SDL neutral release", partial(self.sdl_button, index, 0), 3)
        for index, code in enumerate(definition["axes"]):
            self.probe.permission()
            self.probe.active_pad().write(evdev.ecodes.EV_ABS, code, -24000)
            self.probe.active_pad().syn()
            try:
                wait_for("actual SDL axis identity", partial(self.sdl_axis, index), 3)
                qualified.append(["axis", code, index])
            finally:
                self.probe.active_pad().write(evdev.ecodes.EV_ABS, code, 0)
                self.probe.active_pad().syn()
            wait_for("SDL neutral axis", partial(self.sdl_axis, index, neutral=True), 3)
        for code, value, expected in ((16, 1, 2), (16, -1, 8), (17, -1, 1), (17, 1, 4)):
            self.probe.permission()
            self.probe.active_pad().write(evdev.ecodes.EV_ABS, code, value)
            self.probe.active_pad().syn()
            try:
                wait_for("actual SDL hat identity", partial(self.sdl_hat, expected), 3)
                qualified.append(["hat", code, expected])
            finally:
                self.probe.active_pad().write(evdev.ecodes.EV_ABS, code, 0)
                self.probe.active_pad().syn()
            wait_for("SDL neutral hat", partial(self.sdl_hat, 0), 3)
        return qualified

    def sdl_button(self, index: int, value: int) -> bool:
        """Observe one qualified SDL button."""
        self.probe.active_sdl().SDL_JoystickUpdate()
        return (
            self.probe.active_sdl().SDL_JoystickGetButton(self.probe.joystick, index)
            == value
        )

    def sdl_axis(self, index: int, *, neutral: bool = False) -> bool:
        """Observe the suite axis at neutral or its qualification threshold."""
        self.probe.active_sdl().SDL_JoystickUpdate()
        value = self.probe.active_sdl().SDL_JoystickGetAxis(self.probe.joystick, index)
        return value == 0 if neutral else value < SDL_AXIS_QUALIFICATION_THRESHOLD

    def sdl_hat(self, value: int) -> bool:
        """Observe the suite hat bit mask."""
        self.probe.active_sdl().SDL_JoystickUpdate()
        return (
            self.probe.active_sdl().SDL_JoystickGetHat(self.probe.joystick, 0) == value
        )
