"""Test failure captures."""

import errno
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.reports.public_summary import public_summary
from tests.integration.local.native.emulators.capture_fixtures import (
    FilesystemEmulatorWorld,
)
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.evidence_fixtures import fixture_png


@pytest.mark.parametrize("report_failure", ["missing", "malformed", "unsafe-report"])
def test_complete_failure_captures_survive_missing_report_and_real_owned_cleanup(
    tmp_path: Path, report_failure: str
) -> None:
    """Missing, corrupt or unsafe final proof cannot discard safe sibling bytes."""
    world = FilesystemEmulatorWorld(tmp_path, report_failure)
    coordinator, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "failed"
    assert record(report["counts"])["passed"] == 0
    case = record(sequence(report["cases"])[0])
    assert case["isolation"] is not None
    assert case["report"] is None
    assert record(case["cleanup"])["status"] == "passed"
    assert world.state is not None
    assert not world.state.path.exists()
    assert world.effects.count("input") == 1
    assert world.effects[-1] == "remove_state"
    output = coordinator.artifacts.path / str(case["artifact_directory"])
    for name in ("emulator-before-exit.png", "emulator-failure.png"):
        path = output / ("nes-fceumm-" + name)
        assert path.read_bytes() == fixture_png()
        assert path.stat().st_mode & 0o777 == 0o600
    assert (output / "nes-fceumm-selection.json").is_file()
    boundary = output / "nes-fceumm-emulator-chord-released.json"
    assert record(json.loads(boundary.read_text(encoding="utf-8")))["status"] == (
        "incomplete"
    )
    assert boundary.stat().st_mode & 0o777 == 0o600
    if report_failure == "missing":
        assert "Completed owned container lacks its final report" in sequence(
            case["errors"]
        )
        for name in ("failure", "cleanup-start"):
            checkpoint_path = output / f"nes-fceumm-emulator-{name}.json"
            checkpoint = record(json.loads(checkpoint_path.read_bytes()))
            assert checkpoint["status"] == "incomplete"
            assert checkpoint["boundary"] == name
            assert record(checkpoint["observations"])["original_failure"] == {
                "operation": "emulator-startup",
                "class": "OSError",
                "errno": errno.EIO,
                "message": "[Errno 5] Original startup test failure: "
                "'private-startup-operand'",
            }
            assert checkpoint_path.stat().st_mode & 0o777 == 0o600
        assert not (output / "nes-fceumm-emulator-cleanup-returned.json").exists()
        assert "private-startup-operand" not in json.dumps(public_summary(report))
        selected_log = (output / "nes-fceumm-selected.log").read_text(encoding="utf-8")
        assert "Owned emulator cleanup did not complete" in selected_log
        assert "private-startup-operand" not in selected_log
    assert not any(
        ".partial" in path.name or "render-sample" in path.name
        for path in output.iterdir()
    )


@pytest.mark.parametrize("unsafe", ["symlink", "hardlink", "public", "fifo"])
def test_unsafe_capture_is_not_read_and_does_not_discard_safe_owned_evidence(
    tmp_path: Path, unsafe: str
) -> None:
    """An unsafe capture is refused without losing other complete owned evidence."""
    world = FilesystemEmulatorWorld(tmp_path, unsafe)
    coordinator, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "failed"
    case = record(sequence(report["cases"])[0])
    assert any(
        "Selected evidence unavailable" in text(error)
        for error in sequence(case["errors"])
    )
    assert record(case["cleanup"])["status"] == "passed"
    assert world.state is not None
    assert not world.state.path.exists()
    assert (tmp_path / "foreign.png").read_bytes() == fixture_png()
    output = coordinator.artifacts.path / str(case["artifact_directory"])
    assert (
        output / "nes-fceumm-emulator-before-exit.png"
    ).read_bytes() == fixture_png()
    assert not (output / "nes-fceumm-emulator-failure.png").exists()
