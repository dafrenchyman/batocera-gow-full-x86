"""Libretro fixtures."""

import base64
import dataclasses
import json

from batocera_gow.common.records import record, text
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.runtime.emulators.media.catalog import emulator_case
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.emulator_fixtures import EmulatorWorld
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
    fixture_inventory,
)


class RemainingLibretroWorld(EmulatorWorld):
    """Supply case-specific observations independently of coordinator requests."""

    def __init__(
        self, clock: FakeClock, system: str, core: str, failure: str = "none"
    ) -> None:
        """Select the independent stock system, core and modeled failure."""
        super().__init__(clock, failure)
        self.system: str = system
        self.core: str = core
        self.case_name: str = system + "-" + core

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Supply each remaining libretro core's distinct installed inventory."""
        result = super().request(value, timeout)
        if value["action"] == "integrity":
            inventory = record(result["inventory"])
            inventory.update(
                fixture_inventory(
                    "/usr/lib/libretro/snes9x_libretro.so",
                    "/usr/share/libretro/info/snes9x_libretro.info",
                    "/usr/lib/libretro/genesisplusgx_libretro.so",
                    "/usr/share/libretro/info/genesis_plus_gx_libretro.info",
                    "/usr/lib/libretro/stella_libretro.so",
                    "/usr/share/libretro/info/stella_libretro.info",
                )
            )
            result["inventory"] = inventory
        return result

    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Adapt the generic libretro observations to the selected stock core."""
        result = super().evidence(request)
        files = record(result["files"])
        if "emulator-probe.json" not in files:
            return result
        report = record(
            json.loads(base64.b64decode(text(files["emulator-probe.json"])))
        )
        report.update(
            case=self.system + "-" + self.core,
            system=self.system,
            core=self.core,
        )
        if self.failure not in ("absence", "wrong-case-absence"):
            library = {
                "snes9x": "Snes9x",
                "genesisplusgx": "Genesis Plus GX",
                "stella": "Stella",
            }[self.core]
            declaration = emulator_case(self.case_name)
            backend = record(report["backend_identity"])
            backend.update(
                core=self.core,
                core_path=declaration.core_path,
                core_info=declaration.info_path,
                core_library=library,
            )
            report["backend_identity"] = backend
            if self.failure == "other-system":
                report["system"] = "nes"
            elif self.failure == "other-core":
                report["core"] = "picodrive"
            elif self.failure == "other-case":
                report["case"] = "nes-fceumm"
            elif self.failure == "other-backend-core":
                backend["core"] = "fceumm"
                report["backend_identity"] = backend
            elif self.failure == "other-backend-info":
                backend["core_info"] = "/usr/share/libretro/info/fceumm_libretro.info"
                report["backend_identity"] = backend
            elif self.failure == "unopened-final":
                consumption = record(report["native_device_consumption"])
                consumption["opened_devices"] = [[13, 78]]
                report["native_device_consumption"] = consumption
            files["selection.json"] = base64.b64encode(
                json.dumps(
                    {
                        "schema": 1,
                        "system": self.system,
                        "entry": "private-title",
                        "identity": self.media_reference,
                    }
                ).encode()
            ).decode()
        if self.failure == "wrong-case-absence":
            report = {
                "status": "skipped-no-media",
                "case": "nes-fceumm",
                "system": "nes",
                "backend": "libretro",
                "core": "fceumm",
                "assertions": "stock-native-observed-exit-v3",
                "negative_control": "none",
                "reason": "Skipped: no compatible mounted media",
                "native_device_consumption": {"status": "untested"},
                "stock_integrity": {"unchanged": True},
                "cleanup": {"status": "passed"},
            }
        files["emulator-probe.json"] = base64.b64encode(
            json.dumps(report).encode()
        ).decode()
        result["files"] = files
        return result


def remaining_libretro_config(selector: str) -> NativeConfig:
    """Pin distinct core inventories so another core's evidence cannot pass."""
    nes = config(("nes/fceumm",))
    return dataclasses.replace(
        nes,
        selectors=(selector,),
        inventory={
            **nes.inventory,
            **fixture_inventory(
                "/usr/lib/libretro/snes9x_libretro.so",
                "/usr/share/libretro/info/snes9x_libretro.info",
                "/usr/lib/libretro/genesisplusgx_libretro.so",
                "/usr/share/libretro/info/genesis_plus_gx_libretro.info",
                "/usr/lib/libretro/stella_libretro.so",
                "/usr/share/libretro/info/stella_libretro.info",
            ),
        },
    )
