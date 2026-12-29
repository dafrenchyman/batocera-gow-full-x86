"""Modeled native xemu fixtures; never target acceptance evidence."""

import base64
import dataclasses
import json

from batocera_gow.common.records import record, text
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.runtime.emulators.media.catalog import emulator_case
from batocera_gow.runtime.selection import LEGACY_SELECTION
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.emulator_fixtures import EmulatorWorld
from tests.integration.local.native.validation.evidence_fixtures import (
    MISSING_OBSERVATION,
    alter_observations,
)
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
    fixture_inventory,
)


class XemuWorld(EmulatorWorld):
    """Model independent SDL3/stock-disk observations, not an Xbox boot claim."""

    def __init__(self, clock: FakeClock, failure: str = "none") -> None:
        """Choose the Xbox outcome and public metadata-only disc-format evidence."""
        super().__init__(clock, failure)
        self.case_name: str = "xbox-xemu"
        self.selection_entry: str = "xbox/private-xbox-disc.iso"
        # Public descriptor/extent evidence from the resolved ISO, not the
        # selected archive's suffix, an open CD-ROM FD or rendered BIOS pixels.
        self.disc_format: object = {
            "format": "xdvdfs",
            "sector_size": 2048,
            "volume_offset": 65536,
            "image_size": 73728,
            "root_directory_sector": 34,
            "root_directory_size": 28,
            "media_identity": self.media_reference,
        }

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Observe independent SDL3, stock generator and stock HDD identities."""
        previous_reference = self.media_reference
        result = super().request(value, timeout)
        if value["action"] == "seed_selection" and isinstance(self.disc_format, dict):
            disc_format = record(self.disc_format)
            if disc_format.get("media_identity") == previous_reference:
                disc_format["media_identity"] = self.media_reference
                self.disc_format = disc_format
        if value["action"] == "integrity":
            inventory = record(result["inventory"])
            for path in (
                "/usr/bin/retroarch",
                "/usr/lib/libretro/fceumm_libretro.so",
                "/usr/share/libretro/info/fceumm_libretro.info",
                "/usr/lib/python3.12/site-packages/configgen/generators/libretro/libretroGenerator.py",
                "/usr/lib/python3.12/site-packages/configgen/generators/libretro/libretroControllers.py",
            ):
                del inventory[path]
            inventory.update(
                fixture_inventory(
                    "/usr/bin/emulatorlauncher",
                    "/usr/bin/xemu",
                    "/usr/lib/libSDL3.so.0.4.2",
                    "/usr/lib/python3.12/site-packages/configgen/generators/xemu/xemuGenerator.py",
                    "/usr/lib/python3.12/site-packages/configgen/generators/xemu/xemuConfig.py",
                    "/usr/lib/python3.12/site-packages/configgen/generators/xemu/xemuPaths.py",
                    "/usr/share/xemu/data/xbox_hdd.qcow2",
                )
            )
            result["inventory"] = inventory
        return result

    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Publish Xbox-specific input, firmware and disc-format observations."""
        result = super().evidence(request)
        files = record(result["files"])
        if "emulator-probe.json" not in files:
            return result
        report = record(
            json.loads(base64.b64decode(text(files["emulator-probe.json"]))),
        )
        report.update(case="xbox-xemu", system="xbox", backend="xemu", core="xemu")
        if self.failure != "absence":
            self.configure_xemu(report)
            files["selection.json"] = base64.b64encode(
                json.dumps(
                    {
                        "schema": 1,
                        "system": "xbox",
                        "entry": self.selection_entry,
                        "identity": self.media_reference,
                    },
                ).encode(),
            ).decode()
            self._damage_xemu(report)
        files["emulator-probe.json"] = base64.b64encode(
            json.dumps(report).encode(),
        ).decode()
        result["files"] = files
        return result

    def configure_xemu(self, report: dict[str, object]) -> None:
        """Add the Xbox-specific input and lifecycle observations to a probe."""
        self._configure_xemu_inputs(report)
        self._configure_xemu_transition(report)

    def _configure_xemu_inputs(self, report: dict[str, object]) -> None:
        """Provide independently pinned executable, firmware and SDL3 inputs."""
        report["backend_identity"] = {
            "variant": "xemu",
            "executable": "/usr/bin/xemu",
            # Successful version-helper metadata is independent of launcher logs.
            "reported_version": {
                "argument": "-version",
                "exit_code": 0,
                "disposable_config": True,
                "version": "0.8.134",
                # pragma: allowlist nextline secret
                "revision": "fc9980d2962cbec656253106ea2e121fab1e68d4",
                "date": "Fri May 29 06:08:30 AM UTC 2026",
            },
            "package_source": {
                "version": "v0.8.134",
                # pragma: allowlist nextline secret
                "revision": "fc9980d2962cbec656253106ea2e121fab1e68d4",
                "recipe": (
                    "https://github.com/batocera-linux/batocera.linux/blob/"
                    "155c2d8d304cbb53db52e9479dcf683392821d5c/"
                    "package/batocera/emulators/xemu/xemu.mk"
                ),
            },
        }
        report["prerequisites"] = {
            "mcpx": {
                "status": "available",
                "readonly": True,
                "path": "/userdata/bios/mcpx_1.0.bin",
            },
            "bios": {
                "status": "available",
                "readonly": True,
                "path": "/userdata/bios/Complex_4627.bin",
            },
            "hdd": {
                "status": "available",
                "route": "stock",
                "source_identity": "/usr/share/xemu/data/xbox_hdd.qcow2",
                "source_readonly": True,
                "use_disposition": "unchanged-stock-private-disposable-use",
                "owned_copy": True,
            },
        }
        report["disposable_state"] = {
            "identity_verified": True,
            "production_state_copied": False,
            "hdd": "/userdata/saves/xbox/xbox_hdd.qcow2",
            "eeprom": "/userdata/saves/xbox/xemu_eeprom.bin",
            "config": "/userdata/system/configs/xemu/xemu.toml",
            "saves": "/userdata/saves/xbox",
            "cache": "/userdata/system/cache",
        }
        report["native_device_consumption"] = {
            "status": "passed",
            "input_source": "SDL3",
            "pad_device": [13, 78],
            "opened_devices": [[13, 78]],
            "stock_exit_context": "xemu",
            "sdl_object": {
                "status": "mapped",
                "inventory_path": "/usr/lib/libSDL3.so.0.4.2",
            },
            "consumer_topology": {
                "guid": "03" * 16,
                "discovered_gamepads": 1,
                "matching_guid_gamepads": 1,
                "suite_device_matched": True,
            },
            "environment": {
                "sdl_mapping_guid": "03" * 16,
                "suite_mapping_consumed": True,
                "XDG_CONFIG_HOME": "/userdata/system/configs",
                "LC_NUMERIC": "C",
            },
            "generated_mapping": {"input.bindings.port1": "03" * 16},
            "config_path": "/userdata/system/configs/xemu/xemu.toml",
            "configured_files": {
                "flashrom_path": "/userdata/bios/Complex_4627.bin",
                "bootrom_path": "/userdata/bios/mcpx_1.0.bin",
                "hdd_path": "/userdata/saves/xbox/xbox_hdd.qcow2",
                "eeprom_path": "/userdata/saves/xbox/xemu_eeprom.bin",
                "dvd_identity": record(report["media"])["identity"],
            },
        }

    def _configure_xemu_transition(self, report: dict[str, object]) -> None:
        """Select Xbox process IDs without repairing injected identity failures."""
        transition = record(report["transition"])
        emulator = record(transition["emulator"])
        if emulator["pid"] == 31:
            emulator.update(pid=91, start=9100)
        transition["emulator"] = emulator
        display = record(transition["stock_launch_display"])
        del display["exact_core_loaded"]
        display.update(
            active_pid=91,
            exact_backend_loaded=True,
            selected_disc_open=True,
            render_window=True,
            non_dialog=True,
        )
        if self.disc_format is not None:
            display["disc_format"] = self.disc_format
        transition["stock_launch_display"] = display
        report["transition"] = transition
        if "termination_observation" in report:
            termination = record(report["termination_observation"])
            ended = record(termination["emulator"])
            if ended["pid"] == 31:
                ended.update(pid=91, start=9100)
            termination["emulator"] = ended
            launcher = record(termination["launcher"])
            if launcher["pid"] == 30:
                launcher.update(pid=90, start=9000)
            termination["launcher"] = launcher
            report["termination_observation"] = termination

    def _damage_xemu(self, report: dict[str, object]) -> None:
        """Damage one selected Xbox prerequisite or consumption observation."""
        changes: dict[str, dict[tuple[str, ...], object]] = {
            "wrong-executable": {("backend_identity", "executable"): "/wrong-xemu"},
            "package-version-only": {
                ("backend_identity", "reported_version"): MISSING_OBSERVATION,
            },
            "metadata-helper-failed": {
                ("backend_identity", "reported_version", "exit_code"): 1,
            },
            "wrong-case": {("case",): "psx-duckstation"},
            "unopened-pad": {("native_device_consumption", "opened_devices"): []},
            "sdl2-only": {
                ("native_device_consumption", "sdl_object"): {
                    "status": "mapped",
                    "inventory_path": "/usr/lib/libSDL2-2.0.so.0.3200.8",
                },
            },
            "wrong-port": {
                ("native_device_consumption", "generated_mapping"): {
                    "input.bindings.port1": "04" * 16,
                },
            },
            "wrong-environment": {
                (
                    "native_device_consumption",
                    "environment",
                    "suite_mapping_consumed",
                ): False,
            },
            "wrong-config-path": {
                ("native_device_consumption", "config_path"): (
                    "/userdata/system/configs/xemu/other.toml"
                ),
            },
            "wrong-disc": {
                (
                    "native_device_consumption",
                    "configured_files",
                    "dvd_identity",
                ): "0" * 64,
            },
            "writable-firmware": {("prerequisites", "bios", "readonly"): False},
            "production-hdd": {("disposable_state", "production_state_copied"): True},
            "wrong-hdd-seed": {
                ("prerequisites", "hdd", "source_identity"): "/wrong-seed.qcow2"
            },
            "unqualified-hdd": {
                ("prerequisites", "hdd", "use_disposition"): "unqualified",
            },
            "missing-sdl3-guid": {
                (
                    "native_device_consumption",
                    "consumer_topology",
                    "guid",
                ): MISSING_OBSERVATION,
            },
            "ambiguous-sdl3-guid": {
                (
                    "native_device_consumption",
                    "consumer_topology",
                    "matching_guid_gamepads",
                ): 2,
            },
            "boot-failed": {
                ("transition", "stock_launch_display", "rendered_content"): False,
                ("transition", "stock_launch_display", "non_dialog"): False,
            },
            "pre-chord-death": {
                ("transition", "stock_launch_display", "rendered_content"): False,
                ("transition", "stock_launch_display", "non_dialog"): False,
                ("transition", "stock_launch_display", "live"): False,
                ("transition", "live_before_chord_seconds"): 0,
            },
        }
        prerequisite = self.failure.removeprefix("missing-")
        if self.failure.startswith("missing-") and prerequisite in (
            "mcpx",
            "bios",
            "hdd",
        ):
            alter_observations(
                report,
                {("prerequisites", prerequisite): {"status": "missing"}},
            )
        else:
            alter_observations(report, changes.get(self.failure, {}))


def xemu_config() -> NativeConfig:
    """Pin xemu and shared input sources without constructing an unrelated NES case."""
    stock = StockContract(LEGACY_SELECTION)
    base = config(("xemu/stock",))
    return dataclasses.replace(
        base,
        inventory={
            **base.inventory,
            **fixture_inventory(
                "/opt/gow-full-x86/suite-gamepad.json",
                "/opt/gow-full-x86/suite-es-input.cfg",
                stock.launcher,
                stock.launcher_source,
                "/usr/bin/udevadm",
                stock.sdl2,
                "/lib/libudev.so.1.6.3",
                *emulator_case("xbox-xemu").inventory_paths(LEGACY_SELECTION),
            ),
        },
    )
