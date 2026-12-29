"""Adopt returned capabilities before fallible evidence publication."""

from dataclasses import replace

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.resource_context import remember_retention_resources
from batocera_gow.host.native.run_state import CoordinationState


def adopt_local_namespace(
    coordinator: CoordinationState, result: dict[str, object]
) -> None:
    """Keep original returned authority before fallible evidence publication."""
    namespace = record(result.get("local_namespace"))
    if (
        coordinator.config.target_kind != "local"
        or {**namespace, "pin": None} != coordinator.config.local_namespace
        or not isinstance(namespace.get("pin"), dict)
        or result.get("effective_identity") != {"uid": 0, "gid": 0}
    ):
        message = "Local allocation did not return its original root pin"
        raise NativeError(message)
    coordinator.config = replace(coordinator.config, local_namespace=namespace)
    if coordinator.context is not None:
        coordinator.context.state["local_namespace"] = namespace
        coordinator.context.state["local_effective_identity"] = result[
            "effective_identity"
        ]
        coordinator.context.state["configuration"] = coordinator.config.context_record()


def adopt_call_result(
    coordinator: CoordinationState,
    action: str,
    result: dict[str, object],
    case: NativeCase | None,
    registration: tuple[dict[str, object] | None, str],
) -> None:
    """Adopt returned capabilities before fallible local evidence publication."""
    owners, role = registration
    # Adopt returned capabilities before any fallible local publication.
    if action == "image_local_root_create":
        adopt_local_namespace(coordinator=coordinator, result=result)
    if action == "image_development_freeze" and isinstance(
        result.get("retention_snapshot"), dict
    ):
        coordinator.retention_snapshot = record(result["retention_snapshot"])
        if coordinator.context is not None:
            coordinator.context.state["retention_snapshot"] = (
                coordinator.retention_snapshot
            )
    if case is not None:
        if action in ("allocate", "image_allocate"):
            case.pin = record(result.get("pin"))
        if action == "image_system_create":
            case.container_id = text(result.get("container_id"))
        if action == "create":
            case.lobby_id = text(result.get("lobby_id"))
        remember_retention_resources(coordinator=coordinator, case=case)
        if owners is not None:
            owner = record(owners[role])
            owner.update(
                pin=case.pin,
                container_id=case.container_id,
                lobby_id=case.lobby_id,
            )
            owner["startup_resolved"] = case.startup_resolved
            owners[role] = owner
            if (
                action in ("remove_state", "image_remove_state")
                and result.get("removed") is True
            ):
                del owners[role]
