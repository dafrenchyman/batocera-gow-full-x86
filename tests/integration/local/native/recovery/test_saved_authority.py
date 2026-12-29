"""Saved foreground recovery at actual owned filesystem and authority boundaries."""

import json
import os
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.files import identity
from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.contracts import SystemClock
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.recovery.operation import reconcile_run
from tests.integration.local.native.operations.recovery_fixtures import (
    FilesystemTransport,
)
from tests.integration.local.native.recovery.state_fixtures import (
    allocate_recovery_case,
    recovery_host,
)
from tests.integration.local.native.validation.coordination_fixtures import config


@pytest.mark.parametrize("refuse_publication", [False, True])
@pytest.mark.parametrize("replace_marker", [False, True])
def test_explicit_cleanup_reconciles_real_owned_state_without_replaying_creation(
    tmp_path: Path,
    *,
    replace_marker: bool,
    refuse_publication: bool,
) -> None:
    """Settle only the saved owner and preserve refusals and replaced markers."""
    host_root, foreign = recovery_host(tmp_path)
    native = replace(
        config(),
        host_root=str(host_root),
        session_required=False,
        roots=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    transport = FilesystemTransport()
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": native.image,
                "build_id": native.build_id,
                "selection": native.image_selection.record(),
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": str(host_root),
                "configuration": native.context_record(),
            },
        )
        coordinator = Coordinator(
            native,
            transport,
            SystemClock(),
            artifacts,
            uuid.uuid4().hex,
        )
        coordinator.context = context
        coordinator.preflight = transport.request(
            coordinator.base("image_preflight"),
            2,
        )
        owned = allocate_recovery_case(coordinator)
        original_context = read_private_artifact(artifacts.path / "run-context.json")
        with pytest.raises(NativeError, match="Fresh exact"):
            reconcile_run(
                artifacts.path,
                operation="cleanup",
                transport=transport,
                target="test-target",
                authorized_target="other-target",
                host_root=str(host_root),
                authorized_root=str(host_root),
                enabled=True,
            )
        assert owned.is_dir()
        assert foreign.read_bytes() == b"operator-state"
        with pytest.raises(NativeError, match="still active"):
            reconcile_run(
                artifacts.path,
                operation="cleanup",
                transport=transport,
                target="test-target",
                authorized_target="test-target",
                host_root=str(host_root),
                authorized_root=str(host_root),
                enabled=True,
            )
        assert (
            read_private_artifact(artifacts.path / "run-context.json")
            == original_context
        )
        context.settled("interrupted", cleanup_complete=False)
        terminal = read_private_artifact(artifacts.path / "run-context.json")
        if replace_marker:
            (owned / ".native-owner").unlink()
            (owned / ".native-owner").write_bytes(b"different-owner")
        if refuse_publication:
            artifacts.path.parent.chmod(0o500)
        try:
            result = reconcile_run(
                artifacts.path,
                operation="cleanup",
                transport=transport,
                target="test-target",
                authorized_target="test-target",
                host_root=str(host_root),
                authorized_root=str(host_root),
                enabled=True,
            )
        finally:
            artifacts.path.parent.chmod(0o700)
        assert result["acceptance_complete"] is False
        assert result["test_execution_resumed"] is False
        expected_status = (
            "incomplete" if replace_marker or refuse_publication else "completed"
        )
        assert result["status"] == expected_status
        assert owned.exists() is replace_marker
        assert foreign.read_bytes() == b"operator-state"
        assert read_private_artifact(artifacts.path / "run-context.json") == terminal
        resources = result["resources"]
        assert isinstance(resources, list)
        assert len(resources) == 1
        if replace_marker:
            assert (
                record(record(resources[0])["original_failure"])["class"]
                == "NativeError"
            )
        if not refuse_publication:
            report = (
                Path(str(result["artifact_directory"])) / "reconciliation-report.json"
            )
            assert (
                json.loads(read_private_artifact(report))["status"] == result["status"]
            )
            checkpoint = json.loads(
                read_private_artifact(
                    report.with_name("reconciliation-resources.json"),
                )
            )
            assert checkpoint["operation"] == "cleanup"
            assert checkpoint["local_cleanup_started"] is False
            assert checkpoint["resources"] == resources
            assert checkpoint["original_contexts"][0]["path"] == "run-context.json"


@pytest.mark.parametrize("mismatch", ["local-to-ssh", "ssh-to-local", "other-machine"])
def test_saved_cleanup_refuses_target_kind_or_machine_change_before_owned_effects(
    tmp_path: Path,
    mismatch: str,
) -> None:
    """Identical target/root strings cannot authorize another execution boundary."""
    host_root = tmp_path / "host"
    host_root.mkdir(mode=0o700)
    native = replace(
        config(),
        host_root=str(host_root),
        session_required=False,
        roots=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    actual_identity = {"machine_id": Path("/etc/machine-id").read_text().strip()}
    transport = FilesystemTransport()
    transport.target_kind = "local" if mismatch != "local-to-ssh" else "ssh"
    transport.target = "local"
    transport.target_identity = (
        actual_identity if transport.target_kind == "local" else None
    )
    saved_kind = "ssh" if mismatch == "ssh-to-local" else "local"
    saved_identity = actual_identity if saved_kind == "local" else None
    if mismatch == "other-machine":
        saved_identity = {
            "machine_id": (
                "0" * 32 if actual_identity["machine_id"] != "0" * 32 else "1" * 32
            ),
        }
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": native.image,
                "build_id": native.build_id,
                "target": "local",
                "target_kind": saved_kind,
                "target_identity": saved_identity,
                "host_root": str(host_root),
                "configuration": native.context_record(),
            },
        )
        coordinator = Coordinator(
            native,
            transport,
            SystemClock(),
            artifacts,
            uuid.uuid4().hex,
        )
        coordinator.context = context
        coordinator.preflight = transport.request(
            coordinator.base("image_preflight"),
            2,
        )
        case = NativeCase(
            name="image-reservation",
            case_id=uuid.uuid4().hex + "-reservation",
            token=uuid.uuid4().hex + uuid.uuid4().hex,
            payload={},
            runner={},
        )
        coordinator.call("image_allocate", coordinator.clock.now() + 2, case)
        owned = host_root / "test-runs" / case.case_id
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        with pytest.raises(NativeError, match="target"):
            reconcile_run(
                artifacts.path,
                operation="cleanup",
                transport=transport,
                target="local",
                authorized_target="local",
                host_root=str(host_root),
                authorized_root=str(host_root),
                enabled=True,
            )
        assert owned.is_dir()
        assert read_private_artifact(artifacts.path / "run-context.json") == original


@pytest.mark.parametrize("operation", ["collect", "cleanup"])
def test_local_cleanup_preserves_unresolved_original_namespace_plan(
    tmp_path: Path,
    operation: str,
) -> None:
    """A lost allocation response cannot turn a fresh stat into removal authority."""
    native = config()
    identity_record = {"machine_id": Path("/etc/machine-id").read_text().strip()}
    run_id = uuid.uuid4().hex
    root = "/tmp/gow-native-" + run_id  # noqa: S108 - Saved protocol path only.
    namespace = {
        "root": root,
        "run_id": run_id,
        "owner_token": uuid.uuid4().hex + uuid.uuid4().hex,
        "image": native.image,
        "build_id": native.build_id,
        "target_identity": identity_record,
        "pin": None,
    }

    class UnallocatedLocalTransport:
        target_kind: str = "local"
        target: str = "local"
        target_identity: dict[str, str] = identity_record

        def request(
            self,
            value: dict[str, object],
            timeout: float,
        ) -> dict[str, object]:
            """Reject dispatch rather than manufacture namespace authority."""
            pytest.fail(f"Unresolved namespace dispatched {value!r} at {timeout!r}")

    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": native.image,
                "build_id": native.build_id,
                "target": "local",
                "target_kind": "local",
                "target_identity": identity_record,
                "host_root": root,
                "configuration": native.context_record(),
                "local_namespace": namespace,
            },
        )
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = reconcile_run(
            artifacts.path,
            operation=operation,
            transport=UnallocatedLocalTransport(),
            target="local",
            authorized_target="local",
            host_root=root,
            authorized_root=root,
            enabled=True,
        )
        assert result["status"] == "incomplete"
        assert result["acceptance_complete"] is False
        assert record(result["local_namespace"]) == namespace
        resources = result["resources"]
        assert isinstance(resources, list)
        assert len(resources) == 1
        outcome = record(resources[0])
        assert outcome["role"] == "local-namespace"
        assert "pin unresolved" in str(record(outcome["original_failure"])["message"])
        assert read_private_artifact(artifacts.path / "run-context.json") == original


def test_cleanup_publishes_independently_of_unsafe_original_producer_files(
    tmp_path: Path,
) -> None:
    """A damaged diagnostic history cannot prevent original-owned settlement."""
    host_root = tmp_path / "host"
    host_root.mkdir(mode=0o700)
    native = replace(
        config(),
        host_root=str(host_root),
        session_required=False,
        roots=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    transport = FilesystemTransport()
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": native.image,
                "build_id": native.build_id,
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": str(host_root),
                "configuration": native.context_record(),
            },
        )
        coordinator = Coordinator(
            config=native,
            transport=transport,
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=uuid.uuid4().hex,
        )
        coordinator.context = context
        coordinator.preflight = transport.request(
            coordinator.base("image_preflight"),
            2,
        )
        case = NativeCase(
            name="image-reservation",
            case_id=uuid.uuid4().hex + "-reservation",
            token=uuid.uuid4().hex + uuid.uuid4().hex,
            payload={},
            runner={},
        )
        coordinator.call("image_allocate", coordinator.clock.now() + 2, case)
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        unsafe = artifacts.path / "bad-producer.json"
        unsafe.write_bytes(b"original producer bytes\n")
        unsafe.chmod(0o644)
        result = reconcile_run(
            directory=artifacts.path,
            operation="cleanup",
            transport=transport,
            target="test-target",
            authorized_target="test-target",
            host_root=str(host_root),
            authorized_root=str(host_root),
            enabled=True,
            output_root=tmp_path / "independent-history",
        )
        assert result["status"] == "completed"
        assert result["acceptance_complete"] is False
        assert not (host_root / "test-runs" / case.case_id).exists()
        assert unsafe.read_bytes() == b"original producer bytes\n"
        assert unsafe.stat().st_mode & 0o777 == 0o644
        assert read_private_artifact(artifacts.path / "run-context.json") == original
        report = Path(str(result["artifact_directory"])) / "reconciliation-report.json"
        assert report.is_relative_to(tmp_path / "independent-history")
        assert json.loads(read_private_artifact(report))["status"] == "completed"


@pytest.mark.parametrize("mismatch", [None, "token", "pin", "image", "target"])
def test_cleanup_carries_only_the_original_machine_bound_resource_envelope(
    tmp_path: Path,
    mismatch: str | None,
) -> None:
    """Check host request serialization, not target or native acceptance."""
    native = replace(
        config(),
        host_root=str(tmp_path),
        target_kind="ssh",
        target="test-target",
        target_identity=None,
    )
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        coordinator = Coordinator(
            native,
            FilesystemTransport(),
            SystemClock(),
            artifacts,
            uuid.uuid4().hex,
        )
        coordinator.preflight = {"root_pin": identity(tmp_path.stat())}
        case = NativeCase(
            name="image-reservation",
            case_id=uuid.uuid4().hex + "-reservation",
            token=uuid.uuid4().hex + uuid.uuid4().hex,
            payload={},
            runner={},
            pin={"dev": 17, "ino": 31, "uid": os.getuid(), "gid": os.getgid()},
        )
        original = coordinator.base("retention_inspect", case)
        original.update(
            target_identity={"machine_id": "original-serialization-component"},
            retention_resources={"containers": [], "lobbies": []},
            retention_snapshot=None,
        )
        coordinator.original_retention = original
        upload: dict[str, object] = {
            "request": {
                "case_id": case.case_id,
                "configuration": native.context_record(),
            },
            "snapshot": {"snapshot": "original-upload", "pin": {"dev": 41, "ino": 43}},
        }
        coordinator.original_retention_upload = upload
        if mismatch is not None:
            original[mismatch] = "changed-original"
            with pytest.raises(
                NativeError, match="Original resource authority differs"
            ):
                coordinator.base("image_remove_state", case)
        else:
            request = coordinator.base("image_remove_state", case)
            assert request["target_identity"] is None
            assert request["retention_original"] == original
            assert request["retention_upload"] == upload
            assert "retention_original" not in coordinator.base(
                "retention_inspect", case
            )
