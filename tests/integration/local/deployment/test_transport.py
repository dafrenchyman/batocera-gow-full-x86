"""Private checked SSH requests and bounded transport failures."""

from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.deployment.transport import SSHTransport
from batocera_gow.host.publication.commands import DeliveryError
from batocera_gow.host.remote_payload.json_data import decode, record
from batocera_gow.host.ssh_config import SSHConfig
from tests.integration.local.deployment.boundary_fixtures import ProcessBoundary


def test_ssh_transport_keeps_request_private_and_uses_owned_destination(
    tmp_path: Path,
) -> None:
    """Private configuration travels only on stdin, not the remote command line."""
    (tmp_path / ".git").mkdir()
    boundary = ProcessBoundary('{"ok":true,"result":{"prepared":true}}')
    transport = SSHTransport(
        SSHConfig("fixture-host"),
        ProjectPaths(tmp_path, "/srv/fixture-owned"),
        "/srv/fixture-owned",
        boundary,
    )
    result = transport(
        {
            "action": "activate",
            "config": "private-request-value",
            "deployment_root": "/unowned",
        }
    )
    assert result == {"prepared": True}
    arguments, stdin = boundary.calls[0]
    assert "private-request-value" not in " ".join(arguments)
    assert stdin is not None
    source, separator, payload = stdin.partition("\n")
    assert separator
    assert source
    assert len(arguments[-1].encode()) < 131072
    request = record(decode(payload))
    assert request["config"] == "private-request-value"
    assert request["deployment_root"] == "/srv/fixture-owned"
    assert arguments[0] == "ssh"
    assert arguments[-2] == "fixture-host"


@pytest.mark.parametrize(
    ("stdout", "returncode"),
    [
        ("private-external-output", 7),
        ("private-external-output", 0),
        ('{"ok":false,"result":{},"error":"private-external-output"}', 0),
        ('{"ok":true,"result":[]}', 0),
    ],
)
def test_ssh_failure_does_not_disclose_untrusted_output(
    tmp_path: Path, stdout: str, returncode: int
) -> None:
    """Transport failures and malformed responses yield only bounded messages."""
    (tmp_path / ".git").mkdir()
    transport = SSHTransport(
        SSHConfig("fixture-host"),
        ProjectPaths(tmp_path, "/srv/fixture-owned"),
        "/srv/fixture-owned",
        ProcessBoundary(stdout, returncode),
    )
    with pytest.raises(DeliveryError) as caught:
        transport({"action": "inspect"})
    assert "private-external-output" not in str(caught.value)
    assert "private-stderr-value" not in str(caught.value)
