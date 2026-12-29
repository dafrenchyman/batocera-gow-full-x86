"""Run one admitted case under original startup, scenario and input-lease limits."""

import json
import time

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.acquisition.collection import collect
from batocera_gow.host.native.acquisition.inspection import inspect
from batocera_gow.host.native.acquisition.provider import (
    provider_preflight,
    settle_provider,
    start_provider,
)
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.case_setup import selection_for
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.admission import admit_report
from batocera_gow.host.native.request_evidence import checkpoint_failure
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native.validation.source_logs import admit_source_log_containment
from batocera_gow.host.native.validation.transport import transport_expected
from batocera_gow.host.native.validation.transport_proof import (
    validate_native_transport,
)
from batocera_gow.runtime.emulators.media.catalog import emulator_case
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.integration_cases import get_case


def admit_ready_source_logs(coordinator: CoordinationState, case: NativeCase) -> bool:
    """Admit declared source containment before inspecting or granting input."""
    if (
        coordinator.active_definition is not None
        and coordinator.active_definition.source_log_directories
    ):
        source = case.source_bytes.get(case.name + "-source-log-containment.json")
        if source is None:
            return False
        admit_source_log_containment(
            record(json.loads(source)), coordinator.active_definition
        )
    return True


def seed_case_inputs(
    coordinator: CoordinationState, case: NativeCase, deadline: float
) -> None:
    """Seed admitted input bindings and selections before opening the gate."""
    if (
        case.name == "frontend"
        and coordinator.config.image_selection.display_backend == "stock-labwc"
        and coordinator.config.frontend_scope == "full"
    ):
        armed = coordinator.call("seed_keyboard", deadline, case)
        if armed.get("seeded") is not True:
            msg = "Native keyboard diagnostic request was not armed"
            raise NativeError(msg)
        case.keyboard_binding = record(armed.get("binding"))
    if case.name == "receivers":
        armed = coordinator.call("seed_transport", deadline, case)
        if armed.get("seeded") is not True:
            msg = "Native transport diagnostic request was not armed"
            raise NativeError(msg)
        case.transport_binding = record(armed.get("binding"))
    if case.canonical_id is None:
        msg = "Resolved integration recipe required before seeding"
        raise NativeError(msg)
    selection = selection_for(coordinator=coordinator, identifier=case.canonical_id)
    if selection is not None:
        selected_case = emulator_case(case.name)
        coordinator.call(
            "seed_selection",
            deadline,
            case,
            selection=selection,
            system=selected_case.system,
        )
    qualified = coordinator.config.qualified_inputs.get(case.name)
    if qualified is not None:
        checked = coordinator.call(
            "verify_qualified",
            deadline,
            case,
            expected=qualified.probe,
        )
        if checked.get("matched") is not True:
            msg = "Expanded exact-input prerequisites differ"
            raise NativeError(msg)


def ready_case(coordinator: CoordinationState, case: NativeCase) -> None:
    """Observe startup and recheck exact inputs before opening the gate."""
    b = coordinator.config.budgets
    coordinator.phase = case.name + ":startup"
    deadline = coordinator.clock.now() + b.startup
    case.reached_stages.append("startup")
    while True:
        observed = coordinator.discover(deadline, case)
        if case.startup_resolved and not any(
            record(container).get("running") is True
            for container in sequence(observed["containers"])
        ):
            msg = "Owned container exited before startup completed"
            raise NativeError(msg)
        if case.container_id is not None and collect(
            coordinator=coordinator, case=case, deadline=deadline
        ):
            if not admit_ready_source_logs(coordinator=coordinator, case=case):
                coordinator.pause(deadline)
                continue
            inspect(coordinator=coordinator, case=case, deadline=deadline)
            break
        coordinator.pause(deadline)
    seed_case_inputs(coordinator=coordinator, case=case, deadline=deadline)


def completed_lease(
    coordinator: CoordinationState,
    case: NativeCase,
    deadline: float,
    renewal: dict[str, object],
) -> bool:
    """Collect ordinary completion only after strict withdrawal and revocation."""
    if "completed" in renewal and renewal.get("completed") is not True:
        msg = "Completed lease has invalid completion evidence"
        raise NativeError(msg)
    if renewal.get("completed") is not True:
        return False
    if renewal.get("confirmed") is not False:
        msg = "Completed lease has ambiguous authority"
        raise NativeError(msg)
    coordinator.discover(deadline, case)
    collect(coordinator=coordinator, case=case, deadline=deadline)
    if case.report is None:
        msg = "Completed owned container lacks its final report"
        raise NativeError(msg)
    if (
        case.name == "frontend"
        and coordinator.config.image_selection.display_backend == "stock-labwc"
    ):
        inspect(coordinator=coordinator, case=case, deadline=deadline)
    settle_provider(coordinator=coordinator, case=case)
    admit_report(
        case=case, directory=coordinator.artifacts.path, settings=coordinator.config
    )
    return True


def renew_live_case(
    coordinator: CoordinationState, case: NativeCase, deadline: float
) -> bool:
    """Renew only the current input grant, or consume owned completion."""
    renewal = coordinator.call(
        "lease",
        deadline,
        case,
        lease_seconds=min(
            coordinator.config.budgets.lease, deadline - coordinator.clock.now()
        ),
    )
    if completed_lease(
        coordinator=coordinator, case=case, deadline=deadline, renewal=renewal
    ):
        return True
    if renewal.get("confirmed") is not True:
        msg = "Native input lease was not confirmed"
        raise NativeError(msg)
    case.gate_open = True
    return False


def poll_live_case(
    coordinator: CoordinationState, *, case: NativeCase, deadline: float, emulator: bool
) -> bool:
    """Keep discovery active without transferring bulk emulator evidence."""
    coordinator.discover(deadline, case)
    # The pinned lease request checks emulator completion while the input
    # grant is live. Other session adapters still need their live evidence.
    if not emulator:
        # A snapshot and live collection take separate foreground
        # exchanges. Keep the keyboard holder's grant live between them.
        if (
            case.gate_open
            and case.name == "frontend"
            and coordinator.config.image_selection.display_backend == "stock-labwc"
            and coordinator.config.frontend_scope == "full"
            and renew_live_case(coordinator=coordinator, case=case, deadline=deadline)
        ):
            return True
        collect(coordinator=coordinator, case=case, deadline=deadline)
    return False


def observe_case(coordinator: CoordinationState, case: NativeCase) -> None:
    """Lease only owned native execution until all assertions are observed."""
    b = coordinator.config.budgets
    coordinator.phase = case.name + ":scenario"
    deadline = coordinator.clock.now() + b.scenario
    if case.provider_observer is not None:
        case.provider_observer.limit_deadline(
            time.monotonic() + (deadline - coordinator.clock.now())
        )
    definition = get_case(text(case.canonical_id))
    emulator = definition.adapter == "session" and definition.probe == "emulator"
    case.reached_stages.append("scenario")
    while True:
        if poll_live_case(
            coordinator=coordinator, case=case, deadline=deadline, emulator=emulator
        ):
            break
        if (
            case.name == "receivers"
            and coordinator.config.image_selection.display_backend == "xwayland-openbox"
            and case.transport_observation is not None
            and record(
                record(
                    record(case.transport_observation.get("receipt")).get(
                        "removals", {}
                    )
                ).get("final", {})
            ).get("lifecycle")
            == "required-daemon-terminal-fault"
        ):
            lifecycle = record(case.transport_observation.get("terminal_lifecycle", {}))
            if lifecycle.get("container") == "absent" or (
                lifecycle.get("container") == "present"
                and record(lifecycle.get("state")).get("running") is False
            ):
                case.transport_expected = transport_expected(
                    case, settings=coordinator.config
                )
                case.transport_checks = validate_native_transport(
                    {
                        "binding": case.transport_binding,
                        "root": case.transport_observation,
                        "consumers": case.transport_consumers or {},
                    },
                    expected=case.transport_expected,
                )
                if case.report is None:
                    msg = "Legacy terminal shutdown lacks its receiver report"
                    raise NativeError(msg)
                admit_report(
                    case=case,
                    directory=coordinator.artifacts.path,
                    settings=coordinator.config,
                )
                break
            # A terminal fault never renews the lease or inspects a known
            # destroyed Docker object. Collection uses its pinned home.
            coordinator.pause(deadline)
            continue
        if case.report is not None:
            if (
                case.name == "frontend"
                and coordinator.config.image_selection.display_backend == "stock-labwc"
                and case.report.get("status") == "passed"
            ):
                # ES can start after the pre-gate app snapshot. Keep that
                # proof, but join the completed report to a current one.
                initial = case.isolation
                inspect(coordinator=coordinator, case=case, deadline=deadline)
                case.isolation = dict(record(case.isolation), initial=initial)
            settle_provider(coordinator=coordinator, case=case)
            admit_report(
                case=case,
                directory=coordinator.artifacts.path,
                settings=coordinator.config,
            )
            break
        if renew_live_case(coordinator=coordinator, case=case, deadline=deadline):
            break
        coordinator.pause(deadline)


def execute_case(coordinator: CoordinationState, case: NativeCase) -> None:
    """Allocate, create once, inspect, lease, observe and always clean up."""
    b = coordinator.config.budgets
    allocation_attempted = False
    try:
        coordinator.phase = case.name + ":preflight"
        coordinator.discover(coordinator.clock.now() + b.call, None)
        if case.name in ("psx-duckstation", "psx-duckstation-vulkan"):
            provider_preflight(coordinator=coordinator, case=case)
        allocation_attempted = True
        case.pin = record(
            coordinator.call("allocate", coordinator.clock.now() + b.call, case).get(
                "pin"
            )
        )
        start_provider(coordinator=coordinator, case=case)
        coordinator.phase = case.name + ":create"
        case.create_dispatched = True
        response = coordinator.call(
            "create", coordinator.clock.now() + b.create, case, payload=case.payload
        )
        case.lobby_id = text(response.get("lobby_id"))
        ready_case(coordinator=coordinator, case=case)
        observe_case(coordinator=coordinator, case=case)
    except (
        NativeError,
        MediaError,
        OSError,
        ValueError,
        InterruptedError,
    ) as error:
        case.errors.append(str(error))
        if case.original_failure is None:
            case.original_failure = failure_record(coordinator.phase, error)
            checkpoint_failure(
                coordinator=coordinator, action=coordinator.phase, error=error
            )
        elif (
            case.original_failure.get("class") == "MediaError"
            and case.original_failure.get("operation") == "media-selection"
        ):
            case.diagnostic_failures.append(failure_record(coordinator.phase, error))
        if isinstance(error, MediaError):
            case.blocked_reason = str(error)
        if isinstance(error, InterruptedError) or (
            coordinator.phase.endswith((":startup", ":scenario"))
            and "discover" in str(error).lower()
        ):
            coordinator.interrupted = str(error)
            case.interruption = str(error)
    finally:
        try:
            settle_provider(coordinator=coordinator, case=case, abort=True)
        except (RuntimeError, OSError, ValueError) as error:
            case.diagnostic_failures.append(
                failure_record("settle-renderer-provider", error)
            )
        if case.pin is not None:
            coordinator.cleanup_case(case)
        elif allocation_attempted:
            case.cleanup = {
                "status": "incomplete",
                "state_relative": "test-runs/" + case.case_id,
                "reason": (
                    "Allocation identity response unavailable; state is not "
                    "authorized for removal"
                ),
            }
        else:
            case.cleanup = {"status": "passed", "allocation": "not-started"}
