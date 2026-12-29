"""Publish compact original-bound session results without promoting unrun gates."""

import errno
import json
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native import session as native_session
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.preparation import publication as session_publication
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.reports.saved_origins import read_bound_case_report
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from tests.integration.local.native.session.publication_fixtures import (
    PopulatedReceiverWorld,
    assert_case_origins,
)
from tests.integration.local.native.session.session_fixtures import (
    SessionWorld,
    native_receiver_config,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)


@pytest.mark.parametrize(
    ("scope", "claim_review"),
    [("full", True), ("full", False), ("display", True)],
)
def test_session_complete_display_selection_cannot_award_full_gates(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    scope: str,
    *,
    claim_review: bool,
) -> None:
    """Actual selected bodies cannot supply the unrun inventory or a visual review."""
    snapshot, original_config, images, artifacts = session_inputs
    config = replace(
        native_receiver_config(),
        image=snapshot.image,
        source=original_config.source,
        build_id=snapshot.build_id,
        stock_sha256=original_config.stock_sha256,
        selectors=("frontend/" + scope, "transport/lifecycle"),
    )
    world = SessionWorld(native=True, build_id=snapshot.build_id)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=config,
        transport=FixtureTransport(world),
        images=images,
        artifacts=artifacts,
    )
    try:
        session.prepare()
        frontend = session.run("frontend/" + scope)
        assert frontend["status"] == "visual review pending"
        frontend_case = record(sequence(frontend["cases"])[0])
        assert frontend_case["behavior"] == frontend_case["diagnostics"] == "passed"
        assert record(frontend_case["declaration"])["frontend_scope"] == scope
        assert ("keyboard-arm" in world.effects) is (scope == "full")
        receiver_report = session.run("transport/lifecycle")
        assert receiver_report["status"] == "passed"
        receiver_case = record(sequence(receiver_report["cases"])[0])
        assert [
            record(row)["status"]
            for row in sequence(record(receiver_case["native_transport"])["checks"])
        ] == ["passed"] * 8
        aggregate = session.finish()
        assert aggregate["schema"] == 3
        assert aggregate["status"] == "visual review pending"
        assert aggregate["evidence_complete"] is True
        assert aggregate["cleanup_complete"] is True
        assert aggregate["session_error"] is None
        assert aggregate["image"] == snapshot.image
        assert aggregate["build_id"] == snapshot.build_id
        assert aggregate["full_frontend_receiver_gate"] is (scope == "full")
        assert aggregate["full_regression_gate"] is False
        assert aggregate["acceptance_complete"] is False
        assert {record(row)["case_id"] for row in sequence(aggregate["cases"])} == {
            "frontend/" + scope,
            "transport/lifecycle",
        }
        assert len(sequence(aggregate["receiver_checks"])) == len(RECEIVER_CASES)
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
        path = artifacts.path / "session-report.json"
        assert record(json.loads(path.read_bytes())) == aggregate
        assert validate_saved_run(path) == aggregate
        if claim_review:
            claimed = json.loads(path.read_bytes())
            claimed["cases"][0]["visual_acceptance"] = "accepted"
            path.write_bytes(json.dumps(claimed).encode())
            with pytest.raises(NativeError):
                validate_saved_run(path)
        else:
            assert_case_origins(aggregate, artifacts.path)
    finally:
        artifacts.close()


def test_final_session_publication_indexes_large_owned_case_reports(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real quota accepts a small index even when duplicated rows cannot fit."""
    snapshot, _, images, artifacts = session_inputs
    identifier = "receivers/stock_context_pointer_button"
    config = replace(
        native_receiver_config(), build_id=snapshot.build_id, selectors=(identifier,)
    )
    world = PopulatedReceiverWorld(native=True, build_id=snapshot.build_id)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )
    try:
        with session:
            assert session.run(identifier)["status"] == "passed"
        path = artifacts.path / "session-report.json"
        result = json.loads(path.read_bytes())
        origin, original = read_bound_case_report(
            root=artifacts.path,
            binding=result["report_evidence"][identifier],
            case_id=identifier,
            read_current=validate_saved_run,
        )
        probe = record(record(sequence(original["cases"])[0])["report"])
        provenance = record(probe["retained_operation_provenance"])
        assert len(sequence(provenance["operations"])) == 180
        previous_shape = {"cases": original["cases"], "reports": {identifier: original}}
        assert len(json.dumps(previous_shape).encode()) > artifacts.limits.artifact
        assert len(path.read_bytes()) < 4096
        assert "reports" not in result
        assert "report" not in result["cases"][0]
        assert result["cleanup_complete"] is True
        assert result["full_regression_gate"] is False
        assert validate_saved_run(path) == result
        composed = compose_saved_runs((path,), require=(identifier,))
        assert composed["status"] == "passed"
        assert record(record(composed["case_origins"])[identifier])[
            "case_report"
        ] == str(origin)
        assert "original_runs" not in composed
        assert world.allocations == world.removals
    finally:
        artifacts.close()


def test_final_session_publication_refusal_survives_secondary_refusal(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real exclusive final-path collision remains primary after owned cleanup."""
    snapshot, config, images, artifacts = session_inputs
    world = SessionWorld()
    session = NativeSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )

    def refused_emergency(**_facts: object) -> Path:
        raise OSError(errno.ENOSPC, "Independent publisher has no space")

    monkeypatch.setattr(
        session_publication, "retain_emergency_failure", refused_emergency
    )
    try:
        session.prepare()
        artifacts.put("session-report.json", b'{"existing":"must remain untouched"}\n')
        with pytest.raises(FileExistsError) as refused:
            session.finish()
        assert refused.value.errno == errno.EEXIST
        assert any(
            "Independent publisher has no space" in note
            for note in refused.value.__notes__
        )
        assert (artifacts.path / "session-report.json").read_bytes() == (
            b'{"existing":"must remain untouched"}\n'
        )
        context = json.loads((artifacts.path / "run-context.json").read_bytes())
        assert context["original_failure"]["operation"] == "publish-session-report"
        assert context["original_failure"]["errno"] == errno.EEXIST
        assert context["status"] == "running"
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()
