"""Exercise the public probe's external stock-tool boundary in isolation."""

import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Callable, Generator
from contextlib import ExitStack, closing
from pathlib import Path, PosixPath
from typing import TYPE_CHECKING, Protocol, Self, override, runtime_checkable
from unittest.mock import MagicMock, patch

from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.selection import ImageSelection

if TYPE_CHECKING:
    from tests.integration.local.runtime.diagnostics.emulators.global_patches import (
        PatchOperation,
    )


@runtime_checkable
class PatchFixture(Protocol):
    """Type the adjacent fixture module used by isolated executable consumers."""

    patched_original_global: "PatchOperation"
    set_original_global: Callable[[str, object], None]


patch_spec = importlib.util.spec_from_file_location(
    "emulator_global_patches", Path(__file__).parents[1] / "global_patches.py"
)
if patch_spec is None or patch_spec.loader is None:
    message = "Owned emulator global-patch fixture is unavailable"
    raise ImportError(message)


def _checked_patch_fixture(module: object) -> PatchFixture:
    """Admit the executed module through its actual structural namespace."""
    if not isinstance(module, PatchFixture):
        message = "Owned executable fixture contract is unavailable"
        raise TypeError(message)
    return module


patch_fixture_module = importlib.util.module_from_spec(patch_spec)
patch_spec.loader.exec_module(patch_fixture_module)
patch_fixture = _checked_patch_fixture(patch_fixture_module)


@runtime_checkable
class DisplayFixture(Protocol):
    """Type the directly loaded adjacent fixture's external display boundaries."""

    buffered_stock_output: Callable[
        [ExitStack, Path, str], tuple[subprocess.Popen[bytes], PrivateOutput]
    ]
    observe_legacy_display: Callable[
        [EmulatorProbe, subprocess.Popen[bytes], PrivateOutput, str], dict[str, object]
    ]
    x11_boundaries: Callable[
        [ExitStack, EmulatorProbe, ProcessIdentity, Path, str],
        tuple[MagicMock, MagicMock],
    ]


display_spec = importlib.util.spec_from_file_location(
    "mrboom_display", Path(__file__).with_name("mrboom_display.py")
)
if display_spec is None or display_spec.loader is None:
    message = "Owned MrBoom display fixture is unavailable"
    raise ImportError(message)


def _checked_display_fixture(module: object) -> DisplayFixture:
    """Admit the executed module through its actual structural namespace."""
    if not isinstance(module, DisplayFixture):
        message = "Owned executable fixture contract is unavailable"
        raise TypeError(message)
    return module


display_fixture_module = importlib.util.module_from_spec(display_spec)
display_spec.loader.exec_module(display_fixture_module)
display_fixture = _checked_display_fixture(display_fixture_module)


def observe_wayland(directory: Path, fault: str) -> dict[str, object]:
    """Retain earlier readiness but never forgive a later external-tool failure."""
    probe = EmulatorProbe(directory, case="mrboom-mrboom")
    replies = [
        subprocess.CompletedProcess(
            [], 0, "com.libretro.RetroArch: RetroArch 1.22.2 - Mr.Boom 5.6\n", ""
        ),
        subprocess.CompletedProcess([], 0, "", ""),
    ]
    if fault == "tool-error":
        replies[1] = subprocess.CompletedProcess([], 1, "", "unavailable")
    elif fault == "unexpected-application":
        replies[1] = subprocess.CompletedProcess([], 0, "other: Mr.Boom\n", "")
    elif fault == "stderr-on-success":
        replies[1] = subprocess.CompletedProcess([], 0, "", "incomplete query")
    observed: dict[str, object] = {"initial_ready": False, "failed": False}
    with patch("subprocess.run", side_effect=replies):
        observed["initial_ready"] = len(probe.display.native_windows(active=True)) == 1
        try:
            observed["window_absent"] = not probe.display.native_windows(active=False)
        except ProbeError:
            observed["failed"] = True
    return observed


def observe_x11(directory: Path, fault: str) -> dict[str, object]:
    """Lose the current window while the original pinned process remains alive."""
    legacy = fault.startswith("legacy-")
    probe = EmulatorProbe(
        directory=directory,
        case="mrboom-mrboom",
        image_selection=(
            ImageSelection("43.1", "generic", "xwayland-openbox")
            if legacy
            else ImageSelection("44", "v3", "stock-labwc")
        ),
        mrboom_display="x11",
    )
    observed: dict[str, object] = {"initial_ready": False, "failed": False}
    with ExitStack() as patches, closing(OwnedProcess(os.getpid())) as process:
        pinned = ProcessIdentity(process.pid, process.start)
        probe.emulator_identity = pinned
        current, cardinal = display_fixture.x11_boundaries(
            patches, probe, pinned, directory, fault
        )
        if legacy:
            child, output = display_fixture.buffered_stock_output(
                patches, directory, fault
            )
            probe.launcher_output = output
            return display_fixture.observe_legacy_display(probe, child, output, fault)
        live_output = patches.enter_context(
            patch_fixture.patched_original_global(
                "PrivateOutput", autospec=PrivateOutput
            )
        ).return_value
        live_output.snapshot_available.return_value = (
            b"" if fault == "x11-buffered" else b'[GL] Found GL context: "gl_sdl"\n',
            {},
        )
        probe.launcher_output = live_output
        observed["initial_ready"] = probe.display.native_display(pinned) == pinned.pid
        if fault == "x11-buffered":
            return observed
        observed["initial_window_absent"] = probe.chords.completion().window_absent
        current.return_value = None
        cardinal.return_value = None
        observed["fresh_ready"] = probe.display.native_display(pinned) == pinned.pid
        display = probe.result["backend_display"]
        assert isinstance(display, dict)
        observed["current_window"] = display["window"]
        observed["process_still_live"] = process.valid()
        try:
            completion = probe.chords.completion()
            observed["window_absent"] = completion.window_absent
            observed["default_context_reset"] = completion.default_context_reset
            observed["queried_original_window"] = cardinal.call_args.args[0]
            if fault == "x11-query-error":
                current.side_effect = DiagnosticError("Later X11 observer failed")
                probe.display.native_display(pinned)
            elif fault == "x11-completion-error":
                cardinal.side_effect = DiagnosticError("Later X11 observer failed")
                probe.chords.completion()
        except (ProbeError, DiagnosticError):
            observed["failed"] = True
    return observed


def observe_completion_race(directory: Path, fault: str) -> dict[str, object]:
    """Model a proc entry disappearing between exact executable and start reads."""
    probe = EmulatorProbe(
        directory=directory,
        case="mrboom-mrboom",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    pinned = ProcessIdentity(os.getpid(), 1234)
    probe.emulator_identity = pinned
    probe.original_x11_window = 700
    probe.result["display_protocol"] = "x11"
    observed: dict[str, object] = {"failed": False, "stat_read": False}

    class ProcPath(PosixPath):
        @override
        def iterdir(self) -> Generator[Self, None, None]:
            yield self / str(pinned.pid + (fault == "x11-proc-replacement"))

        @override
        def resolve(self, strict: bool = False) -> Self:
            del strict
            assert self.name == "exe"
            return type(self)("/usr/bin/retroarch")

    def process_start(_pid: int) -> tuple[int, int]:
        observed["stat_read"] = True
        if fault == "x11-proc-vanished":
            raise FileNotFoundError
        if fault == "x11-proc-lookup":
            raise ProcessLookupError
        if fault == "x11-proc-denied":
            raise PermissionError
        return 1, pinned.start + 1

    with ExitStack() as patches:
        patches.enter_context(patch.object(Desktop, "__init__", return_value=None))
        probe.desktop = Desktop()
        patches.enter_context(patch.object(Desktop, "cardinal", return_value=None))
        patches.enter_context(patch_fixture.patched_original_global("input_permitted"))
        patches.enter_context(
            patch_fixture.patched_original_global(
                "native_request", return_value={"default_context_reset": False}
            )
        )
        patches.enter_context(patch_fixture.patched_original_global("Path", ProcPath))
        patches.enter_context(
            patch_fixture.patched_original_global("process_stat", process_start)
        )
        try:
            observed["window_absent"] = probe.chords.completion().window_absent
        except (ProbeError, DiagnosticError, OSError):
            observed["failed"] = True
    return observed


def main() -> None:
    """Publish the before/after outcome through an isolated public probe seam."""
    directory, fault = Path(sys.argv[1]), sys.argv[2]
    observed = (
        observe_completion_race(directory, fault)
        if fault.startswith("x11-proc-")
        else observe_x11(directory, fault)
        if fault.startswith(("x11-", "legacy-"))
        else observe_wayland(directory, fault)
    )
    sys.stdout.write(json.dumps(observed) + "\n")


if __name__ == "__main__":
    main()
