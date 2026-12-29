"""Retain original resource inventory evidence before local workspace cleanup."""

import base64
import errno
import json
import os
import shutil
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Literal

import pytest

from batocera_gow.common.files import identity
from batocera_gow.common.records import record, sequence
from batocera_gow.host.development.snapshot import DevelopmentSnapshot
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.contracts import SystemClock
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.recovery.operation import reconcile_run
from tests.integration.local.native.recovery.state_fixtures import recovery_host
from tests.integration.local.native.recovery.workspace_fixtures import (
    docker_observation,
    saved_development,
    workspace_context,
)
from tests.integration.local.native.retention.refusal_fixtures import (
    InventoryMode,
    RetentionTransport,
)
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.output.reference_fixtures import synthetic_proc


def _assert_empty_view_refusal(
    resource: dict[str, object], actor: dict[str, object]
) -> None:
    """Verify the original typed view refusal in the consumer's private record."""
    assert resource["role"] == "image-reservation"
    assert resource["status"] == "incomplete"
    assert resource.get("cleanup_complete") is not True
    refusal = record(resource["original_failure"])
    assert refusal["message"] == "Native operation failed closed: native/unclassified"
    assert refusal["details_truncated"] is False
    details = record(refusal["details"])
    original = record(details["original_failure"])
    assert original["operation"] == "image_remove_state"
    assert original["message"] == (
        "Original absent state still has protected or unknown resource use"
    )
    cause = record(sequence(original["causes"])[0])
    assert cause["class"] == "FileNotFoundError"
    assert cause["errno"] == errno.ENOENT
    operations = sequence(original["operations"])
    assert len(operations) == 1
    inspection = record(operations[0])
    assert inspection["operation"] == "retention_inspect"
    assert inspection["state_only"] is True
    observed = record(inspection["result"])
    assert observed["complete"] is False
    assert observed["protected"] == [
        "original resource visibility incomplete: mount visibility"
    ]
    assert observed["visibility_events"] == []
    # Unlike syscall or deadline failures, an empty read has no errno or stack.
    assert observed["visibility_error"] == {"operation": "mount visibility", **actor}
    assert "deadline" not in record(original["operands"])
    transport = record(details["transport"])
    assert transport["returncode"] == 1
    assert transport["control_lost"] is False
    assert transport["timed_out"] is False
    for fact in ("payload_received", "stdout_eof", "stderr_eof", "settled"):
        assert transport[fact] is True


def _retire_original_fixture_upload(
    coordinator: Coordinator, context: RunContext, snapshot: DevelopmentSnapshot
) -> Path:
    """Produce both saved epochs before removing only the test's remote state."""
    case = NativeCase(
        name="image-reservation",
        case_id="native-session-reservation",
        token=uuid.uuid4().hex + uuid.uuid4().hex,
        payload={},
        runner={},
    )
    coordinator.call(
        action="image_allocate", deadline=coordinator.clock.now() + 2, case=case
    )
    source = snapshot.path / "runtime"
    files = sorted(path.name for path in source.iterdir())
    uploads = [
        {
            "name": name,
            "content": base64.b64encode((source / name).read_bytes()).decode("ascii"),
        }
        for name in files
    ]
    for action, values in (
        ("image_development_begin", {}),
        ("image_development_put", {"files": uploads}),
    ):
        coordinator.call(
            action=action,
            deadline=coordinator.clock.now() + 2,
            case=case,
            snapshot_id=snapshot.identifier,
            **values,
        )
    frozen = coordinator.call(
        action="image_development_freeze",
        deadline=coordinator.clock.now() + 2,
        case=case,
        snapshot_id=snapshot.identifier,
        files=files,
    )
    assert frozen["frozen"] is True
    remote = str(frozen["path"])
    native = replace(
        coordinator.config,
        development_snapshot=snapshot.identifier,
        development_mounts=tuple(snapshot.mounts(remote)),
    )
    owner = record(record(context.state["owned_requests"])["image-reservation"])
    owner.update(
        development_snapshot=snapshot.identifier,
        development_mounts=list(native.development_mounts),
        configuration=native.context_record(),
    )
    context.state.update(
        configuration=native.context_record(),
        owned_requests={"image-reservation": owner},
        development={
            **record(context.state["development"]),
            "frozen": True,
            "remote_runtime": remote,
        },
    )
    # Model independently settled prior cleanup, not a second recovery attempt.
    reservation = Path(native.host_root) / "test-runs" / case.case_id
    for directory in reservation.rglob("*"):
        if directory.is_dir():
            directory.chmod(0o700)
    shutil.rmtree(reservation)
    return reservation


def _assert_inventory_refusal(
    resource: dict[str, object], saved: Path, transport: RetentionTransport
) -> None:
    """Verify the bounded private diff and the generic public classification."""
    refusal = record(resource["original_failure"])
    assert refusal["message"] == "Native operation failed closed: native/unclassified"
    assert refusal["details_truncated"] is False
    original_failure = record(record(refusal["details"])["original_failure"])
    assert original_failure["operation"] == "image_remove_state"
    assert original_failure["message"] == (
        "Retention resource inventory changed during observation"
    )
    assert sequence(original_failure["operations"]) == [
        {
            "operation": "retention_inventory_comparison",
            "missing": ["b" * 64],
            "added": ["c" * 64],
            "changed": [
                {
                    "id": "a" * 64,
                    "field_paths": [
                        ["LogPath"],
                        ["State", "Health", "Log", 0, "Output"],
                        ["Config", "Env", 0],
                    ],
                }
            ],
            "order_changed": False,
            "shared_binding": {"status": "unchanged", "fields": []},
            "truncated": False,
        }
    ]
    assert b"secret " not in saved.read_bytes()
    assert transport.last_exchange is not None
    response = record(json.loads(transport.last_exchange.stdout))
    assert response["operation_failure"] == {
        "category": "native",
        "code": "unclassified",
        "errno": None,
    }


def _assert_inventory_workspace_retained(
    workspace: dict[str, object], snapshot: Path, development: dict[str, object]
) -> None:
    assert workspace["role"] == "development-workspace"
    assert workspace["status"] == "incomplete"
    assert workspace["cleanup_complete"] is False
    assert "non_use_verified" not in workspace
    assert record(workspace["original_failure"])["message"] == (
        "Owned children or evidence remain unsettled; retain development workspace"
    )
    assert identity(snapshot.lstat()) == development["pin"]
    assert (snapshot / "runtime/runtime.py").read_bytes() == b"original source\n"


def _assert_mount_inventory_refusal(
    *, resource: dict[str, object], saved: Path, mode: InventoryMode
) -> None:
    assert resource["status"] == "incomplete"
    assert resource.get("cleanup_complete") is not True
    refusal = record(resource["original_failure"])
    assert refusal["message"] == "Native operation failed closed: native/unclassified"
    assert refusal["details_truncated"] is False
    original_failure = record(record(refusal["details"])["original_failure"])
    assert original_failure["operation"] == "image_remove_state"
    assert original_failure["message"] == (
        "Retention resource inventory changed during observation"
    )
    (comparison,) = sequence(original_failure["operations"])
    facts = record(comparison)
    assert facts["operation"] == "retention_inventory_comparison"
    assert facts["missing"] == facts["added"] == []
    assert facts["shared_binding"] == {"status": "unchanged", "fields": []}
    assert facts["truncated"] is False
    assert facts["order_changed"] is (mode == "inventory-rows-reordered")
    changed = sequence(facts["changed"])
    if mode == "inventory-rows-reordered":
        assert changed == []
    else:
        (row,) = changed
        difference = record(row)
        assert difference["id"] == "a" * 64
        field_paths = sequence(difference["field_paths"])
        prefix = (
            ["HostConfig", "Mounts"]
            if mode == "inventory-host-mounts-reordered"
            else ["Mounts"]
        )
        assert field_paths
        assert all(sequence(path)[: len(prefix)] == prefix for path in field_paths)
    assert b"secret fixture" not in saved.read_bytes()


def _inventory_checkpoint(
    result: dict[str, object], output: Path
) -> tuple[Path, dict[str, object]]:
    results = Path(str(result["artifact_directory"]))
    assert results.is_relative_to(output)
    saved = results / "reconciliation-resources.json"
    assert saved.stat().st_mode & 0o777 == 0o600
    assert results.stat().st_mode & 0o777 == 0o700
    checkpoint = record(json.loads(read_private_artifact(saved)))
    assert checkpoint["local_cleanup_started"] is False
    return saved, record(sequence(checkpoint["resources"])[0])


@pytest.mark.parametrize(
    "mode",
    [
        "empty-view",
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
    ],
)
def test_recovery_checkpoints_original_observation_before_local_cleanup(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: Literal["empty-view"] | InventoryMode,
) -> None:
    """Check real recovery, including the closing snapshot after a complete scan."""
    docker_observation(monkeypatch, mounts=[])
    host_root, foreign = recovery_host(tmp_path)
    visibility = tmp_path / "visibility"
    proc, _system = synthetic_proc(visibility)
    if mode == "empty-view":
        shutil.rmtree(proc / "123")
    native = replace(
        config(),
        host_root=str(host_root),
        local_root=str(host_root),
        roots=None,
        session_required=False,
        execution_mode="development",
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    transport = RetentionTransport(visibility, mode=mode)
    development = saved_development(development_workspace)
    snapshot = Path(str(development["path"]))
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(
            artifacts=artifacts, workspace=development_workspace, native=native
        )
        context.state["development"] = development
        coordinator = Coordinator(
            config=native,
            transport=transport,
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=artifacts.path.name,
        )
        coordinator.context = context
        coordinator.preflight = coordinator.call(
            "image_preflight", coordinator.clock.now() + 2
        )
        reservation = _retire_original_fixture_upload(
            coordinator=coordinator,
            context=context,
            snapshot=DevelopmentSnapshot(
                path=snapshot,
                identifier=str(development["snapshot"]),
                members=("runtime.py",),
            ),
        )
        context.settled("failed", cleanup_complete=False)
        original_path = artifacts.path / "run-context.json"
        original = read_private_artifact(original_path)
        output = tmp_path / "independent"
        result = reconcile_run(
            directory=artifacts.path,
            operation="cleanup",
            transport=transport,
            target=native.target,
            authorized_target=native.target,
            host_root=str(host_root),
            authorized_root=str(host_root),
            enabled=True,
            output_root=output,
        )
        stable = mode in ("inventory-stable", "inventory-mounts-reordered")
        assert result["status"] == ("completed" if stable else "incomplete")
        saved, resource = _inventory_checkpoint(result, output)
        if mode == "empty-view":
            actor = record(json.loads((visibility / "actor.json").read_bytes()))
            _assert_empty_view_refusal(resource, actor)
        elif mode == "inventory-changed":
            _assert_inventory_refusal(
                resource=resource, saved=saved, transport=transport
            )
        elif not stable:
            _assert_mount_inventory_refusal(resource=resource, saved=saved, mode=mode)
        else:
            assert resource["cleanup_complete"] is True
            assert b"retention_inventory_comparison" not in saved.read_bytes()
        assert read_private_artifact(original_path) == original
    reservation_result, workspace_result = sequence(result["resources"])
    assert reservation_result == resource
    assert foreign.read_bytes() == b"operator-state"
    assert not reservation.exists()
    if stable:
        assert record(workspace_result)["non_use_verified"] is True
        assert not development_workspace.exists()
        return
    _assert_inventory_workspace_retained(
        workspace=record(workspace_result), snapshot=snapshot, development=development
    )
    assert development_workspace.is_dir()
