"""Actual publisher and reader lifetimes protect original diagnostic evidence."""

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.quota import ArtifactLimits
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.retention.protection import (
    hold_publisher,
    protect_evidence,
)
from tests.integration.local.native.reports.producer_fixtures import original_bytes
from tests.integration.local.native.retention.ownership_fixtures import (
    last_activity,
    nested_owned,
    owned,
    owner_policy,
)
from tests.integration.local.output.reference_fixtures import container


def test_stopped_bind_unknown_visibility_and_live_consumer_lock_protect_bytes(
    tmp_path: Path,
) -> None:
    """Stopped binds, unknown use and held consumer locks all preserve evidence."""
    path = owned(tmp_path)
    now = last_activity(path) + 259201
    stopped = container(mounts=[{"Type": "bind", "Source": str(path)}], binds=None)
    retention = owner_policy(tmp_path / "stopped", now=now, containers=[stopped])
    assert retention.retire(path)["reason"] == "actual-reference"
    unknown = owner_policy(tmp_path / "unknown", now=now, complete=False)
    assert unknown.retire(path)["reason"] == "unknown-or-active-resource"
    clear = owner_policy(tmp_path / "clear", now=now)
    with protect_evidence((path,)):
        assert clear.retire(path)["reason"] == "active-owner"
    assert (path / "private.log").read_bytes() == b"private failure observation"


def test_actual_crashed_owner_uses_durable_activity_without_inventing_end(
    tmp_path: Path,
) -> None:
    """A real crashed owner expires from activity while its end stays unknown."""
    fixture = Path(__file__).parent / "executable_fixtures" / "retention_process.py"
    # Qualified interpreter and fixed maintained fixture; never a shell.
    result = subprocess.run(  # noqa: S603
        args=[sys.executable, str(fixture), str(tmp_path / "history"), "crash"],
        check=False,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 17
    path = Path(result.stdout.strip())
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    assert retention.retire(path)["status"] == "retired"
    completion = json.loads((path / "retention-completion.json").read_bytes())
    assert completion["ended_utc"] is None
    assert completion["reason"] == "expired"
    context = json.loads((path / "run-context.json").read_bytes())
    assert context["status"] == "running"
    assert context["original_failure"]["operation"] == "original-child-operation"


def test_actual_publisher_handle_protects_until_qualifier_finishes_not_pid_exit(
    tmp_path: Path,
) -> None:
    """A borrowed real owner handle survives native close, then releases safely."""
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(artifacts, {"mode": "packaged"})
        artifacts.put("private.log", b"native evidence still needed by qualification")
        path = artifacts.path
        with hold_publisher(artifacts):
            context.settled("failed", cleanup_complete=True)
            retention = owner_policy(
                tmp_path / "visibility", now=last_activity(path) + 259201
            )
            assert retention.retire(path)["reason"] == "active-owner"
        assert retention.retire(path)["status"] == "retired"
    assert not (path / "private.log").exists()


def test_unrelated_active_workflow_handles_do_not_pin_all_old_history(
    tmp_path: Path,
) -> None:
    """Only exact known current handles are exempted while its own run stays live."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    proc = retention.references.proc_root
    (proc / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    with Artifacts(path.parent, uuid.uuid4().hex) as active:
        context = RunContext(active, {"mode": "packaged"})
        active.put("private.log", b"current active workflow bytes")
        retention.active_artifacts = active
        assert retention.retire(path)["status"] == "retired"
        assert (
            active.path / "private.log"
        ).read_bytes() == b"current active workflow bytes"
        assert context.state["status"] == "running"
        context.close()


def test_original_run_read_use_lock_protects_nested_case(tmp_path: Path) -> None:
    """A reader of the original run protects its nested case evidence."""
    parent, child = nested_owned(tmp_path, limits=ArtifactLimits())
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(parent) + 259201
    )
    before = original_bytes(parent)
    with protect_evidence((parent / "run-context.json",)):
        assert retention.retire(child)["reason"] == "active-owner"
    assert original_bytes(parent) == before
    assert retention.retire(child)["status"] == "retired"


def test_nested_artifact_read_use_locks_original_leaf_and_shared_run(
    tmp_path: Path,
) -> None:
    """A nested reader protects both original leaf and shared-run ownership."""
    parent, child = nested_owned(tmp_path, limits=ArtifactLimits())
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(parent) + 259201
    )
    before = original_bytes(parent)
    with protect_evidence((child / "private.log",)):
        assert retention.retire(parent)["reason"] == "active-owner"
        assert retention.retire(child)["reason"] == "active-owner"
    assert original_bytes(parent) == before
