"""Test evidence transfer."""

import dataclasses
from pathlib import Path

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.configuration import Budgets
from tests.integration.local.native.emulators.collection_fixtures import (
    SlowEmulatorCollectionWorld,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)


def test_live_emulator_renews_before_large_immutable_evidence_transfer(
    tmp_path: Path,
) -> None:
    """A legal bulk delay cannot expire the live grant or lose original evidence."""
    world = SlowEmulatorCollectionWorld()
    selected = dataclasses.replace(
        config(("nes/fceumm",)),
        budgets=Budgets(poll=6, scenario=25),
    )
    coordinator, report = execute(tmp_path, world, native_config=selected)
    assert report["status"] == "passed"
    assert report["cleanup_complete"] is True
    assert world.grants == [(0, 10), (6, 16)]
    case = record(sequence(report["cases"])[0])
    output = coordinator.artifacts.path / text(case["artifact_directory"])
    assert (output / "nes-fceumm-retroarch-metadata-private.json").read_bytes() == (
        world.capture
    )
