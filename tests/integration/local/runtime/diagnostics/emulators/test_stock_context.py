"""Test stock context."""

import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
    object_record,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.emulators.media.models import (
    MediaSelection,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)

from .global_patches import patch_original_global


@pytest.mark.parametrize("persisted", [None, {"name": "stale", "keys": {"exit": 88}}])
def test_selected44_exit_context_uses_actual_live_state_not_optional_persistence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, persisted: object
) -> None:
    """A missing or stale persistence file cannot replace live stock bus state."""
    live: dict[str, object] = {"name": "retroarch", "keys": {"exit": [42, 1]}}
    response: dict[str, object] = {"context": live, "persisted_context": persisted}
    patch_original_global(
        monkeypatch=monkeypatch, name="native_request", value=lambda _request: response
    )
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path, image_selection=ImageSelection("44", "v3", "stock-labwc")
    )
    assert probe.input_route.stock_context() == live
    observation = object_record(probe.result["stock_context_observation"])
    assert observation["live"] == live
    assert observation["persisted"] == persisted
    response["context"] = None
    with pytest.raises(ProbeError, match="Native observation object malformed"):
        probe.input_route.stock_context()


@pytest.mark.parametrize("private_read_alias", [False, True])
def test_mrboom_receipt_matches_exact_launch_path_not_private_media_view(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    private_read_alias: bool,
) -> None:
    """Real child identities do not excuse a different callback argument spelling."""
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path,
        case="mrboom-mrboom",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    probe.selection = MediaSelection("mrboom", "mrboom/MrBoom.libretro", (), "owned")
    probe.result["display_protocol"] = "wayland"
    monkeypatch.setattr(probe, "permission", lambda: None)
    monkeypatch.setattr(probe.display, "native_windows", lambda **_kwargs: [])
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        probe.launcher = child
        probe.launcher_start = process_stat(child.pid)[1]
        exited = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(.1)"])
        start = process_stat(exited.pid)[1]
        assert exited.wait(timeout=2) == 0
        probe.emulator_identity = ProcessIdentity(exited.pid, start)
        receipt: dict[str, object] = {
            "event": "gameStop",
            "emulator": {"pid": exited.pid, "start": start},
            "launcher": {"pid": child.pid, "start": probe.launcher_start},
            "arguments": [
                "gameStop",
                "mrboom",
                "libretro",
                "mrboom",
                str(
                    (probe.roms_view if private_read_alias else Path("/userdata/roms"))
                    / probe.selection.entry
                ),
            ],
        }
        response: dict[str, object] = {
            "default_context_reset": True,
            "receipt": receipt,
        }
        patch_original_global(
            monkeypatch=monkeypatch,
            name="native_request",
            value=lambda _request: response,
        )
        if private_read_alias:
            with pytest.raises(
                ProbeError, match="does not belong to this exact launch"
            ):
                probe.chords.completion()
        else:
            completed = probe.chords.completion()
            assert completed.window_absent
            assert completed.default_context_reset
            assert completed.hook_receipt == receipt
    finally:
        child.terminate()
        child.wait(timeout=2)
