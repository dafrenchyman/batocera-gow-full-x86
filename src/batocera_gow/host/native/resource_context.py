"""Original retention authority and current authorized diagnostic retention."""

import os

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.retention.workflow import workflow_retention
from batocera_gow.host.native.run_state import CoordinationState

_MAX_RETENTION_RESOURCES = 1024


def original_retention_request(
    coordinator: CoordinationState,
    case: NativeCase,
    request: dict[str, object],
) -> dict[str, object] | None:
    """Carry original saved authority, never a freshly relabeled observation."""
    original = coordinator.original_retention
    if original is None and coordinator.context is not None:
        matches = [
            record(value)
            for value in sequence(
                coordinator.context.state.get("retention_originals", [])
            )
            if record(value).get("case_id") == case.case_id
        ]
        if len(matches) > 1:
            message = "Original resource authority is ambiguous"
            raise NativeError(message)
        original = matches[0] if matches else None
    if original is None or not isinstance(original.get("target_identity"), dict):
        return None
    keys = (
        "case_id",
        "token",
        "pin",
        "root_pin",
        "image",
        "build_id",
        "host_root",
        "target_kind",
        "target",
    )
    if any(original.get(key) != request.get(key) for key in keys):
        message = "Original resource authority differs from its saved request"
        raise NativeError(message)
    return original


def retention_upload_request(
    coordinator: CoordinationState, case: NativeCase
) -> dict[str, object] | None:
    """Keep allocation and completed-upload facts as distinct original epochs."""
    if coordinator.original_retention_upload is not None:
        return coordinator.original_retention_upload
    if coordinator.context is None:
        return None
    snapshot = coordinator.context.state.get("retention_snapshot")
    if not isinstance(snapshot, dict):
        return None
    owners = [
        record(value)
        for value in record(coordinator.context.state.get("owned_requests")).values()
        if record(value).get("case_id") == case.case_id
    ]
    if len(owners) > 1:
        message = "Original upload authority is ambiguous"
        raise NativeError(message)
    return {"request": owners[0], "snapshot": snapshot} if owners else None


def remember_retention_resources(
    coordinator: CoordinationState, case: NativeCase
) -> None:
    """Commit bounded original pins before mutable resource claims disappear."""
    if coordinator.context is None or not case.pin:
        return
    originals = sequence(coordinator.context.state.get("retention_originals", []))
    if len(originals) >= _MAX_RETENTION_RESOURCES:
        message = "Original retention resource inventory exceeds its bound"
        raise NativeError(message)
    original = coordinator.base("retention_inspect", case)
    original["retention_snapshot"] = coordinator.retention_snapshot
    original["target_identity"] = coordinator.preflight.get(
        "retention_target_identity",
        original.get("target_identity"),
    )
    shared = coordinator.preflight.get("wolf_id")
    if not shared:
        original["local_root"] = original["host_root"]
    original["retention_resources"] = {
        "containers": [case.container_id] if case.container_id else [],
        "lobbies": [case.lobby_id] if case.lobby_id else [],
        "development_snapshot": coordinator.config.development_snapshot,
        "shared_container": shared,
    }
    previous = next(
        (
            record(value)
            for value in originals
            if record(value).get("case_id") == case.case_id
        ),
        None,
    )
    if previous is not None:
        for key in (
            "case_id",
            "token",
            "pin",
            "root_pin",
            "image",
            "build_id",
            "host_root",
            "target_identity",
        ):
            if previous.get(key) != original.get(key):
                message = "Original retention resource identity changed"
                raise NativeError(message)
        resources = record(original["retention_resources"])
        old_resources = record(previous.get("retention_resources"))
        for key in ("containers", "lobbies"):
            resources[key] = sorted(
                {
                    text(value)
                    for value in (
                        *sequence(old_resources.get(key)),
                        *sequence(resources[key]),
                    )
                }
            )
        originals = [
            value for value in originals if record(value).get("case_id") != case.case_id
        ]
    originals.append(original)
    coordinator.context.state["retention_originals"] = originals
    coordinator.context.commit()


def retention_pass(coordinator: CoordinationState) -> list[dict[str, object]]:
    """Reconcile owned diagnostics only within this current authorized target."""
    if not isinstance(coordinator.artifacts, Artifacts):
        message = "Retention requires the actual private artifact owner"
        raise NativeError(message)
    return workflow_retention(
        artifacts=coordinator.artifacts,
        project_root=coordinator.config.project_root,
        environment=os.environ,
        request=coordinator.transport.request,
        target=coordinator.config.target,
        target_kind=coordinator.config.target_kind,
        host_root=coordinator.config.host_root,
    )
