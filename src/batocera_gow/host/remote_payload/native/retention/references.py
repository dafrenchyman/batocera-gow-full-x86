"""Original-resource references inspection without removal authority."""

import os
from pathlib import Path

from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
    text,
)
from batocera_gow.host.development.remote import (
    SnapshotUpload,
)
from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.mounts import parse_mountinfo
from batocera_gow.host.output.references import container_bind_sources
from batocera_gow.host.output.retention_matches import RetentionReferenceMatches
from batocera_gow.host.output.visibility import ReferenceVisibilityError
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.observations.startup import (
    MAX_PROCESS_ID,
)
from batocera_gow.host.remote_payload.native.retention import (
    inventory as retention_inventory,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
    retention_target_identity,
)


def retention_bind_uses(
    *,
    matches: RetentionReferenceMatches,
    containers: list[dict[str, object]],
    shared: tuple[str, str, Path, Path] | None,
    shared_container: object,
) -> None:
    """Inspect every declared bind, including stopped and missing-path rows."""
    for container in containers:
        identifier = text(container.get("Id"))
        sources = container_bind_sources(container)
        host = record(container.get("HostConfig"))
        configs = [record(value) for value in sequence(host.get("Mounts") or [])]
        for mount in configs:
            if mount.get("Type") == "bind":
                sources.append(text(mount.get("Source")))
        for source in sources:
            if not Path(source).is_absolute():
                message = "Incomplete original container bind visibility"
                raise NativeError(message)
            if (
                shared is not None
                and identifier == shared_container
                and Path(source) == shared[2]
            ):
                mounts = [record(value) for value in sequence(container["Mounts"])]
                binds = sequence(host.get("Binds") or [])
                if (
                    all(
                        mount.get("Destination") == str(shared[3])
                        for mount in mounts
                        if mount.get("Type") == "bind" and mount.get("Source") == source
                    )
                    and all(
                        text(bind).split(":")[1] == str(shared[3])
                        for bind in binds
                        if text(bind).split(":")[0] == source
                    )
                    and all(
                        mount.get("Target") == str(shared[3])
                        for mount in configs
                        if mount.get("Type") == "bind" and mount.get("Source") == source
                    )
                ):
                    continue
            matches.add(source, "container bind", broad=True)


def require_snapshot_unused(
    context: ObservationContext,
    *,
    state: OwnedState,
    allocation: dict[str, object],
    upload: SnapshotUpload,
    original: list[int],
) -> None:
    """Require actual snapshot-specific non-use without excluding its owner.

    The only candidate is the fixed original snapshot directory. Its parent
    state and ordinary verified Wolf root may remain, but any snapshot bind,
    mount alias, process reference, replacement or incomplete scan refuses.
    """
    try:
        home = state.checked(allocation)
        os.close(home)
        saved = upload.checked()
        descriptor = open_directory(upload.path)
        try:
            if (
                identity(os.fstat(descriptor)) != original
                or saved.get("directory") != original[:2]
            ):
                message = "Original development snapshot retirement identity changed"
                raise NativeError(message)
        finally:
            os.close(descriptor)
        machine = retention_target_identity()
        containers = context.inspect_all()
        selected = context.request.get("wolf_container")
        wolves = [
            container
            for container in containers
            if isinstance(selected, str)
            and (
                container.get("Id") == selected
                or container.get("Name") == "/" + selected
            )
            and any(
                record(mount).get("Type") == "bind"
                and record(mount).get("Source") == str(state.root)
                and record(mount).get("Destination")
                == context.request.get("local_root")
                for mount in sequence(container.get("Mounts"))
            )
        ]
        if len(wolves) > 1:
            message = "Shared snapshot root binding is ambiguous"
            raise NativeError(message)
        shared_id = text(wolves[0].get("Id")) if wolves else None
        resources: dict[str, object] = {
            "shared_container": shared_id,
            "lobbies": [],
        }
        shared = (
            retention_shared(
                context=context, state=state, resources=resources, containers=containers
            )
            if shared_id is not None
            else None
        )
        matches = RetentionReferenceMatches(
            root=state.root,
            candidates=[upload.path],
            inodes={(original[0], original[1]): upload.path},
            shared=shared,
        )
        retention_bind_uses(
            matches=matches,
            containers=containers,
            shared=shared,
            shared_container=shared_id,
        )
        scan_local(matches, Path("/proc"), Path("/sys"))
        if matches.protected:
            message = "Development snapshot has resource consumers: " + "; ".join(
                sorted(set(matches.protected.values()))
            )
            raise NativeError(message)
        fresh = context.inspect_all()
        if any(
            retention_inventory.inventory_difference(containers, fresh).values()
        ) or (
            shared_id is not None
            and retention_shared(
                context=context, state=state, resources=resources, containers=fresh
            )
            != shared
        ):
            message = "Development snapshot resource visibility changed"
            raise NativeError(message)
        if retention_target_identity() != machine:
            message = "Development snapshot target identity changed"
            raise NativeError(message)
        home = state.checked(allocation)
        os.close(home)
        saved = upload.checked()
        descriptor = open_directory(upload.path)
        try:
            if (
                identity(os.fstat(descriptor)) != original
                or saved.get("directory") != original[:2]
            ):
                message = (
                    "Original development snapshot changed during non-use observation"
                )
                raise NativeError(message)
        finally:
            os.close(descriptor)
    except (ReferenceVisibilityError, OSError, ValueError) as error:
        message = "Development snapshot non-use visibility is incomplete"
        raise NativeError(message) from error


def retention_shared(
    context: ObservationContext,
    state: OwnedState,
    resources: dict[str, object],
    containers: list[dict[str, object]],
) -> tuple[str, str, Path, Path] | None:
    """Prove the actual original Wolf bind using its current process root."""
    local = Path(text(context.request.get("local_root")))
    if not local.is_absolute() or ".." in local.parts:
        message = "Invalid original shared local root"
        raise NativeError(message)
    shared = resources.get("shared_container")
    if shared is None:
        if local != state.root or sequence(resources["lobbies"]):
            message = "Original shared-root binding is unavailable"
            raise NativeError(message)
        return None
    matches = [container for container in containers if container.get("Id") == shared]
    if len(matches) != 1:
        message = "Original shared container is unavailable"
        raise NativeError(message)
    container = matches[0]
    mappings = [record(value) for value in sequence(container.get("Mounts"))]
    wanted = [
        mount
        for mount in mappings
        if mount.get("Type") == "bind"
        and mount.get("Destination") == str(local)
        and mount.get("Source") == str(state.root)
        and mount.get("RW") is True
    ]
    status = record(container.get("State"))
    pid = status.get("Pid")
    if (
        len(wanted) != 1
        or status.get("Running") is not True
        or type(pid) is not int
        or not 0 < pid <= MAX_PROCESS_ID
    ):
        message = "Original shared-root process binding is unavailable"
        raise NativeError(message)
    process = Path("/proc") / str(pid)
    process_info = (process / "root").stat()
    namespace = str((process / "ns/mnt").readlink())
    process_root = f"{process_info.st_dev}:{process_info.st_ino}"
    descriptor = open_directory(state.root)
    try:
        root = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if identity((process / "root" / local.relative_to("/")).stat()) != identity(root):
        message = "Original shared-root backing differs"
        raise NativeError(message)
    host_rows = parse_mountinfo(
        Path("/proc/self/mountinfo").read_text(encoding="utf-8")
    )
    covering = [row for row in host_rows if state.root.is_relative_to(row[2])]
    if not covering:
        message = "Original shared-root mount provenance is unavailable"
        raise NativeError(message)
    device, backing, point, _options = max(
        covering, key=lambda row: len(Path(row[2]).parts)
    )
    backing_root = Path(backing) / state.root.relative_to(point)
    rows = parse_mountinfo((process / "mountinfo").read_text(encoding="utf-8"))
    exact = [
        row
        for row in rows
        if row[0] == device and Path(row[1]) == backing_root and Path(row[2]) == local
    ]
    if len(exact) != 1:
        message = "Original shared-root mount provenance differs"
        raise NativeError(message)
    # Extra aliases of this same root are consumers, not the ordinary Wolf
    # root exposure. Do not let the namespace exemption conceal them.
    if any(
        row[0] == device and Path(row[1]) == backing_root and Path(row[2]) != local
        for row in rows
    ):
        message = "Original shared root has another live mount alias"
        raise NativeError(message)
    return namespace, process_root, state.root, local


def require_stable_retention_inventory(
    context: ObservationContext,
    *,
    state: OwnedState,
    resources: dict[str, object],
    containers: list[dict[str, object]],
    shared: tuple[str, str, Path, Path] | None,
) -> None:
    """Refuse any strict mismatch and retain only private comparison facts."""
    fresh = context.inspect_all()
    difference = retention_inventory.inventory_difference(containers, fresh)
    rows_changed = any(
        difference[field] for field in ("missing", "added", "changed", "order_changed")
    )
    fields = []
    try:
        fresh_shared = retention_shared(
            context=context, state=state, resources=resources, containers=fresh
        )
    except (NativeError, OSError, ValueError):
        if not rows_changed:
            raise
        # A failed diagnostic probe cannot replace the original refusal.
        status = "unavailable"
    else:
        if shared is None or fresh_shared is None:
            fields = ["presence"] if shared != fresh_shared else []
        else:
            names = ("mount_namespace", "process_root", "source", "destination")
            fields = [
                field
                for field, old, new in zip(names, shared, fresh_shared, strict=True)
                if old != new
            ]
        status = "changed" if fields else "unchanged"
    if rows_changed or status == "changed":
        context.system_operations.append(
            {
                "operation": "retention_inventory_comparison",
                **difference,
                "shared_binding": {"status": status, "fields": fields},
            }
        )
        message = "Retention resource inventory changed during observation"
        raise NativeError(message)
