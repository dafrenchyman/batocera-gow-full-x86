"""Test duckstation identity."""

import os
import shutil
import subprocess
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
from batocera_gow.runtime.input.process_pins import (
    OwnedProcess,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)

from .consumption_observers import local_input_view
from .global_patches import patch_original_global


def test_duckstation_discovery_treats_same_name_zombie_as_departed(
    tmp_path: Path,
) -> None:
    """A retained short-lived metadata child must not abort the probe's scan."""
    command = shutil.which("true")
    assert command is not None
    executable = tmp_path / "duckstation-qt"
    shutil.copyfile(command, executable)
    executable.chmod(0o700)
    probe = diagnostic_probe.EmulatorProbe(tmp_path, case="psx-duckstation")
    # This is the copied system fixture, not a path from test input.
    with subprocess.Popen([executable]) as child:  # noqa: S603
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        process = Path(f"/proc/{child.pid}")
        assert (process / "comm").read_text().strip() == "duckstation-qt"
        with pytest.raises(ProcessLookupError):
            probe.processes.selected_process_candidate(process)


@pytest.mark.parametrize("release", ["43.1", "44"])
def test_duckstation_fixture_skips_bios_animation_only_for_native44(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, release: str
) -> None:
    """Only owned44 qualification state opts into the stock fast-boot setting."""
    configuration = tmp_path / "batocera.conf"
    configuration.write_text("operator.setting=preserved\n", encoding="utf-8")
    settings = tmp_path / "duckstation/settings.ini"
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path,
        case="psx-duckstation",
        image_selection=(
            ImageSelection("44", "v3", "stock-labwc")
            if release == "44"
            else ImageSelection("43.1", "generic", "xwayland-openbox")
        ),
    )
    patch_original_global(
        monkeypatch=monkeypatch,
        name="Path",
        value=local_input_view(
            {"/userdata/system/batocera.conf": configuration}, {}, tmp_path / "unused"
        ),
    )
    patch_original_global(
        monkeypatch=monkeypatch, name="DUCKSTATION_SETTINGS", value=settings
    )
    probe.duckstation.prepare_duckstation_renderer()
    actual = configuration.read_text(encoding="utf-8")
    assert actual.startswith("operator.setting=preserved\n")
    assert "psx.bezel=none\n" in actual
    assert ("psx.duckstation_PatchFastBoot=true\n" in actual) is (release == "44")


@pytest.mark.parametrize("generated", ["true", "false", "missing"])
def test_duckstation_renderer_records_actual_generated_fastboot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generated: str
) -> None:
    """A requested fixture setting cannot replace its actual generated value."""
    settings = tmp_path / "settings.ini"
    settings.write_text(
        "[GPU]\nRenderer=OpenGL\n[BIOS]\n"
        + ("" if generated == "missing" else "PatchFastBoot=" + generated + "\n"),
        encoding="utf-8",
    )
    patch_original_global(
        monkeypatch=monkeypatch, name="DUCKSTATION_SETTINGS", value=settings
    )
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path,
        case="psx-duckstation",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    actor = OwnedProcess(os.getpid())
    try:
        probe.emulator_identity = ProcessIdentity(actor.pid, actor.start)
        probe.emulator_fd = actor.fd
        probe.result["prerequisites"] = {"bios": {"status": "available"}}
        with settings.open("rb") as pinned_log:
            probe.duckstation_log_fd = pinned_log.fileno()
            if generated == "true":
                assert probe.duckstation_logs.duckstation_renderer() is True
                prerequisites = object_record(probe.result["prerequisites"])
                bios = object_record(prerequisites["bios"])
                assert bios["fast_boot"] is True
            else:
                with pytest.raises(ProbeError, match="fast-boot"):
                    probe.duckstation_logs.duckstation_renderer()
    finally:
        actor.close()
