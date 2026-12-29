"""Test consumption."""

import json
import subprocess

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
    object_record,
)

from .consumption_files import ConsumptionFiles
from .consumption_fixtures import assert_consumption_evidence


@pytest.mark.parametrize(
    ("backend", "fault"),
    [
        ("libretro", fault)
        for fault in (
            "none",
            "pad-unopened",
            "final-unopened",
            "not-keyboard",
            "wrong-driver",
            "wrong-button",
            "wrong-hat",
            "wrong-axis",
            "wrong-player",
            "wrong-exit",
            "no-evmapy",
        )
    ]
    + [
        ("duckstation", fault)
        for fault in (
            "none",
            "pad-unopened",
            "wrong-driver",
            "wrong-button",
            "wrong-hat",
            "wrong-axis",
            "wrong-player",
            "wrong-exit",
            "no-evmapy",
            "wrong-firmware",
            "wrong-environment",
            "no-mapping",
            "duplicate-mapping",
            "wrong-name",
            "multiple-joysticks",
        )
    ],
)
def test_consumption_requires_opened_devices_generated_mapping_and_exit_context(
    consumption_scenario: tuple[
        diagnostic_probe.EmulatorProbe, ConsumptionFiles, subprocess.Popen[bytes]
    ],
    backend: str,
    fault: str,
) -> None:
    """Require opened devices, generated bindings and matching stock shortcuts."""
    probe, files, child = consumption_scenario
    original_config = files.retroarch.read_bytes()
    if fault == "none":
        assert probe.input_route.native_consumption()
        assert_consumption_evidence(probe, child, backend)
    else:
        if fault in ("pad-unopened", "final-unopened"):
            assert probe.input_route.native_consumption() is False
        else:
            with pytest.raises(ProbeError):
                probe.input_route.native_consumption()
        assert probe.result["native_device_consumption"] == {"status": "untested"}
        assert (
            object_record(probe.result["profile"])["stock_controller_config_consumed"]
            is False
        )
    assert probe.result["status"] == "failed"
    assert "private" not in json.dumps(probe.result)
    assert files.retroarch.read_bytes() == original_config
    assert child.poll() is None
