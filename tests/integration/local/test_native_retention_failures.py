"""Preserve obtained retirement refusal facts through real helper pipes/reduction."""

import errno
import json
import os
import shutil
import stat
import sys
from pathlib import Path
from typing import Literal

import pytest

from batocera_gow.host import native_remote
from batocera_gow.host.integration_results import failure_record
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_integration import DeliveredTransport
from batocera_gow.host.native_remote import OwnedState, record, sequence
from batocera_gow.host.native_request import RequestError
from tests.integration.local.test_output_references import synthetic_proc

InventoryMode = Literal[
    "inventory-changed",
    "inventory-stable",
    "inventory-mounts-reordered",
    "inventory-mount-field",
    "inventory-mount-duplicate",
    "inventory-mount-added",
    "inventory-mount-removed",
    "inventory-mount-malformed",
    "inventory-mounts-malformed",
    "inventory-mounts-missing",
    "inventory-host-mounts-reordered",
    "inventory-rows-reordered",
]


class RetentionTransport(DeliveredTransport):
    """Invoke the maintained inspector/refusal producer without SSH or Docker."""

    target_kind = "ssh"
    target = "test-target"
    target_identity: dict[str, str] | None = None

    def __init__(
        self,
        visibility: Path,
        *,
        mode: Literal[
            "ordinary",
            "disappear",
            "empty-view",
        ]
        | InventoryMode = "ordinary",
    ) -> None:
        """Select bounded scanner inputs and one explicit view fault."""
        super().__init__()
        self.visibility = visibility
        self.mode = mode

    def observation_command(self) -> list[str]:
        """Use a real bounded child with independently observed exit and EOFs."""
        return [
            sys.executable,
            "-m",
            "tests.integration.local.native_executable_fixtures.native_retention_refusal",
            str(self.visibility),
            self.mode,
        ]


def cleanup_request(
    root: Path, *, settled: bool
) -> tuple[dict[str, object], OwnedState]:
    """Obtain actual original allocation pins, preserving its historical envelope."""
    root.mkdir(mode=0o700)
    state = OwnedState(
        root=root,
        run_id="0123456789abcdef-0001-system",
        token="a" * 64,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    pin = state.allocate()
    original: dict[str, object] = {
        "action": "retention_inspect",
        "timeout": 3,
        "host_root": str(root),
        "local_root": str(root),
        "root_pin": pin["root"],
        "pin": pin,
        "case_id": state.run_id,
        "run_id": state.run_id,
        "token": state.token,
        "uid": state.uid,
        "gid": state.gid,
        "image": "sha256:" + "b" * 64,
        "build_id": "c" * 32,
        "target_kind": "ssh",
        "target": "fixture",
        "target_identity": native_remote.retention_target_identity(),
        "retention_resources": {
            "containers": [],
            "lobbies": [],
            "development_snapshot": None,
            "shared_container": None,
        },
    }
    original = record(json.loads(json.dumps(original)))
    request: dict[str, object] = {
        **original,
        "action": "image_retire_settled" if settled else "image_remove_state",
        "retention_original": original,
        "target_identity": None,
    }
    if settled:
        request.update(
            staging_settlement={
                **request,
                "schema": 1,
                "status": "failed",
                "cleanup_complete": True,
                "ended_utc": 1,
            },
            staging_intent={
                "schema": 1,
                "operation": "d" * 32,
                "directory": str(root / "private-cleanup"),
                "original_run": str(root / "private-original"),
            },
        )
    else:
        shutil.rmtree(state.path)
    return request, state


def reduced_refusal(
    transport: RetentionTransport, request: dict[str, object]
) -> tuple[dict[str, object], RequestError]:
    """Reduce the actual failed exchange, not a fabricated success receipt."""
    with pytest.raises(RequestError, match="native/unclassified") as caught:
        transport.request(request, timeout=5)
    reduced = failure_record("reconcile-resources", caught.value)
    assert transport.last_exchange is not None
    facts = transport.last_exchange.facts
    assert facts["payload_received"] is True
    assert facts["returncode"] == 1
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True
    assert transport.last_exchange.stderr == b""
    assert record(record(reduced["details"])["transport"])["control_lost"] is False
    return reduced, caught.value


def assert_private_publication(
    *,
    root: Path,
    reduced: dict[str, object],
    error: RequestError,
    transport: RetentionTransport,
) -> None:
    """Publish the private reconciliation record while keeping public facts safe."""
    assert str(root) not in str(error)
    assert "visibility" not in str(error)
    assert "protected" not in str(error)
    assert transport.last_exchange is not None
    public = record(json.loads(transport.last_exchange.stdout))["operation_failure"]
    assert public == {"category": "native", "code": "unclassified", "errno": None}
    with Artifacts(root / "evidence", "e" * 32) as artifacts:
        artifacts.put(
            "reconciliation-resources.json",
            json.dumps({"failures": [reduced]}).encode("utf-8"),
        )
        saved = artifacts.path / "reconciliation-resources.json"
        assert record(json.loads(read_private_artifact(saved)))["failures"] == [reduced]
        assert stat.S_IMODE(saved.stat().st_mode) == 0o600
        assert stat.S_IMODE(artifacts.path.stat().st_mode) == 0o700


@pytest.mark.parametrize("settled", [False, True])
@pytest.mark.parametrize("blocker", ["reference", "visibility"])
def test_retention_refusal_keeps_original_observation_in_private_reconciliation(
    tmp_path: Path, *, settled: bool, blocker: str
) -> None:
    """The original scanner result survives publication without changing refusal."""
    visibility = tmp_path / "visibility"
    proc, _system = synthetic_proc(visibility)
    request, state = cleanup_request(tmp_path / "owned", settled=settled)
    historical = json.dumps(request["retention_original"], sort_keys=True)
    process = proc / "123"
    if blocker == "visibility":
        (process / "maps").unlink()
    else:
        (process / "fd/9").symlink_to(state.path / ".native-control")
    transport = RetentionTransport(visibility)
    reduced, error = reduced_refusal(transport, request)
    original = record(record(reduced["details"])["original_failure"])
    assert original["operation"] == request["action"]
    assert original["class"] == "NativeError"
    assert original["message"] == (
        "Settled staging still has actual users or incomplete visibility"
        if settled
        else "Original absent state still has protected or unknown resource use"
    )
    causes = [record(cause) for cause in sequence(original["causes"])]
    if not settled:
        assert causes[0]["class"] == "FileNotFoundError"
        assert causes[0]["errno"] == errno.ENOENT
    operations = [record(item) for item in sequence(original["operations"])]
    assert len(operations) == 1
    inspection = operations[0]
    assert inspection["operation"] == "retention_inspect"
    assert inspection["state_only"] is (not settled)
    assert inspection["settled_staging"] is settled
    observed = record(inspection["result"])
    assert observed["complete"] is (blocker == "reference")
    assert observed["protected"]
    assert observed["visibility_events"] == []
    if blocker == "visibility":
        failure = record(observed["visibility_error"])
        assert failure["operation"] == "process mapping visibility (errno 2)"
        assert failure["error_class"] == "FileNotFoundError"
        assert failure["errno"] == errno.ENOENT
        assert failure["filename"] == str(process / "maps")
    else:
        assert any(
            "process 123 open file" in str(x) for x in sequence(observed["protected"])
        ), observed
        assert "visibility_error" not in observed
        assert record(observed["bindings"])["state"] == str(state.path)
        if settled:
            assert observed["structural_presence"] == {"home": True, "snapshot": False}
    assert "deadline" not in record(original["operands"])
    assert "interrupted_stack" not in json.dumps(reduced)
    assert reduced["details_truncated"] is False
    assert state.path.exists() is settled
    assert json.dumps(request["retention_original"], sort_keys=True) == historical
    assert_private_publication(
        root=tmp_path, reduced=reduced, error=error, transport=transport
    )


def test_visibility_event_overflow_remains_incomplete_with_all_64_original_facts(
    tmp_path: Path,
) -> None:
    """The 65th uncertain actor refuses instead of dropping facts and passing."""
    visibility = tmp_path / "visibility"
    proc, _system = synthetic_proc(visibility)
    for number in range(64):
        shutil.copytree(proc / "123", proc / str(1000 + number), symlinks=True)
    request, state = cleanup_request(tmp_path / "owned", settled=False)
    reduced, error = reduced_refusal(
        RetentionTransport(visibility, mode="disappear"), request
    )
    original = record(record(reduced["details"])["original_failure"])
    inspection = record(sequence(original["operations"])[0])
    observed = record(inspection["result"])
    assert observed["complete"] is False
    assert observed["protected"]
    events = [record(item) for item in sequence(observed["visibility_events"])]
    assert len(events) == 64
    assert all(item["disposition"] == "disappeared" for item in events)
    assert all(item["errno"] == errno.ESRCH for item in events)
    assert all(len(str(item["strerror"])) == 1024 for item in events)
    actors = {str(item["process"]) for item in events}
    assert len(actors) == 64
    failure = record(observed["visibility_error"])
    assert failure["error_class"] == "ProcessLookupError"
    assert failure["errno"] == errno.ESRCH
    assert failure["process"] not in actors
    assert not Path(str(failure["process"])).exists()
    assert reduced["details_truncated"] is False
    assert len(json.dumps(reduced)) < 512 * 1024
    assert str(visibility) not in str(error)
    assert not state.path.exists()


def test_refusal_before_inspection_does_not_invent_completed_observation(
    tmp_path: Path,
) -> None:
    """Invalid original authority retains ENOENT, not made-up visibility facts."""
    request, state = cleanup_request(tmp_path / "owned", settled=False)
    request["retention_original"] = {}
    reduced, _error = reduced_refusal(RetentionTransport(tmp_path / "unread"), request)
    original = record(record(reduced["details"])["original_failure"])
    assert original["message"] == "Original retained resource capability differs"
    assert "operations" not in original
    assert "visibility_error" not in json.dumps(reduced)
    assert "interrupted_stack" not in json.dumps(reduced)
    assert record(sequence(original["causes"])[0])["errno"] == errno.ENOENT
    assert not state.path.exists()
