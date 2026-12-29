"""Test publication."""

import os
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.qualified import load_qualification
from tests.integration.local.native.emulators.matrix_fixtures import (
    MatrixWorld,
    matrix_config,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
    execute,
)


@pytest.mark.parametrize("selector", ["nes/fceumm", "all"])
def test_emulator_cleanup_failure_cannot_publish_qualification(
    tmp_path: Path, selector: str
) -> None:
    """Validated emulator behavior is not reusable proof before owned cleanup passes."""

    class PublicationWorld(MatrixWorld):
        """Model an unavailable system adapter without acquiring device-free state."""

        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value["action"] == "image_preflight":
                self.requests.append(value)
                message = "Image-only Docker admission unavailable in the session model"
                raise NativeError(message)
            return super().request(value, timeout)

    world = PublicationWorld(cleanup_failure_case="nes-fceumm")
    coordinator, report = execute(
        tmp_path, world, native_config=matrix_config((selector,))
    )
    row = next(
        record(value)
        for value in sequence(report["cases"])
        if record(value)["case_id"] == "nes/fceumm"
    )
    assert row["status"] == "failed"
    assert row["behavior"] == "passed"
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "incomplete"
    assert cleanup["state_removed"] is True
    assert record(row["original_failure"])["operation"] == "stop_lobby"
    assert report["status"] == "failed"
    assert not (coordinator.artifacts.path / "nes-fceumm-qualification.json").exists()
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    if selector == "all":
        rows = [record(row) for row in sequence(report["cases"])]
        later = [
            case
            for case in rows[rows.index(row) + 1 :]
            if case["status"] != "inapplicable"
        ]
        assert later
        assert all(case["status"] == "not-run" for case in later)
        assert world.allocations[-1] == "nes-fceumm"
        assert world.removals == world.allocations


@pytest.mark.parametrize("collision", ["report.json", "nes-fceumm-qualification.json"])
def test_failed_qualification_publication_cannot_be_reused(
    tmp_path: Path, collision: str
) -> None:
    """Publication collisions fail coverage and cannot authorize expanded input."""
    run_id = "5" * 32
    artifacts = Artifacts(tmp_path, run_id)
    original = b'{"status":"failed"}\n'
    artifacts.put(collision, original)
    world = MatrixWorld()
    coordinator = Coordinator(
        matrix_config(("nes/fceumm",)),
        FixtureTransport(world),
        world.clock,
        artifacts,
        run_id,
    )
    try:
        report = coordinator.run()
        assert report["status"] == "failed"
        assert report["evidence_complete"] is False
        assert report["publication_error"]
        assert (artifacts.path / collision).read_bytes() == original
        with pytest.raises((NativeError, OSError, ValueError)):
            load_qualification(
                coordinator=coordinator,
                path=artifacts.path / "nes-fceumm-qualification.json",
            )
    finally:
        artifacts.close()
    assert world.allocations == world.removals


def test_failed_full_run_does_not_qualify_an_earlier_passing_emulator(
    tmp_path: Path,
) -> None:
    """A valid NES result stays diagnostic when another eligible row fails the run."""
    coordinator, report = execute(
        tmp_path, MatrixWorld(fail_case="snes-snes9x"), native_config=matrix_config()
    )
    rows = [record(row) for row in sequence(report["cases"])]
    assert report["status"] == "failed"
    assert (
        next(row for row in rows if row["case_id"] == "nes/fceumm")["status"]
        == "passed"
    )
    assert (
        next(row for row in rows if row["case_id"] == "snes/snes9x")["status"]
        == "failed"
    )
    assert "nes-fceumm" in sequence(report["emulator_exit_cases"])
    assert not (coordinator.artifacts.path / "nes-fceumm-qualification.json").exists()


@pytest.mark.parametrize("target", ["report.json", "nes-fceumm-qualification.json"])
def test_report_sync_failure_leaves_no_reusable_passing_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    """A complete buffered JSON write is not a committed qualification report."""
    sync = os.fsync

    def fail_report_sync(descriptor: int) -> None:
        path = Path("/proc/self/fd", str(descriptor)).readlink()
        if path.name == target or path.name.startswith("." + target + "-"):
            msg = "Injected report durability failure"
            raise OSError(msg)
        sync(descriptor)

    monkeypatch.setattr(os, "fsync", fail_report_sync)
    coordinator, report = execute(
        tmp_path, MatrixWorld(), native_config=matrix_config(("nes/fceumm",))
    )
    assert report["status"] == "failed"
    assert report["publication_error"]
    assert not (coordinator.artifacts.path / "report.json").exists()
    proof = coordinator.artifacts.path / "nes-fceumm-qualification.json"
    assert proof.is_file() is (target == "report.json")
    with pytest.raises(NativeError):
        load_qualification(coordinator=coordinator, path=proof)
    assert not any(
        path.name.startswith(".") and path.name != ".foreground-owner"
        for path in coordinator.artifacts.path.iterdir()
    )
