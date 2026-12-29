"""Startup fixtures."""

import json
import os
from importlib.resources import files
from pathlib import Path

import pytest

from batocera_gow.common.records import record, text
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.ssh_config import SSHConfig
from tests.integration.local.native.coordination.tools import install_fixture_tools
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


class DeliveredStartupWorld(World):
    """Observe a failed second case through the delivered helper and real state."""

    def __init__(
        self, root: Path, monkeypatch: pytest.MonkeyPatch, finding: str
    ) -> None:
        """Stage local SSH and Docker adapters for bounded startup observations."""
        super().__init__(FakeClock())
        self.root: Path
        self.finding: str
        self.root, self.finding = root, finding
        self.model: Path = root / "startup-docker.json"
        install_fixture_tools(
            root,
            monkeypatch,
            {
                "ssh": Path(__file__).parents[1]
                / "transport/executable_fixtures/ssh_payload.py",
                "docker": Path(__file__).parent
                / "executable_fixtures/startup_docker.py",
            },
        )
        monkeypatch.setenv("STARTUP_DOCKER_STATE", str(self.model))
        helper = files("batocera_gow.host").joinpath("remote_payload/native/request.py")
        self.transport: SSHTransport = SSHTransport(
            SSHConfig("fixture-only"), helper.read_text(encoding="utf-8")
        )

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Keep native outcomes injected; collect actual selected startup evidence."""
        action = value["action"]
        receiver = str(value.get("case_id", "")).endswith("-receivers")
        if action == "collect" and receiver:
            return self.transport.request(value, timeout)
        result = super().request(value, timeout)
        if action == "allocate":
            state = OwnedState(
                self.root,
                text(value["case_id"]),
                text(value["token"]),
                os.getuid() or 1000,
                os.getgid() or 1000,
            )
            return {"pin": state.allocate()}
        if action == "create" and receiver:
            self.model.write_text(
                json.dumps(
                    {
                        "finding": self.finding,
                        "container": {
                            "Id": "e" * 64,
                            "Image": "sha256:" + "a" * 64,
                            "Config": {
                                "Labels": {"io.gow.integration.owner": value["token"]}
                            },
                            "Mounts": [
                                {
                                    "Source": str(
                                        self.root / "test-runs" / text(value["case_id"])
                                    ),
                                    "Destination": "/home/retro",
                                }
                            ],
                            "State": {
                                "Running": True,
                                "Paused": False,
                                "Restarting": False,
                                "Dead": False,
                                "OOMKilled": False,
                                "ExitCode": 0,
                                "Pid": 4100,
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
        elif action == "remove_state":
            OwnedState(
                self.root,
                text(value["case_id"]),
                text(value["token"]),
                os.getuid() or 1000,
                os.getgid() or 1000,
            ).remove(record(value["pin"]))
        return result
