"""Refuse invalid receiver entrypoint inputs before native allocation."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "failure",
    [
        "selection",
        "existing-report",
        "relative-results",
        "absent-results",
        "missing-image-selection",
        "invalid-image-selection",
        "malformed-image-selection",
        "unsafe-image-selection",
    ],
)
def test_probe_entrypoint_refuses_before_native_allocation_and_retains_failure(
    tmp_path: Path, failure: str
) -> None:
    """Exercise public main, real immutable metadata and exclusive retained refusals."""
    installed = tmp_path / "installed"
    installed.mkdir()
    selection = installed / "image-selection.json"
    selection.write_text(
        json.dumps(
            {
                "release": "43.1",
                "cpu_variant": "generic",
                "display_backend": "xwayland-openbox",
            }
        ),
        encoding="utf-8",
    )
    selection.chmod(0o644)
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GOW_INPUT_TRIAL_", "GOW_NATIVE_"))
    }
    environment["GOW_INPUT_TRIAL_RESULTS"] = str(tmp_path)
    report = tmp_path / "transport-probe.json"
    if failure == "selection":
        environment["GOW_INPUT_TRIAL_CASE"] = "not-a-supported-scenario"
        reason = "must name a supported receiver scenario"
    elif failure == "existing-report":
        report.write_bytes(b"operator evidence must survive")
        reason = "refusing to overwrite"
    elif failure == "relative-results":
        environment["GOW_INPUT_TRIAL_RESULTS"] = "relative-results"
        reason = "must be an absolute results directory"
    elif failure == "absent-results":
        del environment["GOW_INPUT_TRIAL_RESULTS"]
        reason = "must be an absolute results directory"
    elif failure == "missing-image-selection":
        selection.unlink()
        reason = "image-selection.json"
    elif failure == "invalid-image-selection":
        selection.write_text(
            json.dumps(
                {
                    "release": "44",
                    "cpu_variant": "generic",
                    "display_backend": "stock-labwc",
                }
            ),
            encoding="utf-8",
        )
        reason = "Unsupported packaged release/CPU/display selection"
    elif failure == "malformed-image-selection":
        selection.write_text("[]", encoding="utf-8")
        reason = "Invalid packaged image configuration"
    else:
        selection.chmod(0o666)
        reason = "Unsafe packaged image configuration"
    completed = subprocess.run(  # noqa: S603 - fixed installed fixture and owned temporary runtime
        [
            sys.executable,
            str(
                Path(__file__).parent.parent
                / "receiver/executable_fixtures"
                / "probe_entrypoint.py"
            ),
            str(installed),
        ],
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=5,
        check=False,
    )
    assert completed.returncode == 1
    assert "Traceback" not in completed.stderr
    if failure == "existing-report":
        assert report.read_bytes() == b"operator evidence must survive"
        assert "cannot publish transport diagnostic" in completed.stderr
        assert not report.with_name("transport-probe.json.partial").exists()
        return
    document = json.loads(
        report.read_text(encoding="utf-8") if report.exists() else completed.stderr
    )
    assert document["status"] == "failed"
    assert any(reason in error for error in document["errors"])
    if failure.endswith("image-selection"):
        assert report.is_file()
        assert report.stat().st_mode & 0o777 == 0o600
    assert document["cases"] == []
    assert document["cleanup"] == {"status": "passed", "errors": []}
    assert document["not_run_cases"] == [
        "stock_combo_exit_held_and_pointer_reset",
        "stock_context_pointer_button",
        "context_switch_without_shortcut_leakage",
        "held_graceful_source_removal_and_recreation",
        "stock_command_once_per_stock_release",
    ]
