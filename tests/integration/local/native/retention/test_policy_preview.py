"""Finite eligibility and effect-free diagnostic-retention previews."""

import fcntl
import json
import subprocess
import time
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.cli import main
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.reports.retired import (
    DiagnosticEvidenceExpiredError,
    admit_retired_report,
    refuse_new_review,
)
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.native.retention.policy import RetentionPolicy
from batocera_gow.host.native.retention.protection import protect_evidence
from tests.integration.local.native.reports.producer_fixtures import (
    original_bytes,
    produced,
)
from tests.integration.local.native.retention.ownership_fixtures import (
    last_activity,
    owned,
    owner_policy,
)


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
