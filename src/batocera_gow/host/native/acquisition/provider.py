"""Renderer observer lifetime and original private output acquisition."""

import base64
import errno
import json
import time

from batocera_gow.common.records import NativeError, record, sequence, text, text_number
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.request_evidence import publish_artifact
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.renderer_provider_observation import (
    ObservationResult,
    ProviderCommandTransport,
    ProviderObservation,
    ProviderObservationError,
)
from batocera_gow.host.renderer_provider_remote import PROVIDER_UNAVAILABLE_REASONS
from batocera_gow.runtime.diagnostics.emulators.renderer.contract import ProviderError
from batocera_gow.runtime.emulators.media.models import MediaError


def start_provider(coordinator: CoordinationState, case: NativeCase) -> None:
    """Start one foreground observer before create, with no input handshake."""
    if case.name not in ("psx-duckstation", "psx-duckstation-vulkan"):
        return
    transport = coordinator.transport
    if not isinstance(transport, ProviderCommandTransport):
        message = "Required renderer-provider host transport is unavailable"
        raise MediaError(message)
    duration = min(
        coordinator.config.budgets.create
        + coordinator.config.budgets.startup
        + coordinator.config.budgets.scenario,
        coordinator.invocation_deadline - coordinator.clock.now(),
    )
    request = coordinator.base("provider-observe", case)
    request["timeout"] = duration
    # Separate child ownership avoids last_exchange races. Host and target
    # monotonic clocks are never subtracted from one another.
    try:
        case.provider_observer = ProviderObservation(
            command=transport.observation_command(),
            request=request,
            deadline=time.monotonic() + duration,
            control_prefix=transport.control_prefix(),
        )
    except ProviderError as error:
        raise NativeError(str(error)) from error


def retain_provider_output(
    coordinator: CoordinationState,
    *,
    case: NativeCase,
    result: ObservationResult,
    name: str,
) -> None:
    """Publish original private bytes before any fallible proof reduction."""
    private: dict[str, object] = {
        "exchange": result["exchange"],
        "stdout_base64": base64.b64encode(result["stdout"]).decode("ascii"),
        "stderr_base64": base64.b64encode(result["stderr"]).decode("ascii"),
    }
    publish_artifact(
        coordinator=coordinator,
        name=name,
        data=json.dumps(private, sort_keys=True).encode() + b"\n",
    )
    case.captures[name] = name


def settle_provider(
    coordinator: CoordinationState, case: NativeCase, *, abort: bool = False
) -> None:
    """Retain genuine coverage and independent child/EOF settlement facts."""
    observer = case.provider_observer
    if observer is None or case.provider_settled:
        return
    original: ProviderObservationError | None = None
    try:
        result = observer.finish(
            abort=abort,
            cleanup_timeout=min(5, coordinator.config.budgets.cleanup),
        )
    except ProviderObservationError as error:
        original = error
        result = error.result
    except ProviderError as error:
        raise NativeError(str(error)) from error
    if original is not None or result["exchange"].get("settled") is not True:
        message = "Provider observer settlement is unresolved"
        failure = original or ProviderObservationError(message, result)
        coordinator.interrupted = message
        case.interruption = message
        partial = (
            "provider-observer-cleanup-partial-private.json"
            if abort
            else "provider-observer-partial-private.json"
        )
        try:
            retain_provider_output(
                coordinator=coordinator,
                case=case,
                result=result,
                name=case.name + "-" + partial,
            )
        except (NativeError, OSError, ValueError) as publication_error:
            case.diagnostic_failures.append(
                failure_record("retain-provider-partial-output", publication_error),
            )
        # Publication is a secondary failure, not a replacement for the
        # original owned-observer interruption retained above.
        coordinator.interrupted = message
        case.interruption = message
        case.diagnostic_failures.append(
            failure_record("settle-provider-observer", failure),
        )
        raise NativeError(message) from failure
    case.provider_settled = True
    retain_provider_output(
        coordinator=coordinator,
        case=case,
        result=result,
        name=case.name + "-provider-observer-private.json",
    )
    proof = result.get("proof")
    if isinstance(proof, dict):
        name = case.name + "-duckstation-provider.json"
        data = json.dumps(proof, sort_keys=True).encode() + b"\n"
        publish_artifact(coordinator=coordinator, name=name, data=data)
        case.captures[name] = name
        case.source_bytes[name] = data
    if result.get("diagnostics") != "passed" and (
        case.name + "-emulator-before-chord.json" in case.source_bytes
        or (case.report is not None and case.report.get("status") == "passed")
    ):
        case.diagnostic_failures.append(
            {
                "operation": "acquire-renderer-provider",
                "exchange": result["exchange"],
                "reduction_failure": result.get("reduction_failure"),
            }
        )


def provider_unavailability(observed: dict[str, object]) -> str | None:
    """Accept only a positive host view or a typed missing prerequisite."""
    if observed.get("status") == "unavailable":
        reason = text(observed.get("reason"))
        failure = record(observed.get("failure"))
        if (
            reason not in PROVIDER_UNAVAILABLE_REASONS
            or failure.get("operation") != "provider-prerequisites"
            or failure.get("class") != "FileNotFoundError"
            or type(failure.get("errno")) is not int
            or failure.get("errno") != errno.ENOENT
        ):
            message = "Invalid missing renderer-provider prerequisite"
            raise NativeError(message)
        return reason
    if observed.get("status") != "available":
        message = "Invalid renderer-provider preflight disposition"
        raise NativeError(message)
    device = record(observed.get("device"))
    if not (
        type(device.get("major")) is int
        and text_number(device["major"]) > 0
        and type(device.get("minor")) is int
        and text_number(device["minor"]) >= 0
        and sequence(observed.get("sources"))
    ):
        message = "Incomplete renderer-provider preflight observation"
        raise NativeError(message)
    return None


def provider_preflight(coordinator: CoordinationState, case: NativeCase) -> None:
    """Retain required provider prerequisites before allocating any case state."""
    observed = coordinator.call(
        "provider-preflight",
        coordinator.clock.now() + coordinator.config.budgets.call,
        case,
    )
    unavailable = provider_unavailability(observed=observed)
    prerequisite_name = case.name + "-provider-prerequisites.json"
    publish_artifact(
        coordinator=coordinator,
        name=prerequisite_name,
        data=json.dumps(observed, sort_keys=True).encode() + b"\n",
    )
    case.captures[prerequisite_name] = prerequisite_name
    if unavailable is not None:
        message = "Required renderer-provider host view is unavailable: " + unavailable
        raise MediaError(message)
    if not isinstance(coordinator.transport, ProviderCommandTransport):
        message = "Required provider observation transport is unavailable"
        raise MediaError(message)
