"""Test mrboom display."""

import json
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .media_resources import HELPERS


@pytest.mark.parametrize(
    "fault",
    ["none", "tool-error", "unexpected-application", "stderr-on-success"],
)
def test_mrboom_window_observer_cannot_reuse_earlier_readiness(
    tmp_path: Path, fault: str
) -> None:
    """Required stock-tool failures after title readiness must remain failures."""
    completed = subprocess.run(  # noqa: S603 - fixed isolated helper, owned directory.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_mrboom_toplevel.py"),
            str(tmp_path),
            fault,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    observed = record(json.loads(completed.stdout))
    assert observed["initial_ready"] is True
    assert observed["failed"] is (fault != "none")
    if fault == "none":
        assert observed["window_absent"] is True
    else:
        assert "window_absent" not in observed


@pytest.mark.parametrize(
    "fault", ["x11-window-before-process", "x11-query-error", "x11-completion-error"]
)
def test_mrboom_original_x11_window_survives_fresh_absence(
    tmp_path: Path, fault: str
) -> None:
    """Window loss clears readiness, not the original identity or later errors."""
    completed = subprocess.run(  # noqa: S603 - fixed isolated helper, owned directory.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_mrboom_toplevel.py"),
            str(tmp_path),
            fault,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    observed = record(json.loads(completed.stdout))
    assert observed["initial_ready"] is True
    assert observed["initial_window_absent"] is False
    assert observed["process_still_live"] is True
    assert observed["fresh_ready"] is False
    assert observed["current_window"] is None
    assert observed["window_absent"] is True
    assert observed["queried_original_window"] == 700
    assert observed["default_context_reset"] is False
    assert observed["failed"] is (fault != "x11-window-before-process")


@pytest.mark.parametrize(
    "fault",
    [
        "legacy-buffered",
        "legacy-gl-only",
        "legacy-conflicting",
        "legacy-unsupported",
        "legacy-wrong-context",
        "legacy-missing-context",
        "legacy-forced",
        "legacy-live-window",
        "legacy-timing-refusal",
        "x11-buffered",
    ],
)
def test_mrboom_readiness_uses_release_specific_output_order(
    tmp_path: Path, fault: str
) -> None:
    """Legacy stock buffers child logs; native44 must retain its live log guard."""
    completed = subprocess.run(  # noqa: S603 - fixed checked public probe helper.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_mrboom_toplevel.py"),
            str(tmp_path),
            fault,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    observed = record(json.loads(completed.stdout))
    assert observed["initial_ready"] is (
        fault.startswith("legacy-") and fault != "legacy-timing-refusal"
    )
    if fault == "legacy-timing-refusal":
        assert observed["failed"] is True
        assert (
            observed["error"]
            == "Selected MrBoom refresh differs from its fresh producer"
        )
        timing = record(observed["session_timing"])
        assert record(timing["producer"])["refresh"] == 60
        inspection = record(timing["inspection"])
        assert inspection["configured_refresh"] == "59"
        assert inspection["agrees"] is False
    elif fault.startswith("legacy-"):
        assert observed["live_context_not_claimed"] is True
        assert observed["live_output_absent"] is True
        assert observed["failed"] is (
            fault not in ("legacy-buffered", "legacy-gl-only")
        )
        display = record(observed["completed_display"])
        if fault in ("legacy-buffered", "legacy-gl-only"):
            assert display["observed_gl_context"] == "gl_sdl"
            assert display["gl_context_observation"] == "after-original-launcher-exit"
        else:
            assert display.get("observed_gl_context") is None


@pytest.mark.parametrize(
    "fault",
    [
        "x11-proc-vanished",
        "x11-proc-lookup",
        "x11-proc-denied",
        "x11-proc-reused",
        "x11-proc-replacement",
    ],
)
def test_mrboom_exit_process_scan_accepts_only_expected_disappearance(
    tmp_path: Path,
    fault: str,
) -> None:
    """A vanish race is expected; denied observations and live replacements fail."""
    completed = subprocess.run(  # noqa: S603 - checked fixed helper and owned path.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_mrboom_toplevel.py"),
            str(tmp_path),
            fault,
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    observed = record(json.loads(completed.stdout))
    assert observed["failed"] is (fault not in ("x11-proc-vanished", "x11-proc-lookup"))
    if observed["failed"] is False:
        assert observed["stat_read"] is True
        assert observed["window_absent"] is True
