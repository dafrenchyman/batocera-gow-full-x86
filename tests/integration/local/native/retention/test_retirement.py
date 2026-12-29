"""Original-owner admission and durable truthful retirement outcomes."""

import errno
import json
import os
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.quota import ArtifactLimits
from batocera_gow.host.native.reports.retired import admit_retired_report
from tests.integration.local.native.reports.producer_fixtures import original_bytes
from tests.integration.local.native.retention.ownership_fixtures import (
    last_activity,
    owned,
    owner_policy,
)


def test_symlink_foreign_mode_and_replaced_owner_are_not_adopted(
    tmp_path: Path,
) -> None:
    """Unsafe paths and replaced owners never become cleanup authority."""
    path = owned(tmp_path)
    outside = tmp_path / "outside"
    outside.write_bytes(b"foreign")
    (path / "unsafe.log").symlink_to(outside)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    with pytest.raises(NativeError, match=r"Unsafe|foreign"):
        retention.retire(path)
    assert outside.read_bytes() == b"foreign"
    (path / "unsafe.log").unlink()
    (path / "private.log").chmod(0o644)
    with pytest.raises(NativeError, match=r"Unsafe|foreign"):
        retention.retire(path)
    (path / "private.log").chmod(0o600)
    moved = path.with_name("original")
    path.rename(moved)
    path.mkdir(mode=0o700)
    for name in ("artifact-owner.json", "run-context.json", ".foreground-owner"):
        (path / name).write_bytes((moved / name).read_bytes())
        (path / name).chmod(0o600)
    with pytest.raises(NativeError, match="replaced original diagnostic owner"):
        retention.retire(path)


def test_failed_required_publication_never_deletes_associated_bytes(
    tmp_path: Path,
) -> None:
    """Required receipt publication failure leaves all associated bytes intact."""
    limits = ArtifactLimits(artifact=65536, case=65536, run=65536, history=65536)
    path = owned(tmp_path, limits=limits)
    used = sum(item.stat().st_size for item in path.parent.rglob("*") if item.is_file())
    with Artifacts(
        root=path.parent, run_id=uuid.uuid4().hex, limits=limits
    ) as protected:
        protected.put("protected.log", b"x" * (65536 - used - 1))
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    with pytest.raises(NativeError, match="quota exceeded"):
        retention.retire(path)
    assert (path / "private.log").read_bytes() == b"private failure observation"
    assert not (path / "retention-intent.json").exists()


@pytest.mark.parametrize("damage", ["none", "missing", "changed"])
def test_completion_without_intent_requires_unchanged_originals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
) -> None:
    """No previously absent intent may legitimize unexpected evidence loss."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    link = os.link

    def refuse(
        src: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        dst: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> None:
        if os.fsdecode(dst) == "retention-intent.json":
            raise OSError(errno.ENOSPC, "intent publication refused")
        link(
            src=src,
            dst=dst,
            src_dir_fd=src_dir_fd,
            dst_dir_fd=dst_dir_fd,
            follow_symlinks=follow_symlinks,
        )

    with monkeypatch.context() as patch:
        patch.setattr(os, "link", refuse)
        with pytest.raises(OSError, match="intent publication refused"):
            retention.retire(path)
    completion = (path / "retention-completion.json").read_bytes()
    assert not (path / "retention-intent.json").exists()
    assert (path / "private.log").is_file()
    if damage == "none":
        before_preview = original_bytes(path.parent)
        assert retention.preview(path)["retirement"] == {
            "status": "incomplete",
            "reason": "expired",
            "error": "RetirementIncompleteError",
        }
        assert original_bytes(path.parent) == before_preview
        assert retention.retire(path)["status"] == "retired"
    else:
        if damage == "missing":
            (path / "private.log").unlink()
        else:
            (path / "private.log").write_bytes(b"unexpected changed evidence")
        before = original_bytes(path)
        with pytest.raises((NativeError, OSError)):
            retention.preview(path)
        with pytest.raises((NativeError, OSError)):
            retention.retire(path)
        assert original_bytes(path) == before
        assert not (path / "retention-intent.json").exists()
        assert not (path / "retention-outcome.json").exists()
        assert (path / "second.log").is_file()
    assert (path / "retention-completion.json").read_bytes() == completion


def test_failed_deletion_is_partial_and_never_becomes_completed_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed unlink remains partial until actual guarded reconciliation."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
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
    outcome = retention.retire(path)
    assert outcome["status"] == "partial"
    assert "second.log" in sequence(outcome["removed"])
    assert (path / "private.log").is_file()
    assert not (path / "second.log").exists()
    with pytest.raises(NativeError, match="incomplete or partial"):
        admit_retired_report(path=path / "report.json", report={}, context={})
    original_failure = (path / "retention-original-failure.json").read_bytes()
    before_preview = original_bytes(path.parent)
    assert retention.preview(path)["retirement"] == {
        "status": "incomplete",
        "reason": "expired",
        "error": "RetirementIncompleteError",
    }
    assert original_bytes(path.parent) == before_preview
    monkeypatch.undo()
    settled = retention.retire(path)
    assert settled["status"] == "retired"
    assert settled["attempt"] == 2
    assert (path / "retention-original-failure.json").read_bytes() == original_failure
    assert not (path / "private.log").exists()


def test_interrupted_outcome_is_not_completion_and_reconciles_actual_absence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An interrupted outcome cannot claim completed retirement."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    link = os.link

    def refuse(
        src: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        dst: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        src_dir_fd: int | None = None,
        dst_dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> None:
        if os.fsdecode(dst) == "retention-outcome.json":
            raise OSError(errno.ENOSPC, "fixture publication refused")
        link(
            src=src,
            dst=dst,
            src_dir_fd=src_dir_fd,
            dst_dir_fd=dst_dir_fd,
            follow_symlinks=follow_symlinks,
        )

    with monkeypatch.context() as patch:
        patch.setattr(os, "link", refuse)
        with pytest.raises(OSError, match="publication refused"):
            retention.retire(path)
    assert not (path / "private.log").exists()
    assert (path / "retention-intent.json").is_file()
    with pytest.raises(NativeError, match="incomplete or partial"):
        admit_retired_report(path=path / "report.json", report={}, context={})
    before_preview = original_bytes(path.parent)
    assert retention.preview(path)["retirement"] == {
        "status": "incomplete",
        "reason": "expired",
        "error": "RetirementIncompleteError",
    }
    assert original_bytes(path.parent) == before_preview
    assert retention.retire(path)["status"] == "retired"
    assert (
        json.loads((path / "retention-completion.json").read_bytes())["ended_utc"]
        is not None
    )


def test_unknown_same_owner_file_is_not_adopted_by_directory_or_uid(
    tmp_path: Path,
) -> None:
    """Same-UID adjacent files are not original publisher-owned evidence."""
    path = owned(tmp_path)
    foreign = path / "foreign.log"
    foreign.write_bytes(b"unrelated operator bytes")
    foreign.chmod(0o600)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    with pytest.raises(NativeError, match="Unknown or changed"):
        retention.retire(path)
    assert foreign.read_bytes() == b"unrelated operator bytes"
    assert (path / "private.log").exists()


def test_replaced_retirement_record_cannot_become_adjacent_annotation_authority(
    tmp_path: Path,
) -> None:
    """Even byte-identical replacement must match the original publication pin."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    assert retention.retire(path)["status"] == "retired"
    outcome = path / "retention-outcome.json"
    replacement = path / "replacement.json"
    replacement.write_bytes(outcome.read_bytes())
    replacement.chmod(0o600)
    replacement.replace(outcome)
    with pytest.raises(NativeError, match="changed or became unsafe") as refusal:
        admit_retired_report(path=path / "report.json", report={}, context={})
    assert type(refusal.value) is NativeError
    before = original_bytes(path.parent)
    with pytest.raises(NativeError, match="changed or became unsafe") as preview:
        retention.preview(path)
    assert type(preview.value) is NativeError
    assert original_bytes(path.parent) == before


def test_unexpected_missing_original_bytes_are_not_called_expired(
    tmp_path: Path,
) -> None:
    """Unexpected original loss cannot be relabeled intentional expiry."""
    path = owned(tmp_path)
    (path / "private.log").unlink()
    before = original_bytes(path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    with pytest.raises((NativeError, OSError)):
        retention.retire(path)
    assert original_bytes(path) == before
    assert not (path / "retention-intent.json").exists()
