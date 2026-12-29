"""Refuse unbound source authority, unsafe consumers and unresolved children."""

import json
import uuid
from pathlib import Path

import pytest

from batocera_gow.host.development.snapshot import MARKER
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.context import RunContext
from tests.integration.local.native.recovery.workspace_fixtures import (
    docker_observation,
    mount_observation,
    recover_workspace,
    saved_development,
    workspace_context,
    workspace_record,
)
from tests.integration.local.native.validation.coordination_fixtures import config


@pytest.mark.parametrize(
    "fault",
    [
        "missing-frozen",
        "missing-runtime",
        "unfrozen",
        "foreign-runtime",
        "unknown",
    ],
)
def test_recovery_refuses_unbound_original_upload_metadata(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Upload descriptions cannot replace the original target/path authority."""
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
    if fault == "missing-frozen":
        del development["frozen"]
    elif fault == "missing-runtime":
        del development["remote_runtime"]
    elif fault == "unfrozen":
        development["frozen"] = 1
    elif fault == "foreign-runtime":
        development["remote_runtime"] = str(tmp_path / "foreign-runtime")
    else:
        development["unknown"] = True
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
        context.state["development"] = development
        context.settled("failed", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "incomplete"
        assert Path(str(development["path"])).is_dir()
        assert read_private_artifact(artifacts.path / "run-context.json") == original


@pytest.mark.parametrize(
    "condition",
    [
        "namespace",
        "namespace-related",
        "namespace-malformed",
    ],
)
def test_recovery_distinguishes_namespace_handles_from_workspace_filesystems(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    condition: str,
) -> None:
    """Valid unrelated nsfs handles do not hide unknown or overlapping mounts."""
    docker_observation(monkeypatch, mounts=[])
    mount_observation(monkeypatch, development_workspace, condition)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
        context.state["development"] = saved_development(development_workspace)
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = recover_workspace(artifacts, tmp_path / "independent")
        expected = "completed" if condition == "namespace" else "incomplete"
        assert result["status"] == expected
        assert development_workspace.exists() is (condition != "namespace")
        assert read_private_artifact(artifacts.path / "run-context.json") == original


def _workspace_observation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    snapshot: Path,
    condition: str,
) -> None:
    mounts: list[dict[str, object]] = []
    if condition == "docker-bind":
        mounts = [{"Type": "bind", "Source": str(snapshot / "runtime")}]
    elif condition == "docker-alias":
        alias = tmp_path / "snapshot-alias"
        alias.symlink_to(snapshot, target_is_directory=True)
        mounts = [{"Type": "bind", "Source": str(alias)}]
    docker_observation(
        monkeypatch,
        mounts=mounts,
        visibility={
            "docker-failed": "failed",
            "docker-incomplete": "incomplete",
            "docker-changing": "changing",
        }.get(condition, "complete"),
    )
    if condition.startswith("mount"):
        mount_observation(monkeypatch, snapshot.parent, condition)


def _damage_workspace(
    condition: str,
    workspace: dict[str, object],
    development: dict[str, object],
    tmp_path: Path,
) -> None:
    path = Path(str(workspace["path"]))
    snapshot = Path(str(development["path"]))
    if condition == "unpinned":
        workspace["pin"] = None
    elif condition == "replacement":
        path.rename(tmp_path / "displaced-original")
        path.mkdir(mode=0o700)
    elif condition == "other-machine":
        workspace["host_identity"] = {"machine_id": "not-this-machine"}
    elif condition == "unknown-schema":
        workspace["schema"] = 99
    elif condition == "snapshot-unpinned":
        development.pop("pin")
    elif condition == "snapshot-replacement":
        snapshot.rename(path / "displaced-snapshot")
        snapshot.mkdir(mode=0o700)
    elif condition in ("partial", "workspace-mode"):
        changed = snapshot / "runtime" if condition == "partial" else path
        changed.chmod(0o700 if condition == "partial" else 0o750)
    elif condition == "leftover":
        (path / "unknown-original").write_bytes(b"preserve")


@pytest.mark.parametrize(
    "condition",
    [
        "unrecorded",
        "unpinned",
        "replacement",
        "other-machine",
        "partial",
        "snapshot-unpinned",
        "snapshot-replacement",
        "unknown-schema",
        "leftover",
        "docker-failed",
        "docker-bind",
        "docker-alias",
        "mount",
        "mount-alias",
        "mount-unknown",
        "docker-incomplete",
        "docker-changing",
        "workspace-mode",
    ],
)
def test_recovery_preserves_unsettled_workspace_and_reports_incomplete(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    condition: str,
) -> None:
    """Unknown ownership or incomplete non-use never becomes deletion authority."""
    development = saved_development(development_workspace)
    workspace = workspace_record(development_workspace)
    snapshot = Path(str(development["path"]))
    _workspace_observation(monkeypatch, tmp_path, snapshot, condition)
    _damage_workspace(condition, workspace, development, tmp_path)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
        context.state["development_workspace"] = workspace
        if condition != "unrecorded":
            context.state["development"] = development
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "incomplete"
        assert development_workspace.is_dir()
        if condition == "leftover":
            assert not snapshot.exists()
            assert (
                development_workspace / "unknown-original"
            ).read_bytes() == b"preserve"
        elif condition != "replacement":
            assert snapshot.is_dir()
        assert read_private_artifact(artifacts.path / "run-context.json") == original


@pytest.mark.parametrize("field", ["snapshot", "image", "build_id", "mounts"])
def test_recovery_refuses_changed_original_snapshot_marker(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
) -> None:
    """Saved inode authority cannot substitute for original snapshot attribution."""
    docker_observation(monkeypatch, mounts=[])
    development = saved_development(development_workspace)
    marker_path = Path(str(development["path"])) / "runtime" / MARKER
    marker = json.loads(marker_path.read_text())
    marker[field] = [] if field == "mounts" else "different-original"
    marker_path.chmod(0o600)
    marker_path.write_text(json.dumps(marker))
    marker_path.chmod(0o444)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
        context.state["development"] = development
        context.settled("interrupted", cleanup_complete=False)
        result = recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "incomplete"
        assert marker_path.read_text() == json.dumps(marker)
        assert development_workspace.is_dir()


def test_recovery_retains_workspace_when_child_ownership_remains_unresolved(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A terminal child report does not supply missing resource authority."""
    docker_observation(monkeypatch, mounts=[])
    development = saved_development(development_workspace)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(artifacts, development_workspace)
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
            child_context.state["owned_requests"] = {
                "unresolved": {"configuration": {}},
            }
            context.state["case_directories"] = [child.path.name]
            child_context.settled("failed", cleanup_complete=False)
        context.settled("interrupted", cleanup_complete=False)
        result = recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "incomplete"
        assert Path(str(development["path"])).is_dir()
        assert development_workspace.is_dir()
