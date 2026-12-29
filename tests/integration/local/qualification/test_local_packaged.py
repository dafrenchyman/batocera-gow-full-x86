"""Local behavior and owned packaged consumers refuse incomplete evidence."""

import json
import os
import shutil
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.host.qualification.commands import SystemProcesses
from batocera_gow.host.qualification.installed import STARTUP_CASES
from batocera_gow.host.qualification.local import LocalChecks
from batocera_gow.host.qualification.packaged import PackagedChecks
from tests.integration.local.qualification.build_fixtures import EXECUTABLE_FIXTURES
from tests.integration.local.qualification.packaged_fixtures import ContainerBoundary


@pytest.mark.parametrize("optional_report", ["absent", "failed"])
def test_local_success_does_not_require_optional_measurement(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    optional_report: str,
) -> None:
    """Unexecuted lines and unavailable parent reporting cannot fail behavior."""
    snapshot, _, _ = checkout
    shutil.copyfile(
        EXECUTABLE_FIXTURES / "application_uncovered.py",
        snapshot.root / "src/batocera_gow/application.py",
    )
    if optional_report == "failed":
        (snapshot.root / "coverage.json").write_bytes(b"not a valid report")
        (snapshot.root / "coverage-run.json").write_bytes(b"not a valid receipt")
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    try:
        environment = {
            **os.environ,
            "COV_CORE_DATAFILE": str(snapshot.root / ".coverage"),
            "PYTEST_ADDOPTS": "--cov --cov-report=json:/missing/report.json",
            "COVERAGE_RCFILE": "/missing-parent-coverage-config",
        }
        result = LocalChecks(snapshot.root, SystemProcesses(), environment).run(
            artifacts
        )
        assert result["status"] == "passed"
        assert record(result["pytest"]) == {"status": "passed", "exit_code": 0}
        assert not (artifacts.path / "measurement").exists()
        if optional_report == "failed":
            assert (
                snapshot.root / "coverage.json"
            ).read_bytes() == b"not a valid report"
            assert (
                snapshot.root / "coverage-run.json"
            ).read_bytes() == b"not a valid receipt"
        else:
            assert not (snapshot.root / "coverage.json").exists()
        assert not (snapshot.root / ".coverage").exists()
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "failure", ["none", "check", "cleanup", "foreign", "lost-create", "late-create"]
)
def test_packaged_consumer_pins_owned_image_and_unwinds_partial_creation(
    tmp_path: Path,
    failure: str,
) -> None:
    """Preserve foreign state and remove owned state after a lost create response."""
    boundary = ContainerBoundary(failure=failure)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    try:
        result = PackagedChecks(
            "sha256:" + "a" * 64, ["fixture-docker"], boundary, {}
        ).run(artifacts)
        assert result["status"] == "failed"
        assert result["cleanup_complete"] is (
            failure not in ("cleanup", "foreign", "late-create")
        )
        attempts = (
            1
            if failure in ("cleanup", "foreign", "late-create")
            else len(STARTUP_CASES)
        )
        assert boundary.removed == (
            0 if failure in ("foreign", "late-create") else attempts
        )
        assert boundary.started == (
            0 if failure in ("foreign", "lost-create", "late-create") else attempts
        )
        cases = sequence(result["cases"])
        assert all(
            record(case)["owner"] and record(case)["container_name"] for case in cases
        )
        assert "private stderr" not in (
            artifacts.path / "packaged-check.json"
        ).read_text(encoding="utf-8")
    finally:
        artifacts.close()


def test_qualification_checks_refuse_before_creating_any_container(
    tmp_path: Path,
) -> None:
    """A stale native recipe blocks even the earlier local packaged checks."""
    boundary = ContainerBoundary()
    label = boundary.images.integration_label
    assert label is not None
    revisions = json.loads(label)
    revisions["cases"]["frontend/full"] = 1
    boundary.images.integration_label = json.dumps(revisions)
    with Artifacts(tmp_path / "results", uuid.uuid4().hex) as artifacts:
        result = PackagedChecks(
            image="sha256:" + "a" * 64,
            docker=["fixture-docker"],
            processes=boundary,
            environment={},
            selectors=("all",),
        ).run(artifacts)
        failure = json.loads(
            (artifacts.path / "packaged-preparation-private.json").read_bytes()
        )
    assert result["status"] == "failed"
    assert result["cases"] == []
    assert result["cleanup_complete"] is True
    assert "frontend/full" in failure["message"]
    assert boundary.created == 0
    assert boundary.container is None
