"""Qualification reuses only exact retired originals and refuses unavailable proof."""

import fcntl
import json
import os
import uuid
from dataclasses import replace
from pathlib import Path
from typing import NoReturn

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.native.retention.observation import UseObservation
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.native.retention.policy import RetentionPolicy
from batocera_gow.host.qualification.local import LocalChecks
from batocera_gow.host.qualification.packaged import PackagedChecks
from batocera_gow.host.qualification.workflow import (
    Qualification,
    preservation_evidence,
)
from batocera_gow.runtime import integration_cases
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.reports.producer_fixtures import (
    original_bytes,
    produced,
)
from tests.integration.local.output.reference_fixtures import scanner, synthetic_proc
from tests.integration.local.qualification.build_fixtures import (
    checkout_tree,
    selected44_checkout,
)
from tests.integration.local.qualification.packaged_fixtures import (
    ContainerBoundary,
    use_packaged_component_result,
)


@pytest.mark.parametrize("changed_image", [False, True])
def test_qualification_reuses_only_exact_prior_retired_original(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    changed_image: bool,
) -> None:
    """Retain exact original identity, not copied receipt authority."""
    path, world = produced(tmp_path / "original", ("transport/lifecycle",))
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("transport/lifecycle"),)
    )
    visibility = tmp_path / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    context = json.loads((path.parent / "run-context.json").read_bytes())
    retention = DiagnosticRetention(
        policy=RetentionPolicy(),
        references=scanner(root=visibility, proc=proc, system=system, containers=[]),
        observe=lambda _directory, _context: UseObservation(complete=True),
        now=lambda: float(context["last_activity_utc"]) + 1,
    )
    assert retention.retire(path.parent, report_path=path)["status"] == "retired"
    before = original_bytes(path.parent)
    requests = len(world.requests)
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    current = (
        replace(snapshot, image="sha256:" + "0" * 64) if changed_image else snapshot
    )
    use_packaged_component_result(monkeypatch)
    boundary = ContainerBoundary()

    def no_native() -> NoReturn:
        pytest.fail("Prior completion cannot authorize a new native query")

    with Artifacts(tmp_path / "qualification", uuid.uuid4().hex) as artifacts:
        result = Qualification(
            snapshot=current,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native,
            artifacts=artifacts,
            saved_runs=(path,),
        ).run()
        assert result["full_qualification"] is (not changed_image)
        if not changed_image:
            saved = validate_saved_run(artifacts.path / "saved-native-composition.json")
            assert record(saved["composition"])["from_runs"] == [str(path.resolve())]
            assert record(saved["case_origins"]) == {
                "transport/lifecycle": {"run": str(path), "case_report": str(path)}
            }
            assert sequence(saved["cases"]) == [
                {
                    "case_id": "transport/lifecycle",
                    "status": "passed",
                    "behavior": "passed",
                    "diagnostics": "passed",
                    "visual_acceptance": "not-required",
                    "reached_stages": [
                        "preparation",
                        "startup",
                        "scenario",
                        "cleanup",
                        "rendered",
                    ],
                    "cleanup": {"status": "passed"},
                }
            ]
        assert not list(artifacts.path.rglob("retention-completion.json"))
        assert not list(artifacts.path.rglob("artifact-owner.json"))
    assert original_bytes(path.parent) == before
    assert len(world.requests) == requests


def test_resume_refuses_busy_original_before_use_without_writing_sources(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A held original review consumer cannot race effectful qualification reuse."""
    path, _world = produced(tmp_path / "original", ("transport/lifecycle",))
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("transport/lifecycle"),)
    )
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    use_packaged_component_result(monkeypatch)
    boundary = ContainerBoundary()

    def no_native() -> NoReturn:
        pytest.fail("Qualification must not contact a target")

    with Artifacts(tmp_path / "original-qualification", uuid.uuid4().hex) as artifacts:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native,
            artifacts=artifacts,
            saved_runs=(path,),
        ).run()
        assert result["full_qualification"] is True
        report_path = artifacts.path / "qualification-report.json"
    original = original_bytes(path.parent)
    qualification = original_bytes(report_path.parent)
    descriptor = os.open(path.parent / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with Artifacts(tmp_path / "resumed", uuid.uuid4().hex) as artifacts:
            with pytest.raises(NativeError, match="active exclusive owner"):
                Qualification.resume_review(
                    snapshot=snapshot,
                    report_path=report_path,
                    reviewed_paths=(path,),
                    stock_manifest=stock,
                    preservation=preservation_evidence(snapshot, manifest, stock),
                    build_id=snapshot.build_id,
                    selection=ImageSelection.from_record(json.loads(path.read_bytes())),
                    artifacts=artifacts,
                )
            assert not (artifacts.path / "qualification-report.json").exists()
        assert validate_saved_run(path)["status"] == "passed"
    finally:
        os.close(descriptor)
    assert original_bytes(path.parent) == original
    assert original_bytes(report_path.parent) == qualification


def test_expired_failed_original_cannot_be_promoted_by_qualification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expiry never supplies the original frontend's missing machine proof."""
    path, world = produced(
        root=tmp_path / "failed", selectors=("frontend/full",), missing_resolution=True
    )
    assert json.loads(path.read_bytes())["status"] == "failed"
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("frontend/full"),)
    )
    visibility = tmp_path / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    context = json.loads((path.parent / "run-context.json").read_bytes())
    retention = DiagnosticRetention(
        policy=RetentionPolicy(),
        references=scanner(root=visibility, proc=proc, system=system, containers=[]),
        observe=lambda _directory, _context: UseObservation(complete=True),
        now=lambda: float(context["last_activity_utc"]) + 259201,
    )
    assert retention.retire(path.parent)["status"] == "retired"
    before = original_bytes(path.parent)
    requests = len(world.requests)
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    use_packaged_component_result(monkeypatch)
    boundary = ContainerBoundary()

    def no_native() -> NoReturn:
        pytest.fail("Expired diagnostics cannot authorize native effects")

    with Artifacts(tmp_path / "qualification", uuid.uuid4().hex) as artifacts:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native,
            artifacts=artifacts,
            saved_runs=(path,),
        ).run()
        assert result["status"] == "failed"
        assert result["full_qualification"] is False
        assert (
            record(record(result["phases"])["native"])["failure"]
            == "invalid-explicit-saved-native"
        )
    assert original_bytes(path.parent) == before
    assert len(world.requests) == requests
