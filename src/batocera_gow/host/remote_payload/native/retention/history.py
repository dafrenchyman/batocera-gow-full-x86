"""Original-resource history inspection without removal authority."""

import os
import re
import stat
from pathlib import Path

from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.retention import (
    bindings as retention_bindings,
)
from batocera_gow.host.remote_payload.native.retention.bindings import (
    MAX_DEVELOPMENT_MOUNTS,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
)


def _retention_upload_mounts(
    state: OwnedState,
    original: dict[str, object],
    owner: dict[str, object],
    snapshot: dict[str, object],
    resources: dict[str, object],
) -> None:
    """Join the first uploaded mounts only to their original unbound allocation."""
    if (
        original.get("development_snapshot") is not None
        or original.get("development_mounts") not in (None, [])
        or original.get("retention_snapshot") not in (None, snapshot)
        or resources["development_snapshot"] is not None
    ):
        message = "Original uploaded snapshot identity cannot be replaced"
        raise NativeError(message)
    runtime = (
        state.path
        / ".native-control"
        / ("development-" + text(snapshot["snapshot"]))
        / "runtime"
    )
    mounts = sequence(owner.get("development_mounts"))
    if not mounts or len(mounts) > MAX_DEVELOPMENT_MOUNTS:
        message = "Original uploaded mount inventory is unavailable"
        raise NativeError(message)
    for mount in mounts:
        source = Path(text(record(mount).get("source")))
        if source.parent != runtime:
            message = "Original upload is outside its allocated state"
            raise NativeError(message)


def _retention_uploaded_observation(
    context: ObservationContext,
    *,
    state: OwnedState,
    original: dict[str, object],
    core: set[str],
) -> dict[str, object]:
    """Join an unchanged allocation with a separately saved original upload."""
    binding_fields = ("development_snapshot", "development_mounts")
    changed = any(
        original.get(key) != context.request.get(key) for key in binding_fields
    )
    value = context.request.get("retention_upload")
    if not changed and value is None:
        return original
    proof = record(value)
    if set(proof) != {"request", "snapshot"}:
        message = "Original uploaded lifecycle proof is unavailable"
        raise NativeError(message)
    owner = record(proof["request"])
    configuration = record(owner.get("configuration"))
    snapshot = record(proof["snapshot"])
    resources = record(original.get("retention_resources"))
    if set(resources) != {
        "containers",
        "lobbies",
        "development_snapshot",
        "shared_container",
    }:
        message = "Original allocation resource identities are incomplete"
        raise NativeError(message)
    readonly = context.request.get("action") == "retention_inspect"
    projected = {"target_identity"}
    if readonly and resources["shared_container"] is None:
        if context.request.get("local_root") != original.get(
            "local_root"
        ) or original.get("local_root") != str(state.root):
            message = "Original readonly root projection differs"
            raise NativeError(message)
        projected.add("local_root")
    public_identity = (
        None
        if readonly and context.request.get("target_kind") == "ssh"
        else context.request.get("target_identity")
    )
    immutable = ("canonical_id", "local_namespace", "execution_mode")
    configuration_fields = {
        "image",
        "build_id",
        "host_root",
        "uid",
        "gid",
        "target_kind",
        "target",
        "target_identity",
        "local_namespace",
        "local_root",
        "execution_mode",
        "development_snapshot",
        "development_mounts",
    }
    if (
        not core.issubset(owner)
        or any(owner[key] != original[key] for key in core)
        or any(owner.get(key) != original.get(key) for key in immutable)
        or not configuration_fields.issubset(configuration)
        or any(
            configuration[key] != owner.get(key)
            or (key not in projected and configuration[key] != context.request.get(key))
            for key in configuration_fields
        )
        or configuration["target_identity"] != public_identity
        or any(owner.get(key) != context.request.get(key) for key in binding_fields)
        or original.get("execution_mode") != "development"
        or set(snapshot) != {"snapshot", "pin"}
        or snapshot["snapshot"] != owner.get("development_snapshot")
        or re.fullmatch(r"[a-f0-9]{32}", text(snapshot.get("snapshot"))) is None
    ):
        message = "Original uploaded lifecycle bindings differ"
        raise NativeError(message)
    snapshot_pin = retention_bindings.retention_pin(snapshot["pin"], stat.S_IFDIR)
    if snapshot_pin[3] != os.geteuid():
        message = "Original uploaded snapshot ownership differs"
        raise NativeError(message)
    if changed:
        _retention_upload_mounts(
            state=state,
            original=original,
            owner=owner,
            snapshot=snapshot,
            resources=resources,
        )
    elif original.get("retention_snapshot") not in (
        None,
        snapshot,
    ):
        message = "Original uploaded snapshot receipt differs"
        raise NativeError(message)
    # This is a read-only join of two historical facts. Neither durable
    # record is relabeled, and no current filesystem stat supplies a pin.
    return {
        **original,
        "development_snapshot": owner["development_snapshot"],
        "development_mounts": owner["development_mounts"],
        "retention_snapshot": snapshot,
        "retention_resources": {
            **resources,
            "development_snapshot": snapshot["snapshot"],
        },
    }


def original_retention_observation(
    context: ObservationContext,
    state: OwnedState,
) -> tuple[dict[str, object], dict[str, object]]:
    """Validate the allocation and independent original lifecycle facts."""
    original = record(context.request.get("retention_original"))
    required = {
        "case_id",
        "token",
        "pin",
        "root_pin",
        "image",
        "build_id",
        "host_root",
        "uid",
        "gid",
        "target_kind",
        "target",
    }
    if (
        not required.issubset(original)
        or any(original[key] != context.request.get(key) for key in required)
        or any(
            original.get(key) != context.request.get(key)
            for key in ("canonical_id", "local_namespace", "execution_mode")
        )
    ):
        message = "Original retained resource capability differs"
        raise NativeError(message)
    observation = _retention_uploaded_observation(
        context=context, state=state, original=original, core=required
    )
    machine = original.get("retention_target_identity")
    if machine is None:
        machine = original.get("target_identity")
    if (
        not isinstance(machine, dict)
        or any(not isinstance(key, str) for key in machine)
        or set(machine) != {"machine_id"}
        or context.request.get("retention_target_identity") not in (None, machine)
    ):
        message = "Original retained target identity is unavailable"
        raise NativeError(message)
    return observation, record(machine)
