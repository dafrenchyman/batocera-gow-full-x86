"""Actual failure-capture child retains private bootstrap evidence."""

import base64
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.diagnostics.frontend import capture as frontend_capture
from batocera_gow.runtime.diagnostics.frontend import legacy as frontend_legacy
from batocera_gow.runtime.diagnostics.input.inspection import (
    legacy as inspection_legacy,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    native as inspection_native,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    shortcut as inspection_shortcut,
)
from batocera_gow.runtime.input.process_pins import process_stat

from .fixtures import LOG


def test_existing_capture_child_retains_bootstrap_when_display_is_unavailable(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same bounded child retains setup evidence even before a Canary exists."""
    launcher, child = bootstrap_tree
    root = Path(__file__).resolve().parents[7]
    monkeypatch.setattr(frontend_capture, "RUNTIME_ROOT", root / "build-assets/runtime")
    monkeypatch.setattr(frontend_legacy, "RUNTIME_ROOT", root / "build-assets/runtime")
    monkeypatch.setattr(
        inspection_legacy,
        "RUNTIME_ROOT",
        root / "build-assets/runtime",
    )
    monkeypatch.setattr(
        inspection_native,
        "RUNTIME_ROOT",
        root / "build-assets/runtime",
    )
    monkeypatch.setattr(
        inspection_shortcut,
        "RUNTIME_ROOT",
        root / "build-assets/runtime",
    )
    monkeypatch.setenv("DISPLAY", ":65530")
    monkeypatch.setenv("PYTHONPATH", str(root / "src"))
    result = frontend_capture.capture_checkpoint(
        path=tmp_path / "emulator-failure.png",
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
    )
    assert result["status"] == "invalid"
    assert result["captures"] == {}
    assert result["error"]
    bootstrap = record(result["bootstrap"])
    assert bootstrap["tree_status"] == "complete"
    assert {record(row)["pid"] for row in sequence(bootstrap["actors"])} == {
        launcher.pid,
        child,
    }
    assert "private-" not in json.dumps(result)
    assert not (tmp_path / "emulator-failure.png").exists()


def test_real_failure_capture_child_separates_private_log_from_public_response(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
) -> None:
    """The production capture consumer retains bytes even with no live display."""
    launcher, _child = bootstrap_tree
    root = Path(__file__).resolve().parents[7]
    log = tmp_path / LOG
    payload = b"private-title.iso\n!> unknown private GPU failure\n"
    log.write_bytes(payload)
    completed = subprocess.run(  # noqa: S603 - Owned interpreter and fixed fixture source.
        [
            sys.executable,
            "-m",
            "tests.integration.local.runtime.diagnostics.emulators.xenia.executable_fixtures.capture_failure",
            str(tmp_path),
            "capture-failure",
            str(tmp_path / "emulator-failure.png"),
            "0",
            "0",
            "0",
            str(launcher.pid),
            str(process_stat(launcher.pid)[1]),
        ],
        cwd=root,
        env=os.environ | {"DISPLAY": ":65530", "PYTHONPATH": str(root / "src")},
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    result = record(json.loads(completed.stdout))
    assert result["status"] == "invalid"
    assert record(record(result["bootstrap"])["xenia_log"])["status"] == "observed"
    assert "private-title" not in completed.stdout
    assert "content_base64" not in completed.stdout
    artifact = tmp_path / "xenia-failure-log-private.json"
    retained = record(json.loads(artifact.read_bytes()))
    segment = record(sequence(retained["segments"])[0])
    assert base64.b64decode(str(segment["content_base64"])) == payload
    assert artifact.stat().st_mode & 0o777 == 0o600
