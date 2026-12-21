"""Saved foreground recovery at actual owned filesystem and authority boundaries."""

import base64
import errno
import json
import os
import shutil
import sys
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import pytest

from batocera_gow.host import development_consumers, integration_recovery
from batocera_gow.host.development_snapshot import (
    MARKER,
    RUNTIME_ROOT,
    DevelopmentSnapshot,
)
from batocera_gow.host.integration_recovery import reconcile_run
from batocera_gow.host.integration_results import RunContext
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_integration import (
    Budgets,
    Coordinator,
    DeliveredTransport,
    NativeCase,
    NativeConfig,
    SystemClock,
    main,
)
from batocera_gow.host.native_local import local_target_identity
from batocera_gow.host.native_remote import (
    NativeError,
    Operations,
    identity,
    record,
    sequence,
)
from batocera_gow.host.native_request import Exchange, RecoveryDeadline
from tests.integration.local.test_native_integration import FakeClock, World, config
from tests.integration.local.test_native_retention_failures import (
    InventoryMode,
    RetentionTransport,
)
from tests.integration.local.test_output_references import synthetic_proc


class FilesystemOperations(Operations):
    """Control only the unavailable external Docker inventory, not state safety."""

    def image_snapshot(self) -> dict[str, object]:
        """Observe an empty external inventory without replacing filesystem checks."""
        return {"containers": [], "lobbies": []}


class FilesystemTransport:
    """Use actual remote owned-state operations with an independent empty daemon."""

    target_kind: str = "ssh"
    target: str = "test-target"
    target_identity: dict[str, str] | None = None

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch owned-state requests against the real private test directory."""
        request = {**value, "timeout": timeout}
        if request["action"] == "image_preflight":
            return {"root_pin": identity(Path(str(request["host_root"])).stat())}
        return FilesystemOperations(request).dispatch()


def _recovery_host(tmp_path: Path) -> tuple[Path, Path]:
    """Prepare independent owned state and protected operator bytes."""
    host_root = tmp_path / "host"
    host_root.mkdir(mode=0o700)
    foreign = host_root / "protected-foreign"
    foreign.write_bytes(b"operator-state")
    return host_root, foreign


def _allocate_recovery_case(coordinator: Coordinator) -> Path:
    """Allocate a genuine owned reservation through the maintained coordinator."""
    case = NativeCase(
        name="image-reservation",
        case_id=uuid.uuid4().hex + "-reservation",
        token=uuid.uuid4().hex + uuid.uuid4().hex,
        payload={},
        runner={},
    )
    coordinator.call("image_allocate", coordinator.clock.now() + 2, case)
    return Path(coordinator.config.host_root) / "test-runs" / case.case_id


@pytest.mark.parametrize("refuse_publication", [False, True])
@pytest.mark.parametrize("replace_marker", [False, True])
def test_explicit_cleanup_reconciles_real_owned_state_without_replaying_creation(
    tmp_path: Path,
    *,
    replace_marker: bool,
    refuse_publication: bool,
) -> None:
    """Settle only the saved owner and preserve refusals and replaced markers."""
    host_root, foreign = _recovery_host(tmp_path)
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
        owned = _allocate_recovery_case(coordinator)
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


@pytest.fixture
def development_workspace(monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Allocate only this test's actual private protocol workspace."""
    with TemporaryDirectory(prefix="gow-development-", dir="/tmp") as temporary:
        workspace = Path(temporary)
        _mount_observation(monkeypatch, workspace, "complete")
        yield workspace


def _saved_development(workspace: Path) -> dict[str, object]:
    identifier = uuid.uuid4().hex
    snapshot = workspace / ("development-" + identifier)
    runtime = snapshot / "runtime"
    runtime.mkdir(mode=0o700, parents=True)
    snapshot.chmod(0o700)
    (runtime / "runtime.py").write_bytes(b"original source\n")
    (runtime / "runtime-inputs.json").write_bytes(b"original supporting record\n")
    marker = {
        "schema": 1,
        "snapshot": identifier,
        "mode": "development",
        "image": config().image,
        "build_id": config().build_id,
        "mounts": [RUNTIME_ROOT + "/runtime.py", RUNTIME_ROOT + "/" + MARKER],
    }
    (runtime / MARKER).write_text(json.dumps(marker))
    for member in runtime.iterdir():
        member.chmod(0o444)
    runtime.chmod(0o555)
    return {
        "snapshot": identifier,
        "path": str(snapshot),
        "members": ["runtime.py"],
        "mode": "development",
        "packaged_acceptance": False,
        "pin": identity(snapshot.lstat()),
    }


def _workspace_record(workspace: Path) -> dict[str, object]:
    return {
        "schema": 1,
        "path": str(workspace),
        "pin": identity(workspace.lstat()),
        "mode": 0o700,
        "host_identity": local_target_identity(),
    }


def _docker_observation(
    monkeypatch: pytest.MonkeyPatch,
    *,
    mounts: list[dict[str, object]],
    visibility: str = "complete",
) -> None:
    """Replace only external Docker process results, not ownership operations."""
    listings = 0

    def exchange(
        command: Sequence[str],
        payload: bytes,
        *,
        timeout: float,
        max_response_bytes: int,
        recovery_deadline: RecoveryDeadline | None,
    ) -> Exchange:
        nonlocal listings
        assert payload == b""
        assert timeout > 0
        assert max_response_bytes > 0
        assert recovery_deadline is None
        if "inspect" in command:
            output = (
                b"{}\n"
                if visibility == "incomplete"
                else json.dumps(mounts).encode() + b"\n"
            )
        else:
            listings += 1
            output = (
                b"another-container\n"
                if visibility == "changing" and listings > 1
                else b"owned-container\n"
            )
        return Exchange(
            stdout=output,
            stderr=b"inventory unavailable" if visibility == "failed" else b"",
            facts={"returncode": 1 if visibility == "failed" else 0},
        )

    monkeypatch.setattr(development_consumers, "exchange", exchange)


def _workspace_context(
    artifacts: Artifacts,
    workspace: Path,
    native: NativeConfig | None = None,
) -> RunContext:
    native = native or config()
    return RunContext(
        artifacts,
        {
            "target": "test-target",
            "target_kind": "ssh",
            "target_identity": None,
            "host_root": native.host_root,
            "image": native.image,
            "build_id": native.build_id,
            "configuration": native.context_record(),
            "local_namespace": None,
            "development_workspace": _workspace_record(workspace),
        },
    )


def _recover_workspace(
    artifacts: Artifacts,
    output: Path,
    *,
    operation: str = "cleanup",
) -> dict[str, object]:
    return reconcile_run(
        artifacts.path,
        operation=operation,
        transport=FilesystemTransport(),
        target="test-target",
        authorized_target="test-target",
        host_root=config().host_root,
        authorized_root=config().host_root,
        enabled=True,
        output_root=output,
    )


@pytest.mark.parametrize("child_status", ["failed", "incomplete"])
def test_recovery_retires_original_workspace_after_child_terminal_status(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    child_status: str,
) -> None:
    """Saved children need not have passed for original source cleanup."""
    _docker_observation(monkeypatch, mounts=[])
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        development = _saved_development(development_workspace)
        context.state["development"] = development
        with Artifacts(artifacts.path, uuid.uuid4().hex, parent=artifacts) as child:
            child_context = RunContext(
                child,
                {
                    key: context.state[key]
                    for key in (
                        "target",
                        "target_kind",
                        "target_identity",
                        "host_root",
                        "image",
                        "build_id",
                        "configuration",
                        "local_namespace",
                    )
                },
            )
            context.state["case_directories"] = [child.path.name]
            child_context.settled(child_status, cleanup_complete=True)
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        damaged_producer = artifacts.path / "damaged-producer.json"
        damaged_producer.write_bytes(b"original diagnostic\n")
        damaged_producer.chmod(0o644)
        result = _recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "completed"
        assert result["acceptance_complete"] is False
        assert not development_workspace.exists()
        resources = [record(row) for row in sequence(result["resources"])]
        assert resources[-1]["role"] == "development-workspace"
        assert resources[-1]["snapshot_retired"] is True
        assert read_private_artifact(artifacts.path / "run-context.json") == original
        assert damaged_producer.read_bytes() == b"original diagnostic\n"
        assert Path(str(result["artifact_directory"])).is_relative_to(
            tmp_path / "independent",
        )


@pytest.mark.parametrize("operation", ["collect", "cleanup"])
@pytest.mark.parametrize("present", [False, True])
def test_recovery_admits_original_frozen_upload_record(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    *,
    present: bool,
) -> None:
    """Actual uploaded source metadata preserves independent recovery authority."""
    _docker_observation(monkeypatch, mounts=[])
    development = _saved_development(development_workspace)
    development.update(
        frozen=True,
        remote_runtime=str(
            Path(config().host_root)
            / "test-runs/native-session-reservation"
            / ".native-control"
            / ("development-" + str(development["snapshot"]))
            / "runtime"
        ),
    )
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        context.state["development"] = development
        if not present:
            for member in development_workspace.rglob("*"):
                if member.is_dir():
                    member.chmod(0o700)
            shutil.rmtree(development_workspace)
        context.settled("failed", cleanup_complete=not present)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = _recover_workspace(
            artifacts,
            tmp_path / "independent",
            operation=operation,
        )
        assert result["status"] == "completed"
        assert development_workspace.exists() is (present and operation == "collect")
        assert read_private_artifact(artifacts.path / "run-context.json") == original


@pytest.mark.parametrize(
    "fault",
    [
        "missing-frozen",
        "missing-runtime",
        "unfrozen",
        "foreign-runtime",
        "unknown",
    ],
)
def test_recovery_refuses_unbound_original_upload_metadata(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Upload descriptions cannot replace the original target/path authority."""
    _docker_observation(monkeypatch, mounts=[])
    development = _saved_development(development_workspace)
    development.update(
        frozen=True,
        remote_runtime=str(
            Path(config().host_root)
            / "test-runs/native-session-reservation"
            / ".native-control"
            / ("development-" + str(development["snapshot"]))
            / "runtime"
        ),
    )
    if fault == "missing-frozen":
        del development["frozen"]
    elif fault == "missing-runtime":
        del development["remote_runtime"]
    elif fault == "unfrozen":
        development["frozen"] = 1
    elif fault == "foreign-runtime":
        development["remote_runtime"] = str(tmp_path / "foreign-runtime")
    else:
        development["unknown"] = True
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        context.state["development"] = development
        context.settled("failed", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = _recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "incomplete"
        assert Path(str(development["path"])).is_dir()
        assert read_private_artifact(artifacts.path / "run-context.json") == original


def _mount_observation(
    monkeypatch: pytest.MonkeyPatch,
    workspace: Path,
    condition: str,
) -> None:
    original_read = Path.read_text
    device = f"{os.major(workspace.stat().st_dev)}:{os.minor(workspace.stat().st_dev)}"
    mountinfo = f"1 0 {device} / / rw - ext4 /dev/test rw\n"
    if condition == "mount":
        mountinfo += f"2 1 0:99 / {workspace} rw - tmpfs none rw\n"
    elif condition == "mount-alias":
        mountinfo += f"2 1 {device} {workspace} /alias rw - ext4 /dev/test rw\n"
    elif condition == "mount-unknown":
        mountinfo = "incomplete mount record\n"
    elif condition.startswith("namespace"):
        namespace_device = device if condition == "namespace-related" else "0:4"
        root = (
            "opaque-invalid"
            if condition == "namespace-malformed"
            else "net:[4026531840]"
        )
        mountinfo += (
            f"2 1 {namespace_device} {root} "
            "/run/docker/netns/default rw - nsfs nsfs rw\n"
        )

    def read_text(
        path: Path,
        encoding: str | None = None,
        errors: str | None = None,
    ) -> str:
        if str(path) == "/proc/self/mountinfo":
            return mountinfo
        return original_read(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_text", read_text)


@pytest.mark.parametrize(
    "condition",
    [
        "namespace",
        "namespace-related",
        "namespace-malformed",
    ],
)
def test_recovery_distinguishes_namespace_handles_from_workspace_filesystems(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    condition: str,
) -> None:
    """Valid unrelated nsfs handles do not hide unknown or overlapping mounts."""
    _docker_observation(monkeypatch, mounts=[])
    _mount_observation(monkeypatch, development_workspace, condition)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        context.state["development"] = _saved_development(development_workspace)
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = _recover_workspace(artifacts, tmp_path / "independent")
        expected = "completed" if condition == "namespace" else "incomplete"
        assert result["status"] == expected
        assert development_workspace.exists() is (condition != "namespace")
        assert read_private_artifact(artifacts.path / "run-context.json") == original


def _workspace_observation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    snapshot: Path,
    condition: str,
) -> None:
    mounts: list[dict[str, object]] = []
    if condition == "docker-bind":
        mounts = [{"Type": "bind", "Source": str(snapshot / "runtime")}]
    elif condition == "docker-alias":
        alias = tmp_path / "snapshot-alias"
        alias.symlink_to(snapshot, target_is_directory=True)
        mounts = [{"Type": "bind", "Source": str(alias)}]
    _docker_observation(
        monkeypatch,
        mounts=mounts,
        visibility={
            "docker-failed": "failed",
            "docker-incomplete": "incomplete",
            "docker-changing": "changing",
        }.get(condition, "complete"),
    )
    if condition.startswith("mount"):
        _mount_observation(monkeypatch, snapshot.parent, condition)


def _damage_workspace(
    condition: str,
    workspace: dict[str, object],
    development: dict[str, object],
    tmp_path: Path,
) -> None:
    path = Path(str(workspace["path"]))
    snapshot = Path(str(development["path"]))
    if condition == "unpinned":
        workspace["pin"] = None
    elif condition == "replacement":
        path.rename(tmp_path / "displaced-original")
        path.mkdir(mode=0o700)
    elif condition == "other-machine":
        workspace["host_identity"] = {"machine_id": "not-this-machine"}
    elif condition == "unknown-schema":
        workspace["schema"] = 99
    elif condition == "snapshot-unpinned":
        development.pop("pin")
    elif condition == "snapshot-replacement":
        snapshot.rename(path / "displaced-snapshot")
        snapshot.mkdir(mode=0o700)
    elif condition in ("partial", "workspace-mode"):
        changed = snapshot / "runtime" if condition == "partial" else path
        changed.chmod(0o700 if condition == "partial" else 0o750)
    elif condition == "leftover":
        (path / "unknown-original").write_bytes(b"preserve")


@pytest.mark.parametrize(
    "condition",
    [
        "unrecorded",
        "unpinned",
        "replacement",
        "other-machine",
        "partial",
        "snapshot-unpinned",
        "snapshot-replacement",
        "unknown-schema",
        "leftover",
        "docker-failed",
        "docker-bind",
        "docker-alias",
        "mount",
        "mount-alias",
        "mount-unknown",
        "docker-incomplete",
        "docker-changing",
        "workspace-mode",
    ],
)
def test_recovery_preserves_unsettled_workspace_and_reports_incomplete(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    condition: str,
) -> None:
    """Unknown ownership or incomplete non-use never becomes deletion authority."""
    development = _saved_development(development_workspace)
    workspace = _workspace_record(development_workspace)
    snapshot = Path(str(development["path"]))
    _workspace_observation(monkeypatch, tmp_path, snapshot, condition)
    _damage_workspace(condition, workspace, development, tmp_path)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        context.state["development_workspace"] = workspace
        if condition != "unrecorded":
            context.state["development"] = development
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = _recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "incomplete"
        assert development_workspace.is_dir()
        if condition == "leftover":
            assert not snapshot.exists()
            assert (
                development_workspace / "unknown-original"
            ).read_bytes() == b"preserve"
        elif condition != "replacement":
            assert snapshot.is_dir()
        assert read_private_artifact(artifacts.path / "run-context.json") == original


@pytest.mark.parametrize("operation", ["collect", "cleanup"])
def test_recovery_handles_original_empty_workspace_without_inventing_snapshot(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    """An allocated empty workspace needs no inferred source snapshot."""
    _docker_observation(monkeypatch, mounts=[])
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        context.settled("interrupted", cleanup_complete=False)
        result = _recover_workspace(
            artifacts,
            tmp_path / "independent",
            operation=operation,
        )
        assert result["status"] == "completed"
        assert development_workspace.exists() is (operation == "collect")


@pytest.mark.parametrize("field", ["snapshot", "image", "build_id", "mounts"])
def test_recovery_refuses_changed_original_snapshot_marker(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
) -> None:
    """Saved inode authority cannot substitute for original snapshot attribution."""
    _docker_observation(monkeypatch, mounts=[])
    development = _saved_development(development_workspace)
    marker_path = Path(str(development["path"])) / "runtime" / MARKER
    marker = json.loads(marker_path.read_text())
    marker[field] = [] if field == "mounts" else "different-original"
    marker_path.chmod(0o600)
    marker_path.write_text(json.dumps(marker))
    marker_path.chmod(0o444)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        context.state["development"] = development
        context.settled("interrupted", cleanup_complete=False)
        result = _recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "incomplete"
        assert marker_path.read_text() == json.dumps(marker)
        assert development_workspace.is_dir()


def test_recovery_retains_workspace_when_child_ownership_remains_unresolved(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A terminal child report does not supply missing resource authority."""
    _docker_observation(monkeypatch, mounts=[])
    development = _saved_development(development_workspace)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        context.state["development"] = development
        with Artifacts(artifacts.path, uuid.uuid4().hex, parent=artifacts) as child:
            child_context = RunContext(
                child,
                {
                    key: context.state[key]
                    for key in (
                        "target",
                        "target_kind",
                        "target_identity",
                        "host_root",
                        "image",
                        "build_id",
                        "configuration",
                        "local_namespace",
                    )
                },
            )
            child_context.state["owned_requests"] = {
                "unresolved": {"configuration": {}},
            }
            context.state["case_directories"] = [child.path.name]
            child_context.settled("failed", cleanup_complete=False)
        context.settled("interrupted", cleanup_complete=False)
        result = _recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "incomplete"
        assert Path(str(development["path"])).is_dir()
        assert development_workspace.is_dir()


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
    _docker_observation(monkeypatch, mounts=[])
    host_root, foreign = _recovery_host(tmp_path)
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
    development = _saved_development(development_workspace)
    snapshot = Path(str(development["path"]))
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(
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


def test_recovery_collect_keeps_original_snapshot_and_workspace_unchanged(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Collection observes source non-use without retiring any owned directory."""
    _docker_observation(monkeypatch, mounts=[])
    development = _saved_development(development_workspace)
    runtime = Path(str(development["path"])) / "runtime"
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        context.state["development"] = development
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = _recover_workspace(
            artifacts,
            tmp_path / "independent",
            operation="collect",
        )
        assert result["status"] == "completed"
        assert (runtime / "runtime.py").read_bytes() == b"original source\n"
        assert identity(runtime.parent.lstat()) == development["pin"]
        assert runtime.stat().st_mode & 0o777 == 0o555
        assert read_private_artifact(artifacts.path / "run-context.json") == original


def test_recovery_observes_already_absent_original_workspace_without_reallocation(
    tmp_path: Path,
    development_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A prior empty-root removal remains absent after a fresh saved-run cleanup."""
    _docker_observation(monkeypatch, mounts=[])
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(artifacts, development_workspace)
        context.settled("interrupted", cleanup_complete=False)
        development_workspace.rmdir()
        result = _recover_workspace(artifacts, tmp_path / "independent")
        assert result["status"] == "completed"
        resources = [record(row) for row in sequence(result["resources"])]
        assert resources[-1]["status"] == "already-settled"
        assert resources[-1]["non_use_verified"] is True
        assert not development_workspace.exists()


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


class RecoveryDeadlineTransport(DeliveredTransport):
    """Use the real owned subprocess exchange without a network or Docker target."""

    target_kind: str = "ssh"
    target: str = "test-target"
    target_identity: dict[str, str] | None = None

    def __init__(self, transcript: Path, mode: str) -> None:
        """Retain the wire budget seen by the real helper process."""
        super().__init__()
        self.transcript: Path = transcript
        self.mode: str = mode
        self.recovery_exchanges: list[Exchange] = []

    def request_before(
        self, value: dict[str, object], deadline: RecoveryDeadline
    ) -> dict[str, object]:
        """Retain the actual supervisor's observations from each exchange."""
        try:
            return super().request_before(value, deadline)
        finally:
            if self.last_exchange is not None:
                self.recovery_exchanges.append(self.last_exchange)

    def observation_command(self) -> list[str]:
        """Run the checked local deadline fixture across the actual helper pipes."""
        fixture = (
            Path(__file__).parent / "native_executable_fixtures/native_deadline.py"
        )
        return [sys.executable, str(fixture), "0", str(self.transcript), self.mode]


def _allocate_saved_reservation(context: RunContext, native: NativeConfig) -> Path:
    artifacts = context.artifacts
    coordinator = Coordinator(
        config=native,
        transport=FilesystemTransport(),
        clock=SystemClock(),
        artifacts=artifacts,
        run_id=artifacts.path.name,
    )
    coordinator.context = context
    coordinator.preflight = coordinator.call(
        "image_preflight", coordinator.clock.now() + 2
    )
    reservation = _allocate_recovery_case(coordinator)
    context.settled("interrupted", cleanup_complete=False)
    return reservation


@pytest.fixture
def interrupted_ssh_origin(
    tmp_path: Path, development_workspace: Path
) -> tuple[Path, Path, Path, Path]:
    """Capture original-owned state and a frozen workspace before control is lost."""
    host_root, _foreign = _recovery_host(tmp_path)
    native = replace(
        config(),
        host_root=str(host_root),
        session_required=False,
        roots=None,
        uid=os.getuid(),
        gid=os.getgid(),
        budgets=Budgets(),
    )
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = _workspace_context(
            artifacts=artifacts, workspace=development_workspace, native=native
        )
        development = _saved_development(development_workspace)
        context.state["development"] = development
        reservation = _allocate_saved_reservation(context, native)
        origin = artifacts.path
    with Artifacts(origin.parent, uuid.uuid4().hex) as artifacts:
        unrelated = RunContext(
            artifacts,
            {
                key: context.state[key]
                for key in (
                    "image",
                    "build_id",
                    "target",
                    "target_kind",
                    "target_identity",
                    "host_root",
                    "configuration",
                )
            },
        )
        other_reservation = _allocate_saved_reservation(unrelated, native)
    return origin, reservation, Path(str(development["path"])), other_reservation


def test_saved_ssh_cleanup_settles_case_and_reservation_without_terminal_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Missing probe JSON must not spend the deadline needed for owned teardown."""
    host_root, foreign = _recovery_host(tmp_path)
    clock = FakeClock()
    clock.value = SystemClock().now()
    monkeypatch.setattr(integration_recovery, "SystemClock", lambda: clock)
    world = World(clock)
    world.withhold_report = True
    saw_partial_evidence = False

    class Transport(FilesystemTransport):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            """Keep reservation operations real and stand in for the Wolf session."""
            if str(value["action"]).startswith("image_"):
                return super().request(value, timeout)
            return world.request(value, timeout)

        def request_before(
            self, value: dict[str, object], deadline: RecoveryDeadline
        ) -> dict[str, object]:
            nonlocal saw_partial_evidence
            timeout = deadline.remaining(clock.now())
            if value["action"] == "collect":
                if saw_partial_evidence:
                    # A later transfer can occupy its full wire deadline.
                    clock.sleep(timeout)
                    message = "Probe report still missing"
                    raise TimeoutError(message)
                saw_partial_evidence = True
            return self.request(value, timeout)

    transport = Transport()
    session = replace(config(("frontend/full",)), host_root=str(host_root), roots=None)
    image = replace(session, session_required=False, uid=os.getuid(), gid=os.getgid())
    scope = {
        "target": transport.target,
        "target_kind": transport.target_kind,
        "target_identity": transport.target_identity,
        "host_root": str(host_root),
        "image": image.image,
        "build_id": image.build_id,
        "selection": image.image_selection.record(),
    }
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as outer:
        outer_context = RunContext(
            outer, scope | {"configuration": image.context_record()}
        )
        reservation = _allocate_saved_reservation(outer_context, image)
        child_id = uuid.uuid4().hex
        outer_context.state["case_directories"] = [child_id]
        outer_context.commit()
        with Artifacts(
            outer.path, child_id, parent=outer, case_id="frontend/full"
        ) as child:
            case_context = RunContext(
                child, scope | {"configuration": session.context_record()}
            )
            coordinator = Coordinator(session, transport, clock, child, child_id)
            coordinator.context = case_context
            coordinator.preflight = coordinator.call("preflight", clock.now() + 2)
            case = NativeCase(
                "frontend",
                child_id + "-001-frontend",
                uuid.uuid4().hex * 2,
                {},
                {},
                canonical_id="frontend/full",
            )
            coordinator.call("allocate", clock.now() + 2, case)
            case_context.settled("interrupted", cleanup_complete=False)
    originals = {
        directory / "run-context.json": (directory / "run-context.json").read_bytes()
        for directory in (outer.path, child.path)
    }

    result = reconcile_run(
        outer.path,
        operation="cleanup",
        transport=transport,
        target=transport.target,
        authorized_target=transport.target,
        host_root=str(host_root),
        authorized_root=str(host_root),
        enabled=True,
        output_root=tmp_path / "reconciliation",
        recovery_timeout_seconds=8.0,
    )

    assert result["status"] == "completed"
    statuses = {
        record(row)["role"]: record(row)["status"]
        for row in sequence(result["resources"])
    }
    assert statuses == {"session-case": "cleaned", "image-reservation": "cleaned"}
    assert case.case_id in world.cleaned
    assert not reservation.exists()
    assert foreign.read_bytes() == b"operator-state"
    evidence = Path(str(result["artifact_directory"]))
    assert list(evidence.rglob("frontend-startup.json"))
    assert not list(evidence.rglob("*probe.json"))
    assert result["acceptance_complete"] is False
    assert result["test_execution_resumed"] is False
    assert all(path.read_bytes() == data for path, data in originals.items())


@pytest.mark.parametrize("recovery_seconds", [None, 3.0])
def test_saved_ssh_cleanup_shares_explicit_deadline_across_real_exchanges(
    interrupted_ssh_origin: tuple[Path, Path, Path, Path],
    tmp_path: Path,
    recovery_seconds: float | None,
) -> None:
    """The real wire budget decreases; omission keeps the saved call limit."""
    origin, reservation, snapshot, unrelated = interrupted_ssh_origin
    host_root = reservation.parent.parent
    transport = RecoveryDeadlineTransport(
        tmp_path / "wire.jsonl", "expire" if recovery_seconds is not None else "quick"
    )
    saved = origin / "run-context.json"
    original = saved.read_bytes()
    result = reconcile_run(
        directory=origin,
        operation="cleanup",
        transport=transport,
        target=transport.target,
        authorized_target=transport.target,
        host_root=str(host_root),
        authorized_root=str(host_root),
        enabled=True,
        recovery_timeout_seconds=recovery_seconds,
    )
    assert result["status"] == "incomplete"
    wire = [json.loads(line) for line in transport.transcript.read_text().splitlines()]
    preflight, removal = [row for row in wire if row[0] != "retention_inspect"]
    assert preflight[0] == "image_preflight"
    assert removal[0] == "image_remove_state"
    assert transport.last_exchange is not None
    if recovery_seconds is None:
        assert preflight[1] == pytest.approx(14.5, abs=0.05)
        assert removal[1] == 14.5
        assert wire == [
            ["retention_inspect", 14.0],
            preflight,
            removal,
            ["retention_inspect", 14.0],
        ]
    else:
        assert wire == [preflight, removal]
        first, second = transport.recovery_exchanges
        assert first.facts["settlement_deadline"] == second.facts["settlement_deadline"]
        assert 0 < removal[1] < preflight[1] < recovery_seconds
        resource = record(sequence(result["resources"])[0])
        refusal = record(resource["original_failure"])
        assert refusal["message"] == "Native operation failed closed: native/deadline"
        assert transport.last_exchange.facts["settled"] is True
        assert transport.last_exchange.facts["payload_received"] is True
    workspace = record(sequence(result["resources"])[-1])
    assert workspace["cleanup_complete"] is False
    assert "non_use_verified" not in workspace
    assert reservation.is_dir()
    assert unrelated.is_dir()
    assert snapshot.is_dir()
    assert (host_root / "protected-foreign").read_bytes() == b"operator-state"
    assert saved.read_bytes() == original


@pytest.mark.parametrize(
    ("status", "cleanup_complete"), [("interrupted", False), ("passed", True)]
)
def test_cli_recovery_timeout_upper_bound_requires_unsettled_ssh_origin(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    status: str,
    *,
    cleanup_complete: bool,
) -> None:
    """A real saved origin admits 120 seconds only while recovery is unresolved."""
    host_root, _foreign = _recovery_host(tmp_path)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": str(host_root),
            },
        )
        context.settled(status, cleanup_complete=cleanup_complete)
        saved = artifacts.path / "run-context.json"
        original = saved.read_bytes()
        result = main(
            [
                "cleanup",
                "--from-run",
                str(artifacts.path),
                "--recovery-timeout-seconds",
                "120",
                "--authorize-native",
                "--ssh-target",
                "test-target",
                "--native-authorized-target",
                "test-target",
                "--host-root",
                str(host_root),
                "--native-authorized-root",
                str(host_root),
                "--output",
                str(tmp_path / "independent"),
            ]
        )
        assert saved.read_bytes() == original
    observed = capsys.readouterr()
    if cleanup_complete:
        assert result == 2
        assert not (tmp_path / "independent").exists()
    else:
        assert result == 0
        assert json.loads(observed.out)["status"] == "completed"
