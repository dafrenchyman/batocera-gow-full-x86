"""Keep complete receiver ownership distinct from independently selected leaves."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native import session as native_session
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from tests.integration.local.native.session.session_fixtures import (
    SessionWorld,
    native_receiver_config,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)


def test_native_session_combined_receivers_retains_independent_eight_phase_proof(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A complete receiver selection retains real reductions, not five pass flags."""
    snapshot, _config, images, artifacts = session_inputs
    config = replace(native_receiver_config(), build_id=snapshot.build_id)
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
        with session:
            assert session.run("frontend/full")["status"] == "visual review pending"
            report = session.run("transport")
            assert report["status"] == "passed"
            assert [
                (record(row)["name"], record(row)["status"])
                for row in sequence(report["receiver_checks"])
            ] == [(name, "passed") for name in RECEIVER_CASES]
            receiver = record(sequence(report["cases"])[0])
            proof = record(receiver["native_transport"])
            expected = record(proof["expected"])
            owner = record(receiver["ownership"])
            assert owner["case_id"] == expected["run_id"]
            assert owner["container_id"] == expected["container_id"]
            directory = (
                artifacts.path
                / Path(
                    text(record(session.report_evidence["transport/lifecycle"])["path"])
                ).parent
                / text(receiver["artifact_directory"])
            )
            root_record = record(proof["root"])
            root_raw = (directory / text(root_record["raw_path"])).read_bytes()
            consumer_name = "receivers-native-transport-consumers-raw.json"
            consumer_raw = (directory / consumer_name).read_bytes()
            root_receipt = record(json.loads(root_raw))
            consumer_receipt = record(json.loads(consumer_raw))
            for key in (
                "run_id",
                "image",
                "build_id",
                "container_id",
                "home",
                "control",
            ):
                assert record(root_receipt["binding"])[key] == expected[key]
                assert record(consumer_receipt["binding"])[key] == expected[key]
            assert (
                record(record(root_receipt["preparation"])["final"])["source"]
                == expected["final_source"]
            )
            phases = (
                "normal-native-initial",
                "normal-x11-active",
                "normal-native-return",
                "hold-source",
                "remove-source",
                "hold-final",
                "remove-final",
                "complete",
            )
            assert (
                tuple(record(row)["name"] for row in sequence(root_receipt["cases"]))
                == phases
            )
            assert (
                tuple(
                    record(row)["name"] for row in sequence(consumer_receipt["cases"])
                )
                == phases
            )
            assert [record(row)["status"] for row in sequence(proof["checks"])] == [
                "passed"
            ] * 8
            captures = record(receiver["captures"])
            assert captures[text(root_record["raw_path"])] == root_record["raw_path"]
            assert captures[consumer_name] == consumer_name
            allocations = list(world.allocations)
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_frontend_receiver_gate"] is True
        assert aggregate["full_regression_gate"] is False
        assert aggregate["cleanup_complete"] is True
        assert world.allocations == allocations == ["frontend", "receivers"]
        assert world.removals == allocations
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "selected",
    [(RECEIVER_CASES[0],), RECEIVER_CASES],
    ids=["single", "five-independent"],
)
def test_native_selected_receivers_do_not_supply_same_context_eight_proof(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    selected: tuple[str, ...],
) -> None:
    """A named subset stays selected; five separate owners still cannot supply eight."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld(native=True, diagnostics=False, build_id=snapshot.build_id)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=replace(
            native_receiver_config(),
            build_id=snapshot.build_id,
            selectors=("frontend/full", *("receivers/" + name for name in selected)),
        ),
        transport=FixtureTransport(world),
        images=images,
        artifacts=artifacts,
    )
    try:
        with session:
            assert session.run("frontend/full")["status"] == "visual review pending"
            for name in selected:
                report = session.run("receivers/" + name)
                assert report["status"] == "passed"
                assert [
                    (record(row)["name"], record(row)["status"])
                    for row in sequence(report["receiver_checks"])
                ] == [
                    (case, "passed" if case == name else "not-run")
                    for case in RECEIVER_CASES
                ]
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["status"] == "visual review pending"
        assert aggregate["full_frontend_receiver_gate"] is False
        assert aggregate["full_regression_gate"] is False
        assert aggregate["acceptance_complete"] is False
        assert aggregate["evidence_complete"] is True
        assert aggregate["cleanup_complete"] is True
        assert not list(artifacts.path.rglob("*native-transport*-raw.json"))
        assert world.allocations == ["frontend", *(["receivers"] * len(selected))]
        assert world.removals == world.allocations
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


@pytest.mark.parametrize("group_first", [True, False])
def test_native_receiver_group_and_selected_case_refuse_mixing_before_allocation(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    *,
    group_first: bool,
) -> None:
    """An explicit complete or selected receiver run never authorizes a second form."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld(
        native=True, diagnostics=group_first, build_id=snapshot.build_id
    )
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=replace(
            native_receiver_config(),
            build_id=snapshot.build_id,
            selectors=("receivers",),
        ),
        transport=FixtureTransport(world),
        images=images,
        artifacts=artifacts,
    )
    first, second = (
        ("receivers", "receivers/" + RECEIVER_CASES[0])
        if group_first
        else ("receivers/" + RECEIVER_CASES[0], "receivers")
    )
    try:
        with session:
            assert session.run(first)["status"] == "passed"
            allocated = list(world.allocations)
            with pytest.raises(NativeError):
                session.run(second)
            assert (
                world.allocations
                == allocated
                == ["receivers"] * (5 if group_first else 1)
            )
        assert world.removals == allocated
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["cleanup_complete"] is True
    finally:
        artifacts.close()
