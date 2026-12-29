"""Recovery of original development uploads, empty roots and collected snapshots."""

import shutil
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.files import identity
from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.context import RunContext
from tests.integration.local.native.recovery.workspace_fixtures import (
    docker_observation,
    recover_workspace,
    saved_development,
    workspace_context,
)
from tests.integration.local.native.validation.coordination_fixtures import config


@pytest.mark.parametrize("child_status", ["failed", "incomplete"])
def test_recovery_retires_original_workspace_after_child_terminal_status(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    child_status: str,
) -> None:
    """Saved children need not have passed for original source cleanup."""
    docker_observation(monkeypatch, mounts=[])
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
        development = saved_development(development_workspace)
        context.state["development"] = development
        with Artifacts(artifacts.path, uuid.uuid4().hex, parent=artifacts) as child:
            child_context = RunContext(
                child,
                {
                    key: context.state[key]
                    for key in (
                        "target",
                        "target_kind",
                        "target_identity",
                        "host_root",
                        "image",
                        "build_id",
                        "configuration",
                        "local_namespace",
                    )
                },
            )
            context.state["case_directories"] = [child.path.name]
            child_context.settled(child_status, cleanup_complete=True)
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        damaged_producer = artifacts.path / "damaged-producer.json"
        damaged_producer.write_bytes(b"original diagnostic\n")
        damaged_producer.chmod(0o644)
        result = recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "completed"
        assert result["acceptance_complete"] is False
        assert not development_workspace.exists()
        resources = [record(row) for row in sequence(result["resources"])]
        assert resources[-1]["role"] == "development-workspace"
        assert resources[-1]["snapshot_retired"] is True
        assert read_private_artifact(artifacts.path / "run-context.json") == original
        assert damaged_producer.read_bytes() == b"original diagnostic\n"
        assert Path(str(result["artifact_directory"])).is_relative_to(
            tmp_path / "independent",
        )


@pytest.mark.parametrize("operation", ["collect", "cleanup"])
@pytest.mark.parametrize("present", [False, True])
def test_recovery_admits_original_frozen_upload_record(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    *,
    present: bool,
) -> None:
    """Actual uploaded source metadata preserves independent recovery authority."""
    docker_observation(monkeypatch, mounts=[])
    development = saved_development(development_workspace)
    development.update(
        frozen=True,
        remote_runtime=str(
            Path(config().host_root)
            / "test-runs/native-session-reservation"
            / ".native-control"
            / ("development-" + str(development["snapshot"]))
            / "runtime"
        ),
    )
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
        context.state["development"] = development
        if not present:
            for member in development_workspace.rglob("*"):
                if member.is_dir():
                    member.chmod(0o700)
            shutil.rmtree(development_workspace)
        context.settled("failed", cleanup_complete=not present)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = recover_workspace(
            artifacts,
            tmp_path / "independent",
            operation=operation,
        )
        assert result["status"] == "completed"
        assert development_workspace.exists() is (present and operation == "collect")
        assert read_private_artifact(artifacts.path / "run-context.json") == original


@pytest.mark.parametrize("operation", ["collect", "cleanup"])
def test_recovery_handles_original_empty_workspace_without_inventing_snapshot(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    """An allocated empty workspace needs no inferred source snapshot."""
    docker_observation(monkeypatch, mounts=[])
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
        context.settled("interrupted", cleanup_complete=False)
        result = recover_workspace(
            artifacts,
            tmp_path / "independent",
            operation=operation,
        )
        assert result["status"] == "completed"
        assert development_workspace.exists() is (operation == "collect")


def test_recovery_collect_keeps_original_snapshot_and_workspace_unchanged(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Collection observes source non-use without retiring any owned directory."""
    docker_observation(monkeypatch, mounts=[])
    development = saved_development(development_workspace)
    runtime = Path(str(development["path"])) / "runtime"
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
        context.state["development"] = development
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = recover_workspace(
            artifacts,
            tmp_path / "independent",
            operation="collect",
        )
        assert result["status"] == "completed"
        assert (runtime / "runtime.py").read_bytes() == b"original source\n"
        assert identity(runtime.parent.lstat()) == development["pin"]
        assert runtime.stat().st_mode & 0o777 == 0o555
        assert read_private_artifact(artifacts.path / "run-context.json") == original


def test_recovery_observes_already_absent_original_workspace_without_reallocation(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A prior empty-root removal remains absent after a fresh saved-run cleanup."""
    docker_observation(monkeypatch, mounts=[])
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
        context.settled("interrupted", cleanup_complete=False)
        development_workspace.rmdir()
        result = recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "completed"
        resources = [record(row) for row in sequence(result["resources"])]
        assert resources[-1]["status"] == "already-settled"
        assert resources[-1]["non_use_verified"] is True
        assert not development_workspace.exists()
