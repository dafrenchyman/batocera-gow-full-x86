"""Exercise the public probe's external stock-tool boundary in isolation."""

import json
import os
import subprocess
import sys
import time
from collections.abc import Generator
from contextlib import ExitStack, closing
from decimal import Decimal
from pathlib import Path, PosixPath
from typing import Self, override
from unittest.mock import MagicMock, patch

from batocera_gow.runtime.diagnostics.emulator_probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.transport_probe import ProbeError
from batocera_gow.runtime.emulator_lifecycle import PrivateOutput, ProcessIdentity
from batocera_gow.runtime.input_transport import OwnedProcess
from batocera_gow.runtime.native_diagnostics import Desktop, DiagnosticError
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session_timing import TimingInspection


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
        observed["initial_ready"] = len(probe.native_windows(active=True)) == 1
        try:
            observed["window_absent"] = not probe.native_windows(active=False)
        except ProbeError:
            observed["failed"] = True
    return observed


def x11_boundaries(
    patches: ExitStack,
    probe: EmulatorProbe,
    pinned: ProcessIdentity,
    directory: Path,
    fault: str,
) -> tuple[MagicMock, MagicMock]:
    """Model only the original display, producer and selected timing boundary."""
    patches.enter_context(patch.object(Desktop, "__init__", return_value=None))
    probe.desktop = Desktop()
    current = patches.enter_context(patch.object(Desktop, "menu_window"))
    title = patches.enter_context(patch.object(Desktop, "property_value"))
    cardinal = patches.enter_context(patch.object(Desktop, "cardinal"))
    current.return_value = {
        "window": 700,
        "pid": pinned.pid,
        "start": pinned.start,
        "active": True,
        "listener": {"authentication": "SO_PEERCRED-owned-compositor-listener"},
    }

    def property_value(_window: int, name: str, *, length: int = 1) -> bytes | None:
        """Model Xlib's complete-property bound, not an unlimited text reply."""
        assert name == "_NET_WM_NAME"
        value = b"RetroArch"
        return value if len(value) <= length * 4 else None

    title.side_effect = property_value
    cardinal.return_value = pinned.pid
    patches.enter_context(
        patch(
            "batocera_gow.runtime.diagnostics.emulator_probe.load_producer_mode",
            return_value=ProducerMode(width=1280, height=720, refresh=60),
        )
    )
    patches.enter_context(
        patch(
            "batocera_gow.runtime.diagnostics.emulator_probe.inspect_retroarch_timing",
            return_value=TimingInspection(
                producer_refresh=60,
                generated_config_selected=True,
                config_files=(),
                configured_refresh=(
                    Decimal(59) if fault == "legacy-timing-refusal" else Decimal(60)
                ),
                refresh_source=None,
                problems=(),
            ),
        )
    )
    patches.enter_context(patch.object(Desktop, "dimensions", return_value=(1280, 720)))
    patches.enter_context(
        patch.dict(
            os.environ,
            {
                "GOW_SESSION_MODE_FILE": str(directory / "mode.json"),
                "GAMESCOPE_WIDTH": "1280",
                "GAMESCOPE_HEIGHT": "720",
                "GAMESCOPE_REFRESH": "60",
            },
        )
    )
    patches.enter_context(
        patch("batocera_gow.runtime.diagnostics.emulator_probe.input_permitted")
    )
    patches.enter_context(
        patch(
            "batocera_gow.runtime.diagnostics.emulator_probe.native_request",
            return_value={"default_context_reset": False},
        )
    )
    return current, cardinal


def buffered_stock_output(
    patches: ExitStack, directory: Path, fault: str
) -> tuple[subprocess.Popen[bytes], PrivateOutput]:
    """Own a real stock-order child and its private output sink."""
    ready = directory / "child-ready"
    context = (
        "missing"
        if fault == "legacy-missing-context"
        else "wayland"
        if fault == "legacy-wrong-context"
        else "gl-only"
        if fault == "legacy-gl-only"
        else "conflicting"
        if fault == "legacy-conflicting"
        else "unsupported"
        if fault == "legacy-unsupported"
        else "gl_sdl"
    )
    child = patches.enter_context(
        subprocess.Popen(  # noqa: S603 - Checked owned pipe fixture and current Python.
            [
                sys.executable,
                "-I",
                str(Path(__file__).with_name("buffered_mrboom_launcher.py")),
                "launcher",
                context,
                str(ready),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    )
    assert child.stdin is not None
    assert child.stdout is not None
    patches.callback(child.stdin.close)
    deadline = time.monotonic() + 3
    while not ready.exists():
        assert child.poll() is None
        assert time.monotonic() < deadline
        time.sleep(0.01)
    output = PrivateOutput(child.stdout)
    patches.callback(output.close)
    return child, output


def observe_legacy_display(
    probe: EmulatorProbe,
    child: subprocess.Popen[bytes],
    output: PrivateOutput,
    fault: str,
) -> dict[str, object]:
    """Observe unchanged public legacy timing and post-return output assertions."""
    observed: dict[str, object] = {"initial_ready": False, "failed": False}
    pinned = probe.pinned_emulator()
    if fault == "legacy-timing-refusal":
        try:
            probe.native_display(pinned)
        except ProbeError as error:
            observed["failed"] = True
            observed["error"] = str(error)
        observed["session_timing"] = probe.result.get("session_timing")
        assert child.stdin is not None
        child.stdin.close()
        assert child.wait(timeout=5) == 0
        return observed
    observed["initial_ready"] = probe.native_display(pinned) == pinned.pid
    display = probe.result.get("backend_display", {})
    assert isinstance(display, dict)
    observed["live_context_not_claimed"] = display.get("observed_gl_context") is None
    assert child.stdin is not None
    observed["live_output_absent"] = output.snapshot_available()[0] == b""
    child.stdin.close()
    assert child.wait(timeout=5) == 0
    probe.launcher = child
    transition: dict[str, object] = {
        "same_emulator_exited": True,
        "launcher_code": 0,
        "forced_teardown": False,
        "interaction": {"window_absent": True},
        "stock_launch_display": dict(display),
    }
    if fault == "legacy-forced":
        probe.forced = True
    elif fault == "legacy-live-window":
        transition["interaction"] = {"window_absent": False}
    try:
        probe.complete_legacy_mrboom_display(transition)
    except ProbeError:
        observed["failed"] = True
    observed["completed_display"] = transition["stock_launch_display"]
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
        current, cardinal = x11_boundaries(patches, probe, pinned, directory, fault)
        if legacy:
            child, output = buffered_stock_output(patches, directory, fault)
            probe.launcher_output = output
            return observe_legacy_display(probe, child, output, fault)
        live_output = patches.enter_context(
            patch(
                "batocera_gow.runtime.diagnostics.emulator_probe.PrivateOutput",
                autospec=PrivateOutput,
            )
        ).return_value
        live_output.snapshot_available.return_value = (
            b"" if fault == "x11-buffered" else b'[GL] Found GL context: "gl_sdl"\n',
            {},
        )
        probe.launcher_output = live_output
        observed["initial_ready"] = probe.native_display(pinned) == pinned.pid
        if fault == "x11-buffered":
            return observed
        observed["initial_window_absent"] = probe.completion().window_absent
        current.return_value = None
        cardinal.return_value = None
        observed["fresh_ready"] = probe.native_display(pinned) == pinned.pid
        display = probe.result["backend_display"]
        assert isinstance(display, dict)
        observed["current_window"] = display["window"]
        observed["process_still_live"] = process.valid()
        try:
            completion = probe.completion()
            observed["window_absent"] = completion.window_absent
            observed["default_context_reset"] = completion.default_context_reset
            observed["queried_original_window"] = cardinal.call_args.args[0]
            if fault == "x11-query-error":
                current.side_effect = DiagnosticError("Later X11 observer failed")
                probe.native_display(pinned)
            elif fault == "x11-completion-error":
                cardinal.side_effect = DiagnosticError("Later X11 observer failed")
                probe.completion()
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
        patches.enter_context(
            patch("batocera_gow.runtime.diagnostics.emulator_probe.input_permitted")
        )
        patches.enter_context(
            patch(
                "batocera_gow.runtime.diagnostics.emulator_probe.native_request",
                return_value={"default_context_reset": False},
            )
        )
        patches.enter_context(
            patch("batocera_gow.runtime.diagnostics.emulator_probe.Path", ProcPath)
        )
        patches.enter_context(
            patch(
                "batocera_gow.runtime.diagnostics.emulator_probe.process_stat",
                process_start,
            )
        )
        try:
            observed["window_absent"] = probe.completion().window_absent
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
