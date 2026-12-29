"""Preserve selected media and cleanup barriers across independent case owners."""

import json
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native import session as native_session
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.runtime.integration_cases import resolve_selectors
from tests.integration.local.native.emulators.matrix_fixtures import matrix_config
from tests.integration.local.native.emulators.provider_fixtures import (
    MatrixProviderTransport,
)
from tests.integration.local.native.session.session_fixtures import SessionWorld
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)


@pytest.mark.parametrize("debug", ["0", "1"])
def test_session_consumes_recorded_case_selection_without_leaking_to_other_cases(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    debug: str,
) -> None:
    """Replay the selected media through normal case validation and private evidence."""
    snapshot, _config, images, artifacts = session_inputs
    selection_path = artifacts.path / "original-selection.json"
    selection_path.write_text(
        json.dumps(
            {
                "schema": 1,
                "system": "nes",
                "entry": "nes/private-title.nes",
                "identity": "2" * 32,
                "members": [["private-title", [1, 2, 3, 4], 1]],
            }
        ),
        encoding="utf-8",
    )
    selection_path.chmod(0o600)
    selected = read_reproduction_record(selection_path)
    config = replace(
        matrix_config(),
        build_id=snapshot.build_id,
        case_selections={"nes/fceumm": selected},
        debug=debug,
    )
    world = SessionWorld()
    world.debug = debug
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )
    try:
        with session:
            assert session.run("frontend/full")["status"] == "visual review pending"
            assert session.run("snes/snes9x")["status"] == "passed"
            assert not any(
                request["action"] == "seed_selection" for request in world.requests
            )
            previous_effects = len(world.effects)
            report = session.run("nes/fceumm")
            assert report["status"] == "passed"
            evidence = record(session.report_evidence["nes/fceumm"])
            row = record(sequence(report["cases"])[0])
            directory = (artifacts.path / text(evidence["path"])).parent / text(
                row["artifact_directory"]
            )
            retained = read_reproduction_record(directory / "nes-fceumm-selection.json")
            assert retained == selected
            probe = record(
                json.loads((directory / "nes-fceumm-emulator-probe.json").read_bytes())
            )
            assert record(probe["media"])["identity"] == "2" * 32
            case_effects = world.effects[previous_effects:]
            assert case_effects.index("reproduction") < case_effects.index("input")
            created = [
                request for request in world.requests if request["action"] == "create"
            ]
            assert len(created) == 3
            assert all(
                "GOW_DEBUG=" + debug
                in sequence(record(record(request["payload"])["runner"])["env"])
                for request in created
            )
        assert (
            world.removals
            == world.allocations
            == [
                "frontend",
                "snes-snes9x",
                "nes-fceumm",
            ]
        )
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


@pytest.mark.parametrize("reverse", [False, True])
def test_session_subset_reuses_first_psx_selection_in_either_order_without_full_gate(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    reverse: bool,
) -> None:
    """Preserve renderer identity for a subset without qualifying nine variants."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld()
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    names = [
        "frontend/full",
        "transport/lifecycle",
        "nes/fceumm",
        "snes/snes9x",
        "megadrive/genesisplusgx",
        "atari2600/stella",
        "duckstation/opengl",
        "duckstation/vulkan",
        "xemu/stock",
    ]
    if reverse:
        names.reverse()
    session = NativeSession(
        snapshot,
        replace(matrix_config(), build_id=snapshot.build_id),
        MatrixProviderTransport(world, tmp_path / "provider"),
        images,
        artifacts,
    )
    try:
        with session:
            for name in names:
                report = session.run(name)
                assert report["status"] == (
                    "visual review pending" if name == "frontend/full" else "passed"
                )
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["full_frontend_receiver_gate"] is True
        assert aggregate["cleanup_complete"] is True
        assert len(sequence(aggregate["receiver_checks"])) == 5
        assert {record(row)["case_id"] for row in sequence(aggregate["cases"])} == set(
            names
        )
        assert [record(row)["case_id"] for row in sequence(aggregate["cases"])] == [
            case.id for case in resolve_selectors(tuple(names))
        ]
        seeded = [
            request
            for request in world.requests
            if request["action"] == "seed_selection"
        ]
        assert len(seeded) == 1
        assert record(seeded[0]["selection"])["entry"] == "psx/private-title.cue"
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
        assert len(world.allocations) == len(world.removals) == 9
        for name in names:
            if name in ("frontend/full", "transport/lifecycle"):
                continue
            evidence = record(session.report_evidence[name])
            report = session.reports[name]
            row = record(sequence(report["cases"])[0])
            directory = (artifacts.path / str(evidence["path"])).parent
            path = directory / (text(row["legacy_name"]) + "-qualification.json")
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
            proof = record(json.loads(path.read_text(encoding="utf-8")))
            assert record(proof["qualification"])["status"] == "qualified"
            assert proof["report"] == "report.json"
            observations = record(proof["observations"])
            assert observations["native_device_consumed"] is True
            assert observations["cleanup_complete"] is True
            assert observations["evidence_retained"] is True
    finally:
        artifacts.close()


def test_session_rejects_cross_renderer_selection_mismatch_and_retains_failed_report(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A self-consistent second record cannot qualify a different renderer disc."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld(mismatch=True)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot,
        replace(matrix_config(), build_id=snapshot.build_id),
        MatrixProviderTransport(world, tmp_path / "provider"),
        images,
        artifacts,
    )
    try:
        session.prepare()
        assert session.run("duckstation/opengl")["status"] == "passed"
        second = session.run("duckstation/vulkan")
        assert second["status"] == "failed"
        assert second["cleanup_complete"] is True
        evidence = record(session.report_evidence["duckstation/vulkan"])
        persisted = artifacts.path / text(evidence["path"])
        original = record(json.loads(persisted.read_bytes()))
        row = record(sequence(original["cases"])[0])
        assert row["behavior"] == "passed"
        assert row["status"] == "failed"
        assert not (
            persisted.parent / "psx-duckstation-vulkan-qualification.json"
        ).exists()
        aggregate = session.finish()
        assert aggregate["status"] == "failed"
        assert "different selected media" in str(aggregate["session_error"])
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["status"] == "failed"
        assert aggregate["cleanup_complete"] is True
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


def test_psx_selection_error_cannot_release_incomplete_cleanup_reservation(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Combined media-validation and teardown failures retain the session barrier."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld(mismatch=True)
    world.cleanup_failure_case = "psx-duckstation-vulkan"
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot,
        replace(matrix_config(), build_id=snapshot.build_id),
        MatrixProviderTransport(world, tmp_path / "provider"),
        images,
        artifacts,
    )
    try:
        session.prepare()
        assert session.run("duckstation/opengl")["status"] == "passed"
        second = session.run("duckstation/vulkan")
        assert second["status"] == "failed"
        returned = session.reports["duckstation/vulkan"]
        assert returned["cleanup_complete"] is False
        row = record(sequence(returned["cases"])[0])
        assert row["status"] == "failed"
        assert row["behavior"] == "passed"
        assert session.retain_reservation is True
        with pytest.raises(NativeError):
            session.run("frontend/full")
        aggregate = session.finish()
        assert aggregate["status"] == "failed"
        assert "native-session-reservation" in world.reservation_target.states
        assert world.reservation_target.states["foreign-state"] == "foreign-owner"
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["cleanup_complete"] is False
        assert aggregate["full_regression_gate"] is False
    finally:
        artifacts.close()
