"""Test container admission."""

import json

import pytest

from batocera_gow.host.remote_payload.deployment import operation, process
from batocera_gow.host.remote_payload.json_data import Json, record
from tests.integration.local.deployment.operation_fixtures import (
    allow_deployment_inspect,
    damage_container_observation,
    deployment_container,
)
from tests.integration.local.native.observations.protocol_fixtures import (
    CONTAINER,
    ProcessTranscript,
)


def test_deployment_inspection_checks_runtime_identity_and_redacts_diagnostics(
    deployment: tuple[operation.Deployment, dict[str, Json], ProcessTranscript],
) -> None:
    """Only qualified automatic mounts and the session actor authorize diagnostics."""
    service, request, boundary = deployment
    service.dispatch(request)
    allow_deployment_inspect(service, request, boundary, deployment_container(service))
    result = service.dispatch(request)
    entries = result["containers"]
    assert isinstance(entries, list)
    assert len(entries) == 1
    observed = record(entries[0])
    assert observed["environment"] == {
        "PUID": "1000",
        "PGID": "1000",
        "PULSE_SERVER": "unix:/run/pulse",
    }
    assert observed["nvidia_renderer_verified"] is True
    assert observed["userdata_link"] == "/home/retro/userdata"
    assert observed["state_marker"] == {"release": "43.1", "puid": 1000, "pgid": 1000}
    assert observed["logs"] == "ready\n[redacted sensitive log line]\nfinished"
    assert "private-env" not in json.dumps(result)
    assert "private-log" not in json.dumps(result)
    assert [path.name for path in service.root.iterdir()] == ["deployment.json"]


@pytest.mark.parametrize(
    "damage",
    [
        "image",
        "home",
        "duplicate",
        "writable-roms",
        "ipc",
        "caps",
        "uinput",
        "automatic",
        "nvidia",
        "identity",
        "userdata",
        "xauthority",
    ],
)
def test_deployment_diagnostics_refuse_unqualified_container_before_log_collection(
    deployment: tuple[operation.Deployment, dict[str, Json], ProcessTranscript],
    damage: str,
) -> None:
    """A matching runner prefix never bypasses isolation, content or actor checks."""
    service, request, boundary = deployment
    service.dispatch(request)
    container = deployment_container(service)
    damage_container_observation(service, container, damage)
    allow_deployment_inspect(service, request, boundary, container)
    if damage == "identity":
        boundary.docker(
            "exec",
            CONTAINER,
            "/bin/cat",
            "/home/retro/.gow-full-x86-state.json",
            output={"release": "43.1", "puid": 2000, "pgid": 1000},
            privileged=True,
        )
    elif damage == "userdata":
        boundary.docker(
            "exec",
            CONTAINER,
            "/usr/bin/readlink",
            "/userdata",
            output="/foreign/userdata",
            privileged=True,
        )
    elif damage == "xauthority":
        boundary.docker(
            "exec",
            CONTAINER,
            "/bin/cat",
            "/run/gow-full-x86-session.json",
            output={
                "puid": 1000,
                "pgid": 1000,
                "display": ":0",
                "xauthority": "/foreign/Xauthority",
            },
            privileged=True,
        )
    with pytest.raises(process.RemoteError):
        service.dispatch(request)
    assert not any(call[0][3:4] == ("logs",) for call in boundary.calls)
    assert not service.home.exists()
    assert service.config.read_text(encoding="utf-8") == "unrelated = 'keep'\n"
