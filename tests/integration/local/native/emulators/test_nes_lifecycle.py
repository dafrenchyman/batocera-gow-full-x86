"""Test nes lifecycle."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.reports.public_summary import public_summary
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.duckstation_fixtures import (
    DuckstationWorld,
    duckstation_config,
)
from tests.integration.local.native.validation.emulator_fixtures import EmulatorWorld
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.xemu_fixtures import (
    XemuWorld,
    xemu_config,
)


@pytest.mark.parametrize("diagnostic", ["none", "signaled-log", "no-stream"])
def test_nes_smoke_keeps_native_evidence_and_cleanup_separate(
    tmp_path: Path, diagnostic: str
) -> None:
    """Observed exit passes without log classification or a replacement frontend."""
    world = EmulatorWorld(FakeClock(), diagnostic)
    _, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "passed"
    assert report["full_frontend_receiver_gate"] is False
    assert record(report["counts"])["passed"] == 1
    assert "private-title" not in json.dumps(public_summary(report))
    assert world.effects.count("input") == 1
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert world.effects[-1] == "remove_state"


def test_nes_media_absence_blocks_qualification_without_exit_coverage(
    tmp_path: Path,
) -> None:
    """Missing media blocks the case before launch and leaves input untested."""
    world = EmulatorWorld(FakeClock(), "absence")
    _, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "incomplete"
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "blocked"
    assert record(report["counts"])["blocked"] == 1
    assert record(report["counts"])["passed"] == 0
    probe = record(row["report"])
    assert probe["status"] == "skipped-no-media"
    assert probe["reason"] == "Skipped: no compatible mounted media"
    assert record(probe["native_device_consumption"])["status"] == "untested"
    assert "launcher" not in sequence(row["reached_stages"])
    assert "selection.json" not in record(record(row["evidence"])["files"])
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("selector", "failure"),
    [
        ("nes/fceumm", failure)
        for failure in (
            "wrong-process",
            "forced",
            "receiver-only",
            "no-chord",
            "unreleased-chord",
            "old-assertion",
            "cleanup-forced",
            "cleanup-failed",
            "no-profile-consumption",
            "launcher-error",
            "capture-loss",
            "wrong-asset",
            "wrong-backend",
            "missing-termination",
            "wrong-termination-process",
            "wrong-termination-source",
            "emulator-live",
            "launcher-pending",
            "wrong-launcher",
            "missing-classification",
            "wrong-classifier",
            "unknown-mode",
            "fallback-mode",
            "wrong-sdl",
            "wrong-udev",
        )
    ]
    + [
        (selector, failure)
        for failure in (
            "no-chord",
            "unreleased-chord",
            "no-profile-consumption",
            "launcher-error",
            "emulator-live",
            "wrong-termination-process",
            "cleanup-forced",
            "capture-loss",
        )
        for selector in ("duckstation/opengl", "xemu/stock")
    ],
)
def test_incomplete_emulator_evidence_fails_and_still_cleans_owned_state(
    tmp_path: Path, selector: str, failure: str
) -> None:
    """Each backend rejects incomplete evidence while retaining owned cleanup."""
    world: EmulatorWorld
    if selector == "nes/fceumm":
        world = EmulatorWorld(FakeClock(), failure)
        selected_config = config(("nes/fceumm",))
    elif selector == "duckstation/opengl":
        world = DuckstationWorld(FakeClock(), failure)
        selected_config = duckstation_config()
    else:
        world = XemuWorld(FakeClock(), failure)
        selected_config = xemu_config()
    _, report = execute(
        tmp_path,
        world,
        native_config=selected_config,
    )
    assert report["status"] == "failed"
    assert record(report["counts"])["passed"] == 0
    case = record(sequence(report["cases"])[0])
    assert case["isolation"] is not None
    assert case["report"] is not None
    assert "input" in world.effects
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize("mismatch", ["changed", "missing", "additional"])
def test_nes_integrity_mismatch_prevents_selection_seed_and_input(
    tmp_path: Path, mismatch: str
) -> None:
    """Independent file observations must reject incompatible expected inventory."""
    world = EmulatorWorld(FakeClock())
    world.reproducing = True
    configuration = config(("nes/fceumm",))
    inventory = dict(configuration.inventory)
    if mismatch == "changed":
        inventory["/usr/bin/retroarch"] = {"size": 999}
    elif mismatch == "missing":
        del inventory["/opt/gow-full-x86/suite-es-input.cfg"]
    else:
        inventory["/opt/gow-full-x86/unobserved.py"] = {}
    configuration = dataclasses.replace(
        configuration,
        inventory=inventory,
        selection={"schema": 1, "system": "nes", "entry": "nes/private-title.nes"},
    )
    _, report = execute(tmp_path, world, native_config=configuration)
    assert report["status"] == "failed"
    case = record(sequence(report["cases"])[0])
    assert case["isolation"] is None
    assert case["report"] is None
    assert "reproduction" not in world.effects
    assert "input" not in world.effects
    assert world.effects[-1] == "remove_state"


def test_media_mount_failure_prevents_eligibility_and_input(tmp_path: Path) -> None:
    """Writable content mounts prevent eligibility checks and native input."""
    world = EmulatorWorld(FakeClock(), "writable-media")
    _, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "failed"
    assert "input" not in world.effects
    assert world.effects[-1] == "remove_state"


def test_reproduction_is_seeded_only_after_inspection_and_before_input(
    tmp_path: Path,
) -> None:
    """Reproduction is inspected before seeding and seeded before input leases."""
    world = EmulatorWorld(FakeClock())
    world.reproducing = True
    configuration = dataclasses.replace(
        config(("nes/fceumm",)),
        selection={"schema": 1, "system": "nes", "entry": "nes/private-title.nes"},
    )
    _, report = execute(tmp_path, world, native_config=configuration)
    assert report["status"] == "passed"
    actions = [request["action"] for request in world.requests]
    assert actions.index("integrity") < actions.index("seed_selection")
    assert world.effects.index("reproduction") < world.effects.index("input")
