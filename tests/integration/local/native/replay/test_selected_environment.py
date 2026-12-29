"""Test selected environment."""

import base64
import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.public_summary import public_summary
from batocera_gow.host.native.reports.qualified import load_qualification
from tests.integration.local.native.emulators.matrix_fixtures import (
    MatrixWorld,
    matrix_config,
)
from tests.integration.local.native.emulators.provider_fixtures import (
    MatrixProviderTransport,
)
from tests.integration.local.native.replay.environment_fixtures import (
    SelectedEnvironmentWorld,
)
from tests.integration.local.native.validation.coordination_fixtures import execute


@pytest.mark.parametrize(
    ("case_name", "selector"),
    [
        ("psx-duckstation", "duckstation/opengl"),
        ("psx-duckstation-vulkan", "duckstation/vulkan"),
        ("xbox-xemu", "xemu/stock"),
    ],
)
def test_expanded_standalone_round_trip_preserves_selected_environment(
    tmp_path: Path, case_name: str, selector: str
) -> None:
    """Serialized private proof replays real SDL fields without retaining secrets."""
    first_world = SelectedEnvironmentWorld()
    first, report = execute(
        tmp_path / "first",
        first_world,
        native_config=matrix_config((selector,)),
        transport=MatrixProviderTransport(first_world, tmp_path / "first-provider"),
    )
    assert report["status"] == "passed"
    proof_path = first.artifacts.path / (case_name + "-qualification.json")
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    world = MatrixWorld()
    target = Coordinator(
        matrix_config(("frontend/full", "transport/lifecycle", selector)),
        MatrixProviderTransport(world, tmp_path / "next-provider"),
        world.clock,
        artifacts,
        "2" * 32,
    )
    try:
        qualified = load_qualification(coordinator=target, path=proof_path)
        assert "synthetic-replay-private-marker" not in json.dumps(
            public_summary(report)
        )
        selected = record(qualified.probe["native_device_consumption"])
        environment = record(selected["environment"])
        assert "UNSELECTED_PRIVATE_VALUE" not in environment
        assert environment["sdl_mapping_guid"] == "03" * 16
        assert environment["suite_mapping_consumed"] is True
        assert environment["XDG_CONFIG_HOME"] == "/userdata/system/configs"
        if case_name == "xbox-xemu":
            assert environment["LC_NUMERIC"] == "C"
        else:
            assert environment["SDL_JOYSTICK_HIDAPI"] == "0"
        proof = record(json.loads(proof_path.read_text(encoding="utf-8")))
        assert (
            dataclasses.asdict(qualified.identity)
            == record(proof["qualification"])["identity"]
        )
        assert qualified.selection["identity"] == qualified.identity.media
        private_probe = (
            first.artifacts.path
            / str(record(sequence(report["cases"])[0])["artifact_directory"])
            / (case_name + "-emulator-probe.json")
        )
        assert b"synthetic-replay-private-marker" not in private_probe.read_bytes()
        retained = record(json.loads(private_probe.read_bytes()))
        assert (
            record(retained["native_device_consumption"])["environment"] == environment
        )
        assert private_probe.stat().st_mode & 0o777 == 0o600
        target.config = dataclasses.replace(
            target.config, qualified_inputs={case_name: qualified}
        )
        result = target.run()
    finally:
        artifacts.close()
    assert result["status"] == "visual review pending"
    assert world.allocations == world.removals == ["frontend", "receivers", case_name]
    assert world.effects.count("qualified-input-check") == 1
    assert record(result["counts"])["passed"] == 2
    assert record(result["counts"])["visual review pending"] == 1
    row = next(
        record(row)
        for row in sequence(result["cases"])
        if record(row)["case_id"] == selector
    )
    assert row["status"] == "passed"


@pytest.mark.parametrize(
    "selector", ["duckstation/opengl", "duckstation/vulkan", "xemu/stock"]
)
def test_standalone_invalid_selected_environment_is_not_persisted_as_private_data(
    tmp_path: Path, selector: str
) -> None:
    """Known field names do not permit arbitrary values into retained evidence."""

    class InvalidEnvironmentWorld(SelectedEnvironmentWorld):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            files = record(result.get("files", {}))
            if "emulator-probe.json" in files:
                probe = record(
                    json.loads(base64.b64decode(text(files["emulator-probe.json"])))
                )
                consumption = record(probe["native_device_consumption"])
                environment = record(consumption["environment"])
                consumption["environment"] = dict.fromkeys(
                    environment, "synthetic-replay-private-marker"
                )
                probe["native_device_consumption"] = consumption
                files["emulator-probe.json"] = base64.b64encode(
                    json.dumps(probe).encode()
                ).decode()
                result["files"] = files
            return result

    world = InvalidEnvironmentWorld()
    first, report = execute(
        tmp_path,
        world,
        native_config=matrix_config((selector,)),
        transport=MatrixProviderTransport(world, tmp_path / "provider"),
    )
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    expected = (
        "xemu stock TOML/disc/SDL3 consumer evidence incomplete"
        if selector == "xemu/stock"
        else "DuckStation disc/render/firmware/SDL evidence incomplete"
    )
    assert record(row["original_failure"])["message"] == expected
    assert not list(first.artifacts.path.glob("*-qualification.json"))
    private_probe = (
        first.artifacts.path
        / text(row["artifact_directory"])
        / (text(row["legacy_name"]) + "-emulator-probe.json")
    )
    assert b"synthetic-replay-private-marker" not in private_probe.read_bytes()
    retained = record(json.loads(private_probe.read_bytes()))
    assert record(retained["native_device_consumption"])["environment"] == {}
    assert private_probe.stat().st_mode & 0o777 == 0o600
    assert "synthetic-replay-private-marker" not in json.dumps(public_summary(report))
