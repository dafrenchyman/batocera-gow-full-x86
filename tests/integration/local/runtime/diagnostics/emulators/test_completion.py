"""Test completion."""

import json
import select
import subprocess
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators.lifecycle.mrboom import MrBoomCompletion
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
    object_record,
)
from batocera_gow.runtime.emulators.media.catalog import (
    emulator_case,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)
from batocera_gow.runtime.stock_contract import (
    StockContract,
)

from .global_patches import patch_original_global


@pytest.mark.parametrize("pending", ["window", "emulator", "launcher", "none"])
def test_legacy_completion_checks_live_default_only_after_original_return(
    legacy_completion_processes: tuple[
        diagnostic_probe.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
    pending: str,
) -> None:
    """A post-return check cannot wake or complete either original process."""
    probe, game, launcher = legacy_completion_processes
    checks: list[bool] = []
    if pending != "emulator":
        game.terminate()
        game.wait(timeout=2)
    if pending != "launcher":
        (probe.directory / "launcher-return").touch()
        assert launcher.wait(timeout=2) == 0
    if pending == "window":
        assert probe.desktop is not None
        monkeypatch.setattr(probe.desktop, "cardinal", lambda *_args: game.pid)

    def check() -> dict[str, object]:
        assert game.poll() is not None
        assert probe.active_launcher().poll() == 0
        checks.append(True)
        return {"status": "passed", "kind": "live default-context check"}

    monkeypatch.setattr(probe.legacy_default, "legacy_live_default_check", check)
    result = probe.chords.completion()
    assert result.window_absent is (pending != "window")
    assert result.default_context_reset is (pending == "none")
    assert result.hook_receipt is None
    assert checks == ([True] if pending == "none" else [])


def test_legacy_xenia_completion_does_not_require_or_fabricate_native_callback(
    legacy_completion_processes: tuple[
        diagnostic_probe.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A synchronous original stock return has no independently dispatched hook."""
    probe, game, launcher = legacy_completion_processes
    game.terminate()
    game.wait(timeout=2)
    (probe.directory / "launcher-return").touch()
    assert launcher.wait(timeout=2) == 0
    monkeypatch.setattr(
        probe.legacy_default,
        "legacy_live_default_check",
        lambda: {"status": "passed", "kind": "live default-context check"},
    )
    completed = probe.chords.stock_completion_receipt()
    assert completed["autonomous_launcher_exit"] is True
    assert completed["hook_receipt"] is None
    assert completed["window_absent"] is True
    assert completed["default_context_reset"] is True


def test_native_completion_still_refuses_missing_independent_callback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default reset alone cannot replace44's actual callback."""
    probe = diagnostic_probe.EmulatorProbe(
        directory=tmp_path,
        case="xbox360-xenia-canary",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    monkeypatch.setattr(
        probe.chords,
        "completion",
        lambda: MrBoomCompletion(
            window_absent=True,
            default_context_reset=True,
            hook_receipt=None,
        ),
    )
    with pytest.raises(ProbeError):
        probe.chords.stock_completion_receipt()


@pytest.mark.parametrize(
    "outcome",
    ["complete", "partial", "invalid", "error", "after-lost", "no-pin", "native"],
)
def test_legacy_xenia_failure_capture_is_diagnostic_before_owned_stop(
    legacy_completion_processes: tuple[
        diagnostic_probe.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    """Capture under the original live pin, preserving failure through teardown."""
    probe, game, _launcher = legacy_completion_processes
    probe.case = emulator_case("xbox360-xenia-canary")
    if outcome == "native":
        probe.stock = StockContract(ImageSelection("44", "v3", "stock-labwc"))
    if outcome == "no-pin":
        probe.original_x11_window = None
    probe.result.update(status="failed", errors=["original transition failure"])
    events: list[str] = []
    root: dict[str, object] = {
        "path": "emulator-failure.png",
        "width": 1280,
        "height": 720,
    }
    diagnostic: dict[str, object] = {
        "status": "complete" if outcome == "after-lost" else outcome,
        "stage": "complete" if outcome == "complete" else "selected",
        "captures": {"root": root} if outcome != "invalid" else {},
    }

    def capture(
        path: Path,
        timeout: float = 10,
        *,
        selected: tuple[int, int, int] | None = None,
        **_bootstrap: object,
    ) -> dict[str, object]:
        assert path.parent == probe.directory
        assert probe.emulator_fd is not None
        assert not select.select([probe.emulator_fd], [], [], 0)[0]
        assert selected == (
            None
            if outcome in ("no-pin", "native")
            else (game.pid, process_stat(game.pid)[1], 77)
        )
        assert timeout == 10
        events.append("capture")
        if outcome == "error":
            msg = "private detail must not escape"
            raise RuntimeError(msg)
        if outcome == "after-lost":
            game.terminate()
            game.wait(timeout=2)
        if outcome == "native":
            return root
        return diagnostic

    patch_original_global(
        monkeypatch=monkeypatch, name="capture_checkpoint", value=capture
    )
    if outcome == "native":
        monkeypatch.setattr(probe.capture, "capture_image", capture)
    monkeypatch.setattr(probe.display, "legacy_xenia_window", lambda: {"window": 77})
    monkeypatch.setattr(probe.chords, "release_input", lambda: events.append("release"))
    monkeypatch.setattr(probe.publication, "retain_launcher_output", lambda: None)
    monkeypatch.setattr(
        probe.cleanup, "stop_owned_processes", lambda _errors: events.append("stop")
    )
    monkeypatch.setattr(probe.cleanup, "close_process_observers", lambda _errors: None)
    monkeypatch.setattr(probe.cleanup, "close_native_input", lambda _errors: None)
    monkeypatch.setattr(probe.cleanup, "record_final_integrity", lambda _errors: None)
    assert probe.desktop is not None
    monkeypatch.setattr(probe.desktop, "close", lambda: None)
    probe.close()
    assert events == ["release", "capture", "stop"]
    assert probe.result["status"] == "failed"
    assert probe.result["errors"] == ["original transition failure"]
    if outcome == "native":
        assert "failure_capture_pair" not in probe.result
        assert not (probe.directory / "xenia-failure-captures.json").exists()
        return
    retained = object_record(probe.result["failure_capture_pair"])
    assert retained["status"] == (
        "invalid"
        if outcome in ("error", "no-pin")
        else "partial"
        if outcome == "after-lost"
        else outcome
    )
    assert "private detail" not in json.dumps(retained)
    sidecar = probe.directory / "xenia-failure-captures.json"
    assert json.loads(sidecar.read_text()) == retained
    assert sidecar.stat().st_mode & 0o777 == 0o600
