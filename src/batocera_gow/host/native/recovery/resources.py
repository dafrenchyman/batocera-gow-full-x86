"""Explicit collection and settlement of original native and parent resources."""

import json
from pathlib import Path

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.acquisition.collection import collect
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.contracts import Transport
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.retained import RetainedEvidence
from batocera_gow.host.native_request import RecoveryDeadline
from batocera_gow.host.qualification.parent_checks import ParentInputChecks
from batocera_gow.runtime.integration_cases import get_case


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


def parent_resource(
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
            launch=launch,
            runner=runner,
            operation=operation,
            transport=transport,
            deadline=deadline,
        )
        result["cleanup_complete"] = response.get("cleanup_complete") is True
        _retain_parent_response(artifacts, response)
        result.update(
            status=resource_status(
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


def resource_status(operation: str, *, complete: bool) -> str:
    """Describe collection separately from independently completed cleanup."""
    if operation == "collect":
        return "collected"
    return "cleaned" if complete else "incomplete"


def resource_preflight(
    coordinator: Coordinator,
    owner: dict[str, object],
) -> None:
    """Revalidate the saved shared-root pin through the fresh target."""
    config = coordinator.config
    protected = [str(Path(config.host_root) / "profile-data")]
    if config.roots:
        protected.extend((config.roots.roms, config.roots.bios))
    coordinator.preflight = coordinator.call(
        action="preflight" if config.session_required else "image_preflight",
        deadline=coordinator.clock.now() + config.budgets.call,
        protected=protected,
    )
    if owner.get("root_pin") != coordinator.preflight.get("root_pin"):
        message = "Saved shared-root identity changed"
        raise NativeError(message)
    if config.session_required:
        coordinator.wolf_id = text(coordinator.preflight.get("wolf_id"))


def resource_case(owner: dict[str, object]) -> NativeCase:
    """Restore only saved resource ownership, never infer a lost allocation reply."""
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


def reconcile_case(
    coordinator: Coordinator,
    case: NativeCase,
    *,
    role: object,
    operation: str,
) -> dict[str, object]:
    """Collect or settle an original owned resource without replaying its scenario."""
    config = coordinator.config
    if case.canonical_id is not None:
        coordinator.active_definition = get_case(case.canonical_id)
    if role in ("image-reservation", "image-transfer"):
        if operation == "cleanup":
            settled = coordinator.call(
                action="image_remove_state",
                deadline=coordinator.clock.now() + config.budgets.cleanup,
                case=case,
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
        from batocera_gow.host.qualification import system as integration_system  # noqa: PLC0415 - saved system adapter borrows the initialized coordinator.

        return integration_system.reconcile_system_case(
            coordinator=coordinator,
            case=case,
            operation=operation,
        )
    coordinator.discover(coordinator.clock.now() + config.budgets.call, case)
    if operation == "cleanup":
        coordinator.cleanup_case(case)
        return {
            "cleanup": case.cleanup,
            "cleanup_complete": case.cleanup.get("status") == "passed",
        }
    collect(
        coordinator=coordinator,
        case=case,
        deadline=coordinator.clock.now() + config.budgets.evidence,
        diagnose_missing=True,
    )
    return {"cleanup_complete": False}
