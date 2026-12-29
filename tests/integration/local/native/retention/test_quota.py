"""Retained history and nested original publishers preserve their actual budgets."""

import errno
import json
import os
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.creator import register_owner
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.quota import ArtifactLimits
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.retention.policy import DEFAULT_EXPIRY_SECONDS
from tests.integration.local.native.reports.producer_fixtures import original_bytes
from tests.integration.local.native.retention.ownership_fixtures import (
    last_activity,
    nested_owned,
    owned,
    owner_policy,
)


def test_protected_old_payload_keeps_charging_history_until_actual_retirement(
    tmp_path: Path,
) -> None:
    """Protected bytes block new publication rather than being evicted for space."""
    history = tmp_path / "history"
    limits = ArtifactLimits(artifact=32768, case=32768, run=32768, history=32768)
    with Artifacts(history, uuid.uuid4().hex, limits=limits) as owner:
        context = RunContext(owner, {"mode": "packaged"})
        owner.put("private.log", b"x" * 24576)
        context.settled("failed", cleanup_complete=True)
        original = owner.path
    now = last_activity(original) + DEFAULT_EXPIRY_SECONDS + 1
    unknown = owner_policy(tmp_path / "unknown", now=now, complete=False)
    assert unknown.retire(original)["reason"] == "unknown-or-active-resource"
    with (
        Artifacts(history, uuid.uuid4().hex, limits=limits) as current,
        pytest.raises(NativeError, match="history quota exceeded"),
    ):
        current.put("required.log", b"y" * 16384)
    assert (original / "private.log").stat().st_size == 24576

    clear = owner_policy(tmp_path / "clear", now=now)
    assert clear.retire(original)["status"] == "retired"
    with Artifacts(history, uuid.uuid4().hex, limits=limits) as current:
        current.put("required.log", b"y" * 16384)
        assert (current.path / "required.log").stat().st_size == 16384


def test_original_supported_owner_required_and_reopen_counts_actual_bytes(
    tmp_path: Path,
) -> None:
    """Reopening requires original ownership and restores actual quota usage."""
    with Artifacts(
        root=tmp_path / "history",
        run_id=uuid.uuid4().hex,
        limits=ArtifactLimits(artifact=4096, case=8192, run=8192, history=16384),
    ) as artifacts:
        artifacts.put("private.log", b"a" * 1000)
        with pytest.raises(NativeError):
            Artifacts.reopen_retention(artifacts.path)
        register_owner(artifacts)
        context = RunContext(artifacts, {"mode": "packaged"})
        context.settled("failed", cleanup_complete=True)
        path = artifacts.path
    with Artifacts.reopen_retention(path) as reopened:
        assert reopened.used >= 1000
        with pytest.raises(NativeError, match="quota exceeded"):
            reopened.put("too-large.log", b"b" * 9000)
    assert (path / "private.log").read_bytes() == b"a" * 1000


def test_reopen_restores_original_run_budget_not_leaf_bytes(tmp_path: Path) -> None:
    """Nested reopening restores the shared original run budget."""
    limits = ArtifactLimits(
        artifact=65536, case=256 * 1024, run=200 * 1024, history=1024**2
    )
    parent, child = nested_owned(
        tmp_path, limits=limits, parent_payloads=(65536, 65536), child_bytes=16384
    )
    before = original_bytes(parent)
    actual = sum(path.stat().st_size for path in parent.rglob("*") if path.is_file())
    with Artifacts.reopen_retention(child) as reopened:
        assert reopened.used == actual
        assert reopened.history_root == parent.parent
        assert reopened.limits == limits
        with pytest.raises(NativeError, match="run evidence quota"):
            reopened.put("extra.log", b"x" * 65536)
    assert original_bytes(parent) == before


def test_reopen_restores_shared_case_budget_across_original_siblings(
    tmp_path: Path,
) -> None:
    """Sibling publishers keep their original shared case quota after reopening."""
    limits = ArtifactLimits(artifact=32768, case=65536, run=256 * 1024, history=1024**2)
    parent, child = nested_owned(
        tmp_path, limits=limits, child_bytes=16384, sibling_bytes=24576
    )
    before = original_bytes(parent)
    with Artifacts.reopen_retention(child) as reopened:
        assert reopened.case_id == "owned-case"
        assert reopened.case_used["owned-case"] > 40960
        with pytest.raises(NativeError, match="case evidence quota"):
            reopened.put("extra.log", b"x" * 32768)
    assert original_bytes(parent) == before


def test_nested_workflow_retires_children_before_parent(tmp_path: Path) -> None:
    """Postorder retirement settles original children before their parent."""
    parent, child = nested_owned(
        tmp_path, limits=ArtifactLimits(), parent_payloads=(64,)
    )
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(parent) + 259201
    )
    with pytest.raises(NativeError, match="settle retention first"):
        retention.retire(parent)
    outcomes = retention.workflow_pass(parent.parent)
    assert [(value["directory"], value["status"]) for value in outcomes] == [
        (str(child), "retired"),
        (str(parent), "retired"),
    ]
    assert not (child / "private.log").exists()
    assert not (parent / "parent-0.log").exists()
    assert retention.preview(parent)["retirement"] == {
        "status": "retired",
        "reason": "expired",
    }


def test_missing_parent_context_refuses_effectful_reopen(tmp_path: Path) -> None:
    """Missing original parent context refuses reopening before effects."""
    parent, child = nested_owned(tmp_path, limits=ArtifactLimits())
    (parent / "run-context.json").unlink()
    before = original_bytes(parent)
    with pytest.raises(NativeError):
        Artifacts.reopen_retention(child)
    assert original_bytes(parent) == before
    assert (child / "private.log").is_file()


def test_schema1_registration_is_not_new_quota_authority(tmp_path: Path) -> None:
    """Historical registration cannot become current quota authority."""
    path = owned(tmp_path)
    owner_path = path / "artifact-owner.json"
    owner = json.loads(owner_path.read_bytes())
    owner["schema"] = 1
    owner_path.write_bytes(json.dumps(owner).encode())
    before = original_bytes(path)
    with pytest.raises(NativeError, match="Unsupported"):
        Artifacts.reopen_retention(path)
    assert original_bytes(path) == before
    assert (path / "private.log").is_file()


def test_partial_nested_deletion_reopens_with_all_actual_remaining_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Partial nested deletion charges every actually remaining original byte."""
    parent, child = nested_owned(
        tmp_path, limits=ArtifactLimits(), parent_payloads=(128,)
    )
    with Artifacts.reopen_retention(child) as publisher:
        publisher.put("second.log", b"another private owned observation")
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(parent) + 259201
    )
    unlink = os.unlink

    def refuse(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        dir_fd: int | None = None,
    ) -> None:
        if os.fsdecode(path) == "private.log":
            raise PermissionError(errno.EACCES, "fixture deletion refused")
        unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "unlink", refuse)
    assert retention.retire(child)["status"] == "partial"
    monkeypatch.undo()
    actual = sum(path.stat().st_size for path in parent.rglob("*") if path.is_file())
    with Artifacts.reopen_retention(child) as publisher:
        assert publisher.used == actual
        assert publisher.case_used["owned-case"] >= len(b"c" * 16)
        assert publisher.history_used == actual
    assert retention.retire(child)["status"] == "retired"
    assert (parent / "parent-0.log").read_bytes() == b"p" * 128
