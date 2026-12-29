"""Test xemu consumption."""

import json
import os
import subprocess

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
    object_record,
)

from .global_patches import patch_original_global
from .xemu_consumption_files import XboxConsumptionFiles, write_xbox_settings


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "pad-unopened",
        "nonexecutable-map",
        "different-library",
        "wrong-home",
        "wrong-locale",
        "no-mapping",
        "duplicate-mapping",
        "wrong-button",
        "wrong-axis",
        "wrong-hat",
        "flashrom_path",
        "bootrom_path",
        "hdd_path",
        "eeprom_path",
        "missing-disc",
        "wrong-disc",
        "wrong-port",
        "wrong-context",
        "wrong-exit",
        "no-evmapy",
    ],
)
def test_xbox_consumption_binds_real_process_to_selected_disc_and_generated_routes(
    xbox_consumption_scenario: tuple[
        diagnostic_probe.EmulatorProbe, XboxConsumptionFiles, subprocess.Popen[bytes]
    ],
    fault: str,
) -> None:
    """Reject incomplete consumption without changing disc, settings or pass state."""
    probe, files, child = xbox_consumption_scenario
    before = (files.config.read_bytes(), files.disc.read_bytes())
    if fault == "none":
        assert probe.xemu.xemu_consumption()
        observed = object_record(probe.result["native_device_consumption"])
        assert observed["status"] == "passed"
        assert observed["input_source"] == "SDL3"
        assert observed["pad_device"] == [13, 101]
        assert observed["opened_devices"] == [[13, 101], [13, 102]]
        assert observed["generated_mapping"] == {
            # pragma: allowlist nextline secret
            "input.bindings.port1": "0123456789abcdef0123456789abcdef"
        }
        assert observed["environment"] == {
            # pragma: allowlist nextline secret
            "sdl_mapping_guid": "0123456789abcdef0123456789abcdef",
            "suite_mapping_consumed": True,
            "XDG_CONFIG_HOME": "/userdata/system/configs",
            "LC_NUMERIC": "C",
        }
        configured = object_record(observed["configured_files"])
        assert configured["dvd_identity"] == "selected-disc-identity"
        assert "dvd_path" not in configured
        assert (
            object_record(observed["sdl_object"])["inventory_path"] == probe.stock.sdl3
        )
        assert (
            object_record(probe.result["profile"])["stock_controller_config_consumed"]
            is True
        )
    else:
        if fault == "pad-unopened":
            assert probe.xemu.xemu_consumption() is False
        else:
            with pytest.raises(ProbeError):
                probe.xemu.xemu_consumption()
        assert probe.result["native_device_consumption"] == {"status": "untested"}
        assert (
            object_record(probe.result["profile"])["stock_controller_config_consumed"]
            is False
        )
    assert "private" not in json.dumps(probe.result)
    assert probe.result["status"] == "failed"
    assert (files.config.read_bytes(), files.disc.read_bytes()) == before
    assert child.poll() is None


@pytest.mark.parametrize("fault", ["observed-guid"])
@pytest.mark.parametrize("port_matches", [False, True])
def test_xbox_port_must_match_observed_sdl_guid_not_only_environment_mapping(
    xbox_consumption_scenario: tuple[
        diagnostic_probe.EmulatorProbe, XboxConsumptionFiles, subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
    *,
    port_matches: bool,
) -> None:
    """Consume synthetic SDL metadata and cache it without claiming library proof."""
    probe, files, _child = xbox_consumption_scenario
    actual_guid = "11111111111111111111111111111111"
    if port_matches:
        write_xbox_settings(files.config, files.disc, "wrong-port")
    observations: list[int] = []

    def observe_gamepad(
        device: int, mapping: str, name: str, *, library_path: str
    ) -> dict[str, object]:
        assert library_path == probe.stock.sdl3
        assert device == os.makedev(13, 101)
        assert "start:b7" in mapping
        assert name == "Suite fixture"
        observations.append(device)
        return {
            "guid": actual_guid,
            "discovered_gamepads": 2,
            "matching_guid_gamepads": 1,
            "suite_device_matched": True,
        }

    patch_original_global(
        monkeypatch=monkeypatch, name="sdl3_gamepad", value=observe_gamepad
    )
    probe.xemu_topology = None
    if port_matches:
        assert probe.xemu.xemu_consumption()
        assert probe.xemu.xemu_consumption()
        evidence = object_record(probe.result["native_device_consumption"])
        assert evidence["generated_mapping"] == {"input.bindings.port1": actual_guid}
        assert object_record(evidence["consumer_topology"])["discovered_gamepads"] == 2
    else:
        with pytest.raises(ProbeError):
            probe.xemu.xemu_consumption()
        assert probe.result["native_device_consumption"] == {"status": "untested"}
        assert (
            object_record(probe.result["profile"])["stock_controller_config_consumed"]
            is False
        )
    assert observations == [os.makedev(13, 101)]
    assert "private" not in json.dumps(probe.result)
