# pyright: reportImportCycles=false
# native_integration._recovery_cli imports reconcile_run only on invocation.
# Coordinator initialization has completed before this module borrows its types
# and consumers; no recovery or test execution occurs during module import.
"""Explicit owned collection and cleanup, without replaying test execution."""

import fcntl
import json
import math
import os
import re
import stat
import uuid
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from batocera_gow.host.common import docker_command
from batocera_gow.host.development_consumers import local_bind_consumers
from batocera_gow.host.development_remote import bind_sources
from batocera_gow.host.development_snapshot import (
    MARKER,
    RUNTIME_ROOT,
    DevelopmentSnapshot,
)
from batocera_gow.host.integration_evidence import configuration_from_record
from batocera_gow.host.integration_results import failure_record
from batocera_gow.host.integration_retention import workflow_retention
from batocera_gow.host.native_artifacts import (
    Artifacts,
    read_private_artifact,
    retention_file_pin,
    retention_registration,
)
from batocera_gow.host.native_integration import (
    Coordinator,
    NativeCase,
    NativeConfig,
    RetainedEvidence,
    SystemClock,
    Transport,
)
from batocera_gow.host.native_local import local_target_identity
from batocera_gow.host.native_remote import (
    NativeError,
    identity,
    open_directory,
    record,
    sequence,
    text,
)
from batocera_gow.host.native_request import (
    MAX_RECOVERY_TIMEOUT_SECONDS,
    RecoveryDeadline,
)
from batocera_gow.host.output_references import ReferenceScanner
from batocera_gow.host.qualification_checks import ParentInputChecks
from batocera_gow.host.runtime_inputs import PRESERVED_PATHS, read_input
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION, get_case

_CONTEXT_SCHEMA = 2
_MAX_CONTEXTS = 1024
_LOCAL_ROOT_PREFIX = "/tmp/gow-native-"  # noqa: S108 - Protocol path, not allocation.
_PRIVATE_DIRECTORY_MODE = 0o700
_PIN_FIELDS = 5
_MOUNT_FIELDS = 6
_MOUNT_BACKEND_FIELDS = 3
_RECONCILIATION_SCHEMA = 1
_RECONCILIATION_OWNER = "reconciliation-owner.json"
_RECONCILIATION_REPORT = "reconciliation-report.json"
_RECONCILIATION_CHECKPOINT = "reconciliation-resources.json"
_RECONCILIATION_SETTLEMENT = "reconciliation-settlement.json"
_RECONCILIATION_MEMBERS = (
    _RECONCILIATION_OWNER,
    _RECONCILIATION_REPORT,
    _RECONCILIATION_CHECKPOINT,
)


def _contexts(directory: Path) -> list[Path]:
    """Follow only previously committed case directories, never directory scans."""
    result = [directory / "run-context.json"]
    context = record(json.loads(read_private_artifact(result[0])))
    for value in sequence(context.get("case_directories", [])):
        relative = Path(text(value))
        if re.fullmatch(r"[a-f0-9]{32}", str(value)) is None:
            message = "Saved case context escapes its original run"
            raise NativeError(message)
        result.extend(_contexts(directory / relative))
        if len(result) > _MAX_CONTEXTS:
            message = "Saved foreground context inventory exceeds its bound"
            raise NativeError(message)
    return result


def _lock_context(stack: ExitStack, path: Path) -> dict[str, object]:
    context = record(json.loads(read_private_artifact(path)))
    if (
        context.get("schema") != _CONTEXT_SCHEMA
        or context.get("manifest_version") != MANIFEST_VERSION
    ):
        message = "Unsupported saved foreground context"
        raise NativeError(message)
    descriptor = os.open(path.parent / ".foreground-owner", os.O_RDWR | os.O_NOFOLLOW)
    stack.callback(os.close, descriptor)
    metadata = os.fstat(descriptor)
    if (
        not stat.S_ISREG(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or metadata.st_mode & 0o077
        or metadata.st_nlink != 1
    ):
        message = "Unsafe foreground owner lock"
        raise NativeError(message)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        message = "Foreground owner is still active; reconciliation refused"
        raise NativeError(message) from error
    return context


@contextmanager
def _publication(
    root: Path,
    *,
    operation: str,
    fallback: Path,
    failures: list[dict[str, object]],
    parent: Artifacts | RetainedEvidence | None = None,
) -> Iterator[Artifacts | RetainedEvidence]:
    """Storage failure cannot suppress explicitly authorized owned cleanup."""
    if isinstance(parent, RetainedEvidence):
        yield parent
        return
    try:
        owner = Artifacts(root, uuid.uuid4().hex, parent=parent)
    except (NativeError, OSError, ValueError) as error:
        if operation != "cleanup":
            raise
        failures.append(failure_record("open-reconciliation-evidence", error))
        yield RetainedEvidence(fallback)
    else:
        try:
            yield owner
        finally:
            owner.close()


def _parent_response(
    launch: dict[str, object],
    runner: dict[str, object],
    *,
    operation: str,
    transport: Transport | None,
    deadline: RecoveryDeadline | None,
) -> dict[str, object]:
    if transport is None:
        message = "Saved parent recovery requires its maintained remote adapter"
        raise NativeError(message)
    pin = record(record(runner.get("runner")).get("root_pin"))
    if any(pin.get(key) != launch.get(key) for key in ("owner", "image", "build_id")):
        message = "Saved parent ownership differs from original launch"
        raise NativeError(message)
    request = {
        "operation": operation,
        "owner": launch.get("owner"),
        "image": launch.get("image"),
        "build_id": launch.get("build_id"),
        "required_cases": pin.get("required_cases"),
        "retained_remote_root": runner.get("retained_remote_root"),
        "root_pin": pin,
    }
    if deadline is not None:
        return deadline.request(transport, request)
    return transport.request(request, timeout=90)


def _retain_parent_response(
    artifacts: Artifacts | RetainedEvidence,
    response: dict[str, object],
) -> None:
    if not isinstance(artifacts, Artifacts):
        message = "Owned parent cleanup settled but evidence publication is unavailable"
        raise NativeError(message)
    ParentInputChecks.retain_remote_response(artifacts, response)


def _parent_resource(
    directory: Path,
    *,
    operation: str,
    transport: Transport | None,
    artifacts: Artifacts | RetainedEvidence,
    deadline: RecoveryDeadline | None,
) -> dict[str, object]:
    """Use the maintained parent adapter's saved root pin, never a guessed path."""
    result: dict[str, object] = {
        "role": "parent-input",
        "operation": operation,
        "status": "incomplete",
    }
    try:
        launch = record(
            json.loads(
                read_private_artifact(
                    directory / "parent-input-launch.json",
                )
            )
        )
        runner = record(
            json.loads(
                read_private_artifact(
                    directory / "remote-runner.json",
                )
            )
        )
        if (
            runner.get("cleanup_complete") is True
            and runner.get("retained_remote_root") is None
        ):
            result.update(status="already-settled", cleanup_complete=True)
            return result
        response = _parent_response(
            launch,
            runner,
            operation=operation,
            transport=transport,
            deadline=deadline,
        )
        result["cleanup_complete"] = response.get("cleanup_complete") is True
        _retain_parent_response(artifacts, response)
        result.update(
            status=_resource_status(
                operation,
                complete=response.get("cleanup_complete") is True,
            ),
            cleanup_complete=response.get("cleanup_complete") is True,
        )
    except (NativeError, OSError, ValueError, TypeError) as error:
        result["status"] = "incomplete"
        result["original_failure"] = failure_record(
            "explicit-parent-" + operation,
            error,
        )
    return result


def _target_boundary(transport: Transport, target: str) -> dict[str, object]:
    """Authenticate the current transport boundary, not just its target string."""
    kind = getattr(transport, "target_kind", None)
    identity = getattr(transport, "target_identity", None)
    if kind not in ("ssh", "local") or getattr(transport, "target", None) != target:
        message = "Fresh target transport boundary is unavailable"
        raise NativeError(message)
    if kind == "local":
        if (
            target != "local"
            or not isinstance(identity, dict)
            or set(identity) != {"machine_id"}
            or not isinstance(identity["machine_id"], str)
            or re.fullmatch(r"[a-f0-9]{32}", identity["machine_id"]) is None
        ):
            message = "Fresh local target machine identity is unavailable"
            raise NativeError(message)
    elif identity is not None:
        message = "SSH target unexpectedly carries a local machine identity"
        raise NativeError(message)
    return {"target": target, "target_kind": kind, "target_identity": identity}


def _saved_boundary(
    context: dict[str, object],
    boundary: dict[str, object],
    host_root: str,
) -> None:
    if context.get("host_root") != host_root or any(
        key not in context or context[key] != value for key, value in boundary.items()
    ):
        message = "Fresh authority differs from saved target boundary/resource"
        raise NativeError(message)


def _saved_namespace(
    context: dict[str, object],
    boundary: dict[str, object],
    host_root: str,
) -> dict[str, object] | None:
    namespace = context.get("local_namespace")
    if boundary["target_kind"] != "local":
        if namespace is not None:
            message = "SSH target cannot reconcile a local namespace"
            raise NativeError(message)
        return None
    namespace = record(namespace)
    run_id = namespace.get("run_id")
    if (
        not isinstance(run_id, str)
        or re.fullmatch(r"[a-f0-9]{32}", run_id) is None
        or namespace.get("root") != host_root
        or host_root != _LOCAL_ROOT_PREFIX + run_id
        or namespace.get("target_identity") != boundary["target_identity"]
        or namespace.get("image") != context.get("image")
        or namespace.get("build_id") != context.get("build_id")
    ):
        message = "Saved local target namespace differs from fresh authority"
        raise NativeError(message)
    return namespace


def _saved_configuration(
    owner: dict[str, object],
    context: dict[str, object],
    boundary: dict[str, object],
    namespace: dict[str, object] | None,
) -> NativeConfig:
    captured = record(owner.get("configuration"))
    if any(captured.get(key) != value for key, value in boundary.items()):
        message = "Saved resource target boundary differs from original run"
        raise NativeError(message)
    config = configuration_from_record(captured)
    if boundary["target_kind"] == "local" and config.local_namespace != namespace:
        message = "Saved resource local namespace differs from original run"
        raise NativeError(message)
    if (
        config.host_root != context.get("host_root")
        or config.image != context.get("image")
        or config.build_id != context.get("build_id")
    ):
        message = "Saved resource configuration differs from original run"
        raise NativeError(message)
    return config


def _original_namespace(
    context: dict[str, object],
    *,
    operation: str,
    safe: bool = True,
) -> dict[str, object]:
    """Require the saved pin, never promote a fresh observation to authority."""
    namespace = record(context.get("local_namespace"))
    if not isinstance(namespace.get("pin"), dict):
        action = (
            "inspection refused" if operation == "collect" else "retain allocation plan"
        )
        message = "Original local namespace pin unresolved; " + action
        raise NativeError(message)
    if not safe:
        message = "Owned resources or evidence remain unsettled; retain local namespace"
        raise NativeError(message)
    return namespace


def _validate_namespace_response(
    response: dict[str, object],
    namespace: dict[str, object],
    *,
    operation: str,
) -> None:
    if operation == "collect":
        present = response.get("present")
        if (
            type(present) is not bool
            or response.get("local_namespace") != namespace
            or response.get("non_use_verified") is not (not present)
        ):
            message = "Original local namespace observation is unresolved"
            raise NativeError(message)
    elif (
        response.get("removed") is not True
        or response.get("local_namespace") != namespace
        or (
            response.get("non_use_verified") is not True
            and response.get("already_absent") is not True
        )
    ):
        message = "Original local namespace removal is unresolved"
        raise NativeError(message)


def _inspect_local_namespace(
    context: dict[str, object],
    *,
    transport: Transport,
    artifacts: Artifacts | RetainedEvidence,
) -> dict[str, object]:
    """Observe the original namespace with no cleanup or inferred new authority."""
    outcome: dict[str, object] = {
        "role": "local-namespace",
        "operation": "collect",
        "status": "incomplete",
    }
    try:
        namespace = _original_namespace(context, operation="collect")
        config = configuration_from_record(record(context.get("configuration")))
        coordinator = Coordinator(
            config=config,
            transport=transport,
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=uuid.uuid4().hex,
        )
        response = coordinator.call(
            "image_local_root_inspect",
            coordinator.clock.now() + config.budgets.call,
            local_namespace=namespace,
        )
        _validate_namespace_response(response, namespace, operation="collect")
        present = response["present"]
        artifacts.put(
            "local-namespace-inspection.json",
            json.dumps(response, sort_keys=True).encode() + b"\n",
        )
        outcome.update(
            status="collected",
            cleanup_complete=not present,
            original_response=response,
        )
    except (NativeError, OSError, ValueError, TypeError, InterruptedError) as error:
        outcome["original_failure"] = failure_record(
            "explicit-local-namespace-inspect",
            error,
        )
    return outcome


def _remove_local_namespace(
    context: dict[str, object],
    *,
    transport: Transport,
    artifacts: Artifacts | RetainedEvidence,
    safe: bool,
) -> dict[str, object]:
    """Remove the original local namespace only after owned child settlement."""
    outcome: dict[str, object] = {
        "role": "local-namespace",
        "operation": "cleanup",
        "status": "incomplete",
    }
    try:
        namespace = _original_namespace(context, operation="cleanup", safe=safe)
        config = configuration_from_record(record(context.get("configuration")))
        coordinator = Coordinator(
            config,
            transport,
            SystemClock(),
            artifacts,
            uuid.uuid4().hex,
        )
        coordinator.phase = "explicit-local-namespace-cleanup"
        response = coordinator.call(
            "image_local_root_remove",
            coordinator.clock.now() + config.budgets.cleanup,
            local_namespace=namespace,
        )
        outcome["original_response"] = response
        _validate_namespace_response(response, namespace, operation="cleanup")
        artifacts.put(
            "local-namespace-cleanup.json",
            json.dumps(response, sort_keys=True).encode() + b"\n",
        )
        outcome.update(status="cleaned", cleanup_complete=True)
    except (NativeError, OSError, ValueError, TypeError, InterruptedError) as error:
        outcome["original_failure"] = failure_record(
            "explicit-local-namespace-cleanup",
            error,
        )
    return outcome


def _resource_status(operation: str, *, complete: bool) -> str:
    if operation == "collect":
        return "collected"
    return "cleaned" if complete else "incomplete"


def _history_root(context: dict[str, object], directory: Path) -> Path:
    root = Path(text(context.get("history_root")))
    if (
        not root.is_absolute()
        or ".." in root.parts
        or not directory.is_relative_to(root)
    ):
        message = "Saved evidence history root differs from original run"
        raise NativeError(message)
    return root


def _resource_preflight(
    coordinator: Coordinator,
    owner: dict[str, object],
) -> None:
    config = coordinator.config
    protected = [str(Path(config.host_root) / "profile-data")]
    if config.roots:
        protected.extend((config.roots.roms, config.roots.bios))
    coordinator.preflight = coordinator.call(
        "preflight" if config.session_required else "image_preflight",
        coordinator.clock.now() + config.budgets.call,
        protected=protected,
    )
    if owner.get("root_pin") != coordinator.preflight.get("root_pin"):
        message = "Saved shared-root identity changed"
        raise NativeError(message)
    if config.session_required:
        coordinator.wolf_id = text(coordinator.preflight.get("wolf_id"))


def _resource_case(owner: dict[str, object]) -> NativeCase:
    pin = owner.get("pin")
    if not isinstance(pin, dict):
        message = "Allocation response unresolved; no saved owned-state pin"
        raise NativeError(message)
    canonical_id = owner.get("canonical_id")
    container_id = owner.get("container_id")
    lobby_id = owner.get("lobby_id")
    case = NativeCase(
        name=text(owner.get("name")),
        case_id=text(owner.get("case_id")),
        token=text(owner.get("token")),
        payload=record(owner.get("payload")),
        runner=record(owner.get("runner")),
        pin=pin,
        canonical_id=canonical_id if isinstance(canonical_id, str) else None,
        container_id=container_id if isinstance(container_id, str) else None,
        lobby_id=lobby_id if isinstance(lobby_id, str) else None,
        create_dispatched=owner.get("create_dispatched") is True,
        startup_resolved=owner.get("startup_resolved") is True,
    )
    for binding in ("transport_binding", "keyboard_binding"):
        if isinstance(owner.get(binding), dict):
            setattr(case, binding, record(owner[binding]))
    return case


def _reconcile_case(
    coordinator: Coordinator,
    case: NativeCase,
    *,
    role: object,
    operation: str,
) -> dict[str, object]:
    config = coordinator.config
    if case.canonical_id is not None:
        coordinator.active_definition = get_case(case.canonical_id)
    if role in ("image-reservation", "image-transfer"):
        if operation == "cleanup":
            settled = coordinator.call(
                "image_remove_state",
                coordinator.clock.now() + config.budgets.cleanup,
                case,
                startup_resolved=True,
            )
            return {"cleanup_complete": settled.get("removed") is True}
        observed = coordinator.call(
            "image_snapshot",
            coordinator.clock.now() + config.budgets.call,
        )
        return {"resource_observation": observed, "cleanup_complete": False}
    if (
        coordinator.active_definition is not None
        and coordinator.active_definition.adapter == "device-free-system"
    ):
        # Preserve deferred loading at the saved-resource adapter boundary.
        from batocera_gow.host import integration_system  # noqa: PLC0415

        return integration_system.reconcile_system_case(
            coordinator,
            case,
            operation=operation,
        )
    coordinator.discover(coordinator.clock.now() + config.budgets.call, case)
    if operation == "cleanup":
        coordinator.cleanup_case(case)
        return {
            "cleanup": case.cleanup,
            "cleanup_complete": case.cleanup.get("status") == "passed",
        }
    coordinator.collect(
        case,
        coordinator.clock.now() + config.budgets.evidence,
        diagnose_missing=True,
    )
    return {"cleanup_complete": False}


def _original_pin(value: object) -> list[int]:
    if (
        not isinstance(value, list)
        or len(value) != _PIN_FIELDS
        or any(type(part) is not int or part < 0 for part in value)
    ):
        message = "Original development filesystem pin is unresolved"
        raise NativeError(message)
    return [int(part) for part in value]


def _workspace_path(context: dict[str, object]) -> tuple[Path, list[int]]:
    saved = record(context.get("development_workspace"))
    if (
        set(saved) != {"schema", "path", "pin", "mode", "host_identity"}
        or type(saved.get("schema")) is not int
        or saved["schema"] != 1
        or saved.get("mode") != _PRIVATE_DIRECTORY_MODE
        or saved.get("host_identity") != local_target_identity()
    ):
        message = "Original development workspace authority is unresolved"
        raise NativeError(message)
    path = Path(text(saved.get("path")))
    if (
        path.parent != Path("/tmp")  # noqa: S108 - Protocol comparison only.
        or saved.get("path") != str(path)
        or re.fullmatch(r"gow-development-[a-z0-9_]{8}", path.name) is None
    ):
        message = "Original development workspace path differs"
        raise NativeError(message)
    return path, _original_pin(saved.get("pin"))


def _checked_directory(path: Path, pin: list[int]) -> int:
    descriptor = open_directory(path)
    try:
        observed = os.fstat(descriptor)
    except BaseException:
        os.close(descriptor)
        raise
    if (
        identity(observed) != pin
        or observed.st_uid != os.geteuid()
        or stat.S_IMODE(observed.st_mode) != _PRIVATE_DIRECTORY_MODE
    ):
        os.close(descriptor)
        message = "Original development directory identity changed"
        raise NativeError(message)
    return descriptor


def _snapshot_record(
    context: dict[str, object],
    workspace: Path,
) -> tuple[DevelopmentSnapshot, list[int]] | None:
    if "development" not in context:
        return None
    saved = record(context["development"])
    identifier = text(saved.get("snapshot"))
    members = sequence(saved.get("members"))
    path = workspace / ("development-" + identifier)
    original_fields = {
        "snapshot",
        "path",
        "members",
        "mode",
        "packaged_acceptance",
        "pin",
    }
    uploaded = bool({"frozen", "remote_runtime"} & saved.keys())
    if uploaded and (
        saved.get("frozen") is not True
        or saved.get("remote_runtime")
        != str(
            Path(text(context.get("host_root")))
            / "test-runs/native-session-reservation/.native-control"
            / ("development-" + identifier)
            / "runtime"
        )
    ):
        message = "Original development upload binding is unresolved"
        raise NativeError(message)
    if (
        set(saved)
        != (
            original_fields | {"frozen", "remote_runtime"}
            if uploaded
            else original_fields
        )
        or re.fullmatch(r"[a-f0-9]{32}", identifier) is None
        or saved.get("path") != str(path)
        or saved.get("mode") != "development"
        or saved.get("packaged_acceptance") is not False
        or not all(
            isinstance(member, str)
            and member not in ("", ".", "..", MARKER, *PRESERVED_PATHS)
            and Path(member).name == member
            for member in members
        )
        or len(set(members)) != len(members)
    ):
        message = "Original development snapshot record is unresolved"
        raise NativeError(message)
    return (
        DevelopmentSnapshot(
            path,
            identifier,
            tuple(text(member) for member in members),
        ),
        _original_pin(saved.get("pin")),
    )


def _checked_snapshot(
    snapshot: DevelopmentSnapshot,
    pin: list[int],
    context: dict[str, object],
) -> None:
    descriptor = _checked_directory(snapshot.path, pin)
    try:
        runtime = snapshot.path / "runtime"
        for path in snapshot.path.rglob("*"):
            observed = path.lstat()
            if (
                observed.st_uid != os.geteuid()
                or observed.st_mode & 0o222
                or not (
                    stat.S_ISDIR(observed.st_mode) or stat.S_ISREG(observed.st_mode)
                )
            ):
                message = "Original development snapshot is partial or redirected"
                raise NativeError(message)
        if {path.name for path in snapshot.path.iterdir()} != {"runtime"} or {
            path.name for path in runtime.iterdir() if path.name not in PRESERVED_PATHS
        } != {*snapshot.members, MARKER}:
            message = "Original development snapshot member inventory is partial"
            raise NativeError(message)
        marker = record(json.loads(read_input(runtime / MARKER)))
        if (
            marker.get("schema") != 1
            or marker.get("snapshot") != snapshot.identifier
            or marker.get("mode") != "development"
            or marker.get("image") != context.get("image")
            or marker.get("build_id") != context.get("build_id")
            or marker.get("mounts")
            != [RUNTIME_ROOT + "/" + member for member in (*snapshot.members, MARKER)]
        ):
            message = "Original development snapshot marker changed"
            raise NativeError(message)
    finally:
        os.close(descriptor)


def _mount_record(line: str) -> tuple[Path, Path | None, str]:
    left, separator, right = line.partition(" - ")
    fields, backend = left.split(), right.split()
    if (
        not separator
        or len(fields) < _MOUNT_FIELDS
        or len(backend) < _MOUNT_BACKEND_FIELDS
        or re.fullmatch(r"[0-9]+:[0-9]+", fields[2]) is None
    ):
        message = "Development workspace mount visibility is incomplete"
        raise NativeError(message)
    mountpoint, root = (
        re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)
        for value in (fields[4], fields[3])
    )
    path = Path(mountpoint)
    if not path.is_absolute() or ".." in path.parts:
        message = "Development workspace mount path is unresolved"
        raise NativeError(message)
    if backend[0] == "nsfs" and re.fullmatch(r"[a-z][a-z0-9_]*:\[[0-9]+\]", root):
        # Linux namespace handles have kernel-object roots, not filesystem paths.
        return path, None, fields[2]
    source = Path(root)
    if not source.is_absolute() or ".." in source.parts:
        message = "Development workspace mount path is unresolved"
        raise NativeError(message)
    return path, source, fields[2]


def _workspace_mount_nonuse(workspace: Path, pin: list[int]) -> None:
    mounts = [
        _mount_record(line)
        for line in Path("/proc/self/mountinfo").read_text().splitlines()
    ]
    containing = [mount for mount in mounts if workspace.is_relative_to(mount[0])]
    if not containing:
        message = "Development workspace consuming mount is unknown"
        raise NativeError(message)
    primary = max(containing, key=lambda mount: len(mount[0].parts))
    device = f"{os.major(pin[0])}:{os.minor(pin[0])}"
    if primary[2] != device or primary[1] is None:
        message = "Development workspace consuming filesystem changed"
        raise NativeError(message)
    source = primary[1] / workspace.relative_to(primary[0])
    for mount in mounts:
        if mount[0].is_relative_to(workspace) or (
            mount is not primary
            and mount[2] == device
            and (
                mount[1] is None
                or mount[1].is_relative_to(source)
                or source.is_relative_to(mount[1])
            )
        ):
            message = "Development workspace has an active mount or filesystem alias"
            raise NativeError(message)


def _workspace_nonuse(
    workspace: Path,
    pin: list[int],
    *,
    deadline: RecoveryDeadline | None,
) -> list[dict[str, object]]:
    consumers = local_bind_consumers(docker_command(), recovery_deadline=deadline)
    for source in bind_sources(consumers):
        if source.is_relative_to(workspace) or workspace.is_relative_to(source):
            message = "Development workspace still has a Docker bind consumer"
            raise NativeError(message)
    _workspace_mount_nonuse(workspace, pin)
    if deadline is not None:
        deadline.remaining()
    return consumers


def _workspace_permission(*, operation: str, safe: bool) -> None:
    if operation == "cleanup" and not safe:
        message = (
            "Owned children or evidence remain unsettled; retain development workspace"
        )
        raise NativeError(message)


def _retire_workspace_snapshot(
    context: dict[str, object],
    workspace: Path,
    consumers: list[dict[str, object]],
    *,
    deadline: RecoveryDeadline | None,
) -> bool:
    saved = _snapshot_record(context, workspace)
    if saved is None:
        return False
    snapshot, pin = saved
    try:
        snapshot.path.lstat()
    except FileNotFoundError:
        return False
    _checked_snapshot(snapshot, pin, context)
    if deadline is not None:
        deadline.remaining()
    snapshot.retire(consumers=consumers, visibility_complete=True)
    return True


def _snapshot_present(snapshot: DevelopmentSnapshot) -> bool:
    try:
        snapshot.path.lstat()
    except FileNotFoundError:
        return False
    return True


def _workspace_inventory(
    workspace: Path,
    saved: tuple[DevelopmentSnapshot, list[int]] | None,
) -> None:
    allowed: set[str] = set() if saved is None else {saved[0].path.name}
    if any(path.name not in allowed for path in workspace.iterdir()):
        message = "Original development workspace has unrecorded contents"
        raise NativeError(message)


def _workspace_action(  # noqa: PLR0913 - Keep cleanup authority and time explicit.
    context: dict[str, object],
    outcome: dict[str, object],
    *,
    operation: str,
    artifacts: Artifacts | RetainedEvidence,
    safe: bool,
    deadline: RecoveryDeadline | None,
) -> None:
    workspace, pin = _workspace_path(context)
    saved = _snapshot_record(context, workspace)
    _workspace_permission(operation=operation, safe=safe)
    consumers = _workspace_nonuse(workspace, pin, deadline=deadline)
    outcome.update(consumers=consumers, non_use_verified=True)
    with ExitStack() as stack:
        parent = open_directory(workspace.parent)
        stack.callback(os.close, parent)
        try:
            os.stat(workspace.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            outcome["present"] = False
            outcome.update(status="already-settled", cleanup_complete=True)
            return
        descriptor = _checked_directory(workspace, pin)
        stack.callback(os.close, descriptor)
        outcome["present"] = True
        if saved is not None and _snapshot_present(saved[0]):
            _checked_snapshot(saved[0], saved[1], context)
        artifacts.put(
            "development-workspace-observation.json",
            json.dumps(
                {
                    "workspace": context["development_workspace"],
                    "development": context.get("development"),
                    "consumers": consumers,
                    "non_use_verified": True,
                },
                sort_keys=True,
            ).encode()
            + b"\n",
        )
        if operation == "collect":
            _workspace_inventory(workspace, saved)
            outcome.update(status="collected", cleanup_complete=False)
            return
        outcome["snapshot_retired"] = _retire_workspace_snapshot(
            context=context,
            workspace=workspace,
            consumers=consumers,
            deadline=deadline,
        )
        _workspace_nonuse(workspace, pin, deadline=deadline)
        observed = os.stat(workspace.name, dir_fd=parent, follow_symlinks=False)
        current = os.fstat(descriptor)
        if (
            identity(observed) != pin
            or identity(current) != pin
            or stat.S_IMODE(observed.st_mode) != _PRIVATE_DIRECTORY_MODE
            or stat.S_IMODE(current.st_mode) != _PRIVATE_DIRECTORY_MODE
        ):
            message = "Original development workspace changed before removal"
            raise NativeError(message)
        if deadline is not None:
            deadline.remaining()
        os.rmdir(workspace.name, dir_fd=parent)
        outcome.update(status="cleaned", cleanup_complete=True)


def _workspace_resource(
    context: dict[str, object],
    *,
    operation: str,
    artifacts: Artifacts | RetainedEvidence,
    safe: bool,
    deadline: RecoveryDeadline | None = None,
) -> dict[str, object]:
    outcome: dict[str, object] = {
        "role": "development-workspace",
        "operation": operation,
        "status": "incomplete",
        "cleanup_complete": False,
        "workspace": context.get("development_workspace"),
        "development": context.get("development"),
    }
    try:
        _workspace_action(
            context=context,
            outcome=outcome,
            operation=operation,
            artifacts=artifacts,
            safe=safe,
            deadline=deadline,
        )
    except (NativeError, OSError, ValueError, TypeError, InterruptedError) as error:
        outcome["original_failure"] = failure_record(
            "explicit-development-workspace-" + operation,
            error,
        )
    return outcome


def _original_contexts(
    directory: Path, contexts: list[tuple[Path, dict[str, object]]]
) -> list[dict[str, object]]:
    return [
        {
            "path": path.relative_to(directory).as_posix(),
            "image": context.get("image"),
            "build_id": context.get("build_id"),
            "retention_originals": sequence(context.get("retention_originals", [])),
        }
        for path, context in contexts
    ]


def _original_context_binding(
    path: Path, context: dict[str, object]
) -> dict[str, object]:
    owner, members = retention_registration(path.parent)
    published = record(members.get(path.name))
    pin = retention_file_pin(path.parent, path.name, exact_change=True)
    if any(pin[key] != published.get(key) for key in ("file", "parent")) or (
        record(json.loads(read_private_artifact(path, pin=pin))) != context
    ):
        message = "Original reconciliation context changed"
        raise NativeError(message)
    return {"owner_token": owner["owner_token"], "pin": pin}


def _reconciliation_directory_pin(path: Path) -> list[int]:
    descriptor = open_directory(path)
    try:
        metadata = os.fstat(descriptor)
        if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
            message = "Reconciliation evidence location is not private"
            raise NativeError(message)
        return identity(metadata)
    finally:
        os.close(descriptor)


def _reconciliation_location(
    directory: Path, *, expected_pin: list[int] | None = None
) -> dict[str, object]:
    directory_pin = _reconciliation_directory_pin(directory)
    if expected_pin is not None and directory_pin != expected_pin:
        message = "Reconciliation publication directory changed"
        raise NativeError(message)
    return {
        "directory": str(directory),
        "directory_pin": directory_pin,
        "history_root": str(directory.parent),
        "history_pin": _reconciliation_directory_pin(directory.parent),
        "foreground_pin": retention_file_pin(
            directory=directory, name=".foreground-owner", exact_change=True
        ),
    }


def _reconciliation_origins(
    original: Path, owner: dict[str, object]
) -> list[tuple[Path, dict[str, object]]]:
    contexts = [
        (path, record(json.loads(read_private_artifact(path))))
        for path in _contexts(original)
    ]
    boundary = record(owner.get("boundary"))
    host_root = owner.get("host_root")
    _history_root(contexts[0][1], original)
    if set(boundary) != {"target", "target_kind", "target_identity"} or (
        not isinstance(host_root, str) or not Path(host_root).is_absolute()
    ):
        message = "Reconciliation operation target boundary is unresolved"
        raise NativeError(message)
    for _path, context in contexts:
        _saved_boundary(context, boundary, host_root)
    if owner.get("context_bindings") != [
        _original_context_binding(path, context) for path, context in contexts
    ]:
        message = "Reconciliation operation lost its registered originals"
        raise NativeError(message)
    return contexts


def _settled_reconciliation_members(
    *,
    directory: Path,
    owner: dict[str, object],
    expected: list[dict[str, object]],
) -> bool:
    settlement_path = directory / _RECONCILIATION_SETTLEMENT
    if not settlement_path.exists() and not settlement_path.is_symlink():
        return False
    settlement = record(json.loads(read_private_artifact(settlement_path)))
    members = record(settlement.get("members"))
    if (
        type(settlement.get("schema")) is not int
        or settlement.get("schema") != _RECONCILIATION_SCHEMA
        or set(members) != set(_RECONCILIATION_MEMBERS)
    ):
        message = "Invalid reconciliation settlement membership"
        raise NativeError(message)
    bound = {
        name: record(
            json.loads(
                read_private_artifact(directory / name, pin=record(members[name]))
            )
        )
        for name in _RECONCILIATION_MEMBERS
    }
    report = bound[_RECONCILIATION_REPORT]
    checkpoint = bound[_RECONCILIATION_CHECKPOINT]
    boundary = record(owner["boundary"])
    resources = sequence(checkpoint.get("resources"))
    reported_resources = sequence(report.get("resources"))
    status = "cleaned" if owner["operation"] == "cleanup" else "collected"
    if (
        bound[_RECONCILIATION_OWNER] != owner
        or report.get("schema") != _RECONCILIATION_SCHEMA
        or report.get("status") != "completed"
        or report.get("acceptance_complete") is not False
        or report.get("test_execution_resumed") is not False
        or report.get("publication_failures") != []
        or report.get("artifact_directory") != str(directory)
        or report.get("target_kind") != boundary["target_kind"]
        or report.get("target_identity") != boundary["target_identity"]
        or checkpoint.get("schema") != _RECONCILIATION_SCHEMA
        or checkpoint.get("phase") != "owned-resources-observed"
        or checkpoint.get("local_cleanup_started") is not False
        or checkpoint.get("original_contexts") != expected
        or reported_resources[: len(resources)] != resources
        or any(
            record(row).get("status") not in (status, "already-settled")
            for row in reported_resources
        )
        or any(
            value.get(key) != owner[key]
            for value in (report, checkpoint)
            for key in ("operation", "original_run")
        )
    ):
        message = "Reconciliation checkpoint or report differs from original binding"
        raise NativeError(message)
    return True


@dataclass(frozen=True)
class ReconciliationOperation:
    """Read-only view of the images and settlement of a validated operation."""

    original: Path
    operation: str
    images: tuple[object, ...]
    completed: bool
    originals_settled: bool


def reconciliation_operation(directory: Path) -> ReconciliationOperation | None:
    """Admit only maintained operation evidence bound to original registered runs.

    Missing ownership is not an operation. A registered operation without a
    settlement record is incomplete. Changed origins or control files refuse;
    callers must still inspect actual use before retiring any of its images.
    """
    directory = directory.absolute()
    path = directory / _RECONCILIATION_OWNER
    if not path.exists() and not path.is_symlink():
        if any(
            member.exists() or member.is_symlink()
            for member in (
                directory / _RECONCILIATION_REPORT,
                directory / _RECONCILIATION_CHECKPOINT,
                directory / _RECONCILIATION_SETTLEMENT,
            )
        ):
            message = "Reconciliation records have no original operation owner"
            raise NativeError(message)
        return None
    owner = record(json.loads(read_private_artifact(path)))
    location = _reconciliation_location(directory)
    operation = text(owner.get("operation"))
    original = Path(text(owner.get("original_run")))
    if (
        type(owner.get("schema")) is not int
        or owner.get("schema") != _RECONCILIATION_SCHEMA
        or re.fullmatch(r"[a-f0-9]{32}", directory.name) is None
        or operation not in ("collect", "cleanup")
        or not original.is_absolute()
        or ".." in original.parts
        or any(owner.get(key) != value for key, value in location.items())
        or any(
            member.exists() or member.is_symlink()
            for member in (
                directory / "run-context.json",
                directory / "artifact-owner.json",
            )
        )
    ):
        message = "Invalid or replaced reconciliation operation owner"
        raise NativeError(message)
    contexts = _reconciliation_origins(original, owner)
    return ReconciliationOperation(
        original=original,
        operation=operation,
        images=tuple(context.get("image") for _path, context in contexts),
        completed=_settled_reconciliation_members(
            directory=directory,
            owner=owner,
            expected=_original_contexts(original, contexts),
        ),
        originals_settled=all(_staging_settled(context) for _path, context in contexts),
    )


@dataclass(frozen=True)
class _Recovery:
    """Keep one operation's authority and publication failures together."""

    directory: Path
    operation: str
    transport: Transport
    parent_transport: Transport | None
    boundary: dict[str, object]
    namespace: dict[str, object] | None
    deadline: RecoveryDeadline | None
    publication_failures: list[dict[str, object]] = field(default_factory=list)

    def publish_owner(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
    ) -> None:
        """Pin this distinct operation before it can be used as settlement proof."""
        if not isinstance(artifacts, Artifacts):
            return
        try:
            artifacts.claim_foreground()
            location = _reconciliation_location(
                artifacts.path, expected_pin=identity(artifacts.pin)
            )
            owner = {
                "schema": _RECONCILIATION_SCHEMA,
                "operation": self.operation,
                "original_run": str(self.directory),
                "host_root": contexts[0][1]["host_root"],
                "boundary": self.boundary,
                "context_bindings": [
                    _original_context_binding(path, context)
                    for path, context in contexts
                ],
                **location,
            }
            artifacts.put(
                _RECONCILIATION_OWNER,
                json.dumps(owner, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError, TypeError) as error:
            self.publication_failures.append(
                failure_record("publish-reconciliation-owner", error)
            )

    @staticmethod
    def publish_settlement(
        artifacts: Artifacts | RetainedEvidence, result: dict[str, object]
    ) -> None:
        """Bind the exact published owner, resource checkpoint and final report."""
        if not isinstance(artifacts, Artifacts) or result.get("status") != "completed":
            return
        try:
            settlement = {
                "schema": _RECONCILIATION_SCHEMA,
                "members": {
                    name: artifacts.published_binding(name)["pin"]
                    for name in _RECONCILIATION_MEMBERS
                },
            }
            artifacts.put(
                _RECONCILIATION_SETTLEMENT,
                json.dumps(settlement, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError) as error:
            result.update(
                status="incomplete",
                publication_failure=failure_record(
                    "publish-reconciliation-settlement", error
                ),
            )

    def _parents(
        self,
        path: Path,
        context: dict[str, object],
        artifacts: Artifacts | RetainedEvidence,
    ) -> Iterator[dict[str, object]]:
        for value in sequence(context.get("parent_case_directories", [])):
            if (
                not isinstance(value, str)
                or re.fullmatch(r"[a-f0-9]{32}", value) is None
            ):
                message = "Saved parent origin escapes its foreground run"
                raise NativeError(message)
            with _publication(
                artifacts.path,
                operation=self.operation,
                fallback=self.directory,
                failures=self.publication_failures,
                parent=artifacts,
            ) as evidence:
                yield _parent_resource(
                    path.parent / value,
                    operation=self.operation,
                    transport=self.parent_transport,
                    artifacts=evidence,
                    deadline=self.deadline,
                )

    def _owned_resource(
        self,
        owner: dict[str, object],
        context: dict[str, object],
        outcome: dict[str, object],
        artifacts: Artifacts | RetainedEvidence,
    ) -> None:
        config = _saved_configuration(
            owner,
            context,
            self.boundary,
            self.namespace,
        )
        with _publication(
            artifacts.path,
            operation=self.operation,
            fallback=self.directory,
            failures=self.publication_failures,
            parent=artifacts,
        ) as evidence:
            coordinator = Coordinator(
                config=config,
                transport=self.transport,
                clock=SystemClock(),
                artifacts=evidence,
                run_id=uuid.uuid4().hex,
                recovery_deadline=self.deadline,
            )
            coordinator.phase = "explicit-" + self.operation
            originals = [
                record(value)
                for value in sequence(context.get("retention_originals", []))
                if record(value).get("case_id") == owner.get("case_id")
            ]
            if len(originals) > 1:
                msg = "Original resource authority is ambiguous"
                raise NativeError(msg)
            coordinator.original_retention = originals[0] if originals else None
            if isinstance(context.get("retention_snapshot"), dict):
                coordinator.original_retention_upload = {
                    "request": owner,
                    "snapshot": context["retention_snapshot"],
                }
            _resource_preflight(coordinator, owner)
            case = _resource_case(owner)
            outcome.update(
                _reconcile_case(
                    coordinator,
                    case,
                    role=outcome["role"],
                    operation=self.operation,
                )
            )
            outcome["artifacts"] = evidence.path.relative_to(
                artifacts.path,
            ).as_posix()
            outcome["status"] = _resource_status(
                self.operation,
                complete=outcome.get("cleanup_complete") is True,
            )

    def _resources(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
    ) -> list[dict[str, object]]:
        outcomes: list[dict[str, object]] = []
        # Child consumers must settle before the outer image reservation.
        for path, context in reversed(contexts):
            outcomes.extend(self._parents(path, context, artifacts))
            for role, value in record(context.get("owned_requests", {})).items():
                owner = record(value)
                outcome: dict[str, object] = {
                    "context": path.relative_to(self.directory).as_posix(),
                    "role": role,
                    "status": "incomplete",
                    "operation": self.operation,
                }
                outcomes.append(outcome)
                try:
                    self._owned_resource(owner, context, outcome, artifacts)
                except (
                    NativeError,
                    OSError,
                    ValueError,
                    TypeError,
                    InterruptedError,
                ) as error:
                    outcome["original_failure"] = failure_record(
                        "explicit-" + self.operation,
                        error,
                    )
        return outcomes

    def _workspaces(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
        outcomes: list[dict[str, object]],
    ) -> None:
        for _path, context in reversed(contexts):
            if "development_workspace" not in context and "development" not in context:
                continue
            with _publication(
                artifacts.path,
                operation=self.operation,
                fallback=self.directory,
                failures=self.publication_failures,
                parent=artifacts,
            ) as evidence:
                outcomes.append(
                    _workspace_resource(
                        context,
                        operation=self.operation,
                        artifacts=evidence,
                        safe=not self.publication_failures
                        and all(
                            row.get("cleanup_complete") is True
                            and row["status"] in ("cleaned", "already-settled")
                            for row in outcomes
                        ),
                        deadline=self.deadline,
                    )
                )

    def _local_namespace(
        self,
        outer: dict[str, object],
        artifacts: Artifacts | RetainedEvidence,
        outcomes: list[dict[str, object]],
    ) -> None:
        if self.boundary["target_kind"] != "local":
            return
        if self.operation == "collect":
            outcomes.append(
                _inspect_local_namespace(
                    outer,
                    transport=self.transport,
                    artifacts=artifacts,
                )
            )
        else:
            outcomes.append(
                _remove_local_namespace(
                    outer,
                    transport=self.transport,
                    artifacts=artifacts,
                    safe=not self.publication_failures
                    and all(
                        row.get("cleanup_complete") is True
                        and row["status"] in ("cleaned", "already-settled")
                        for row in outcomes
                    ),
                )
            )

    def _report(
        self,
        artifacts: Artifacts | RetainedEvidence,
        outcomes: list[dict[str, object]],
    ) -> dict[str, object]:
        complete = not self.publication_failures and all(
            row["status"] in ("collected", "cleaned", "already-settled")
            for row in outcomes
        )
        report: dict[str, object] = {
            "schema": _RECONCILIATION_SCHEMA,
            "operation": self.operation,
            "status": "completed" if complete else "incomplete",
            "acceptance_complete": False,
            "test_execution_resumed": False,
            "original_run": str(self.directory),
            "resources": outcomes,
            "artifact_directory": str(artifacts.path),
            "target_kind": self.boundary["target_kind"],
            "target_identity": self.boundary["target_identity"],
            "local_namespace": self.namespace,
            "publication_failures": self.publication_failures,
        }
        if self.deadline is not None:
            try:
                self.deadline.remaining()
            except TimeoutError as error:
                report.update(
                    status="incomplete",
                    original_failure=failure_record("explicit-cleanup", error),
                )
        try:
            artifacts.put(
                _RECONCILIATION_REPORT,
                json.dumps(report, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError) as error:
            report.update(
                status="incomplete",
                publication_failure=failure_record("publish-reconciliation", error),
            )
        return report

    def _checkpoint_resources(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
        outcomes: list[dict[str, object]],
    ) -> None:
        """Preserve remote outcomes before a distinct local cleanup can fail."""
        checkpoint = {
            "schema": _RECONCILIATION_SCHEMA,
            "operation": self.operation,
            "phase": "owned-resources-observed",
            "local_cleanup_started": False,
            "original_run": str(self.directory),
            "resources": outcomes,
            "original_contexts": _original_contexts(self.directory, contexts),
        }
        try:
            artifacts.put(
                _RECONCILIATION_CHECKPOINT,
                json.dumps(checkpoint, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError) as error:
            self.publication_failures.append(
                failure_record("publish-resource-reconciliation", error),
            )

    def reconcile(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
    ) -> dict[str, object]:
        """Settle saved children, inspect or settle the namespace, then publish."""
        outcomes = self._resources(contexts, artifacts)
        self._checkpoint_resources(contexts, artifacts, outcomes)
        self._workspaces(contexts, artifacts, outcomes)
        self._local_namespace(contexts[0][1], artifacts, outcomes)
        return self._report(artifacts, outcomes)


def _recovery_deadline(
    seconds: float | None, *, operation: str, boundary: dict[str, object]
) -> RecoveryDeadline | None:
    if seconds is None:
        return None
    if (
        operation != "cleanup"
        or boundary["target_kind"] != "ssh"
        or isinstance(seconds, bool)
        or not 0 < seconds <= MAX_RECOVERY_TIMEOUT_SECONDS
    ):
        message = (
            "Expected a positive finite SSH cleanup recovery timeout up to "
            f"{MAX_RECOVERY_TIMEOUT_SECONDS} seconds"
        )
        raise NativeError(message)
    return RecoveryDeadline(SystemClock().now() + seconds)


def _require_interrupted_origin(outer: dict[str, object]) -> None:
    if outer.get("cleanup_complete") is True or outer.get("status") not in (
        "running",
        "interrupted",
        "failed",
        "incomplete",
    ):
        message = "Recovery timeout requires an unsettled interrupted SSH run"
        raise NativeError(message)


def reconcile_run(  # noqa: PLR0913 - Preserve the public recovery API.
    directory: Path,
    *,
    operation: str,
    transport: Transport,
    target: str,
    authorized_target: str | None,
    host_root: str,
    authorized_root: str | None,
    enabled: bool,
    parent_transport: Transport | None = None,
    output_root: Path | None = None,
    recovery_timeout_seconds: float | None = None,
) -> dict[str, object]:
    """Reconcile saved resources with fresh exact target/root permission.

    Original reports and context remain immutable. A separate private operation
    directory records collection or cleanup. No creation, lease renewal, input,
    execution, retry, or success promotion is performed.
    A supplied recovery timeout is shared across the entire unsettled SSH cleanup
    without changing saved timing or checking unrelated diagnostic history.
    """
    if operation not in ("collect", "cleanup"):
        message = "Explicit collect or cleanup operation required"
        raise NativeError(message)
    if not enabled or target != authorized_target or host_root != authorized_root:
        message = "Fresh exact target/resource authorization required"
        raise NativeError(message)
    if os.environ.get("PYTEST_XDIST_WORKER"):
        message = "Foreground reconciliation refuses parallel workers"
        raise NativeError(message)
    boundary = _target_boundary(transport, target)
    deadline = _recovery_deadline(
        seconds=recovery_timeout_seconds, operation=operation, boundary=boundary
    )
    if not directory.is_dir():
        directory = directory.parent
    with ExitStack() as stack:
        contexts = [(path, _lock_context(stack, path)) for path in _contexts(directory)]
        for _path, context in contexts:
            _saved_boundary(context, boundary, host_root)
        outer = contexts[0][1]
        if deadline is not None:
            _require_interrupted_origin(outer)
        namespace = _saved_namespace(outer, boundary, host_root)
        if (
            parent_transport is not None
            and _target_boundary(parent_transport, target) != boundary
        ):
            message = "Parent target boundary differs from fresh authority"
            raise NativeError(message)
        history_root = _history_root(outer, directory)
        recovery = _Recovery(
            directory=directory,
            operation=operation,
            transport=transport,
            parent_transport=parent_transport,
            boundary=boundary,
            namespace=namespace,
            deadline=deadline,
        )
        with _publication(
            history_root if output_root is None else output_root,
            operation=operation,
            fallback=directory,
            failures=recovery.publication_failures,
        ) as artifacts:
            recovery.publish_owner(contexts, artifacts)
            if deadline is None and isinstance(artifacts, Artifacts):
                workflow_retention(
                    artifacts=artifacts,
                    project_root=Path.cwd(),
                    environment=os.environ,
                    request=transport.request,
                    target=target,
                    target_kind=text(boundary["target_kind"]),
                    host_root=host_root,
                )
            result = recovery.reconcile(contexts, artifacts)
            recovery.publish_settlement(artifacts, result)
    if (
        deadline is None
        and isinstance(artifacts, Artifacts)
        and not recovery.publication_failures
    ):
        workflow_retention(
            artifacts=artifacts,
            project_root=Path.cwd(),
            environment=os.environ,
            request=transport.request,
            target=target,
            target_kind=text(boundary["target_kind"]),
            host_root=host_root,
        )
    return result


def _staging_reconciled(directory: Path, contexts: list[dict[str, object]]) -> bool:
    """Admit original explicit cleanup proof without rewriting interrupted context."""
    history = _history_root(contexts[0], directory)
    if not history.exists():
        return False
    entries = list(history.iterdir())
    if len(entries) > _MAX_CONTEXTS:
        msg = "Staging reconciliation inventory exceeds its bound"
        raise NativeError(msg)
    for entry in entries:
        owner_path = entry / _RECONCILIATION_OWNER
        if entry.is_symlink() or not entry.is_dir() or not owner_path.exists():
            continue
        owner = record(json.loads(read_private_artifact(owner_path)))
        if owner.get("original_run") != str(directory):
            continue
        operation = reconciliation_operation(entry)
        if (
            operation is not None
            and operation.original == directory
            and operation.operation == "cleanup"
            and operation.completed
        ):
            return True
    return False


def _staging_settled(context: dict[str, object]) -> bool:
    ended = context.get("ended_utc")
    return (
        context.get("cleanup_complete") is True
        and context.get("status")
        in ("passed", "failed", "blocked", "visual review pending")
        and not isinstance(ended, bool)
        and isinstance(ended, (int, float))
        and math.isfinite(ended)
    )


def preview_settled_staging(directory: Path) -> dict[str, object]:
    """Read original staging ownership and settlement without locks or target I/O.

    Interrupted or incomplete runs require explicit cleanup from that original
    run before a sweep can consider any of their staging.
    """
    contexts: list[dict[str, object]] = []
    for path in _contexts(directory):
        retention_registration(path.parent)
        context = record(json.loads(read_private_artifact(path)))
        if (
            context.get("schema") != _CONTEXT_SCHEMA
            or context.get("manifest_version") != MANIFEST_VERSION
        ):
            msg = "Unsupported saved staging context"
            raise NativeError(msg)
        contexts.append(context)
    settled = all(_staging_settled(context) for context in contexts)
    settled = settled or _staging_reconciled(directory, contexts)
    return {
        "directory": str(directory),
        "status": "eligible" if settled else "deferred",
        "reason": None if settled else "explicit-cleanup-from-run-required",
        "resources": [
            {
                "development_snapshot": record(context["development"]).get("snapshot")
                if context.get("development") is not None
                else None,
                "development_workspace": record(context["development_workspace"]).get(
                    "path"
                )
                if context.get("development_workspace") is not None
                else None,
                "owned_request_count": len(
                    sequence(context.get("retention_originals", []))
                ),
                "owned_cases": [
                    {
                        key: record(original).get(key)
                        for key in ("case_id", "target_kind", "target", "host_root")
                    }
                    for original in sequence(context.get("retention_originals", []))
                ],
            }
            for context in contexts
        ],
    }


@dataclass(frozen=True)
class StagingTarget:
    """Fresh target inputs for one sweep, never replayed authorization grants."""

    transport: Transport
    target: str
    host_root: str


_SETTLED_STAGING_OUTCOMES = ("retired", "absent", "cleaned", "already-settled")


def _sweep_staging_request(
    coordinator: Coordinator,
    context: dict[str, object],
    owner: dict[str, object],
    original_run: Path,
    artifacts: Artifacts,
) -> dict[str, object]:
    original = [
        record(item)
        for item in sequence(context.get("retention_originals", []))
        if record(item).get("case_id") == owner.get("case_id")
    ]
    if len(original) != 1:
        msg = "Original settled resource authority is unavailable"
        raise NativeError(msg)
    coordinator.original_retention = original[0]
    if isinstance(context.get("retention_snapshot"), dict):
        coordinator.original_retention_upload = {
            "request": owner,
            "snapshot": context["retention_snapshot"],
        }
    case = _resource_case(owner)
    coordinator.preflight = {"root_pin": original[0]["root_pin"]}
    action = "image_retire_settled"
    bindings = coordinator.base(action, case)
    settlement = {
        "schema": 1,
        "cleanup_complete": True,
        "status": context.get("status")
        if context.get("cleanup_complete") is True
        and context.get("status")
        in ("passed", "failed", "blocked", "visual review pending")
        else "reconciled",
        "ended_utc": context.get("ended_utc"),
        **{
            key: bindings[key]
            for key in (
                "case_id",
                "token",
                "pin",
                "root_pin",
                "image",
                "build_id",
                "target_kind",
                "target",
                "host_root",
            )
        },
    }
    result = coordinator.call(
        action,
        coordinator.clock.now() + coordinator.config.budgets.cleanup,
        case,
        startup_resolved=True,
        staging_settlement=settlement,
        staging_intent={
            "schema": 1,
            "operation": artifacts.path.name,
            "directory": str(artifacts.path),
            "original_run": str(original_run),
        },
        retention_parent_roots=context.get("retention_parent_roots", []),
    )
    return {
        "status": "absent"
        if result.get("already_absent") is True
        else "retired"
        if result.get("removed") is True
        else "deferred",
        "observation": result,
    }


def sweep_settled_staging(
    directory: Path,
    *,
    target: StagingTarget,
    references: ReferenceScanner,
    output_root: Path,
) -> dict[str, object]:
    """Retire settled original staging only, never stop or revoke a consumer.

    The caller supplies fresh exact target/root authority. Existing original
    foreground locks and kernel/container/snapshot guards are reused. Required
    durable intent precedes deletion and observed outcomes follow. This does
    not call recovery cleanup, resume tests or run diagnostic retention.
    """
    preview = preview_settled_staging(directory)
    if preview["status"] != "eligible":
        return preview
    boundary = _target_boundary(target.transport, target.target)
    with ExitStack() as stack:
        contexts = [(path, _lock_context(stack, path)) for path in _contexts(directory)]
        for _path, context in contexts:
            _saved_boundary(context, boundary, target.host_root)
        # Re-read settlement under every original foreground lock.
        if preview_settled_staging(directory)["status"] != "eligible":
            msg = "Staging settlement changed before sweep"
            raise NativeError(msg)
        namespace = _saved_namespace(contexts[0][1], boundary, target.host_root)
        local_paths = [
            _workspace_path(context)[0]
            for _path, context in contexts
            if "development_workspace" in context
        ]
        protected = references.protected(local_paths)
        if protected:
            return {
                "directory": str(directory),
                "status": "deferred",
                "reason": "actual-or-unknown-use",
                "protected": list(protected.values()),
            }
        with Artifacts(output_root, uuid.uuid4().hex) as artifacts:
            artifacts.put(
                "staging-retirement-intent.json",
                json.dumps(
                    {
                        "schema": 1,
                        "original_run": str(directory),
                        "contexts": [
                            {"path": str(path), "context": context}
                            for path, context in contexts
                        ],
                    },
                    sort_keys=True,
                ).encode()
                + b"\n",
            )
            outcomes: list[dict[str, object]] = []
            for path, context in reversed(contexts):
                for role, value in record(context.get("owned_requests", {})).items():
                    try:
                        owner = record(value)
                        config = _saved_configuration(
                            owner, context, boundary, namespace
                        )
                        coordinator = Coordinator(
                            config,
                            target.transport,
                            SystemClock(),
                            artifacts,
                            uuid.uuid4().hex,
                        )
                        coordinator.phase = "settled-staging:cleanup"
                        outcome = _sweep_staging_request(
                            coordinator, context, owner, directory, artifacts
                        )
                    except (NativeError, OSError, ValueError) as error:
                        outcome = {
                            "status": "deferred",
                            "failure": failure_record("settled-staging", error),
                        }
                    outcomes.append({"context": str(path), "role": role, **outcome})
                if "development_workspace" in context:
                    if references.protected([_workspace_path(context)[0]]):
                        outcomes.append(
                            {
                                "context": str(path),
                                "status": "deferred",
                                "reason": "actual-or-unknown-local-use",
                            }
                        )
                    else:
                        outcomes.append(
                            _workspace_resource(
                                context,
                                operation="cleanup",
                                artifacts=artifacts,
                                safe=all(
                                    row.get("status") in _SETTLED_STAGING_OUTCOMES
                                    for row in outcomes
                                ),
                            )
                        )
            result: dict[str, object] = {
                "schema": 1,
                "directory": str(directory),
                "status": "complete"
                if all(
                    row.get("status") in _SETTLED_STAGING_OUTCOMES for row in outcomes
                )
                else "deferred",
                "resources": outcomes,
                "artifact_directory": str(artifacts.path),
            }
            artifacts.put(
                "staging-retirement-outcome.json",
                json.dumps(result, sort_keys=True).encode() + b"\n",
            )
            return result
