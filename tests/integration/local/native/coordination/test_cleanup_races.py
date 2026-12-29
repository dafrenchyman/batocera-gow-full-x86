"""Owned disappearance races and inconclusive absence protection."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from tests.integration.local.native.coordination.cleanup_fixtures import (
    DeliveredCleanupWorld,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)


@pytest.mark.parametrize(
    ("race", "operation"),
    [
        ("before-query", "stop_container"),
        ("inspect", "stop_container"),
        ("stop", "stop_container"),
        ("rm", "remove_container"),
    ],
)
def test_automatic_owned_removal_is_confirmed_without_false_cleanup_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, race: str, operation: str
) -> None:
    """Wolf removal may win before inspect, during stop or during explicit removal."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race=race)
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["container_absent"] is True
    assert cleanup["lobby_absent"] is True
    assert cleanup["state_removed"] is True
    attempt = next(
        record(value)
        for value in sequence(cleanup["attempts"])
        if record(value)["operation"] == operation
    )
    assert attempt["already_absent"] is True
    assert not (tmp_path / "test-runs" / ("1" * 32 + "-001-frontend")).exists()
    model = world.saved_model()
    assert set(record(model["containers"])) == {"f" * 64}
    assert all(
        record(effect)["id"] == "e" * 64 for effect in sequence(model["effects"])
    )
    assert world.effects.count("create") == 1


@pytest.mark.parametrize(
    ("race", "fault"),
    [
        ("none", "stop-failed"),
        ("none", "rm-failed"),
        ("none", "malformed-inspect"),
        ("none", "inspect-failed"),
        ("none", "changed-owner"),
        ("none", "changed-image"),
        ("none", "changed-home"),
        ("stop", "query-failed"),
        ("stop", "query-malformed"),
        ("stop", "query-prefix"),
        ("stop", "query-foreign"),
        ("stop", "query-duplicate"),
        ("none", "global-inspect"),
    ],
)
def test_failed_or_unknown_owned_absence_retains_state_and_stops_later_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, race: str, fault: str
) -> None:
    """Errors, partial IDs and incomplete global discovery never authorize deletion."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race=race, fault=fault)
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(config(), host_root=str(tmp_path)),
    )
    assert report["status"] == "failed"
    rows = [record(value) for value in sequence(report["cases"])]
    cleanup = record(rows[0]["cleanup"])
    assert cleanup["status"] == "incomplete"
    assert cleanup["state_removed"] is False
    assert rows[1]["status"] == "not-run"
    assert world.effects.count("create") == 1
    assert "remove_state" not in world.effects
    assert (tmp_path / "test-runs" / ("1" * 32 + "-001-frontend")).is_dir()
    assert not any(
        record(attempt).get("already_absent") is True
        for attempt in sequence(cleanup["attempts"])
    )
    model = world.saved_model()
    if fault != "global-inspect":
        assert "f" * 64 in record(model["containers"])
    assert all(
        record(effect)["id"] == "e" * 64 for effect in sequence(model["effects"])
    )
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["cases"][0]["cleanup"] == cleanup
