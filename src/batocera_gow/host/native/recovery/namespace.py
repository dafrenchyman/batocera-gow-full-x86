"""Original local namespace observation and guarded removal."""

import json
import uuid

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.contracts import SystemClock, Transport
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.probe import configuration_from_record
from batocera_gow.host.native.reports.retained import RetainedEvidence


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


def inspect_local_namespace(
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
            action="image_local_root_inspect",
            deadline=coordinator.clock.now() + config.budgets.call,
            local_namespace=namespace,
        )
        _validate_namespace_response(
            response=response, namespace=namespace, operation="collect"
        )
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


def remove_local_namespace(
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
        namespace = _original_namespace(context=context, operation="cleanup", safe=safe)
        config = configuration_from_record(record(context.get("configuration")))
        coordinator = Coordinator(
            config=config,
            transport=transport,
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=uuid.uuid4().hex,
        )
        coordinator.phase = "explicit-local-namespace-cleanup"
        response = coordinator.call(
            action="image_local_root_remove",
            deadline=coordinator.clock.now() + config.budgets.cleanup,
            local_namespace=namespace,
        )
        outcome["original_response"] = response
        _validate_namespace_response(
            response=response, namespace=namespace, operation="cleanup"
        )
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
