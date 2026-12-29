"""Test lease."""

import json
import subprocess
import time
from pathlib import Path

import pytest

import batocera_gow.common.files as native_files
import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.json_data import Json, record
from batocera_gow.host.remote_payload.native import target
from batocera_gow.runtime import resources
from batocera_gow.runtime.integration_cases import native_session_command
from tests.integration.local.native.observations.protocol_fixtures import (
    CONTAINER,
    ProcessTranscript,
    allow_owned,
    native_container,
    native_request,
)


def test_native_lease_and_revocation_use_only_pinned_control(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Revoke the renewable root input permission without touching app state."""
    request, home, boundary = native_run
    allow_owned(boundary, home)
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    request.update(action="lease", lease_seconds=7)
    assert target.Operations(request).dispatch() == {"confirmed": True}
    lease = home / ".native-control/lease"
    assert json.loads(lease.read_text(encoding="utf-8")) == {"expires": 107.0}
    request["lease_seconds"] = 11
    target.Operations(request).dispatch()
    assert json.loads(lease.read_text(encoding="utf-8")) == {"expires": 111.0}
    assert not (lease.parent / "lease-next").exists()
    request["action"] = "revoke"
    target.Operations(request).dispatch()
    target.Operations(request).dispatch()
    assert not lease.exists()


@pytest.mark.parametrize(
    "terminal", ["stopped", "published-report", "unsafe-report", "unknown-state"]
)
def test_emulator_lease_withholds_renewal_at_the_exact_terminal_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, terminal: str
) -> None:
    """A terminal request revokes the old grant without reading report bytes."""
    tmp_path.chmod(0o700)
    case_id = "local-contract-nes-fceumm"
    home = tmp_path / "test-runs" / case_id
    request = native_request(tmp_path, "allocate")
    request.update(case_id=case_id, root_pin=native_files.identity(tmp_path.stat()))
    request["pin"] = target.Operations(request).dispatch()["pin"]
    boundary = ProcessTranscript()
    monkeypatch.setattr(subprocess, "run", boundary)
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    container = native_container(home)
    config = record(container["Config"])
    command: list[Json] = [*native_session_command("nes/fceumm")]
    config["Cmd"] = command
    container["Config"] = config
    container["State"] = {"Running": True, "Paused": False, "Status": "running"}
    boundary.docker("inspect", CONTAINER, output=[container])
    request.update(
        action="lease",
        canonical_id="nes/fceumm",
        lease_seconds=7,
        startup_resolved=True,
    )
    report = home / ".native-evidence/emulator-probe.json"
    partial = report.with_suffix(".json.partial")
    partial.write_bytes(b"unfinished")
    assert target.Operations(request).dispatch() == {"confirmed": True}
    lease = home / ".native-control/lease"
    assert json.loads(lease.read_bytes()) == {"expires": 107.0}
    partial.unlink()
    if terminal == "stopped":
        container["State"] = {"Running": False, "Paused": False, "Status": "exited"}
    elif terminal == "published-report":
        resources.publish_bytes(report, b"{broken JSON")
    elif terminal == "unsafe-report":
        report.symlink_to("absent-target")
    else:
        container["State"] = {"Status": "unknown"}
    boundary.docker("inspect", CONTAINER, output=[container])
    request["lease_seconds"] = 9
    if terminal == "unknown-state":
        with pytest.raises(native_records.NativeError, match="Incomplete Docker"):
            target.Operations(request).dispatch()
        assert json.loads(lease.read_bytes()) == {"expires": 107.0}
    else:
        assert target.Operations(request).dispatch() == {
            "confirmed": False,
            "completed": True,
        }
        assert not lease.exists()
    assert not (lease.parent / "lease-next").exists()
