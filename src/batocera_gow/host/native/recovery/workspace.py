"""Original development workspace admission, non-use proof and retirement."""

import json
import os
import re
import stat
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.build.inputs import PRESERVED_PATHS, read_input
from batocera_gow.host.common import docker_command
from batocera_gow.host.development.consumers import local_bind_consumers
from batocera_gow.host.development.remote import bind_sources
from batocera_gow.host.development.snapshot import (
    MARKER,
    RUNTIME_ROOT,
    DevelopmentSnapshot,
)
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.retained import RetainedEvidence
from batocera_gow.host.native.transport.local import local_target_identity
from batocera_gow.host.native_request import RecoveryDeadline

_PRIVATE_DIRECTORY_MODE = 0o700


_PIN_FIELDS = 5


_MOUNT_FIELDS = 6


_MOUNT_BACKEND_FIELDS = 3


def _original_pin(value: object) -> list[int]:
    if (
        not isinstance(value, list)
        or len(value) != _PIN_FIELDS
        or any(type(part) is not int or part < 0 for part in value)
    ):
        message = "Original development filesystem pin is unresolved"
        raise NativeError(message)
    return [int(part) for part in value]


def workspace_path(context: dict[str, object]) -> tuple[Path, list[int]]:
    """Admit the original machine-bound workspace path and filesystem pin."""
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
            path=path,
            identifier=identifier,
            members=tuple(text(member) for member in members),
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
        re.sub(
            pattern=r"\\([0-7]{3})",
            repl=lambda match: chr(int(match[1], 8)),
            string=value,
        )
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
    _checked_snapshot(snapshot=snapshot, pin=pin, context=context)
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
    workspace, pin = workspace_path(context)
    saved = _snapshot_record(context, workspace)
    _workspace_permission(operation=operation, safe=safe)
    consumers = _workspace_nonuse(workspace=workspace, pin=pin, deadline=deadline)
    outcome.update(consumers=consumers, non_use_verified=True)
    with ExitStack() as stack:
        parent = open_directory(workspace.parent)
        stack.callback(os.close, parent)
        try:
            os.stat(path=workspace.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            outcome["present"] = False
            outcome.update(status="already-settled", cleanup_complete=True)
            return
        descriptor = _checked_directory(workspace, pin)
        stack.callback(os.close, descriptor)
        outcome["present"] = True
        if saved is not None and _snapshot_present(saved[0]):
            _checked_snapshot(snapshot=saved[0], pin=saved[1], context=context)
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
        _workspace_nonuse(workspace=workspace, pin=pin, deadline=deadline)
        observed = os.stat(path=workspace.name, dir_fd=parent, follow_symlinks=False)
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


def workspace_resource(
    context: dict[str, object],
    *,
    operation: str,
    artifacts: Artifacts | RetainedEvidence,
    safe: bool,
    deadline: RecoveryDeadline | None = None,
) -> dict[str, object]:
    """Reconcile the original workspace after child and evidence settlement."""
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
