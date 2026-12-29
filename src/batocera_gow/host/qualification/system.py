# pyright: reportImportCycles=false
# Coordinator types are imported only for annotations; the coordinator imports
# this adapter during execution, after serial coordination has initialized.
"""Run installed device-free cases through existing owned native resources."""

import base64
import json
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.delivery.admission import case_storage_phases
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.case_reduction import reduce_case
from batocera_gow.host.native_request import Exchange
from batocera_gow.runtime.integration_cases import CaseDefinition

if TYPE_CHECKING:
    from batocera_gow.host.native.configuration import NativeConfig
    from batocera_gow.host.native.run_state import CoordinationState


def _retain(
    coordinator: "CoordinationState", result: dict[str, object], name: str
) -> None:
    """Publish returned original operation facts before another remote call."""
    try:
        coordinator.artifacts.put(
            name, json.dumps(result, sort_keys=True).encode() + b"\n"
        )
    except (NativeError, OSError, ValueError):
        coordinator.interrupted = "Private system evidence publication failed"
        raise


@dataclass
class _SystemScenario:
    """Retain reached actor and deadline facts even when execution refuses."""

    terminal: dict[str, object] = field(default_factory=dict)
    deadline: float | None = None
    allocation_attempted: bool = False

    def execute(
        self,
        coordinator: "CoordinationState",
        case: "NativeCase",
        initial: "NativeConfig",
    ) -> None:
        """Preflight, create and observe the fixed installed scenario in order."""
        coordinator.phase = "system:preflight"
        coordinator.preflight = coordinator.call(
            "image_preflight",
            coordinator.clock.now() + initial.budgets.call,
            protected=[
                str(Path(initial.host_root) / "profile-data"),
                *(
                    [initial.roots.roms, initial.roots.bios]
                    if initial.roots is not None
                    else []
                ),
            ],
        )
        capacity = coordinator.call(
            "image_capacity",
            coordinator.clock.now() + initial.budgets.call,
            storage_phases=case_storage_phases(),
        )
        _retain(coordinator, capacity, "system-storage-admission.json")
        self.allocation_attempted = True
        coordinator.call(
            "image_allocate", coordinator.clock.now() + initial.budgets.create, case
        )
        coordinator.phase = "system:startup"
        case.reached_stages.append("startup")
        # Creation starts the actor; the response cannot reset its budget.
        self.deadline = coordinator.clock.now() + initial.budgets.scenario
        case.create_dispatched = True
        created = coordinator.call(
            "image_system_create",
            coordinator.clock.now() + initial.budgets.create,
            case,
            debug=initial.debug,
        )
        _retain(coordinator, created, "system-host-create.json")
        coordinator.phase = "system:scenario"
        case.reached_stages.append("scenario")
        deadline = self.deadline
        while coordinator.clock.now() < deadline:
            observed = coordinator.call("image_system_observe", deadline, case)
            self.terminal = record(observed.get("state"))
            if self.terminal.get("Running") is False:
                if (
                    self.terminal.get("Status") != "exited"
                    or type(self.terminal.get("ExitCode")) is not int
                ):
                    message = "Original system container terminal status unavailable"
                    raise NativeError(message)
                _retain(coordinator, observed, "system-host-terminal.json")
                break
            if self.terminal.get("Running") is not True:
                message = "Original system container state is unavailable"
                raise NativeError(message)
            coordinator.clock.sleep(
                min(initial.budgets.poll, max(0, deadline - coordinator.clock.now()))
            )
        else:
            message = "System scenario deadline expired"
            raise NativeError(message)
        if self.terminal.get("ExitCode") != 0:
            message = "Installed system scenario failed"
            raise NativeError(message)


def _require_system_acquisition(result: dict[str, object]) -> None:
    if (
        result.get("unavailable")
        or result.get("collection_failures")
        or result.get("console_failure")
        or result.get("console_observation") == "unavailable"
    ):
        message = "Required system acquisition failed"
        raise NativeError(message)


@dataclass
class _SystemAcquisition:
    """Keep independently retained artifacts separate from transport completion."""

    files: dict[str, str] = field(default_factory=dict)
    settlement: dict[str, object] = field(default_factory=dict)

    def collect(self, coordinator: "CoordinationState", case: "NativeCase") -> None:
        """Acquire bounded original files before the stopped source is retired."""
        result = coordinator.call(
            "image_system_collect",
            coordinator.clock.now() + coordinator.config.budgets.evidence,
            case,
        )
        try:
            _retain(
                coordinator,
                {key: value for key, value in result.items() if key != "files"},
                "system-host-collection.json",
            )
        except (NativeError, OSError, ValueError) as error:
            case.diagnostic_failures.append(
                failure_record("retain-system-operation-facts", error)
            )
        for name, encoded in record(result.get("files")).items():
            try:
                data = base64.b64decode(text(encoded), validate=True)
                coordinator.artifacts.put(name, data)
                self.files[name] = name
            except (NativeError, OSError, ValueError) as error:
                case.diagnostic_failures.append(
                    failure_record(
                        "retain-system-original-artifact", error, {"name": name}
                    )
                )
        if "system-probe.json" in self.files:
            case.report = record(
                json.loads(
                    (coordinator.artifacts.path / "system-probe.json").read_bytes()
                )
            )
        captured = getattr(coordinator.transport, "last_exchange", None)
        if isinstance(captured, Exchange):
            self.settlement = {
                **captured.facts,
                "payload_received": case.report is not None,
            }
        _require_system_acquisition(result)


def _settle_system_case(
    coordinator: "CoordinationState",
    case: "NativeCase",
    *,
    acquisition: _SystemAcquisition,
    allocation_attempted: bool,
) -> float:
    """Stop original writers, retain their output, then remove only that container."""
    stop_ok = removed = False
    coordinator.phase = "system:cleanup"
    cleanup_deadline = coordinator.clock.now() + coordinator.config.budgets.cleanup
    if case.pin is not None:
        try:
            stopped = coordinator.call("image_system_stop", cleanup_deadline, case)
            stop_ok = stopped.get("settled") is True
            _retain(coordinator, stopped, "system-host-stop.json")
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            case.diagnostic_failures.append(
                failure_record("stop-system-writers", error)
            )
        if stop_ok:
            try:
                coordinator.phase = "system:collection"
                acquisition.collect(coordinator, case)
            except (NativeError, OSError, ValueError, InterruptedError) as error:
                case.diagnostic_failures.append(
                    failure_record("retain-system-evidence", error)
                )
            finally:
                coordinator.phase = "system:cleanup"
                try:
                    cleanup = coordinator.call(
                        "image_system_cleanup", cleanup_deadline, case
                    )
                    removed = cleanup.get("absent") is True
                    _retain(coordinator, cleanup, "system-host-cleanup.json")
                except (NativeError, OSError, ValueError, InterruptedError) as error:
                    case.diagnostic_failures.append(
                        failure_record("remove-system-container", error)
                    )
    else:
        stop_ok = removed = not allocation_attempted
    case.cleanup = {
        "status": "incomplete",
        "actor_settled": stop_ok,
        "container_absent": removed,
        "state_removed": False,
    }
    case.reached_stages.append("cleanup")
    return cleanup_deadline


def _retire_system_state(
    coordinator: "CoordinationState",
    case: "NativeCase",
    *,
    observations: dict[str, object],
    cleanup_deadline: float,
    allocation_attempted: bool,
) -> bool:
    """Publish the pre-retirement snapshot before removing safe unused state."""
    observations_published = False
    try:
        _retain(coordinator, observations, "case-observations.json")
        observations_published = True
    except (NativeError, OSError, ValueError) as error:
        case.diagnostic_failures.append(
            failure_record("retain-system-case-observations", error)
        )
        case.original_failure = case.original_failure or failure_record(
            "system:publication", error
        )
    # The observation is a truthful pre-retirement snapshot. No required
    # diagnostic publication may fail after we discard its remote source.
    state_removed = not allocation_attempted
    if (
        case.pin is not None
        and case.cleanup["container_absent"]
        and observations_published
        and not case.diagnostic_failures
    ):
        try:
            retired = coordinator.call("image_remove_state", cleanup_deadline, case)
            state_removed = retired.get("removed") is True
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            case.diagnostic_failures.append(
                failure_record("remove-system-state", error)
            )
    case.cleanup.update(
        status="passed"
        if case.cleanup["actor_settled"]
        and case.cleanup["container_absent"]
        and state_removed
        and not case.diagnostic_failures
        else "incomplete",
        state_removed=state_removed,
    )
    return observations_published


def run_system_definition(
    coordinator: "CoordinationState",
    definition: CaseDefinition,
    initial: "NativeConfig",
) -> dict[str, object]:
    """Allocate, run, acquire and settle one fixed installed lower-level case.

    The same disposable state, private publisher, foreground context and remote
    owner are used as session cases. No Wolf, display, audio, input or media
    operation is admitted by this route.
    """
    parent = coordinator.artifacts
    if not isinstance(parent, Artifacts):
        message = "System execution requires a private artifact owner"
        raise NativeError(message)
    coordinator.active_definition = definition
    coordinator.config = replace(
        initial,
        selectors=(definition.id,),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        selection=None,
        case_selections={},
        qualified_inputs={},
        replay_origins={},
    )
    try:
        with Artifacts(
            parent.path, uuid.uuid4().hex, parent=parent, case_id=definition.id
        ) as owned:
            coordinator.artifacts = owned
            case = NativeCase(
                name=definition.id,
                case_id=coordinator.run_id
                + "-"
                + str(len(coordinator.cases) + 1).zfill(3),
                token=uuid.uuid4().hex + uuid.uuid4().hex,
                payload={},
                runner={},
                canonical_id=definition.id,
                evidence_directory=owned.path,
            )
            coordinator.cases.append(case)
            context = {
                "schema": 1,
                "case_id": definition.id,
                "contract_version": definition.contract_version,
                "declaration": definition.record(initial.image_selection),
                "image": initial.image,
                "build_id": initial.build_id,
                "selection": initial.image_selection.record(),
                "debug": initial.debug,
                "mode": initial.execution_mode,
                "development_snapshot": initial.development_snapshot,
            }
            owned.put(
                "case-context.json",
                json.dumps(context, sort_keys=True).encode() + b"\n",
            )
            case.reached_stages.append("preparation")
            acquisition = _SystemAcquisition()
            scenario = _SystemScenario()
            behavior_failed = False
            try:
                scenario.execute(coordinator, case, initial)
            except (
                NativeError,
                OSError,
                ValueError,
                InterruptedError,
                KeyboardInterrupt,
            ) as error:
                behavior_failed = True
                if isinstance(error, (InterruptedError, KeyboardInterrupt)):
                    coordinator.interrupted = type(error).__name__
                case.original_failure = case.original_failure or failure_record(
                    coordinator.phase, error
                )
                if coordinator.interrupted in (
                    "Private system evidence publication failed",
                    "Private evidence publication failed",
                ):
                    case.diagnostic_failures.append(
                        failure_record("retain-system-original-failure", error)
                    )
                case.errors.append(str(error))
            finally:
                cleanup_deadline = _settle_system_case(
                    coordinator=coordinator,
                    case=case,
                    acquisition=acquisition,
                    allocation_attempted=scenario.allocation_attempted,
                )
            observations: dict[str, object] = {
                "schema": 1,
                "case_id": definition.id,
                "configuration": coordinator.config.context_record(),
                "resource_case_id": case.case_id,
                "token": case.token,
                "pin": case.pin,
                "container_id": case.container_id,
                "terminal": scenario.terminal,
                "cleanup": case.cleanup,
                "scenario_deadline": scenario.deadline,
                "state_retirement": "pending",
            }
            observations_published = _retire_system_state(
                coordinator=coordinator,
                case=case,
                observations=observations,
                cleanup_deadline=cleanup_deadline,
                allocation_attempted=scenario.allocation_attempted,
            )
            behavior = (
                "interrupted"
                if coordinator.interrupted
                else "passed"
                if (
                    not behavior_failed
                    and scenario.terminal.get("ExitCode") == 0
                    and case.report is not None
                    and case.report.get("status") == "passed"
                )
                else "failed"
            )
            row: dict[str, object] = {
                **context,
                "name": definition.id,
                "status": behavior,
                "behavior": behavior,
                "cleanup": case.cleanup,
                "reached_stages": case.reached_stages,
                "original_failure": case.original_failure,
                "diagnostic_failures": case.diagnostic_failures,
                "process_settlement": acquisition.settlement,
                "child_action_attempted": case.create_dispatched,
                "artifact_directory": owned.path.relative_to(parent.path).as_posix(),
                "evidence": {
                    "files": {
                        "case-context.json": "case-context.json",
                        **(
                            {"case-observations.json": "case-observations.json"}
                            if observations_published
                            else {}
                        ),
                        **acquisition.files,
                    }
                },
            }
            return reduce_case(
                definition=definition,
                row=row,
                selection=initial.image_selection,
                directory=owned.path,
            )
    finally:
        coordinator.artifacts = parent
        coordinator.config = initial


def reconcile_system_case(
    coordinator: "CoordinationState",
    case: "NativeCase",
    *,
    operation: str,
) -> dict[str, object]:
    """Collect or settle a saved system owner without executing its scenario."""
    deadline = coordinator.clock.now() + coordinator.config.budgets.cleanup
    if operation == "cleanup":
        stopped = coordinator.call("image_system_stop", deadline, case)
        if stopped.get("settled") is not True:
            message = "Saved system actor did not settle"
            raise NativeError(message)
    result = coordinator.call("image_system_collect", deadline, case)
    failures: list[dict[str, object]] = []
    try:
        _retain(
            coordinator,
            {key: value for key, value in result.items() if key != "files"},
            "system-host-collection.json",
        )
    except (NativeError, OSError, ValueError) as error:
        failures.append(failure_record("retain-saved-system-operation-facts", error))
    acquisition_failed = bool(
        result.get("unavailable")
        or result.get("collection_failures")
        or result.get("console_failure")
        or result.get("console_observation") == "unavailable"
    )
    for name, encoded in record(result.get("files")).items():
        try:
            coordinator.artifacts.put(
                name, base64.b64decode(text(encoded), validate=True)
            )
        except (NativeError, OSError, ValueError) as error:
            failures.append(failure_record("retain-saved-system-evidence", error))
    if operation == "cleanup":
        absent = coordinator.call("image_system_cleanup", deadline, case)
        if absent.get("absent") is not True:
            message = "Saved system container absence is unavailable"
            raise NativeError(message)
        if not failures and not acquisition_failed:
            removed = coordinator.call("image_remove_state", deadline, case)
            return {"cleanup_complete": removed.get("removed") is True}
    if failures or acquisition_failed:
        message = "Saved system evidence acquisition failed; retain owned state"
        raise NativeError(message)
    return {"cleanup_complete": False}
