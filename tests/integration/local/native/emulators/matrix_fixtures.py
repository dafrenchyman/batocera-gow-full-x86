"""Matrix fixtures."""

import base64
import dataclasses
import json

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.runtime.emulators.media.catalog import emulator_cases
from batocera_gow.runtime.selection import LEGACY_SELECTION
from tests.integration.local.native.emulators.libretro_fixtures import (
    RemainingLibretroWorld,
    remaining_libretro_config,
)
from tests.integration.local.native.emulators.provider_fixtures import (
    missing_provider_fixture,
)
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.duckstation_fixtures import (
    DuckstationWorld,
    duckstation_config,
)
from tests.integration.local.native.validation.emulator_fixtures import EmulatorWorld
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
    fixture_inventory,
)
from tests.integration.local.native.validation.session_world import World
from tests.integration.local.native.validation.xemu_fixtures import (
    XemuWorld,
    xemu_config,
)


def matrix_config(
    selectors: tuple[str, ...] = (
        "frontend/full",
        "transport/lifecycle",
        "nes/fceumm",
        "snes/snes9x",
        "megadrive/genesisplusgx",
        "atari2600/stella",
        "duckstation/opengl",
        "duckstation/vulkan",
        "xemu/stock",
        "mrboom/x11",
        "xenia/canary",
    ),
) -> NativeConfig:
    """Combine independent installed-inventory fixtures without native claims."""
    return dataclasses.replace(
        config(("nes/fceumm",)),
        selectors=selectors,
        inventory={
            **remaining_libretro_config("snes/snes9x").inventory,
            **duckstation_config().inventory,
            **xemu_config().inventory,
            **fixture_inventory(
                *(path for case in LEGACY_CASES for path in case.inventory_paths())
            ),
        },
    )


class MatrixWorld(World):
    """Run existing lifecycle/behavior models as separate sequential owners."""

    def __init__(
        self,
        *,
        absent: bool = False,
        fail_case: str = "",
        unsafe_cleanup: bool = False,
        changed_qualified_input: bool = False,
        cleanup_failure_case: str = "",
    ) -> None:
        """Select independent case owners and optional lifecycle-failure controls."""
        super().__init__(FakeClock())
        self.current: World | None = None
        self.absent: bool = absent
        self.fail_case: str = fail_case
        self.unsafe_cleanup: bool = unsafe_cleanup
        self.cleanup_failure_case: str = cleanup_failure_case
        self.changed_qualified_input: bool = changed_qualified_input
        self.allocations: list[str] = []
        self.removals: list[str] = []

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch sequential modeled owners without sharing owned case state."""
        action = text(value["action"])
        if action == "provider-preflight":
            self.requests.append(value)
            return missing_provider_fixture()
        if action == "allocate":
            self._allocate_case(value)
        if action == "create" and isinstance(self.current, EmulatorWorld):
            runner = record(record(value["payload"])["runner"])
            self.current.reproducing = "GOW_EMULATOR_REPRODUCE=1" in sequence(
                runner["env"]
            )
            self.current.negative_control = next(
                (
                    item.removeprefix("GOW_EMULATOR_NEGATIVE_CONTROL=")
                    for item in sequence(runner["env"])
                    if isinstance(item, str)
                    and item.startswith("GOW_EMULATOR_NEGATIVE_CONTROL=")
                ),
                "none",
            )
        if action == "verify_qualified":
            assert self.current is not None
            assert not self.current.leased
            self.effects.append("qualified-input-check")
            self.requests.append(value)
            return {"matched": not self.changed_qualified_input}
        result = (
            self.current.request(value, timeout)
            if self.current is not None
            else super().request(value, timeout)
        )
        if action == "integrity":
            result["inventory"] = matrix_config().inventory
        if action == "remove_state":
            self.removals.append(self.allocations[-1])
        if action == "collect":
            files = record(result["files"])
            if "selection.json" in files and "emulator-probe.json" in files:
                probe = record(
                    json.loads(base64.b64decode(text(files["emulator-probe.json"])))
                )
                selection = record(
                    json.loads(base64.b64decode(text(files["selection.json"])))
                )
                selection["identity"] = record(probe["media"])["identity"]
                selection["members"] = [["private-title", [1, 2, 3, 4], 1]]
                files["selection.json"] = base64.b64encode(
                    json.dumps(selection).encode()
                ).decode()
                result["files"] = files
        return result

    def _allocate_case(self, value: dict[str, object]) -> None:
        """Create a case-specific owner only after the prior owner was removed."""
        assert len(self.allocations) == len(self.removals), (
            "previous owner still exists"
        )
        name = text(value["case_id"]).split("-", 2)[2]
        self.allocations.append(name)
        failure = (
            "wrong-process"
            if name == self.fail_case
            else "absence"
            if self.absent
            else "none"
        )
        if name == "nes-fceumm":
            self.current = EmulatorWorld(self.clock, failure)
        elif name.startswith(("snes-", "megadrive-", "atari2600-")):
            system, core = name.split("-", 1)
            self.current = RemainingLibretroWorld(self.clock, system, core, failure)
        elif name.startswith("psx-"):
            self.current = DuckstationWorld(
                self.clock,
                failure,
                "Vulkan" if name.endswith("-vulkan") else "OpenGL",
            )
        elif name == "xbox-xemu":
            self.current = XemuWorld(self.clock, failure)
        else:
            self.current = World(self.clock)
        self.current.debug = self.debug
        self.current.effects = self.effects
        self.current.requests = self.requests
        if self.unsafe_cleanup or name == self.cleanup_failure_case:
            self.current.fail_stop = True


def passing_matrix_rows() -> list[dict[str, object]]:
    """Supply validated dispositions at the approved aggregation seam."""
    return [
        {"name": name, "status": "passed"}
        for name in (
            "frontend",
            "receivers",
            *(case.identifier for case in LEGACY_CASES),
        )
    ]


LEGACY_CASES = emulator_cases(LEGACY_SELECTION)
