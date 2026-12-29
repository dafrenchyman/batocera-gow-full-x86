"""Selected stock inputs and settings govern actual native configuration."""

import json
import stat
from pathlib import Path

import pytest

import batocera_gow.host.native.preparation.configuration as preparation_configuration
from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case_setup import make_case
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.validation.mrboom_evidence import validate_mrboom_evidence
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime import integration_cases
from batocera_gow.runtime.emulators.media.catalog import emulator_cases
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.native.reports.mrboom.model_fixtures import (
    STOCK_CONTENT,
    legacy_mrboom_probe,
    mrboom_probe,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World
from tests.integration.local.qualification.build_fixtures import ROOT


@pytest.mark.parametrize(
    "selection",
    [
        ImageSelection("43.1", "generic", "xwayland-openbox"),
        ImageSelection("44", "v3", "stock-labwc"),
    ],
)
@pytest.mark.parametrize("fault", ["none", "missing-render-node", "invalid-account"])
@pytest.mark.parametrize("debug", [None, "0", "1"])
def test_session_configuration_revalidates_selected_stock_and_settings(
    tmp_path: Path, fault: str, selection: ImageSelection, debug: str | None
) -> None:
    """Actual configuration intake preserves shipped-only scope and setting barriers."""
    contract = StockContract(selection)
    names = (
        "/usr/bin/hotkeygen",
        "/usr/bin/evmapy",
        "/usr/bin/udevadm",
        contract.launcher,
        contract.launcher_source,
        contract.sdl2,
        "/lib/libudev.so.1.6.3",
        "/etc/hotkeygen/default_mapping.conf",
        "/etc/hotkeygen/default_context.conf",
        "/etc/hotkeygen/common_context.conf",
        "/usr/share/evmapy/hotkeys.keys",
        "/usr/share/emulationstation/es_systems.cfg",
        contract.package_root + "/evmapy/controller.py",
        *contract.input_sources,
        *(
            path
            for case in emulator_cases(selection)
            for path in case.inventory_paths(selection)
        ),
    )
    entries = {
        name: {
            "type": stat.S_IFREG,
            "mode": 0o755,
            "uid": 0,
            "gid": 0,
            "size": 1,
            "link": "",
        }
        for name in names
    }
    stock = tmp_path / "stock.json"
    stock.write_text(json.dumps({"entries": entries}))
    build = tmp_path / "build.json"
    build.write_text(
        json.dumps(
            {
                "schema": 2,
                "build_id": "f" * 32,
                "source_kind": "git",
                "local_image": selection.immutable_tag("f" * 32),
                "status": "success",
                "inventory_verified": True,
                **selection.record(),
                "image_id": "sha256:" + "a" * 64,
                "adapter_revision": "b" * 40,
                "input_sha256": "c" * 64,
                "preservation": {
                    "schema": 2,
                    "image": "sha256:" + "a" * 64,
                    "build_id": "f" * 32,
                },
            }
        )
    )
    values = {
        "BATOCERA_GOW_SSH_TARGET": "test-target",
        "BATOCERA_GOW_RENDER_NODE": "/dev/dri/renderD128",
        "BATOCERA_GOW_VIDEO_CAPS": "video/x-raw(memory:CUDAMemory)",
    }
    if debug is not None:
        values["GOW_DEBUG"] = debug
    if selection.display_backend == "xwayland-openbox":
        values.update(
            BATOCERA_GOW_ROMS_ROOT="/ROMs",
            BATOCERA_GOW_BIOS_ROOT="/ROMs/bioses",
        )
    if fault == "missing-render-node":
        values.pop("BATOCERA_GOW_RENDER_NODE")
    elif fault == "invalid-account":
        values["BATOCERA_GOW_UID"] = "not-a-number"
    if fault != "none":
        with pytest.raises(NativeError):
            preparation_configuration.configured_native(
                HostSettings(values), ROOT, build, stock
            )
    else:
        configured = preparation_configuration.configured_native(
            HostSettings(values), ROOT, build, stock
        )
        assert (configured.roots is None) == (
            selection.display_backend == "stock-labwc"
        )
        assert configured.image_selection == selection
        assert configured.build_id == "f" * 32
        assert configured.debug == ("1" if debug is None else debug)
        assert (
            configured.inventory[contract.launcher_source]
            == entries[contract.launcher_source]
        )

        expected_display = "x11" if selection.release == "43.1" else "wayland"
        artifacts = Artifacts(tmp_path / "display-evidence", "1" * 32)
        try:
            clock = FakeClock()
            world = World(clock)
            coordinator = Coordinator(configured, world, clock, artifacts, "1" * 32)
            coordinator.active_definition = integration_cases.get_case(
                "mrboom/" + expected_display
            )
            case = make_case(coordinator=coordinator, name="mrboom-mrboom")
            environment = sequence(record(case.payload["runner"])["env"])
            assert "GOW_MRBOOM_DISPLAY=" + expected_display in environment
            assert "GOW_DEBUG=" + ("1" if debug is None else debug) in environment
            assert world.effects == []
            probe, receipt = (
                (legacy_mrboom_probe(), {})
                if selection.release == "43.1"
                else mrboom_probe()
            )
            assert (
                len(
                    validate_mrboom_evidence(
                        probe=probe,
                        receipt=receipt,
                        stock_inventory={STOCK_CONTENT: {}},
                        geometry=(1, 1),
                        display=configured.mrboom_display,
                        selection=selection,
                    )
                )
                == 4
            )
            probe["legacy_stock_completion"] = {}
            if selection.release == "43.1":
                with pytest.raises(NativeError):
                    validate_mrboom_evidence(
                        probe=probe,
                        receipt=receipt,
                        stock_inventory={STOCK_CONTENT: {}},
                        geometry=(1, 1),
                        display=configured.mrboom_display,
                        selection=selection,
                    )
        finally:
            artifacts.close()
