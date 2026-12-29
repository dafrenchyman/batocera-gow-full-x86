"""Independent session ownership and complete container discovery."""

import dataclasses
import json
from contextlib import closing
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case_setup import make_case
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.runtime.integration_cases import get_case
from tests.integration.local.native.coordination.cleanup_fixtures import (
    DeliveredCleanupWorld,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.evidence_fixtures import (
    alter_observations,
)


def test_bound_owned_disappearance_during_snapshot_preserves_normal_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A complete partial inspect plus exact owned absence is not discovery loss."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race="snapshot")
    coordinator, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "visual review pending"
    assert coordinator.interrupted is None
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "visual review pending"
    assert record(row["cleanup"])["known_container_id"] == "e" * 64
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects.count("input") == 1
    assert not (tmp_path / "test-runs" / ("1" * 32 + "-001-frontend")).exists()
    model = world.saved_model()
    assert model["absence_ready"] is True
    assert set(record(model["containers"])) == {"f" * 64}
    assert record(record(model["containers"])["f" * 64])["Name"] == "/unrelated-stopped"
    assert model["effects"] == []


@pytest.mark.parametrize(
    "fault",
    [
        "foreign-missing",
        "unknown-missing",
        "prefix-missing",
        "extra-error",
        "duplicate-error",
        "unrelated-error",
        "exit-two",
        "duplicate-row",
        "missing-row",
        "extra-row",
        "owned-row",
        "malformed-json",
        "nonlist-json",
        "empty-json",
        "success-missing-row",
        "incomplete-state",
        "still-present",
        "query-failed",
        "query-malformed",
        "query-prefix",
        "query-foreign",
        "query-duplicate",
    ],
)
def test_snapshot_disappearance_never_hides_unknown_or_incomplete_observations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Partial/error/foreign observations interrupt before a later input or case."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race="snapshot", fault=fault)
    coordinator, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(config(), host_root=str(tmp_path)),
    )
    cleanup_blocked = fault == "incomplete-state" or fault.startswith("query-")
    expected_status = "failed" if cleanup_blocked else "interrupted"
    assert report["cleanup_complete"] is not cleanup_blocked
    assert report["status"] == expected_status
    assert coordinator.interrupted is not None
    rows = [record(row) for row in sequence(report["cases"])]
    assert rows[0]["status"] == expected_status
    assert rows[1]["status"] == "not-run"
    assert world.effects.count("input") == 1
    assert world.effects.count("create") == 1
    if fault != "foreign-missing":
        assert "f" * 64 in record(world.saved_model()["containers"])
    output = tmp_path / "output" / ("1" * 32)
    assert all(
        b"private daemon failure" not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize("fault", ["paused-foreign", "running-foreign"])
def test_complete_discovery_preserves_unrelated_family_activity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Known unrelated activity is not an ownership collision or idle-only gate."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race="snapshot", fault=fault)
    coordinator, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "visual review pending"
    assert coordinator.interrupted is None
    assert world.effects.count("input") == 1
    model = world.saved_model()
    assert set(record(model["containers"])) == {"f" * 64}
    assert model["effects"] == []


@pytest.mark.parametrize(
    "binding", ["no-case", "unobserved", "owner", "image", "home", "marker", "pin"]
)
def test_snapshot_reconciliation_requires_independently_bound_owned_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, binding: str
) -> None:
    """Neither preflight nor an unbound/changed capability can classify absence."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race="snapshot")
    native_config = dataclasses.replace(
        config(("frontend/full",)), host_root=str(tmp_path)
    )
    with closing(Artifacts(tmp_path / "output", "1" * 32)) as artifacts:
        coordinator = Coordinator(
            native_config, world, world.clock, artifacts, "1" * 32
        )
        coordinator.wolf_id = "d" * 64
        coordinator.active_definition = get_case("frontend/full")
        case = make_case(coordinator=coordinator, name="frontend")
        deadline = world.clock.now() + 2
        case.pin = record(coordinator.call("allocate", deadline, case)["pin"])
        case.create_dispatched = True
        coordinator.call("create", deadline, case, payload=case.payload)
        model = world.saved_model()
        if binding in ("owner", "image", "home"):
            if binding == "owner":
                change: tuple[str, ...] = (
                    "Config",
                    "Labels",
                    "io.gow.integration.owner",
                )
                value = "foreign"
            elif binding == "image":
                change, value = ("Image",), "sha256:" + "f" * 64
            else:
                change, value = ("Mounts",), "foreign"
            alter_observations(
                model,
                {
                    ("containers", "e" * 64, *change): [
                        {"Destination": "/home/retro", "Source": "/foreign/home"}
                    ]
                    if binding == "home"
                    else value
                },
            )
            world.model.write_text(json.dumps(model), encoding="utf-8")
            with pytest.raises((NativeError, InterruptedError)):
                coordinator.discover(deadline, case)
            assert case.container_id is None
        elif binding != "unobserved":
            coordinator.discover(deadline, case)
            assert case.container_id == "e" * 64
            assert case.startup_resolved is True
        if binding == "marker":
            (tmp_path / "test-runs" / case.case_id / ".native-owner").write_text(
                "foreign", encoding="utf-8"
            )
        elif binding == "pin":
            case.pin["home"] = [0, 0, 0, 1000]
        model["scenario"] = True
        world.model.write_text(json.dumps(model), encoding="utf-8")
        with pytest.raises((NativeError, InterruptedError)):
            coordinator.discover(deadline, None if binding == "no-case" else case)
        assert "input" not in world.effects
        assert "f" * 64 in record(world.saved_model()["containers"])
        assert (tmp_path / "test-runs" / case.case_id).is_dir()
