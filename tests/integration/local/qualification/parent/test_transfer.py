"""Preserve real transferred parent outcomes and launch identity."""

import errno
import json
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.qualification import parent_checks, parent_evidence
from tests.integration.local.native.validation.coordination_fixtures import (
    config as native_config,
)
from tests.integration.local.qualification.parent_fixtures import (
    BUILD_ID,
    IMAGE,
    ParentProcessTransport,
    parent_gate_checks,
)


@pytest.mark.parametrize(
    "fault", ["none", "fail", "skip", "wrong-image", "wrong-build", "traversal"]
)
def test_remote_parent_gate_consumes_real_transferred_process_evidence(
    tmp_path: Path,
    fault: str,
) -> None:
    """The authorized-target adapter must not upgrade remote failure or bad files."""
    checks = parent_gate_checks(tmp_path)
    checks.remote = ParentProcessTransport(tmp_path, fault)
    checks.native = native_config()
    artifacts = Artifacts(tmp_path / "remote-results", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == ("passed" if fault == "none" else "failed")
        if fault != "traversal":
            assert result["exit_code"] == (1 if fault == "fail" else 0)
            assert result["cleanup_complete"] is True
            assert (artifacts.path / "remote-runner.json").is_file()
            assert (
                parent_evidence.retained_parent_input(
                    artifacts.path / "parent-input-report.json",
                    image=IMAGE,
                    build_id=BUILD_ID,
                )
                == result
            )
        assert not (artifacts.path.parent / "foreign.json").exists()
    finally:
        artifacts.close()


@pytest.mark.parametrize("fault", ["collision", "missing-exit"])
def test_remote_parent_transfer_rejects_overwrite_or_missing_process_outcome(
    tmp_path: Path,
    fault: str,
) -> None:
    """Transferred success rows cannot replace launch identity or invent exit zero."""
    checks = parent_gate_checks(tmp_path)
    checks.remote = ParentProcessTransport(tmp_path, fault)
    checks.native = native_config()
    artifacts = Artifacts(tmp_path / "remote-results", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == "failed"
        failure = record(result["failure"])
        assert failure["operation"] == "parent-input"
        if fault == "collision":
            assert failure["class"] == "FileExistsError"
            assert failure["errno"] == errno.EEXIST
        else:
            assert failure["class"] == "NativeError"
            assert failure["message"] == "Remote parent-input process outcome missing"
        launch = json.loads((artifacts.path / "parent-input-launch.json").read_bytes())
        assert launch["image"] == IMAGE
        assert launch["build_id"] == BUILD_ID
        assert (artifacts.path / "parent-input.xml").read_bytes().startswith(b"<?xml")
        remote = record(
            json.loads((artifacts.path / "remote-runner.json").read_bytes())
        )
        runner = record(remote["runner"])
        assert runner["name"] == launch["runner_name"]
        assert runner["absent"] is True
        assert remote["cleanup_complete"] is True
    finally:
        artifacts.close()


@pytest.mark.parametrize("fault", ["missing-target", "file-budget"])
def test_remote_parent_gate_requires_target_and_bounded_retained_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """No target or an excessive real bundle can become remote qualification."""
    checks = parent_gate_checks(tmp_path)
    checks.remote = ParentProcessTransport(tmp_path, "none")
    if fault == "file-budget":
        checks.native = native_config()
        monkeypatch.setattr(parent_checks, "MAX_PARENT_FILES", 1)
    artifacts = Artifacts(tmp_path / "remote-results", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == "failed"
        assert record(result["failure"])["class"] == "NativeError"
        assert not (artifacts.path / "remote-runner.json").exists()
        assert not (artifacts.path / "parent-input.xml").exists()
        assert (artifacts.path / "parent-input-launch.json").exists() is (
            fault == "file-budget"
        )
    finally:
        artifacts.close()
