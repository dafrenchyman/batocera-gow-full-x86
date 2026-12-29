"""Owned emulator xemu operations."""

import os
import re
import stat
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.backends.xemu_seed import seed_xemu_hdd
from batocera_gow.runtime.diagnostics.emulators.configuration import (
    MAX_METADATA_BYTES,
    MAX_PROCFS_BYTES,
    PROC_MAP_REQUIRED_FIELDS,
    XEMU_CONFIG,
    XEMU_FILES,
)
from batocera_gow.runtime.diagnostics.emulators.gamepad.assets import (
    profile_button,
    sdl_mapping_bindings,
    suite_profile,
)
from batocera_gow.runtime.diagnostics.emulators.gamepad.sdl3 import sdl3_gamepad
from batocera_gow.runtime.diagnostics.emulators.process_metadata import (
    opened_input_devices,
    process_environment,
)
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.emulators.stock import (
    stock_xemu_generator,
    validate_exit_context,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.emulators.media.catalog import XEMU_HDD, object_record

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Xemu:
    """Borrow the probe lifetime for xemu operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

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
        return record(tomllib.loads(raw.decode("utf-8")))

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
        selected = Path("/userdata/roms") / self.probe.selection.entry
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
        self.probe.result["prerequisites"] = {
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
                record(self.probe.result["prerequisites"])[key] = {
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
        self.probe.permission()
        record(self.probe.result["prerequisites"])["hdd"] = seed_xemu_hdd(
            userdata, Path(XEMU_HDD)
        )
        self.probe.result["disposable_state"] = {
            "identity_verified": True,
            "production_state_copied": False,
            "hdd": XEMU_FILES["hdd_path"],
            "eeprom": XEMU_FILES["eeprom_path"],
            "config": str(XEMU_CONFIG),
            "saves": "/userdata/saves/xbox",
            "cache": "/userdata/system/cache",
        }
        if not self.probe.stock.legacy:
            configuration = userdata / "system/batocera.conf"
            with configuration.open("a", encoding="utf-8") as stream:
                stream.write("\nxbox.xemu_bootanim=true\n")

    def xemu_consumption(self) -> bool:
        """Bind mapped SDL3, suite-pad FD and stock TOML/environment to this case."""
        pid = self.probe.pinned_emulator().pid
        opened = opened_input_devices(pid)
        pad = (os.major(self.probe.pad_device), os.minor(self.probe.pad_device))
        if pad not in opened:
            return False
        library_info = Path(self.probe.stock.sdl3).stat()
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
            for key, value in process_environment(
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
        rows = [
            row for row in mapping.splitlines() if row.startswith(self.probe.guid + ",")
        ]
        require(len(rows) == 1, "Actual xemu suite SDL mapping missing")
        bindings = sdl_mapping_bindings(rows[0])
        profile = suite_profile()
        for sdl_name, es_name in (
            ("a", "b"),
            ("b", "a"),
            ("start", "start"),
            ("back", "select"),
        ):
            button = profile_button(profile, es_name)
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
        if self.probe.xemu_topology is None:
            self.probe.xemu_topology = sdl3_gamepad(
                device=self.probe.pad_device,
                mapping=mapping,
                name=self.probe.definition["name"],
                library_path=self.probe.stock.sdl3,
            )
        guid = self.probe.xemu_topology["guid"]
        config = self.xemu_settings()
        files = object_record(object_record(config.get("sys")).get("files"))
        for key, expected in XEMU_FILES.items():
            require(
                files.get(key) == expected, "Stock xemu writable/firmware route differs"
            )
        if not self.probe.stock.legacy:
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
        hotkeys = self.probe.input_route.stock_context()
        expected_context = (
            stock_xemu_generator().XemuGenerator().getHotkeysContext()
            if self.probe.stock.legacy
            else self.probe.stock.hotkey_context("xemu")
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
        configured_files: dict[str, object] = {
            **XEMU_FILES,
            "dvd_identity": self.probe.selection.identity,
        }
        self.probe.result["native_device_consumption"] = {
            "status": "passed",
            "input_source": "SDL3",
            "pad_device": list(pad),
            "opened_devices": [list(device) for device in sorted(opened)],
            "sdl_object": {
                "status": "mapped",
                "inventory_path": self.probe.stock.sdl3,
            },
            "consumer_topology": self.probe.xemu_topology,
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
        self.probe.input_route.record_native_final_route(require_discovery=True)
        if not self.probe.stock.legacy:
            record(self.probe.result["native_device_consumption"])["boot_fixture"] = {
                "setting": "xbox.xemu_bootanim",
                "generated_skip_boot_anim": True,
                "scope": "private disposable userdata only",
            }
        return True
