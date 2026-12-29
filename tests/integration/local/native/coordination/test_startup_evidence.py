"""Bounded startup attribution without opening later case input."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence, text
from batocera_gow.runtime import resources
from tests.integration.local.native.coordination.startup_fixtures import (
    DeliveredStartupWorld,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize(
    "finding",
    [
        "audio",
        "unknown",
        "lookalike",
        "absent",
        "unknown-container",
        "oversize",
        "many-lines",
    ],
)
def test_missing_second_case_startup_retains_only_owned_bounded_attribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, finding: str
) -> None:
    """Frontend success cannot hide a receiver startup failure or invent its cause."""
    world = DeliveredStartupWorld(tmp_path, monkeypatch, finding)
    native_config = dataclasses.replace(config(), host_root=str(tmp_path))
    _, report = execute(tmp_path, world, native_config=native_config)
    rows = [record(row) for row in sequence(report["cases"])]
    assert report["status"] == "failed"
    assert report["full_frontend_receiver_gate"] is False
    assert rows[0]["status"] == "visual review pending"
    assert rows[1]["status"] in ("failed", "interrupted")
    observations = [record(row) for row in sequence(rows[1]["startup_observations"])]
    assert observations
    observation = record(observations[0]["observation"])
    if finding in ("absent", "unknown-container"):
        assert observation["container"] == (
            "absent" if finding == "absent" else "unknown"
        )
        assert "state" not in observation
    else:
        assert observation["container"] == "present"
        assert record(observation["state"])["pid"] == 4100
        process_evidence = record(observation["processes"])
        assert process_evidence["status"] == "complete"
        assert {
            record(process)["role"] for process in sequence(process_evidence["roles"])
        } == {"supervisor", "input-worker", "runtime-session", "xwayland"}
        logs = record(observation["logs"])
        assert logs["status"] == (
            "truncated" if finding in ("oversize", "many-lines") else "complete"
        )
        assert logs["failure_codes"] == (
            ["runtime-audio-contract"] if finding == "audio" else []
        )
    if finding == "audio":
        assert rows[1]["status"] == "failed"
        assert "Native startup failed: runtime-audio-contract" in sequence(
            rows[1]["errors"]
        )
    checks = [record(row) for row in sequence(report["receiver_checks"])]
    assert len(checks) == 5
    assert all(row["status"] == "not-run" for row in checks)
    assert all(record(row["cleanup"])["state_removed"] is True for row in rows)
    assert world.effects.count("create") == 2
    assert world.effects.count("input") == 1
    creates = [
        index for index, effect in enumerate(world.effects) if effect == "create"
    ]
    assert world.effects.index("remove_state") < creates[1]
    assert not (tmp_path / "test-runs" / ("1" * 32 + "-002-receivers")).exists()
    output = tmp_path / "output" / ("1" * 32)
    saved = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert saved["cases"][1]["startup_observations"] == rows[1]["startup_observations"]
    assert all(
        b"synthetic-private-startup-marker" not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )


def test_missing_final_report_keeps_runtime_observations_after_valid_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A startup marker cannot suppress owned failure attribution or invent a pass."""

    class StartedWorld(DeliveredStartupWorld):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            if value["action"] == "allocate" and text(value["case_id"]).endswith(
                "-receivers"
            ):
                resources.publish_json(
                    self.root
                    / "test-runs"
                    / text(value["case_id"])
                    / ".native-evidence/startup.json",
                    {"uid": 1000, "gid": 1000},
                )
            return result

    world = StartedWorld(tmp_path, monkeypatch, "unknown")
    native_config = dataclasses.replace(config(), host_root=str(tmp_path))
    _, report = execute(tmp_path, world, native_config=native_config)
    rows = [record(row) for row in sequence(report["cases"])]
    assert rows[0]["status"] == "visual review pending"
    assert rows[1]["status"] in ("failed", "interrupted")
    assert rows[1]["errors"]
    assert report["status"] == "failed"
    assert report["full_frontend_receiver_gate"] is False
    assert rows[1]["report"] is None
    observations = [record(row) for row in sequence(rows[1]["startup_observations"])]
    assert observations
    assert all(row["phase"] == "receivers:cleanup" for row in observations)
    observation = record(observations[0]["observation"])
    assert observation["container"] == "present"
    assert record(observation["state"])["pid"] == 4100
    assert record(observation["logs"]) == {
        "status": "complete",
        "failure_codes": [],
    }
    processes = record(observation["processes"])
    assert processes["status"] == "complete"
    assert {record(process)["role"] for process in sequence(processes["roles"])} == {
        "supervisor",
        "input-worker",
        "runtime-session",
        "xwayland",
    }
    assert world.effects.count("input") == 1
    assert all(
        record(check)["status"] == "not-run"
        for check in sequence(report["receiver_checks"])
    )
    for row in rows:
        cleanup = record(row["cleanup"])
        assert cleanup["status"] == "passed"
        assert cleanup["lobby_absent"] is True
        assert cleanup["container_absent"] is True
        assert cleanup["state_removed"] is True
    assert not world.container
    assert not world.lobby
    assert not (tmp_path / "test-runs" / ("1" * 32 + "-002-receivers")).exists()
    output = tmp_path / "output" / ("1" * 32)
    assert json.loads(
        (
            output / str(rows[1]["artifact_directory"]) / "receivers-startup.json"
        ).read_bytes()
    ) == {
        "uid": 1000,
        "gid": 1000,
    }
    assert not (
        output / str(rows[1]["artifact_directory"]) / "receivers-transport-probe.json"
    ).exists()
    saved = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert saved["cases"][1]["report"] is None
    assert saved["cases"][1]["startup_observations"] == observations
    assert all(
        b"synthetic-private-startup-marker" not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize("field", ["container", "state", "logs", "processes", "extra"])
def test_unrecognized_startup_fields_cannot_leak_or_open_second_case_input(
    tmp_path: Path, field: str
) -> None:
    """Only the fixed startup schema may enter persisted cross-case evidence."""
    # pragma: allowlist nextline secret
    secret = "synthetic-private-startup-marker"  # noqa: S105  # Privacy-test marker.
    observation: dict[str, object] = {
        "container": "present",
        "state": {
            "running": True,
            "paused": False,
            "restarting": False,
            "dead": False,
            "oom_killed": False,
            "exit_code": 0,
            "pid": 4100,
        },
        "logs": {"status": "complete", "failure_codes": []},
        "processes": {"status": "complete", "roles": []},
    }
    if field == "container":
        observation[field] = secret
    elif field == "state":
        observation[field] = {**record(observation[field]), "error": secret}
    elif field == "logs":
        observation[field] = {"status": "complete", "failure_codes": [secret]}
    elif field == "processes":
        observation[field] = {
            "status": "complete",
            "roles": [{"role": secret, "pid": 4108, "parent_pid": 4100, "uid": 1000}],
        }
    else:
        observation[field] = secret

    class UnrecognizedStartupWorld(World):
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            response = super().evidence(request)
            if text(request["case_id"]).endswith("-receivers"):
                response["startup_observation"] = observation
            return response

    world = UnrecognizedStartupWorld(FakeClock())
    _, report = execute(tmp_path, world)
    rows = [record(row) for row in sequence(report["cases"])]
    assert rows[0]["status"] == "visual review pending"
    assert rows[1]["status"] == "failed"
    assert rows[1]["startup_observations"] == []
    assert report["status"] == "failed"
    assert world.effects.count("input") == 1
    assert all(record(row["cleanup"])["state_removed"] is True for row in rows)
    output = tmp_path / "output" / ("1" * 32)
    assert all(
        secret.encode() not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )
