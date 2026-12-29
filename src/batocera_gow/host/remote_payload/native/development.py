"""Development upload and settled staging retirement with original non-use proof."""

import fcntl
import math
import os
import re
import stat
from pathlib import Path

from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.development.remote import SnapshotUpload
from batocera_gow.host.remote_payload.native import images, session, system
from batocera_gow.host.remote_payload.native.context import TargetContext
from batocera_gow.host.remote_payload.native.image_receiver import stream_receipt
from batocera_gow.host.remote_payload.native.namespace import LocalNamespace
from batocera_gow.host.remote_payload.native.retention import (
    bindings as retention_bindings,
)
from batocera_gow.host.remote_payload.native.retention import (
    history as retention_history,
)
from batocera_gow.host.remote_payload.native.retention import (
    observer as retention_observer,
)
from batocera_gow.host.remote_payload.native.retention import (
    references as retention_references,
)
from batocera_gow.host.remote_payload.native.state import OwnedState


def image_development_begin(
    context: TargetContext, state: OwnedState
) -> dict[str, object]:
    """Allocate the requested snapshot under this checked original state."""
    return SnapshotUpload(state.path, text(context.request.get("snapshot_id"))).begin()


def image_development_put(
    context: TargetContext, state: OwnedState
) -> dict[str, object]:
    """Write only declared files into the owned unfinished snapshot."""
    files = [record(value) for value in sequence(context.request.get("files"))]
    return SnapshotUpload(state.path, text(context.request.get("snapshot_id"))).put(
        files
    )


def image_development_freeze(
    context: TargetContext, state: OwnedState
) -> dict[str, object]:
    """Freeze declared files and retain the original directory identity."""
    names = [text(value) for value in sequence(context.request.get("files"))]
    upload = SnapshotUpload(state.path, text(context.request.get("snapshot_id")))
    result = upload.freeze(names)
    descriptor = open_directory(upload.path)
    try:
        result["retention_snapshot"] = {
            "snapshot": upload.identifier,
            "pin": identity(os.fstat(descriptor)),
        }
    finally:
        os.close(descriptor)
    return result


def image_development_retire(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Retire only the original snapshot after repeated complete non-use proof."""
    upload = SnapshotUpload(state.path, text(context.request.get("snapshot_id")))
    saved = upload.checked()
    descriptor = open_directory(upload.path)
    try:
        original = identity(os.fstat(descriptor))
    finally:
        os.close(descriptor)
    if saved.get("directory") != original[:2]:
        message = "Original development snapshot changed before retirement"
        raise NativeError(message)
    historical = context.request.get("retention_snapshot")
    if historical is not None and historical != {
        "snapshot": upload.identifier,
        "pin": original,
    }:
        message = "Original development snapshot retirement pin differs"
        raise NativeError(message)

    def check_nonuse() -> None:
        retention_references.require_snapshot_unused(
            context=context,
            state=state,
            allocation=pin,
            upload=upload,
            original=original,
        )

    return upload.retire(context.inspect_all(), check_nonuse=check_nonuse)


def image_remove_state(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Read the pinned receipt or remove state after independent non-use checks."""
    if "receipt_only" in context.request:
        if context.request["receipt_only"] is not True:
            message = "Invalid image stream receipt request"
            raise NativeError(message)
        return stream_receipt(state=state, pin=pin, image=context.request.get("image"))
    if (
        str(context.request.get("canonical_id", "")).startswith("system/")
        and system.system_identity(context, state) is not None
    ):
        message = "Original system container still uses owned state"
        raise NativeError(message)
    require_unentered = "require_unentered" in context.request
    if require_unentered and context.request["require_unentered"] is not True:
        message = "Invalid unentered image stream cleanup request"
        raise NativeError(message)
    home = state.checked(pin)
    try:
        # A receiver that has not entered must acquire this same lock
        # and publish its entry before Docker can consume any bytes.
        fcntl.flock(home, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt = stream_receipt(
            state=state, pin=pin, image=context.request.get("image")
        )
        if receipt.get("entered") is not False and (
            require_unentered or receipt.get("settled") is not True
        ):
            message = "Remote image load settlement is unresolved; retain owned state"
            raise NativeError(message)
        session.require_unused_state(
            context=context, state=state, snapshot=images.image_snapshot(context)
        )
        state.remove(pin)
    finally:
        os.close(home)
    return {"removed": True}


def already_absent_image_state(
    context: TargetContext,
    state: OwnedState,
    pin: dict[str, object],
) -> dict[str, object]:
    """Observe repeated cleanup only under the matching original capability."""
    observation, machine = retention_history.original_retention_observation(
        context, state
    )

    def require_absent() -> None:
        if context.request.get("target_kind") == "local":
            descriptor = LocalNamespace(context.request).checked()
            os.close(descriptor)
        for path, key in ((state.root, "root"), (state.path.parent, "parent")):
            expected = retention_bindings.retention_pin(pin.get(key), stat.S_IFDIR)
            descriptor = open_directory(path)
            try:
                if identity(os.fstat(descriptor)) != expected:
                    message = "Original absent-state directory binding differs"
                    raise NativeError(message)
                if key == "parent":
                    try:
                        os.stat(
                            path=state.run_id, dir_fd=descriptor, follow_symlinks=False
                        )
                    except FileNotFoundError:
                        pass
                    else:
                        message = (
                            "Original state is present during absence reconciliation"
                        )
                        raise NativeError(message)
            finally:
                os.close(descriptor)

    require_absent()
    request = context.request
    socket = context.socket
    try:
        # Borrow the historical envelope only for the same read-only
        # implementation. The current deadline and external observers stay
        # unchanged; no new allocation, permission or lease is reconstructed.
        context.request = {
            **observation,
            "action": "retention_inspect",
            "run_id": state.run_id,
            "target_identity": machine,
        }
        observed = retention_observer.inspect_retention(context, state_only=True)
    finally:
        context.request = request
        context.socket = socket
    context.system_operations.append(
        {
            "operation": "retention_inspect",
            "state_only": True,
            "settled_staging": False,
            "result": observed,
        }
    )
    if observed.get("complete") is not True or observed.get("protected") != []:
        message = "Original absent state still has protected or unknown resource use"
        raise NativeError(message)
    require_absent()
    return {"removed": True, "already_absent": True, "non_use_verified": True}


def _settled_staging_contract(context: TargetContext) -> None:
    settlement = record(context.request.get("staging_settlement"))
    intent = record(context.request.get("staging_intent"))
    fields = (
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
    if (
        settlement.get("schema") != 1
        or settlement.get("cleanup_complete") is not True
        or settlement.get("status")
        not in (
            "passed",
            "failed",
            "blocked",
            "visual review pending",
            "reconciled",
        )
        or any(settlement.get(field) != context.request.get(field) for field in fields)
        or intent.get("schema") != 1
        or re.fullmatch(r"[a-f0-9]{32}", text(intent.get("operation"))) is None
        or not Path(text(intent.get("directory"))).is_absolute()
        or not Path(text(intent.get("original_run"))).is_absolute()
    ):
        message = (
            "Settled staging requires original terminal ownership and durable intent"
        )
        raise NativeError(message)
    if settlement["status"] != "reconciled":
        ended = settlement.get("ended_utc")
        if (
            not isinstance(ended, (int, float))
            or isinstance(ended, bool)
            or not math.isfinite(ended)
            or ended <= 0
        ):
            message = "Settled staging completion time is unavailable"
            raise NativeError(message)


def _settled_staging_nonuse(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Inspect full original resource use, targeting only owned structure."""
    session.require_revoked_lease(state, pin)
    request, socket = context.request, context.socket
    try:
        original = record(request.get("retention_original"))
        machine = original.get("retention_target_identity")
        if machine is None:
            machine = original.get("target_identity")
        context.request = {
            **request,
            "action": "retention_inspect",
            "local_root": original.get("local_root"),
            "target_identity": machine,
        }
        observation, machine = retention_history.original_retention_observation(
            context, state
        )
        context.request = {
            **observation,
            "action": "retention_inspect",
            "run_id": state.run_id,
            "target_identity": machine,
            "retention_parent_roots": [
                *sequence(observation.get("retention_parent_roots", [])),
                *sequence(request.get("retention_parent_roots", [])),
            ],
        }
        observed = retention_observer.inspect_retention(context, settled_staging=True)
    finally:
        context.request, context.socket = request, socket
    context.system_operations.append(
        {
            "operation": "retention_inspect",
            "state_only": False,
            "settled_staging": True,
            "result": observed,
        }
    )
    if observed.get("complete") is not True or sequence(observed.get("protected")):
        message = "Settled staging still has actual users or incomplete visibility"
        raise NativeError(message)
    session.require_revoked_lease(state, pin)
    return {
        **record(observed.get("structural_presence")),
        "development_snapshot": observation.get("development_snapshot"),
        "retention_snapshot": observation.get("retention_snapshot"),
    }


def retire_settled_staging(context: TargetContext) -> dict[str, object]:
    """Sweep one settled original state without stop, lease revoke or adoption."""
    _settled_staging_contract(context)
    state = context.state()
    pin = record(context.request.get("pin"))
    if context.request.get("target_kind") == "local" and state.root.exists():
        descriptor = LocalNamespace(context.request).checked()
        os.close(descriptor)
    try:
        descriptor = state.checked(pin)
    except FileNotFoundError:
        return already_absent_image_state(context=context, state=state, pin=pin)
    os.close(descriptor)
    structural = _settled_staging_nonuse(context=context, state=state, pin=pin)
    snapshot_retired = False
    if structural.get("snapshot") is True:
        identifier = text(structural.get("development_snapshot"))
        upload = SnapshotUpload(state.path, identifier)
        if upload.checked().get("frozen") is not True:
            message = "Only an original frozen snapshot can be swept"
            raise NativeError(message)
        context.request["snapshot_id"] = identifier
        context.request["retention_snapshot"] = structural["retention_snapshot"]
        image_development_retire(context=context, state=state, pin=pin)
        snapshot_retired = True
    _settled_staging_nonuse(context=context, state=state, pin=pin)
    result = image_remove_state(context=context, state=state, pin=pin)
    return {
        **result,
        "non_use_verified": True,
        "snapshot_retired": snapshot_retired,
    }
