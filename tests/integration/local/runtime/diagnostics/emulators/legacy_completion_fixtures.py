"""Legacy completion fixtures."""

import os
import subprocess
import sys
from collections.abc import (
    Iterator,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.display.x11 import (
    Desktop,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)

from .global_patches import patch_original_global
from .resources import HELPERS


@pytest.fixture
def legacy_completion_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[
    tuple[
        diagnostic_probe.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ]
]:
    """Pin real original process lifetimes, borrowing only the X11 boundary."""
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path, case="mrboom-mrboom", mrboom_display="x11"
    )
    program = str(HELPERS / "legacy_completion_process.py")
    game = subprocess.Popen(  # noqa: S603 - Maintained inert original lifetime fixture.
        [sys.executable, "-I", program, "game"]
    )
    launcher = subprocess.Popen(  # noqa: S603 - Maintained fixture and owned return path.
        [
            sys.executable,
            "-I",
            program,
            "launcher",
            str(tmp_path / "launcher-return"),
        ]
    )
    try:
        probe.launcher = launcher
        probe.launcher_start = process_stat(launcher.pid)[1]
        probe.emulator_identity = ProcessIdentity(game.pid, process_stat(game.pid)[1])
        probe.emulator_fd = os.pidfd_open(game.pid)
        probe.desktop = object.__new__(Desktop)
        probe.original_x11_window = 77
        probe.result["display_protocol"] = "x11"
        probe.legacy_default_context = {
            "name": "emulationstation",
            "keys": {"menu": 57, "exit": 1, "files": 59},
        }
        probe.legacy_context_reader = lambda: probe.legacy_default_context
        patch_original_global(
            monkeypatch=monkeypatch, name="LEGACY_CONTEXT", value=tmp_path / "context"
        )
        monkeypatch.setattr(probe, "permission", lambda: None)
        monkeypatch.setattr(probe.chords, "require_original_emulator", lambda: None)
        monkeypatch.setattr(probe.desktop, "cardinal", lambda *_args: None)

        def no_native_request(_request: dict[str, object]) -> dict[str, object]:
            message = "43 cannot use a44 dispatched hook or native stock-state receipt"
            raise AssertionError(message)

        patch_original_global(
            monkeypatch=monkeypatch, name="native_request", value=no_native_request
        )
        yield probe, game, launcher
    finally:
        for child in (game, launcher):
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=2)
        if probe.emulator_fd is not None:
            os.close(probe.emulator_fd)
