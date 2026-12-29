"""Test retained proof."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.qualified import load_qualification
from tests.integration.local.native.emulators.matrix_fixtures import (
    MatrixWorld,
    matrix_config,
)
from tests.integration.local.native.emulators.provider_fixtures import (
    MatrixProviderTransport,
)
from tests.integration.local.native.replay.evidence_fixtures import (
    damage_replay_evidence,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
    execute,
)


@pytest.mark.parametrize(
    ("case_name", "selector"),
    [
        ("psx-duckstation", "duckstation/opengl"),
        ("psx-duckstation-vulkan", "duckstation/vulkan"),
        ("xbox-xemu", "xemu/stock"),
    ],
)
@pytest.mark.parametrize(
    "damage",
    [
        "unlisted",
        "missing",
        "corrupt",
        "malformed",
        "wrong-case",
        "summary-mismatch",
        "lossy-environment",
        "invalid-environment",
        "stale-identity",
    ],
)
def test_expanded_standalone_incomplete_or_inconsistent_proof_refuses_before_transport(
    tmp_path: Path, case_name: str, selector: str, damage: str
) -> None:
    """A private qualification cannot replace missing or inconsistent observations."""
    world = MatrixWorld()
    first, report = execute(
        tmp_path / "first",
        world,
        native_config=matrix_config((selector,)),
        transport=MatrixProviderTransport(world, tmp_path / "provider"),
    )
    assert report["status"] == "passed"
    directory = first.artifacts.path
    proof_path = directory / (case_name + "-qualification.json")
    report_path = directory / "report.json"
    capture_name = case_name + "-emulator-probe.json"
    capture_path = (
        directory
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / capture_name
    )
    persisted = record(json.loads(report_path.read_bytes()))
    row = record(sequence(persisted["cases"])[0])
    damage_replay_evidence(row, capture_path, proof_path, damage)
    persisted["cases"] = [row]
    report_bytes = json.dumps(persisted).encode()
    report_path.write_bytes(report_bytes)
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    world = MatrixWorld()
    target = Coordinator(
        matrix_config(
            (
                "frontend/full",
                "transport/lifecycle",
            )
        ),
        world,
        world.clock,
        artifacts,
        "2" * 32,
    )
    try:
        expected = {
            "unlisted": "Required qualified final emulator-probe capture missing",
            "summary-mismatch": "Qualified final probe differs from persisted summary",
            "stale-identity": "Qualification identity differs from observed inputs",
        }.get(damage, "Retained required integration evidence is unavailable")
        with pytest.raises(NativeError, match=expected):
            load_qualification(coordinator=target, path=proof_path)
        assert world.requests == []
        assert world.allocations == []
        assert world.effects == []
    finally:
        artifacts.close()


def test_expanded_changed_current_input_never_opens_emulator_lease(
    tmp_path: Path,
) -> None:
    """A stale mounted input fails before assertion input but still owns cleanup."""
    first, report = execute(
        tmp_path / "first",
        MatrixWorld(),
        native_config=dataclasses.replace(matrix_config(), selectors=("nes/fceumm",)),
    )
    assert report["status"] == "passed"
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    world = MatrixWorld(changed_qualified_input=True)
    target = Coordinator(
        matrix_config(("frontend/full", "transport/lifecycle", "nes/fceumm")),
        FixtureTransport(world),
        world.clock,
        artifacts,
        "2" * 32,
    )
    try:
        qualified = load_qualification(
            coordinator=target,
            path=first.artifacts.path / "nes-fceumm-qualification.json",
        )
        target.config = dataclasses.replace(
            target.config, qualified_inputs={"nes-fceumm": qualified}
        )
        result = target.run()
    finally:
        artifacts.close()
    assert result["status"] == "failed"
    assert (
        world.allocations == world.removals == ["frontend", "receivers", "nes-fceumm"]
    )
    assert world.effects.count("input") == 2
    assert world.effects.count("qualified-input-check") == 1
    assert record(sequence(result["cases"])[-1])["status"] == "failed"


def test_expanded_executes_only_current_qualified_replay_and_retains_gaps(
    tmp_path: Path,
) -> None:
    """An exact NES proof never authorizes RPCS3 or any other current definition."""
    first, report = execute(
        tmp_path / "first",
        MatrixWorld(),
        native_config=dataclasses.replace(matrix_config(), selectors=("nes/fceumm",)),
    )
    assert report["status"] == "passed"
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    world = MatrixWorld()
    target = Coordinator(
        matrix_config(("frontend/full", "transport/lifecycle", "nes/fceumm")),
        FixtureTransport(world),
        world.clock,
        artifacts,
        "2" * 32,
    )
    try:
        qualified = load_qualification(
            coordinator=target,
            path=first.artifacts.path / "nes-fceumm-qualification.json",
        )
        target.config = dataclasses.replace(
            target.config, qualified_inputs={"nes-fceumm": qualified}
        )
        result = target.run()
    finally:
        artifacts.close()
    assert result["status"] == "visual review pending"
    assert result["full_regression_gate"] is False
    assert (
        world.allocations == world.removals == ["frontend", "receivers", "nes-fceumm"]
    )
    assert world.effects.count("qualified-input-check") == 1
    assert record(result["counts"])["passed"] == 2
    assert record(result["counts"])["visual review pending"] == 1
    assert {
        record(row)["case_id"]: record(row)["status"]
        for row in sequence(result["cases"])
    } == {
        "frontend/full": "visual review pending",
        "transport/lifecycle": "passed",
        "nes/fceumm": "passed",
    }
