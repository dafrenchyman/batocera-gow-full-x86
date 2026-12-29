"""Cleanup fixtures."""

import json
import os
import socket
from importlib.resources import files
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.files import identity
from batocera_gow.common.records import record, text
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.ssh_config import SSHConfig
from tests.integration.local.native.coordination.tools import install_fixture_tools
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_rows,
)
from tests.integration.local.native.validation.audio.fixtures import (
    FIXTURE_PULSE_SERVER,
    pulse_response,
    pulse_with_lobby,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


class DeliveredCleanupWorld(World):
    """Run discovery/cleanup through the real helper and local Docker transport."""

    def __init__(
        self,
        root: Path,
        monkeypatch: pytest.MonkeyPatch,
        *,
        race: str,
        fault: str = "",
    ) -> None:
        """Stage real owned-state cleanup with controlled local Docker races."""
        super().__init__(FakeClock())
        self.root: Path = root
        self.model: Path = root / "docker-state.json"
        self.runtime_local = str(
            Path(FIXTURE_PULSE_SERVER.removeprefix("unix:")).parent
        )
        self.race: str = race
        self.fault: str = fault
        self.teardown: bool = False
        install_fixture_tools(
            root,
            monkeypatch,
            {
                "ssh": Path(__file__).parents[1]
                / "transport/executable_fixtures/ssh_payload.py",
                "docker": Path(__file__).parent
                / "executable_fixtures/cleanup_docker.py",
                "curl": Path(__file__).parent / "executable_fixtures/cleanup_curl.py",
            },
        )
        monkeypatch.setenv("CLEANUP_DOCKER_STATE", str(self.model))
        descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            with socket.socket(socket.AF_UNIX) as pulse:
                pulse.bind(f"/proc/self/fd/{descriptor}/pulse-socket")
        finally:
            os.close(descriptor)
        helper = files("batocera_gow.host").joinpath("remote_payload/native/request.py")
        self.transport: SSHTransport = SSHTransport(
            SSHConfig("fixture-only"), helper.read_text(encoding="utf-8")
        )

    def saved_model(self) -> dict[str, object]:
        """Read externally visible resource state, not command-string assertions."""
        return record(json.loads(self.model.read_text(encoding="utf-8")))

    def delivered(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Execute the unchanged isolated payload against only owned local files."""
        request = {
            **value,
            "uid": os.getuid() or 1000,
            "gid": os.getgid() or 1000,
            "root_pin": identity(self.root.stat()),
        }
        return self.transport.request(request, timeout)

    @override
    def inspection(self, request: dict[str, object]) -> dict[str, object]:
        """Read the same effective container that the delivered helper discovers."""
        model = self.saved_model()
        return {
            "content_roots": model["content_roots"],
            "container": record(model["containers"])[text(request["container_id"])],
        }

    def stage_docker(self, request: dict[str, object], lobby: object) -> None:
        """Stage the running app, its selected Pulse socket and the protected pair."""
        inspection = super().inspection(request)
        container = record(inspection["container"])
        (mount,) = (
            mount
            for mount in fixture_rows(container["Mounts"])
            if mount["Destination"] == FIXTURE_PULSE_SERVER.removeprefix("unix:")
        )
        mount["Source"] = str(self.root / "pulse-socket")
        container.update(
            Name="/owned-native",
            Image=request["image"],
            Config={
                **record(container["Config"]),
                "Labels": {"io.gow.integration.owner": request["token"]},
            },
            State={"Running": self.running, "Paused": False},
        )
        identifier = text(container["Id"])
        model = {
            "race": self.race,
            "fault": self.fault,
            "unknown": False,
            "absence_ready": False,
            "scenario": False,
            "effects": [],
            "container_id": identifier,
            "content_roots": inspection["content_roots"],
            "lobby": {
                "id": lobby,
                "name": request["case_id"],
                "started_by_profile_id": request["profile"],
                "pin_required": True,
                "connected_sessions": [],
                "runner": request["runner"],
            },
            "pulse": pulse_response(FIXTURE_PULSE_SERVER),
            "pulse_live": pulse_with_lobby(),
            "wolf": {
                "Id": "d" * 64,
                "Name": "/wolf",
                "Image": "sha256:" + "d" * 64,
                "Config": {
                    "Labels": {},
                    "Env": ["XDG_RUNTIME_DIR=" + self.runtime_local],
                },
                "State": {
                    "Running": True,
                    "Paused": False,
                    "StartedAt": "fixture-start",
                },
                "Mounts": [
                    {
                        "Type": "bind",
                        "Source": str(self.root),
                        "Destination": self.runtime_local,
                    }
                ],
            },
            "containers": {
                identifier: container,
                "f" * 64: {
                    "Id": "f" * 64,
                    "Name": "/unrelated-stopped",
                    "Image": "sha256:" + "f" * 64,
                    "Config": {"Labels": {}},
                    "Mounts": [],
                    "State": {"Running": False, "Paused": False},
                },
            },
        }
        self.model.write_text(json.dumps(model), encoding="utf-8")

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Deliver real discovery and cleanup around modeled probe observations."""
        action = value["action"]
        if action == "allocate":
            super().request(value, timeout)
            return self.delivered(value, timeout)
        if action == "snapshot" and (
            self.teardown or (self.race == "snapshot" and self.model.exists())
        ):
            return self.delivered(value, timeout)
        if action in ("stop_container", "remove_container", "remove_state"):
            self.effects.append(text(action))
            result = self.delivered(value, timeout)
            if action == "remove_state":
                self.cleaned.append(text(value["case_id"]))
                self.active: dict[str, object] | None = None
            return result
        result = super().request(value, timeout)
        if action == "preflight":
            result.update(runtime_host=str(self.root), runtime_local=self.runtime_local)
        elif action == "create":
            self.stage_docker(value, result["lobby_id"])
        elif action == "lease" and self.race == "snapshot":
            model = self.saved_model()
            model["scenario"] = True
            self.model.write_text(json.dumps(model), encoding="utf-8")
        elif action == "stop_lobby":
            self.teardown = True
            model = self.saved_model()
            model["lobby"] = None
            self.model.write_text(json.dumps(model), encoding="utf-8")
        return result
