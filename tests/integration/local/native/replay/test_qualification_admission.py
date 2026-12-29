"""Test qualification admission."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.qualified import load_qualification
from tests.integration.local.native.emulators.matrix_fixtures import (
    MatrixWorld,
    matrix_config,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
    execute,
)
from tests.integration.local.native.validation.session_inputs import FakeClock


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "evidence",
        "image",
        "firmware",
        "profile",
        "media",
        "image_profile",
        "build_id",
    ],
)
def test_expanded_qualification_revalidates_retained_exact_inputs(
    tmp_path: Path, change: str
) -> None:
    """Real coordinator artifacts are required, not a hand-written qualified flag."""
    world = MatrixWorld()
    configuration = dataclasses.replace(matrix_config(), selectors=("nes/fceumm",))
    first, report = execute(tmp_path / "first", world, native_config=configuration)
    assert report["status"] == "passed"
    proof_path = first.artifacts.path / "nes-fceumm-qualification.json"
    if change == "evidence":
        (
            first.artifacts.path
            / str(record(sequence(report["cases"])[0])["artifact_directory"])
            / "nes-fceumm-emulator-before-exit.png"
        ).unlink()
    elif change != "none":
        proof = json.loads(proof_path.read_text(encoding="utf-8"))
        proof["qualification"]["identity"][change] = {
            "image_profile": "batocera-v44-v3",
            "build_id": "f" * 32,
        }.get(change, "different-input")
        proof_path.write_text(json.dumps(proof), encoding="utf-8")
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    try:
        target = Coordinator(
            matrix_config(
                (
                    "frontend/full",
                    "transport/lifecycle",
                )
            ),
            MatrixWorld(),
            FakeClock(),
            artifacts,
            "2" * 32,
        )
        if change != "none":
            with pytest.raises((NativeError, OSError, ValueError)):
                load_qualification(coordinator=target, path=proof_path)
        else:
            qualified = load_qualification(coordinator=target, path=proof_path)
            assert qualified.identity.case == "nes-fceumm"
            assert qualified.selection["identity"] == qualified.identity.media
            assert qualified.identity.image_profile == "batocera-v43.1-generic"
            assert qualified.identity.build_id == "e" * 32
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "damage", ["health", "invalid-health", "context", "under-lock"]
)
def test_current_qualification_requires_original_shared_proof_before_effects(
    tmp_path: Path,
    damage: str,
) -> None:
    """Real producer qualifications cannot bypass saved-run shared admission."""
    first, report = execute(
        tmp_path / "first",
        MatrixWorld(),
        native_config=dataclasses.replace(matrix_config(), selectors=("nes/fceumm",)),
    )
    assert report["status"] == "passed"
    proof = first.artifacts.path / "nes-fceumm-qualification.json"
    world = MatrixWorld()
    with Artifacts(tmp_path / "next", "2" * 32) as artifacts:
        target = Coordinator(
            matrix_config(("nes/fceumm",)),
            FixtureTransport(world),
            world.clock,
            artifacts,
            "2" * 32,
        )
        qualified = load_qualification(coordinator=target, path=proof)
        if damage == "context":
            (proof.parent / "run-context.json").unlink()
        else:
            health = sequence(report["service_health_observations"])
            assert len(health) >= 2
            health_path = proof.parent / text(health[0])
            if damage == "invalid-health":
                health_path.write_bytes(b'{"pulse_audio":{"status":"unavailable"}}')
            else:
                health_path.unlink()
        if damage == "under-lock":
            target.config = dataclasses.replace(
                target.config,
                qualified_inputs={"nes-fceumm": qualified},
            )
            with pytest.raises((NativeError, OSError)):
                target.run()
        else:
            with pytest.raises((NativeError, OSError)):
                load_qualification(coordinator=target, path=proof)
    assert world.effects == []
    assert world.allocations == []


def test_qualified_complete_case_from_behavior_failed_run_keeps_valid_shared_proof(
    tmp_path: Path,
) -> None:
    """An unrelated behavioral failure is not an aggregate-pass prerequisite."""
    first, report = execute(
        tmp_path / "first",
        MatrixWorld(fail_case="snes-snes9x"),
        native_config=matrix_config(("nes/fceumm", "snes/snes9x")),
    )
    assert report["status"] == "failed"
    assert report["cleanup_complete"] is True
    original = (first.artifacts.path / "report.json").read_bytes()
    with Artifacts(tmp_path / "next", "2" * 32) as artifacts:
        world = MatrixWorld()
        target = Coordinator(
            matrix_config(("nes/fceumm",)),
            FixtureTransport(world),
            world.clock,
            artifacts,
            "2" * 32,
        )
        qualified = load_qualification(
            coordinator=target,
            path=first.artifacts.path / "nes-fceumm-qualification.json",
        )
        assert qualified.identity.case == "nes-fceumm"
        assert world.effects == []
    assert (first.artifacts.path / "report.json").read_bytes() == original
