"""Owned emulator duckstation operations."""

import configparser
import importlib.util
import os
import stat
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    DUCKSTATION_SETTINGS,
    LINUX_INPUT_MAJOR,
    SDL_MAPPING_PREFIX_FIELDS,
)
from batocera_gow.runtime.diagnostics.emulators.gamepad.api import stock_udev
from batocera_gow.runtime.diagnostics.emulators.gamepad.assets import (
    profile_button,
    suite_profile,
)
from batocera_gow.runtime.diagnostics.emulators.process_metadata import (
    process_environment,
)
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.emulators.stock import (
    V44DuckstationFirmwareAPI,
    stock_duckstation_generator,
    validate_exit_context,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.emulators.duckstation.wrapper import (
    CasePreservingConfigParser,
)

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Duckstation:
    """Borrow the probe lifetime for duckstation operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def duckstation_firmware(self) -> None:
        """Observe stock-recognized operator BIOS files, not boot compatibility."""
        if self.probe.stock.legacy:
            generator = stock_duckstation_generator()
            found = generator.find_bios(generator.bios_lists)
        else:
            module = importlib.import_module("batocera_launch.emulators.duckstation")
            if not isinstance(module, V44DuckstationFirmwareAPI):
                msg = "Stock firmware API missing"
                raise ProbeError(msg)
            # The inspected stock module exposes only this private finder.
            found = module._find_bios()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        self.probe.result["prerequisites"] = {
            "bios": {"status": "missing" if not found else "available"}
        }
        require(found, "Eligible disc requires operator PS1 BIOS")
        self.probe.bios_files = {}
        for region, name in found.items():
            path = Path("/userdata/bios") / name
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as stream:
                require(
                    stat.S_ISREG(os.fstat(stream.fileno()).st_mode),
                    "BIOS is not a regular file",
                )
                self.probe.bios_files[region] = (
                    name,
                    str(path),
                )
        identities = sorted(
            (region, value[1]) for region, value in self.probe.bios_files.items()
        )
        record(record(self.probe.result["prerequisites"])["bios"]).update(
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
            if not self.probe.stock.legacy:
                # Qualify guest output, not the firmware's startup animation.
                # This stock option changes only this disposable test home.
                stream.write("\npsx.duckstation_PatchFastBoot=true\n")
            stream.write(
                "\npsx.duckstation_gfxbackend=" + self.probe.case.renderer + "\n"
            )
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
        if not self.probe.stock.legacy:
            fast_boot = generated.get("BIOS", "PatchFastBoot", fallback="") == "true"
            require(fast_boot, "DuckStation fixture fast-boot setting not generated")
            bios = record(record(self.probe.result["prerequisites"])["bios"])
            bios["fast_boot"] = fast_boot
        if selected != self.probe.case.renderer:
            message = "Generated DuckStation renderer differs from selected variant"
            raise ProbeError(message)

    def duckstation_settings(self) -> configparser.ConfigParser:
        """Read only stock-generated settings in this owned disposable home."""
        if DUCKSTATION_SETTINGS.is_symlink():
            message = "DuckStation settings is a symlink"
            raise ProbeError(message)
        config = CasePreservingConfigParser(interpolation=None)
        with DUCKSTATION_SETTINGS.open(encoding="utf-8") as stream:
            config.read_file(stream)
        return config

    def duckstation_consumption(self) -> bool:
        """Bind the effective SDL mapping to the actual opened suite pad.

        A single observed joystick removes SDL player reassignment ambiguity.
        The configured index is labeled as such, not independently logged state.
        No RetroArch input drivers or final-keyboard FD are required by Qt.
        """
        pyudev = stock_udev()
        context = pyudev.Context()
        opened = set()
        joysticks = set()
        for path in Path(f"/proc/{self.probe.pinned_emulator().pid}/fd").iterdir():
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
        pad = (os.major(self.probe.pad_device), os.minor(self.probe.pad_device))
        if pad not in opened:
            return False
        discovered = record(
            record(record(self.probe.result["pad_discovery"])["sdl"])["latest"]
        )["joysticks"]
        require(
            discovered == 1 and self.probe.pad_index == 0 and joysticks == {pad},
            "DuckStation suite-pad topology is ambiguous",
        )
        environment = process_environment(
            self.probe.pinned_emulator().pid,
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
            if row.startswith(self.probe.guid.encode("ascii") + b",")
        ]
        require(len(mappings) == 1, "Actual DuckStation suite SDL mapping missing")
        row = mappings[0]
        require(
            len(row) > SDL_MAPPING_PREFIX_FIELDS
            and row[1] == self.probe.definition["name"].encode("utf-8"),
            "Actual SDL mapping name differs",
        )
        bindings = dict(field.split(b":", 1) for field in row[2:] if b":" in field)
        profile = suite_profile()
        for sdl_name, es_name in (
            (b"a", "b"),
            (b"b", "a"),
            (b"start", "start"),
            (b"back", "select"),
        ):
            button = profile_button(profile, es_name)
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
            bios = self.probe.bios_files.get("Uni", self.probe.bios_files.get(region))
            if bios is not None:
                require(
                    config.get("BIOS", "Path" + region, fallback=None) == bios[0],
                    "Stock DuckStation firmware selection differs",
                )
        record(record(self.probe.result["prerequisites"])["bios"])[
            "stock_configured_route"
        ] = True
        hotkeys = self.probe.input_route.stock_context()
        expected_context = (
            stock_duckstation_generator().DuckstationGenerator().getHotkeysContext()
            if self.probe.stock.legacy
            else self.probe.stock.hotkey_context("duckstation")
        )
        validate_exit_context(
            hotkeys,
            expected_context,
            self.probe.case.backend,
            numeric=not self.probe.stock.legacy,
        )
        require(
            any(
                source["name"] == "evmapy"
                for source in self.probe.input_route.shortcut_sources()
            ),
            "Stock launcher evmapy was not forwarded",
        )
        record(self.probe.result["profile"])["stock_controller_config_consumed"] = True
        self.probe.result["native_device_consumption"] = {
            "status": "passed",
            "input_source": "SDL",
            "pad_device": list(pad),
            "opened_devices": [list(device) for device in sorted(opened)],
            "generated_mapping": expected,
            "stock_exit_context": hotkeys["name"],
            "environment": {
                "sdl_mapping_guid": self.probe.guid,
                "suite_mapping_consumed": True,
                "SDL_JOYSTICK_HIDAPI": "0",
                "XDG_CONFIG_HOME": "/userdata/system/configs",
            },
            "consumer_topology": {
                "discovered_joysticks": discovered,
                "opened_joysticks": [list(pad)],
                "configured_player_index": self.probe.pad_index,
                "index_basis": "single-observed-suite-pad",
            },
        }
        self.probe.input_route.record_native_final_route(require_discovery=True)
        return True
