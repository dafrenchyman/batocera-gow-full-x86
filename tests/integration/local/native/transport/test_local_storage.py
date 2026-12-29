"""Exercise the fixed local privileged helper through actual process/stdin IO."""

import json
import os
import socket
import subprocess
import sys
import tempfile
from importlib.resources import files
from pathlib import Path

import pytest

from batocera_gow.common.files import identity
from batocera_gow.common.records import record


def probe(request: dict[str, object]) -> dict[str, object]:
    """Run the checked fixed module, without an injected program or package path."""
    loader = files("batocera_gow.host.native.transport").joinpath("loader.py")
    result = subprocess.run(  # noqa: S603 - fixed checked helper and qualified interpreter.
        [
            str(Path(sys.executable).resolve()),
            "-I",
            "-B",
            str(loader),
            "--local-storage",
        ],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        timeout=5,
        check=True,
    )
    assert result.stderr == ""
    return record(json.loads(result.stdout))


@pytest.mark.parametrize("field", ["command", "action", "environment", "source"])
def test_local_storage_helper_never_accepts_executable_request_fields(
    field: str,
) -> None:
    """Operation dispatch and arbitrary argv cannot enter the privileged observer."""
    result = probe({"timeout": 2, field: ["/bin/false"]})
    assert result["ok"] is False
    assert record(result["failure"])["message"] == "Invalid local storage probe request"


@pytest.mark.parametrize("damage", ["socket", "namespace"])
def test_local_storage_helper_rejects_changed_selected_authority(damage: str) -> None:
    """Refuse stale socket or caller namespace pins before any Docker query."""
    with tempfile.TemporaryDirectory(prefix="gow-ls-") as directory:
        endpoint = Path(directory) / "docker.sock"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(endpoint))
            pin = identity(endpoint.stat())
            namespaces = {
                name: identity(Path("/proc/self/ns", name).stat())
                for name in ("mnt", "user")
            }
            if damage == "socket":
                pin[1] += 1
            else:
                namespaces["mnt"][1] += 1
            result = probe(
                {
                    "endpoint": str(endpoint),
                    "endpoint_pin": pin,
                    "info": {},
                    "timeout": 2,
                    "namespaces": namespaces,
                }
            )
    assert result["ok"] is False
    expected = (
        "Selected local Docker socket changed"
        if damage == "socket"
        else "Local storage helper namespace differs from caller"
    )
    assert record(result["failure"])["message"] == expected


def test_local_storage_helper_does_not_claim_unprivileged_visibility() -> None:
    """A valid request without root capability refuses rather than guessing facts."""
    if os.geteuid() == 0:
        pytest.skip("This control requires an actual ordinary-user process")
    with tempfile.TemporaryDirectory(prefix="gow-ls-") as directory:
        endpoint = Path(directory) / "docker.sock"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(endpoint))
            result = probe(
                {
                    "endpoint": str(endpoint),
                    "endpoint_pin": identity(endpoint.stat()),
                    "info": {},
                    "timeout": 2,
                    "namespaces": {
                        name: identity(Path("/proc/self/ns", name).stat())
                        for name in ("mnt", "user")
                    },
                }
            )
    assert result["ok"] is False
    assert record(result["failure"])["message"] == (
        "Local storage inspection requires read-only root capability"
    )
