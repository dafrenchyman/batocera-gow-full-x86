"""Borrowed X11 timing and owned buffered-output fixture boundaries."""

import importlib.util
import os
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import ExitStack
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable
from unittest.mock import MagicMock, patch

from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.session_timing import TimingInspection
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.output import PrivateOutput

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
        patch_fixture.patched_original_global(
            "load_producer_mode",
            return_value=ProducerMode(width=1280, height=720, refresh=60),
        )
    )
    patches.enter_context(
        patch_fixture.patched_original_global(
            "inspect_retroarch_timing",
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
    patches.enter_context(patch_fixture.patched_original_global("input_permitted"))
    patches.enter_context(
        patch_fixture.patched_original_global(
            "native_request", return_value={"default_context_reset": False}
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
            probe.display.native_display(pinned)
        except ProbeError as error:
            observed["failed"] = True
            observed["error"] = str(error)
        observed["session_timing"] = probe.result.get("session_timing")
        assert child.stdin is not None
        child.stdin.close()
        assert child.wait(timeout=5) == 0
        return observed
    observed["initial_ready"] = probe.display.native_display(pinned) == pinned.pid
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
        probe.display.complete_legacy_mrboom_display(transition)
    except ProbeError:
        observed["failed"] = True
    observed["completed_display"] = transition["stock_launch_display"]
    return observed
