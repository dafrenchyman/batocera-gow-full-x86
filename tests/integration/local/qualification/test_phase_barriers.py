"""Qualification phase ordering and original native failure precedence."""

import json
import os
import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

import batocera_gow.host.native.session as native_session
from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.host.qualification.local import LocalChecks
from batocera_gow.host.qualification.packaged import PackagedChecks
from batocera_gow.host.qualification.workflow import (
    Qualification,
    preservation_evidence,
)
from tests.integration.local.native.delivery.preparation_fixtures import Images
from tests.integration.local.native.emulators.matrix_fixtures import matrix_config
from tests.integration.local.native.session.session_fixtures import SessionWorld
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)
from tests.integration.local.qualification.build_fixtures import EXECUTABLE_FIXTURES
from tests.integration.local.qualification.native_fixtures import (
    InterruptedWorld,
    assert_partial_native_inventory,
    finite_case_inventory,
)
from tests.integration.local.qualification.packaged_fixtures import (
    ContainerBoundary,
    use_packaged_component_result,
)


def assert_phase_progress(
    phases: dict[str, object],
    boundary: ContainerBoundary,
    world: SessionWorld,
    failure: str,
) -> None:
    """Require the intended fault's phase, not an earlier accidental failure."""
    local = record(phases["local"])
    expected = {"local": ("failed", 1, 0)}.get(failure, ("passed", 0, 1))
    assert local["status"] == expected[0]
    assert record(local["pytest"])["exit_code"] == expected[1]
    assert boundary.packaged_phase_calls == expected[2]
    if failure in ("interrupted", "native-cleanup", "none", "worktree-edit"):
        assert record(phases["packaged"])["status"] == "passed"
        assert world.allocations
    if failure == "interrupted":
        assert isinstance(world, InterruptedWorld)
        assert world.interrupted is True


@pytest.mark.parametrize(
    "failure",
    ["local", "packaged", "worktree-edit", "interrupted", "native-cleanup", "none"],
)
def test_qualification_runs_real_local_gate_and_maintained_native_service(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Phase barriers and native no-media/cleanup survive one complete consumer flow."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = checkout
    finite_case_inventory(monkeypatch, *matrix_config().selectors)
    if failure == "local":
        shutil.copyfile(
            EXECUTABLE_FIXTURES / "application_failure.py",
            snapshot.root / "tests/safe/test_application.py",
        )
    boundary = ContainerBoundary(
        failure="check" if failure == "packaged" else "none",
        drift=snapshot.root / "uv.lock" if failure == "worktree-edit" else None,
    )
    world = InterruptedWorld() if failure == "interrupted" else SessionWorld()
    world.absent = True
    if failure == "native-cleanup":
        world.cleanup_failure_case = "frontend"
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            with NativeSession(
                snapshot,
                replace(matrix_config(), build_id=snapshot.build_id),
                FixtureTransport(world),
                Images(snapshot.build_id),
                owned,
            ) as session:
                yield session
        finally:
            owned.close()

    try:
        result = Qualification(
            snapshot,
            lambda: preservation_evidence(snapshot, manifest, stock),
            LocalChecks(snapshot.root, boundary, os.environ),
            PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native,
            artifacts=artifacts,
        ).run()
        assert result["full_qualification"] is False
        assert result["status"] == "failed"
        phases = record(result["phases"])
        assert_phase_progress(phases, boundary, world, failure)
        if failure in ("local", "packaged"):
            assert record(phases["native"])["status"] == "not-run"
            assert world.allocations == []
        if failure == "local":
            assert record(phases["packaged"])["status"] == "not-run"
            assert boundary.started == 0
        if failure == "worktree-edit":
            assert result["build_id"] == snapshot.build_id
            assert "drift" not in result
        if failure == "native-cleanup":
            assert result["cleanup_complete"] is False
        if failure == "none":
            assert (
                world.allocations
                == world.removals
                == [
                    "frontend",
                    "receivers",
                    "nes-fceumm",
                    "snes-snes9x",
                    "megadrive-genesisplusgx",
                    "atari2600-stella",
                    "xbox-xemu",
                    "mrboom-mrboom",
                ]
            )
            assert result["cleanup_complete"] is True
            assert_partial_native_inventory(record(phases["native"]), artifacts.path)
        saved = (artifacts.path / "qualification-report.json").read_text(
            encoding="utf-8"
        )
        assert "private interruption detail" not in saved
        assert str(tmp_path) not in saved
        assert (artifacts.path.stat().st_mode & 0o777) == 0o700
        assert (
            (artifacts.path / "qualification-report.json").stat().st_mode & 0o777
        ) == 0o600
    finally:
        artifacts.close()


def test_qualification_reduces_legacy_rows_instead_of_carried_green_flags(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A rewritten aggregate cannot qualify absent eight-phase or emulator proof."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = checkout
    finite_case_inventory(monkeypatch, *matrix_config().selectors)
    world = SessionWorld()
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    boundary = ContainerBoundary()

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            with NativeSession(
                snapshot,
                replace(matrix_config(), build_id=snapshot.build_id),
                FixtureTransport(world),
                Images(snapshot.build_id),
                owned,
            ) as session:
                yield session
            path = owned.path / "session-report.json"
            report = record(json.loads(path.read_bytes()))
            report.update(
                status="passed",
                full_regression_gate=True,
                cleanup_complete=True,
                evidence_complete=True,
            )
            report["cases"] = [
                {"name": "frontend", "status": "passed"},
                {"name": "receivers", "status": "passed"},
            ]
            path.write_text(json.dumps(report))
        finally:
            owned.close()

    try:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, os.environ),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=native,
            artifacts=artifacts,
        ).run()
        assert result["full_qualification"] is False
        assert result["status"] == "failed"
        assert (
            record(record(result["phases"])["native"]).get("full_regression_gate")
            is not True
        )
    finally:
        artifacts.close()
