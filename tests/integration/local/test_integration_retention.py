"""Tiny owned filesystem/process retention and actual saved-producer admission."""

import ctypes
import errno
import fcntl
import json
import os
import select
import shutil
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from threading import Event, get_native_id

import pytest

from batocera_gow.host.integration_report import compose_saved_runs, validate_saved_run
from batocera_gow.host.integration_results import RunContext
from batocera_gow.host.integration_retention import (
    DEFAULT_EXPIRY_SECONDS,
    AuthorizedUseObserver,
    DiagnosticEvidenceExpiredError,
    DiagnosticRetention,
    RetentionPolicy,
    UseObservation,
    admit_retired_case,
    admit_retired_report,
    hold_publisher,
    protect_evidence,
    refuse_new_review,
    register_owner,
)
from batocera_gow.host.native_artifacts import ArtifactLimits, Artifacts
from batocera_gow.host.native_integration import (
    main,
    review_mrboom_artifacts,
    review_xemu_artifacts,
    review_xenia_artifacts,
)
from batocera_gow.host.native_remote import NativeError, record, sequence
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.test_output_references import (
    FIXTURE,
    container,
    scanner,
    synthetic_proc,
)
from tests.integration.local.test_saved_integration_results import (
    original_bytes,
    produced,
)


def owned(
    root: Path, *, ended: bool = True, limits: ArtifactLimits | None = None
) -> Path:
    """Use the maintained publisher/checkpoints, never a handwritten pass row."""
    with Artifacts(
        root=root / "history", run_id=uuid.uuid4().hex, limits=limits
    ) as artifacts:
        register_owner(artifacts)
        context = RunContext(artifacts, {"mode": "packaged", "stage": "preparation"})
        artifacts.put("private.log", b"private failure observation")
        artifacts.put("second.log", b"another attributed failure observation")
        artifacts.put("original-private.json", b'{"raw":"private child bytes"}')
        context.failed("fixture-operation", OSError(5, "original private failure"))
        if ended:
            context.settled("failed", cleanup_complete=True)
        else:
            context.close()
        return artifacts.path


def owner_policy(
    root: Path,
    *,
    now: float,
    containers: list[dict[str, object]] | None = None,
    complete: bool = True,
) -> DiagnosticRetention:
    """Run actual filesystem and Docker-transcript reference inspection."""
    root.mkdir(parents=True, exist_ok=True)
    proc, system = synthetic_proc(root)
    references = scanner(
        root=root, proc=proc, system=system, containers=containers or []
    )
    return DiagnosticRetention(
        policy=RetentionPolicy(),
        references=references,
        observe=lambda _directory, _context: UseObservation(complete=complete),
        now=lambda: now,
    )


def last_activity(path: Path) -> float:
    """Read the original durable activity boundary used by the fake clock."""
    return float(
        json.loads((path / "run-context.json").read_bytes())["last_activity_utc"]
    )


def nested_owned(
    root: Path,
    *,
    limits: ArtifactLimits,
    parent_payloads: tuple[int, ...] = (),
    child_bytes: int = 16,
    sibling_bytes: int = 0,
) -> tuple[Path, Path]:
    """Exercise original shared budget owners through real nested publishers."""
    with Artifacts(root / "history", uuid.uuid4().hex, limits=limits) as parent:
        parent_context = RunContext(parent, {"mode": "packaged"})
        for index, size in enumerate(parent_payloads):
            parent.put("parent-" + str(index) + ".log", b"p" * size)
        child_path: Path | None = None
        for size in (child_bytes, sibling_bytes):
            if not size:
                continue
            with Artifacts(
                parent.path, uuid.uuid4().hex, parent=parent, case_id="owned-case"
            ) as child:
                context = RunContext(child, {"mode": "packaged"})
                child.put("private.log", b"c" * size)
                context.failed("case", OSError(5, "original owned case failure"))
                context.settled("failed", cleanup_complete=True)
                if child_path is None:
                    child_path = child.path
        parent_context.failed("session", OSError(5, "original owned session failure"))
        parent_context.settled("failed", cleanup_complete=True)
        assert child_path is not None
        return parent.path, child_path


def test_three_days_expires_with_abundant_capacity_and_preserves_original_failure(
    tmp_path: Path,
) -> None:
    """Free space does not postpone finite expiry or rewrite the original failure."""
    path = owned(tmp_path)
    original = (path / "run-context.json").read_bytes()
    before = original_bytes(path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259199)
    assert retention.preview(path)["eligibility"] == "retained"
    assert original_bytes(path) == before
    assert retention.retire(path)["status"] == "deferred"
    expired = DiagnosticRetention(
        policy=RetentionPolicy(),
        references=retention.references,
        observe=retention.observe,
        now=lambda: last_activity(path) + 259201,
    )
    result = expired.retire(path)
    assert result["status"] == "retired"
    assert not (path / "private.log").exists()
    assert (path / "run-context.json").read_bytes() == original
    with pytest.raises(NativeError, match="expired"):
        admit_retired_report(path / "report.json", {}, json.loads(original))
    with pytest.raises(NativeError, match="Retired captures"):
        refuse_new_review(path)


def test_report_and_list_show_due_and_recorded_expiry_without_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The public commands inspect exactly the given owner and never act on it."""
    path = owned(tmp_path)
    now = last_activity(path) + 259201
    monkeypatch.setattr(time, "time", lambda: now)

    def check_readonly(*, retired: bool) -> None:
        before = original_bytes(path.parent)
        with monkeypatch.context() as patch:

            def forbid_effect(*_args: object, **_kwargs: object) -> None:
                pytest.fail("List/report must not lock, publish or start a process")

            patch.setattr(fcntl, "flock", forbid_effect)
            patch.setattr(Artifacts, "put", forbid_effect)
            patch.setattr(subprocess, "Popen", forbid_effect)
            for operation, expected in (("list", 0), ("report", 1)):
                assert main([operation, "--from-run", str(path)]) == expected
                summary = json.loads(capsys.readouterr().out)
                assert summary["diagnostic_retention"] == [
                    {
                        "eligibility": "expired",
                        "retirement": "retired" if retired else None,
                    }
                ]
                assert str(path) not in json.dumps(summary)
        assert original_bytes(path.parent) == before

    check_readonly(retired=False)
    retention = owner_policy(tmp_path / "visibility", now=now)
    assert retention.retire(path)["status"] == "retired"
    # A later clock or policy change does not undo the recorded eligibility.
    now = last_activity(path) + 1
    check_readonly(retired=True)


def test_settled_development_success_expires_without_packaged_approval(
    tmp_path: Path,
) -> None:
    """A passed development workflow is age-expirable, never packaged proof."""
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        path = artifacts.path
        context = RunContext(artifacts, {"mode": "development"})
        artifacts.put("private.log", b"private development observations")
        artifacts.put(
            "session-report.json", b'{"mode":"development","status":"passed"}'
        )
        context.settled("passed", cleanup_complete=True)
    report = path / "session-report.json"
    original = report.read_bytes()
    current = last_activity(path)
    younger = owner_policy(tmp_path / "young", now=current + 1)
    assert younger.preview(path)["eligibility"] == "retained"
    assert younger.retire(path)["reason"] == "retained"
    assert (path / "private.log").is_file()

    due = owner_policy(tmp_path / "due", now=current + 259201)
    assert due.preview(path)["eligibility"] == "expired"
    assert due.retire(path)["status"] == "retired"
    assert report.read_bytes() == original
    assert not (path / "private.log").exists()
    with pytest.raises(DiagnosticEvidenceExpiredError):
        admit_retired_report(report, {}, context.state)


@pytest.mark.parametrize("interval", [0, -1, float("inf"), float("nan"), True])
def test_invalid_expiry_cannot_disable_finite_retention(interval: float) -> None:
    """Invalid intervals cannot disable bounded diagnostic retention."""
    with pytest.raises(NativeError, match="positive finite"):
        RetentionPolicy(expiry_seconds=interval)


def test_closed_unended_workflow_expires_after_actual_reconciliation(
    tmp_path: Path,
) -> None:
    """A live SDK creator is not a permanent resource or ownership claim."""
    path = owned(tmp_path, ended=False)
    now = last_activity(path) + 259201
    context = (path / "run-context.json").read_bytes()
    unknown = owner_policy(tmp_path / "unknown", now=now, complete=False)
    assert unknown.preview(path)["eligibility"] == "deferred-unreconciled"
    assert unknown.retire(path)["reason"] == "unknown-or-active-resource"
    assert (path / "private.log").exists()
    retention = owner_policy(tmp_path / "visibility", now=now)
    with protect_evidence((path,)):
        assert retention.retire(path)["reason"] == "active-owner"
    assert retention.retire(path)["status"] == "retired"
    assert (path / "run-context.json").read_bytes() == context
    assert "ended_utc" not in json.loads(context)
    assert (
        RetentionPolicy().eligibility(
            context={"last_activity_utc": 200}, now=100, reviewed=False
        )
        == "deferred-unknown-clock"
    )
    assert (
        RetentionPolicy().eligibility(context={}, now=300000, reviewed=False)
        == "deferred-unknown-clock"
    )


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


@pytest.mark.parametrize("reviewed", [False, True])
def test_preview_admits_only_complete_original_selection_without_effects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, reviewed: bool
) -> None:
    """Actual complete producer acceptance, not a pass flag, sets eligibility."""
    if reviewed:
        report_path, world = produced(tmp_path / "producer", ("transport/lifecycle",))
    else:
        report_path, world = produced(
            root=tmp_path / "producer",
            selectors=("frontend/full",),
            missing_resolution=True,
        )
        report = json.loads(report_path.read_bytes())
        # Deliberately lost resolution transfer keeps this original failed.
        # Preview cannot infer missing proof from captures or review status.
        assert report["status"] == "failed"
        assert report["acceptance_complete"] is False
    directory = report_path.parent
    retention = owner_policy(tmp_path / "visibility", now=last_activity(directory) + 1)
    before = original_bytes(directory.parent)
    requests = len(world.requests)

    def refuse_effect(*_args: object, **_kwargs: object) -> None:
        message = "Preview must not lock, reopen, register, query or publish"
        raise AssertionError(message)

    with monkeypatch.context() as patch:
        patch.setattr(fcntl, "flock", refuse_effect)
        patch.setattr(Artifacts, "reopen_retention", refuse_effect)
        patch.setattr(Artifacts, "register_retention_owner", refuse_effect)
        patch.setattr(Artifacts, "put", refuse_effect)
        patch.setattr(retention.references, "protected", refuse_effect)
        patch.setattr(retention, "observe", refuse_effect)
        patch.setattr(world, "request", refuse_effect)
        result = retention.preview(directory)
    assert result == {
        "directory": str(directory),
        "eligibility": "reviewed-success" if reviewed else "retained",
        "retirement": None,
    }
    assert original_bytes(directory.parent) == before
    assert len(world.requests) == requests


@pytest.mark.parametrize("damage", ["missing", "unsafe", "corrupt", "unknown"])
def test_preview_refuses_unexpected_loss_and_untrusted_retirement(
    tmp_path: Path, damage: str
) -> None:
    """A read-only preview cannot adopt missing originals or adjacent receipts."""
    directory = owned(tmp_path)
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(directory) + 259201
    )
    if damage == "missing":
        (directory / "private.log").unlink()
    elif damage == "unsafe":
        (directory / "private.log").chmod(0o644)
    else:
        receipt = directory / "retention-completion.json"
        receipt.write_bytes(b"{" if damage == "corrupt" else b'{"schema":999}')
        receipt.chmod(0o600)
    before = original_bytes(directory.parent)
    with pytest.raises((NativeError, OSError)):
        retention.preview(directory)
    assert original_bytes(directory.parent) == before


def test_actual_saved_producer_retirement_retains_prior_case_not_new_review(
    tmp_path: Path,
) -> None:
    """Exact original acceptance survives retirement without granting new review."""
    path, _world = produced(tmp_path / "producer", ("transport/lifecycle",))
    # Registration must originate before effects. The producer now registers
    # through RunContext; tests do not synthesize an owner from a historic path.
    assert (path.parent / "artifact-owner.json").is_file()
    report = json.loads(path.read_bytes())
    context = json.loads((path.parent / "run-context.json").read_bytes())
    assert report["status"] == "passed"
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(path.parent) + 1
    )
    assert retention.retire(path.parent, report_path=path)["status"] == "retired"
    assert admit_retired_report(path=path, report=report, context=context) == report
    row = record(sequence(report["cases"])[0])
    case_directory = path.parent / str(row["artifact_directory"])
    assert (
        admit_retired_case(
            directory=case_directory,
            row=row,
            definition=get_case("transport/lifecycle"),
            selection=ImageSelection.from_record(report),
        )
        == row
    )
    changed = {**row, "image": "sha256:" + "0" * 64}
    with pytest.raises(NativeError, match="new approval"):
        admit_retired_case(
            directory=case_directory,
            row=changed,
            definition=get_case("transport/lifecycle"),
            selection=ImageSelection.from_record(report),
        )
    with pytest.raises(NativeError, match="new content review"):
        refuse_new_review(path.parent)
    before = original_bytes(path.parent)

    assert validate_saved_run(path) == report
    assert (
        compose_saved_runs((path,), require=("transport/lifecycle",))["status"]
        == "passed"
    )
    assert original_bytes(path.parent) == before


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


def test_actual_crashed_owner_uses_durable_activity_without_inventing_end(
    tmp_path: Path,
) -> None:
    """A real crashed owner expires from activity while its end stays unknown."""
    fixture = Path(__file__).with_name("retention_process_fixture.py")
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


def test_only_exact_owned_retention_descriptors_are_exempt_not_other_same_uid_child(
    tmp_path: Path,
) -> None:
    """Only exact held retention descriptions are exempt from live-use protection."""
    candidate = owned(tmp_path / "case")
    payload = candidate / "private.log"
    proc, system = synthetic_proc(tmp_path)
    (proc / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    references = scanner(root=tmp_path, proc=proc, system=system, containers=[])
    with Artifacts.reopen_retention(candidate) as artifacts:
        foreground = os.open(
            candidate / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW
        )
        try:
            fcntl.flock(foreground, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with artifacts.retention_transaction():
                descriptors = (
                    artifacts.descriptor,
                    artifacts.history_descriptor,
                    artifacts.quota_descriptor,
                    foreground,
                )
                assert candidate in references.protected((candidate,))
                assert (
                    references.protected(
                        (candidate,), retention_descriptors=descriptors
                    )
                    == {}
                )
                with payload.open("rb") as stream:
                    assert candidate in references.protected(
                        (candidate,), retention_descriptors=descriptors
                    )
                    refused = references.protected(
                        (candidate,), retention_descriptors=(stream.fileno(),)
                    )
                    assert refused[candidate].startswith("unknown use:")
                # Qualified interpreter and fixed maintained fixture; never a shell.
                with subprocess.Popen(  # noqa: S603
                    args=[sys.executable, "-S", str(FIXTURE), "hold"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                ) as child:
                    assert child.stdin is not None
                    assert child.stdout is not None
                    try:
                        child.stdin.write(
                            json.dumps({"path": str(payload), "kind": "open"}) + "\n"
                        )
                        child.stdin.flush()
                        assert child.stdout.readline().strip() == "ready"
                        (proc / str(child.pid)).symlink_to(
                            Path("/proc") / str(child.pid), target_is_directory=True
                        )
                        protected = references.protected(
                            (candidate,), retention_descriptors=descriptors
                        )
                        assert protected[candidate] == f"process {child.pid} open file"
                    finally:
                        child.communicate(input="\n", timeout=5)
                assert child.returncode == 0
        finally:
            os.close(foreground)


def test_reused_descriptor_during_real_scan_is_unknown_not_exempt(
    tmp_path: Path,
) -> None:
    """FD number reuse during an actual subprocess scan cannot exempt new data."""
    candidate = owned(tmp_path / "case")
    control = tmp_path / "control"
    control.mkdir(mode=0o700)
    os.mkfifo(control / "ready", 0o600)
    os.mkfifo(control / "continue", 0o600)
    proc, system = synthetic_proc(tmp_path)
    (proc / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    references = scanner(root=tmp_path, proc=proc, system=system, containers=[])
    fixture = Path(__file__).with_name("retention_process_fixture.py")
    references.docker = [sys.executable, str(fixture), "docker-gate"]
    references.environment["RETENTION_GATE_ROOT"] = str(control)
    with ExitStack() as stack:
        ready_fd = os.open(control / "ready", os.O_RDWR | os.O_NONBLOCK)
        stack.callback(os.close, ready_fd)
        continue_fd = os.open(control / "continue", os.O_RDWR | os.O_NONBLOCK)
        stack.callback(os.close, continue_fd)
        artifacts = stack.enter_context(Artifacts.reopen_retention(candidate))
        foreground = os.open(
            candidate / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW
        )
        stack.callback(os.close, foreground)
        fcntl.flock(foreground, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with (
            artifacts.retention_transaction(),
            ThreadPoolExecutor(max_workers=1) as workers,
        ):
            descriptors = (
                artifacts.descriptor,
                artifacts.history_descriptor,
                artifacts.quota_descriptor,
                foreground,
            )
            result = workers.submit(
                references.protected, (candidate,), retention_descriptors=descriptors
            )
            readable, _, _ = select.select([ready_fd], [], [], 5)
            assert readable
            assert os.read(ready_fd, 1) == b"r"
            replacement = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.dup2(replacement, artifacts.descriptor)
            finally:
                os.close(replacement)
            os.write(continue_fd, b"c")
            assert result.result(timeout=5)[candidate].startswith("unknown use:")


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


def test_only_the_held_open_description_can_be_exempted(tmp_path: Path) -> None:
    """An unheld same-inode lock descriptor cannot claim a held-description waiver."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    with ExitStack() as stack:
        artifacts = stack.enter_context(Artifacts.reopen_retention(path))
        held = os.open(path / ".foreground-owner", os.O_RDWR | os.O_NOFOLLOW)
        stack.callback(os.close, held)
        fcntl.flock(held, fcntl.LOCK_EX)
        unheld = os.open(path / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
        stack.callback(os.close, unheld)
        with artifacts.retention_transaction():
            common = (
                artifacts.descriptor,
                artifacts.history_descriptor,
                artifacts.quota_descriptor,
            )
            refused = retention.references.protected(
                (path,), retention_descriptors=(*common, unheld)
            )
            assert path in refused
            assert "unknown use" in refused[path]
            assert (
                retention.references.protected(
                    (path,), retention_descriptors=(*common, held)
                )
                == {}
            )


def _hold_unshared_reference(
    path: Path,
    publisher_descriptor: int,
    ready: Event,
    finish: Event,
    thread_ids: list[int],
) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    close_range = libc.close_range
    close_range.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_uint]
    close_range.restype = ctypes.c_int
    try:
        # CLOSE_RANGE_UNSHARE copies this task's descriptor table
        # without dropping any actual descriptors.
        if close_range(0x7FFFFFFF, 0xFFFFFFFF, 2) != 0:
            raise OSError(ctypes.get_errno(), "thread FD unshare failed")
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.dup2(descriptor, publisher_descriptor)
        finally:
            os.close(descriptor)
        try:
            thread_ids.append(get_native_id())
            ready.set()
            if not finish.wait(5):
                message = "thread reference was not released"
                raise TimeoutError(message)
        finally:
            os.close(publisher_descriptor)
    finally:
        ready.set()


def test_unshared_thread_same_descriptor_is_not_a_retention_exemption(
    tmp_path: Path,
) -> None:
    """An independently opened same-number directory remains an actual reader."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    ready, finish = Event(), Event()
    thread_ids: list[int] = []
    with ExitStack() as stack:
        artifacts = stack.enter_context(Artifacts.reopen_retention(path))
        held = os.open(path / ".foreground-owner", os.O_RDWR | os.O_NOFOLLOW)
        stack.callback(os.close, held)
        fcntl.flock(held, fcntl.LOCK_EX)

        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                _hold_unshared_reference,
                path=path,
                publisher_descriptor=artifacts.descriptor,
                ready=ready,
                finish=finish,
                thread_ids=thread_ids,
            )
            try:
                assert ready.wait(5)
                if not thread_ids:
                    future.result(timeout=5)
                process = tmp_path / "visibility/proc/123"
                process.rename(process.with_name(str(os.getpid())))
                process = process.with_name(str(os.getpid()))
                task = process / "task" / str(thread_ids[0])
                shutil.copytree(
                    process,
                    task,
                    symlinks=True,
                    ignore=shutil.ignore_patterns("task", "fd"),
                )
                (task / "fd").symlink_to(f"/proc/self/task/{thread_ids[0]}/fd")
                with artifacts.retention_transaction():
                    protected = retention.references.protected(
                        (path,),
                        retention_descriptors=(
                            artifacts.descriptor,
                            artifacts.history_descriptor,
                            artifacts.quota_descriptor,
                            held,
                        ),
                    )
                assert path in protected
                assert "open file" in protected[path]
                assert (path / "private.log").is_file()
            finally:
                finish.set()
                future.result(timeout=5)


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


@pytest.mark.parametrize("reviewer", ["mrboom", "xenia", "xemu"])
def test_specialized_review_refuses_expired_original_before_any_new_publication(
    tmp_path: Path,
    reviewer: str,
) -> None:
    """Specialized review refuses retired captures without publishing new records."""
    directory = owned(tmp_path)
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(directory) + 259201
    )
    assert retention.retire(directory)["status"] == "retired"
    before = original_bytes(directory)
    if reviewer == "mrboom":
        with pytest.raises(NativeError, match="Retired captures"):
            review_mrboom_artifacts(
                report_path=directory / "report.json",
                stock_manifest=tmp_path / "not-opened.json",
                reviewer="fixture",
                accepted=(),
            )
    else:
        review = (
            review_xenia_artifacts if reviewer == "xenia" else review_xemu_artifacts
        )
        with pytest.raises(NativeError, match="Retired captures"):
            review(
                report_path=directory / "report.json",
                stock_manifest=tmp_path / "not-opened.json",
                reviewer="fixture",
                judgments={},
                project_root=tmp_path,
            )
    assert original_bytes(directory) == before


def test_copied_completion_cannot_adopt_original_approved_identity(
    tmp_path: Path,
) -> None:
    """A copied receipt cannot adopt the original approved owner identity."""
    path, _world = produced(tmp_path / "producer", ("transport/lifecycle",))
    report = validate_saved_run(path)
    context = json.loads((path.parent / "run-context.json").read_bytes())
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(path.parent) + 1
    )
    assert retention.retire(path.parent, report_path=path)["status"] == "retired"
    copied = tmp_path / "copied"
    shutil.copytree(path.parent, copied)
    with pytest.raises(NativeError, match="owner changed"):
        admit_retired_report(path=copied / path.name, report=report, context=context)
    assert validate_saved_run(path) == report


def test_original_resource_observer_never_replays_saved_authority(
    tmp_path: Path,
) -> None:
    """Saved authority cannot authorize fresh original-resource inspection."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)

    def unauthorized(_request: dict[str, object], _timeout: float) -> dict[str, object]:
        message = "Saved context must not grant a target query"
        raise AssertionError(message)

    observer = AuthorizedUseObserver(
        references=retention.references,
        request=unauthorized,
        target="fresh-target",
        target_kind="ssh",
        host_root="/authorized-root",
    )
    context = json.loads((path / "run-context.json").read_bytes())
    context.update(
        target="old-target",
        target_kind="ssh",
        host_root="/old-root",
        cleanup_complete=True,
    )
    result = observer(path, context)
    assert result.complete is False
    assert result.protected == ("fresh-original-target-authority-unavailable",)


def test_resource_observer_keeps_original_allocation_and_saved_upload_separate(
    tmp_path: Path,
) -> None:
    """Host serialization never promotes a component callback to target proof."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    original: dict[str, object] = {
        "case_id": "original-allocation",
        "target": "fresh-target",
        "target_kind": "ssh",
        "host_root": "/authorized-root",
        "development_snapshot": None,
        "development_mounts": [],
        "retention_snapshot": None,
        "retention_resources": {"development_snapshot": None},
    }
    configuration = {
        "development_snapshot": "saved-snapshot",
        "development_mounts": [{"source": "saved-runtime", "target": "/runtime"}],
    }
    owner = {"case_id": "original-allocation", "configuration": configuration}
    snapshot = {"snapshot": "saved-snapshot", "pin": [1, 2, 3, 4, 5]}
    before = json.dumps(original, sort_keys=True)
    calls: list[dict[str, object]] = []

    def observe(request: dict[str, object], _timeout: float) -> dict[str, object]:
        calls.append(request)
        assert request["retention_original"] == original
        assert request["retention_upload"] == {"request": owner, "snapshot": snapshot}
        assert request["development_snapshot"] == configuration["development_snapshot"]
        assert request["development_mounts"] == configuration["development_mounts"]
        assert request["retention_snapshot"] == snapshot
        return {"complete": False, "protected": ["component-is-not-target-proof"]}

    context = json.loads((path / "run-context.json").read_bytes())
    context.update(
        target="fresh-target",
        target_kind="ssh",
        host_root="/authorized-root",
        retention_originals=[original],
        retention_snapshot=snapshot,
        owned_requests={"image-reservation": owner},
    )
    observer = AuthorizedUseObserver(
        references=retention.references,
        request=observe,
        target="fresh-target",
        target_kind="ssh",
        host_root="/authorized-root",
    )
    result = observer(path, context)
    assert len(calls) == 1
    assert result == UseObservation(
        complete=False, protected=("component-is-not-target-proof",)
    )
    assert json.dumps(original, sort_keys=True) == before
