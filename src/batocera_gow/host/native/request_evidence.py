"""Original protocol bytes, request checkpoints and first-failure retention."""

import json

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native_request import Exchange, RequestError


def publish_artifact(coordinator: CoordinationState, name: str, data: bytes) -> None:
    """Stop new cases on local evidence failure without suppressing cleanup."""
    try:
        coordinator.artifacts.put(name, data)
    except (NativeError, OSError, ValueError):
        coordinator.interrupted = "Private evidence publication failed"
        if coordinator.cases:
            coordinator.cases[-1].interruption = coordinator.interrupted
        raise


def exchange_evidence(
    coordinator: CoordinationState,
    action: str,
    *,
    failed: bool,
    case: NativeCase | None,
) -> dict[str, object]:
    """Retain attributed original protocol/error bytes before another call."""
    captured = getattr(coordinator.transport, "last_exchange", None)
    if not isinstance(captured, Exchange):
        return {}
    facts = dict(captured.facts)
    if not failed and not captured.stderr:
        return facts
    prefix = "operation-" + str(len(coordinator.timings)).zfill(6)
    prefix += "-failed" if failed else "-observed"
    references: dict[str, str] = {}
    failures: list[dict[str, object]] = []
    for stream, payload in (
        ("stdout", captured.stdout if failed else b""),
        ("stderr", captured.stderr),
    ):
        if not payload:
            continue
        name = prefix + "-" + stream + ".log"
        try:
            publish_artifact(coordinator=coordinator, name=name, data=payload)
            references[stream] = name
        except (NativeError, OSError, ValueError) as error:
            failures.append(
                failure_record(
                    "retain-protocol-" + stream,
                    error,
                    {"operation": action, "source_role": "owned-native-helper"},
                )
            )
    facts.update(artifacts=references, retention_failures=failures)
    try:
        publish_artifact(
            coordinator=coordinator,
            name=prefix + "-process.json",
            data=json.dumps(facts, sort_keys=True).encode() + b"\n",
        )
    except (NativeError, OSError, ValueError) as error:
        failures.append(failure_record("retain-protocol-process", error))
    if case is not None:
        case.diagnostic_failures.extend(failures)
    return facts


def checkpoint_call(
    coordinator: CoordinationState,
    *,
    policy: tuple[str, bool],
    request: dict[str, object],
    facts: dict[str, object],
    case: NativeCase | None,
) -> tuple[dict[str, object] | None, str]:
    """Save original resource requests before dispatching an effect."""
    action, cleanup_action = policy
    owners: dict[str, object] | None = None
    role = ""
    if coordinator.context is not None:
        if case is not None:
            saved = coordinator.context.state.setdefault("owned_requests", {})
            if not isinstance(saved, dict):
                message = "Invalid foreground ownership context"
                raise NativeError(message)
            owners = saved
            role = (
                case.name
                if case.name
                in (
                    "image-reservation",
                    "image-transfer",
                )
                else "session-case"
            )
            owners[role] = {
                **request,
                "name": case.name,
                "canonical_id": case.canonical_id,
                "payload": case.payload,
                "create_dispatched": case.create_dispatched,
                "startup_resolved": case.startup_resolved,
                "transport_binding": case.transport_binding,
                "keyboard_binding": case.keyboard_binding,
                "configuration": coordinator.config.context_record(),
            }
        try:
            coordinator.context.entered(
                action,
                stage=coordinator.phase,
                case_id=case.canonical_id if case else None,
                facts=facts,
            )
        except (NativeError, OSError, ValueError) as error:
            if not cleanup_action:
                raise
            if case is not None:
                case.diagnostic_failures.append(
                    failure_record("checkpoint-cleanup", error)
                )
    return owners, role


def complete_call(
    coordinator: CoordinationState,
    *,
    policy: tuple[str, bool],
    deadline: float,
    case: NativeCase | None,
    observed: dict[str, object],
) -> None:
    """Require timely retained evidence before completing the call checkpoint."""
    action, cleanup_action = policy
    require_call_deadline(
        coordinator=coordinator,
        action=action,
        deadline=deadline,
        case=case,
        cleanup_action=cleanup_action,
    )
    if observed.get("retention_failures") and not cleanup_action:
        message = "Required private protocol output was not retained"
        raise NativeError(message)
    if coordinator.context is not None:
        try:
            coordinator.context.completed(action, observed)
        except (NativeError, OSError, ValueError) as error:
            if not cleanup_action:
                raise
            if case is not None:
                case.diagnostic_failures.append(
                    failure_record("checkpoint-cleanup", error)
                )


def require_call_deadline(
    coordinator: CoordinationState,
    action: str,
    deadline: float,
    case: NativeCase | None,
    *,
    cleanup_action: bool,
) -> None:
    """Refuse late results without adopting authority or extending the invocation."""
    if coordinator.clock.now() >= deadline:
        if (
            not cleanup_action
            and coordinator.clock.now() >= coordinator.invocation_deadline
        ):
            coordinator.interrupted = "Foreground invocation deadline expired"
            if case is not None:
                case.interruption = coordinator.interrupted
        raise NativeError("Deadline expired during " + action)


def record_call_failure(
    coordinator: CoordinationState,
    action: str,
    error: Exception,
    facts: dict[str, object],
    case: NativeCase | None,
) -> None:
    """Preserve original failures before secondary checkpoint errors."""
    facts["process"] = exchange_evidence(
        coordinator=coordinator,
        action=action,
        failed=True,
        case=case,
    )
    if (
        isinstance(error, RequestError)
        and record(error.facts["transport"]).get("control_lost") is True
    ):
        coordinator.interrupted = "Native control stream settlement is unknown"
        if case is not None:
            case.interruption = coordinator.interrupted
    original = failure_record(action, error, facts)
    if case is not None:
        if case.original_failure is None:
            case.original_failure = original
        elif action == "collect" and coordinator.phase.endswith(":cleanup"):
            case.diagnostic_failures.append(original)
    checkpoint_failure(coordinator=coordinator, action=action, error=error, facts=facts)


def checkpoint_failure(
    coordinator: CoordinationState,
    action: str,
    error: Exception,
    facts: dict[str, object] | None = None,
) -> None:
    """Retain the original cause even when its checkpoint cannot publish."""
    if coordinator.context is not None:
        try:
            coordinator.context.failed(action, error, facts)
        except (NativeError, OSError, ValueError) as secondary:
            error.add_note("Failure checkpoint also failed: " + str(secondary))
