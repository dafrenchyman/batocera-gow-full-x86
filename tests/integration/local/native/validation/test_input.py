"""Preserve native input admission and original failure contracts."""

import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import record, sequence
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize("field", ["Uid", "Gid"])
@pytest.mark.parametrize(
    "value",
    [
        pytest.param(Ellipsis, id="missing"),
        None,
        1000,
        True,
        [1000, 1000, 1000, 1000],
        "",
        "1000\t1000\t1000",
        "1000\t1000\t1000\t1000\t1000",
        "1000\t1000\t0\t1000",
        "-1000\t1000\t1000\t1000",
        "+1000\t1000\t1000\t1000",
        "1000x\t1000\t1000\t1000",
        "\uff11\uff10\uff10\uff10\t1000\t1000\t1000",
        "1000\n1000\t1000\t1000",
        "1000\t1000\t1000\t1000\n",
        "1000\r1000\t1000\t1000",
        "1000\v1000\t1000\t1000",
        "1000\f1000\t1000\t1000",
        "1000\0 1000\t1000\t1000",
        "1000\x1f1000\t1000\t1000",
        "1000\x7f1000\t1000\t1000",
        "1000\u00a01000\t1000\t1000",
    ],
)
def test_invalid_proc_credentials_deny_input_and_preserve_cleanup(
    tmp_path: Path, field: str, value: object
) -> None:
    """Only four matching ASCII decimal IDs cross the host credential boundary."""
    credential_value = value

    class InvalidCredentialsWorld(World):
        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            if value.get("action") == "integrity":
                credential = record(sequence(result["credentials"])[0])
                if credential_value is Ellipsis:
                    credential.pop(field)
                else:
                    credential[field] = credential_value
                result["credentials"] = [credential]
            return result

    world = InvalidCredentialsWorld(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is None
    assert row["report"] is None
    assert "input" not in world.effects
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["lobby_absent"] is True
    assert cleanup["container_absent"] is True
    assert cleanup["state_removed"] is True
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["cases"][0]["cleanup"] == cleanup


def test_tabs_in_non_proc_literals_still_deny_the_input_gate(tmp_path: Path) -> None:
    """The proc-field exception cannot relax effective environment validation."""

    class TabbedEnvironmentWorld(World):
        def inspection(self, request: dict[str, object]) -> dict[str, object]:
            observed = super().inspection(request)
            container = record(observed["container"])
            configuration = record(container["Config"])
            configuration["Env"] = [
                *sequence(configuration["Env"]),
                "UNRELATED=not\tliteral",
            ]
            container["Config"] = configuration
            observed["container"] = container
            return observed

    world = TabbedEnvironmentWorld(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is None
    assert "input" not in world.effects
    assert record(row["cleanup"])["status"] == "passed"
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize(
    "path",
    [
        "/dev/nvidia0",
        "/dev/nvidia12",
        "/dev/nvidiactl",
        "/dev/nvidia-modeset",
        "/dev/nvidia-uvm",
        "/dev/nvidia-uvm-tools",
        "/dev/nvidia-caps/nvidia-cap1",
        "/dev/dri/card0",
        "/dev/dri/renderD128",
    ],
)
def test_effective_native_gpu_devices_allow_inspected_input_gate(
    tmp_path: Path, path: str
) -> None:
    """Wolf GPU paths pass actual isolation consumption before the first lease."""
    world = World(FakeClock())
    world.devices.append(
        {"PathOnHost": path, "PathInContainer": path, "CgroupPermissions": "rwm"}
    )
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is not None
    actions = [request["action"] for request in world.requests]
    assert (
        actions.index("inspect") < actions.index("integrity") < actions.index("lease")
    )
    assert "input" in world.effects
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize(
    ("host_path", "container_path", "permissions"),
    [
        ("/dev/nvidiamodeset", "/dev/nvidiamodeset", "rwm"),
        ("/dev/nvidiauvm", "/dev/nvidiauvm", "rwm"),
        ("/dev/nvidiauvm-tools", "/dev/nvidiauvm-tools", "rwm"),
        ("/dev/nvidia-ctl", "/dev/nvidia-ctl", "rwm"),
        ("/dev/nvidia-uvm/foreign", "/dev/nvidia-uvm/foreign", "rwm"),
        ("/dev/nvidia-unknown", "/dev/nvidia-unknown", "rwm"),
        ("/dev/sda", "/dev/sda", "rwm"),
        ("/dev/nvidia0", "/dev/nvidia1", "rwm"),
        ("/dev/sda", "/dev/nvidia-uvm", "rwm"),
        ("/dev/nvidia-uvm", "/dev/sda", "rwm"),
        ("/dev/nvidia-uvm", "/dev/nvidia-uvm", "rwmx"),
    ],
)
def test_effective_unknown_or_mismatched_device_denies_input_and_still_cleans(
    tmp_path: Path, host_path: str, container_path: str, permissions: str
) -> None:
    """Rejected effective devices never obtain a lease or suppress owned cleanup."""
    world = World(FakeClock())
    world.devices.append(
        {
            "PathOnHost": host_path,
            "PathInContainer": container_path,
            "CgroupPermissions": permissions,
        }
    )
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    assert row["isolation"] is None
    assert row["report"] is None
    assert "input" not in world.effects
    assert not any(request["action"] == "integrity" for request in world.requests)
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["lobby_absent"] is True
    assert cleanup["container_absent"] is True
    assert cleanup["state_removed"] is True
    assert world.lobby is False
    assert world.container is False
    assert world.active is None
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert world.effects.index("remove_container") < world.effects.index("remove_state")
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["status"] == "failed"
    assert saved["cases"][0]["status"] == "failed"
    assert saved["cases"][0]["cleanup"] == cleanup
