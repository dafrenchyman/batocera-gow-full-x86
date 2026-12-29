"""Test remaining libretro."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.cli import main
from batocera_gow.host.native.reports.public_summary import public_summary
from tests.integration.local.native.emulators.libretro_fixtures import (
    RemainingLibretroWorld,
    remaining_libretro_config,
)
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import FakeClock


@pytest.mark.parametrize(
    ("selector", "system", "core"),
    [
        ("snes/snes9x", "snes", "snes9x"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx"),
        ("atari2600/stella", "atari2600", "stella"),
    ],
)
def test_remaining_libretro_smoke_retains_only_selected_observed_exit(
    tmp_path: Path, selector: str, system: str, core: str
) -> None:
    """A selected backend gets its own accepted evidence, never NES coverage."""
    world = RemainingLibretroWorld(FakeClock(), system, core)
    _, report = execute(
        tmp_path, world, native_config=remaining_libretro_config(selector)
    )
    assert report["status"] == "passed"
    assert report["full_frontend_receiver_gate"] is False
    rows = [record(row) for row in sequence(report["cases"])]
    assert len(rows) == 1
    row = rows[0]
    assert row["case_id"] == selector
    assert row["status"] == "passed"
    assert record(row["report"])["core"] == core
    assert record(report["counts"])["passed"] == 1
    assert report["emulator_exit_coverage"] != "No emulator exit coverage"
    output = tmp_path / "output" / ("1" * 32) / str(row["artifact_directory"])
    assert (output / (system + "-" + core + "-emulator-before-exit.png")).is_file()
    assert not (output / "nes-fceumm-emulator-before-exit.png").exists()
    assert "private-title" not in json.dumps(public_summary(report))
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects.count("create") == 1
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("selector", "system", "core"),
    [
        ("snes/snes9x", "snes", "snes9x"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx"),
        ("atari2600/stella", "atari2600", "stella"),
    ],
)
def test_remaining_libretro_absence_never_claims_exit_or_native_consumption(
    tmp_path: Path, selector: str, system: str, core: str
) -> None:
    """The selected case blocks qualification without claiming emulator activity."""
    world = RemainingLibretroWorld(FakeClock(), system, core, "absence")
    _, report = execute(
        tmp_path, world, native_config=remaining_libretro_config(selector)
    )
    assert report["status"] == "incomplete"
    rows = [record(row) for row in sequence(report["cases"])]
    assert len(rows) == 1
    assert rows[0]["case_id"] == selector
    assert rows[0]["status"] == "blocked"
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["blocked"] == 1
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    observed = record(rows[0]["report"])
    assert observed["status"] == "skipped-no-media"
    assert "launcher" not in sequence(rows[0]["reached_stages"])
    assert record(observed["native_device_consumption"])["status"] == "untested"
    assert record(rows[0]["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("selector", "system", "core", "failure"),
    [
        ("snes/snes9x", "snes", "snes9x", "other-system"),
        ("snes/snes9x", "snes", "snes9x", "wrong-case-absence"),
        ("snes/snes9x", "snes", "snes9x", "other-backend-core"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx", "other-core"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx", "other-backend-info"),
        ("atari2600/stella", "atari2600", "stella", "other-case"),
        ("atari2600/stella", "atari2600", "stella", "unopened-final"),
        ("snes/snes9x", "snes", "snes9x", "launcher-error"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx", "cleanup-forced"),
        ("atari2600/stella", "atari2600", "stella", "no-chord"),
    ],
)
def test_remaining_libretro_eligible_failure_cannot_pass_or_become_media_skip(
    tmp_path: Path, selector: str, system: str, core: str, failure: str
) -> None:
    """Valid receiver/profile evidence cannot repair wrong consumers or exit."""
    world = RemainingLibretroWorld(FakeClock(), system, core, failure)
    _, report = execute(
        tmp_path, world, native_config=remaining_libretro_config(selector)
    )
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["case_id"] == selector
    assert row["status"] == "failed"
    assert row["report"] is not None
    assert row["isolation"] is not None
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert "input" in world.effects
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects.count("create") == 1
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("selector", "case"),
    [
        ("snes/snes9x", "snes-snes9x"),
        ("megadrive/genesisplusgx", "megadrive-genesisplusgx"),
        ("atari2600/stella", "atari2600-stella"),
    ],
)
def test_remaining_libretro_plan_is_separate_and_target_independent(
    selector: str,
    case: str,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real CLI advertises one implemented subset without remote permission."""
    monkeypatch.delenv("BATOCERA_GOW_SSH_TARGET", raising=False)
    assert main(["list", selector]) == 0
    plan = record(json.loads(capsys.readouterr().out))
    declarations = sequence(plan["cases"])
    assert len(declarations) == 1
    assert record(declarations[0])["id"] == selector
    assert record(declarations[0])["legacy_name"] == case
    assert plan["native_effects"] is False


def test_remaining_libretro_refuses_another_system_reproduction_before_run() -> None:
    """A NES selection cannot start a SNES lifecycle or be treated as absence."""
    with pytest.raises(NativeError, match="exact selected emulator leaf"):
        dataclasses.replace(
            remaining_libretro_config("snes/snes9x"),
            selection={"schema": 1, "system": "nes", "entry": "nes/private-title.nes"},
        )
