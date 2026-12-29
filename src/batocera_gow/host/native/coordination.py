"""Single serial native owner and independent bounded cleanup."""

import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.acquisition.collection import collect_final
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.configuration import NativeConfig, request_fields
from batocera_gow.host.native.contracts import Clock, Transport
from batocera_gow.host.native.discovery import (
    bind_observed_resources,
    find_owned_containers,
    record_pulse_exit,
    settle_service_case,
    snapshot_rows,
    validate_container_activity,
)
from batocera_gow.host.native.execution import run_serial
from batocera_gow.host.native.reports.qualified import load_qualification
from batocera_gow.host.native.reports.retained import RetainedEvidence
from batocera_gow.host.native.request_evidence import (
    checkpoint_call,
    complete_call,
    exchange_evidence,
    record_call_failure,
    require_call_deadline,
)
from batocera_gow.host.native.request_ownership import adopt_call_result
from batocera_gow.host.native.resource_context import (
    original_retention_request,
    retention_pass,
    retention_upload_request,
)
from batocera_gow.host.native.retention.protection import protect_evidence
from batocera_gow.host.native.validation.audio_contracts import (
    AudioObservationError,
    PulseSample,
)
from batocera_gow.host.native.validation.pulse_routes import require_running_pulse_route
from batocera_gow.host.native_request import RecoveryDeadline

if TYPE_CHECKING:
    from batocera_gow.host.native.context import RunContext
    from batocera_gow.runtime.integration_cases import CaseDefinition


class Coordinator:
    """Own serial case transitions, request adoption and independent cleanup."""

    def __init__(  # noqa: PLR0913 - Recovery shares time across separate coordinators.
        self,
        config: NativeConfig,
        transport: Transport,
        clock: Clock,
        artifacts: Artifacts | RetainedEvidence,
        run_id: str,
        *,
        recovery_deadline: RecoveryDeadline | None = None,
    ) -> None:
        """Borrow lifecycle boundaries and own this run's observations."""
        self.config: NativeConfig
        self.transport: Transport
        self.clock: Clock
        self.artifacts: Artifacts | RetainedEvidence
        self.run_id: str
        self.recovery_deadline: RecoveryDeadline | None = recovery_deadline
        self.config, self.transport, self.clock, self.artifacts, self.run_id = (
            config,
            transport,
            clock,
            artifacts,
            run_id,
        )
        self.report_artifact_root: Path = artifacts.path
        self.wolf_id: str | None = None
        self.service_health_observations: list[str] = []
        self.pulse_samples: list[PulseSample] = []
        self.previous_pulse_sample: PulseSample | None = None
        self.service_health: dict[str, object] = {}
        self.interrupted: str | None = None
        self.replay_selections: dict[str, dict[str, object]] = dict(
            config.case_selections
        )
        self.phase: str = "configuration"
        self.timings: list[dict[str, object]] = []
        self.cases: list[NativeCase] = []
        self.preflight: dict[str, object] = {}
        self.parent_input: dict[str, object] | None = None
        self.parent_input_evidence: str | None = None
        self.parent_input_environment: Mapping[str, str] = dict(os.environ)
        self.context: RunContext | None = None
        self.retention_snapshot: dict[str, object] | None = None
        self.original_retention: dict[str, object] | None = None
        self.original_retention_upload: dict[str, object] | None = None
        self.active_definition: CaseDefinition | None = None
        self.invocation_deadline = clock.now() + config.budgets.invocation

    def base(self, action: str, case: NativeCase | None = None) -> dict[str, object]:
        """Assemble only required request fields, never the host environment."""
        c = self.config
        result = request_fields(
            c=c, action=action, wolf_id=self.wolf_id, preflight=self.preflight
        )
        result["render_node"] = c.render_node
        result["content_roots"] = (
            {"roms": c.roots.roms, "bios": c.roots.bios}
            if c.roots is not None and (case is None or case.name != "mrboom-mrboom")
            else None
        )
        if case is not None:
            result.update(
                case_id=case.case_id,
                token=case.token,
                pin=case.pin,
                lobby_id=case.lobby_id,
                container_id=case.container_id,
                runner=case.runner,
                lobby_pin=case.payload.get("pin"),
                startup_resolved=case.startup_resolved or not case.create_dispatched,
                canonical_id=case.canonical_id,
            )
            if action != "retention_inspect":
                original = original_retention_request(
                    coordinator=self, case=case, request=result
                )
                if original is not None:
                    result["retention_original"] = original
                    upload = retention_upload_request(coordinator=self, case=case)
                    if upload is not None:
                        result["retention_upload"] = upload
            if (
                case.name == "frontend"
                and c.image_selection.display_backend == "stock-labwc"
                and c.frontend_scope == "full"
            ):
                result.update(keyboard_diagnostic=True, build_id=c.build_id)
            if case.name == "receivers":
                result.update(
                    transport_diagnostic=True,
                    build_id=c.build_id,
                    transport_binding=case.transport_binding,
                    transport_full=c.receiver_case is None,
                )
        return result

    def call(
        self,
        action: str,
        deadline: float,
        case: NativeCase | None = None,
        **values: object,
    ) -> dict[str, object]:
        """Checkpoint ownership before effects; require independently settled I/O."""
        cleanup_action = self.phase.endswith(":cleanup") or action in (
            "revoke",
            "stop_lobby",
            "stop_container",
            "remove_container",
            "remove_state",
            "image_remove_state",
            "image_system_stop",
            "image_system_cleanup",
            "image_development_retire",
            "image_local_root_remove",
        )
        started = self.clock.now()
        recovery = self.recovery_deadline
        if recovery is not None:
            if action == "collect" and deadline < recovery.expires_at:
                recovery = RecoveryDeadline(deadline)
            deadline = recovery.expires_at
        elif not cleanup_action:
            deadline = min(deadline, self.invocation_deadline)
        remaining = deadline - started
        if remaining <= 0:
            if not cleanup_action and started >= self.invocation_deadline:
                self.interrupted = "Foreground invocation deadline expired"
                if case is not None:
                    case.interruption = self.interrupted
            raise NativeError("Deadline expired before " + action)
        duration = remaining
        if recovery is None:
            per_call = (
                self.config.budgets.create
                if action in ("create", "image_system_create")
                else self.config.budgets.call
            )
            duration = min(remaining, per_call)
        request = self.base(action, case)
        request.update(values)
        if recovery is None:
            request["timeout"] = max(0.001, duration - min(0.5, duration / 10))
        facts: dict[str, object] = {
            "started": started,
            "deadline": deadline,
            "remaining": remaining,
            "call_budget": duration,
            "invocation_deadline": self.invocation_deadline,
            "roles": {
                "state": case.pin,
                "container": case.container_id,
                "lobby": case.lobby_id,
            }
            if case is not None
            else {},
        }
        policy = (action, cleanup_action)
        registration = checkpoint_call(
            coordinator=self,
            policy=policy,
            request=request,
            facts=facts,
            case=case,
        )
        try:
            result = (
                self.transport.request(request, duration)
                if recovery is None
                else recovery.request(self.transport, request)
            )
            call_deadline = (
                deadline if recovery is not None else min(deadline, started + duration)
            )
            # A late response does not settle ownership. Timely capabilities
            # must still be available for cleanup if local retention fails.
            require_call_deadline(
                coordinator=self,
                action=action,
                deadline=call_deadline,
                case=case,
                cleanup_action=cleanup_action,
            )
            adopt_call_result(
                coordinator=self,
                action=action,
                result=result,
                case=case,
                registration=registration,
            )
            observed = exchange_evidence(
                coordinator=self, action=action, failed=False, case=case
            )
            complete_call(
                coordinator=self,
                policy=policy,
                deadline=call_deadline,
                case=case,
                observed=observed,
            )
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            record_call_failure(
                coordinator=self, action=action, error=error, facts=facts, case=case
            )
            raise
        finally:
            self.timings.append(
                {
                    "phase": self.phase,
                    "operation": action,
                    "started": started,
                    "elapsed": self.clock.now() - started,
                    "deadline": deadline,
                    "call_budget": duration,
                }
            )
        return result

    def discover(
        self,
        deadline: float,
        case: NativeCase | None,
        *,
        enforce_ownership: bool = True,
    ) -> dict[str, object]:
        """Recover identities from independent markers, never a name alone."""
        if self.clock.now() >= deadline:
            msg = "Discovery phase deadline expired"
            raise NativeError(msg)
        try:
            _snapshot, lobbies, containers = snapshot_rows(
                coordinator=self, deadline=deadline, case=case
            )
        except (NativeError, OSError, ValueError) as error:
            if enforce_ownership:
                self.interrupted = (
                    str(error)
                    if isinstance(error, NativeError)
                    else "Reliable discovery lost"
                )
                raise InterruptedError(self.interrupted) from error
            raise
        owned_lobbies = [
            lobby
            for lobby in lobbies
            if (
                case is not None
                and lobby.get("name") == case.case_id
                and lobby.get("profile") == self.config.profile
                and lobby.get("runner") == case.runner
                and lobby.get("pin_required") is True
            )
        ]
        owned_containers = find_owned_containers(
            coordinator=self, containers=containers, case=case
        )
        if len(owned_lobbies) > 1 or len(owned_containers) > 1:
            msg = "Ambiguous owned native resources"
            raise NativeError(msg)
        if case is not None:
            bind_observed_resources(
                case=case,
                owned_lobbies=owned_lobbies,
                owned_containers=owned_containers,
            )
        unrelated = [v for v in lobbies if v not in owned_lobbies]
        validate_container_activity(containers=containers)
        # Foreign family activity remains observed, never stopped or used as an
        # idle gate. Only a collision with this case's independently owned
        # namespace or an external connection to its lobby stops owned work.
        contention = bool(
            case is not None
            and (
                any(v.get("connected") != 0 for v in owned_lobbies)
                or any(v.get("name") == case.case_id for v in unrelated)
                or any(
                    str(Path(self.config.host_root) / "test-runs" / case.case_id)
                    in sequence(v.get("home"))
                    for v in containers
                    if v not in owned_containers
                )
            )
        )
        if contention and case is not None:
            self.interrupted = "Owned native resource collision detected"
            case.interruption = self.interrupted
            if enforce_ownership:
                msg = "Owned native resource collision detected"
                raise InterruptedError(msg)
        if (
            enforce_ownership
            and case is not None
            and owned_lobbies
            and owned_containers
            and owned_containers[0].get("running") is True
        ):
            try:
                require_running_pulse_route(self.service_health, case.lobby_id)
            except AudioObservationError as error:
                self.interrupted = str(error)
                raise InterruptedError(self.interrupted) from error
        record_pulse_exit(
            coordinator=self,
            case=case,
            owned_lobbies=owned_lobbies,
            owned_containers=owned_containers,
        )
        return {"lobbies": owned_lobbies, "containers": owned_containers}

    def pause(self, deadline: float) -> None:
        """Observe within a deadline without an off-by-one boundary action."""
        remaining = deadline - self.clock.now()
        if remaining <= 0:
            msg = "Phase deadline expired"
            raise NativeError(msg)
        self.clock.sleep(min(self.config.budgets.poll, remaining))

    @staticmethod
    def _require_resolved_startup(case: NativeCase) -> None:
        """Require observed startup before accepting create cancellation."""
        if not case.startup_resolved:
            msg = "Unresolved dispatched startup has no qualified cancellation barrier"
            raise NativeError(msg)

    def _confirm_absence(
        self,
        case: NativeCase,
        failures: list[str],
        remove_stopped: Callable[[], object],
    ) -> bool:
        """Prove independent absence before authorizing disposable state removal."""
        if not case.create_dispatched:
            return True
        deadline = (
            self.recovery_deadline.expires_at
            if self.recovery_deadline is not None
            else self.clock.now() + self.config.budgets.cleanup
        )
        removal_attempted = False
        try:
            while True:
                observed = self.discover(deadline, case, enforce_ownership=False)
                containers = [record(v) for v in sequence(observed.get("containers"))]
                lobbies = sequence(observed.get("lobbies"))
                if (
                    containers
                    and not removal_attempted
                    and all(
                        v.get("running") is False and v.get("paused") is False
                        for v in containers
                    )
                ):
                    remove_stopped()
                    removal_attempted = True
                if not lobbies and not containers:
                    self._require_resolved_startup(case)
                    return settle_service_case(
                        coordinator=self, case=case, deadline=deadline
                    )
                self.pause(deadline)
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            failures.append("Absence confirmation: " + str(error))
        return False

    def _cleanup_stop_container(
        self,
        case: NativeCase,
        failures: list[str],
        stop: Callable[[], object],
    ) -> None:
        """Stop only an owned container still present after fresh discovery."""
        try:
            observed = self.discover(
                self.clock.now() + self.config.budgets.call,
                case,
                enforce_ownership=False,
            )
            if sequence(observed.get("containers")):
                stop()
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            failures.append("Container stop discovery: " + str(error))

    def cleanup_case(self, case: NativeCase) -> None:
        """Attempt independent teardown steps even after evidence/stop failure."""
        self.phase = case.name + ":cleanup"
        case.reached_stages.append("cleanup")
        attempts: list[object] = []
        failures: list[str] = []

        # Foreground teardown uses independent call and absence budgets. Explicit
        # SSH recovery shares its deadline without inheriting any old clock.
        def attempt(action: str, **values: object) -> dict[str, object] | None:
            try:
                result = self.call(
                    action, self.clock.now() + self.config.budgets.call, case, **values
                )
                observation: dict[str, object] = {
                    "operation": action,
                    "status": "passed",
                }
                if result.get("already_absent") is True:
                    observation["already_absent"] = True
                attempts.append(observation)
            except (NativeError, OSError, ValueError, InterruptedError) as error:
                failures.append(action + ": " + str(error))
                attempts.append({"operation": action, "status": "failed"})
                return None
            else:
                return result

        attempt("revoke")
        collect_final(coordinator=self, case=case)
        # Recover even a lost create response using the exact runner record, profile,
        # label, immutable image and effective state evidence. Never retry create.
        try:
            self.discover(
                self.clock.now() + self.config.budgets.call,
                case,
                enforce_ownership=False,
            )
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            failures.append("Ownership recovery: " + str(error))
        if case.lobby_id is not None:
            attempt("stop_lobby")
        if case.container_id is not None:
            # A stop may race Wolf's own removal. Fresh discovery distinguishes
            # confirmed absence from a failed inspect before another operation.
            self._cleanup_stop_container(
                case, failures, lambda: attempt("stop_container")
            )
        absent = self._confirm_absence(
            case, failures, lambda: attempt("remove_container")
        )
        removed = False
        if absent:
            removed = attempt("remove_state") is not None
        else:
            failures.append(
                "Disposable state retained because native absence/startup is unresolved"
            )
        case.cleanup = {
            "status": "passed" if absent and removed and not failures else "incomplete",
            "attempts": attempts,
            "errors": failures,
            "lobby_absent": absent,
            "container_absent": absent,
            "state_removed": removed,
            "startup_resolved": case.startup_resolved,
            "known_lobby_id": case.lobby_id,
            "known_container_id": case.container_id,
            "state_relative": "test-runs/" + case.case_id,
        }

    def run(self) -> dict[str, object]:
        """Protect original qualified inputs throughout all effectful consumption."""
        paths = tuple(
            Path(value.proof_path) for value in self.config.qualified_inputs.values()
        )
        with protect_evidence(paths):
            for value in self.config.qualified_inputs.values():
                if (
                    load_qualification(coordinator=self, path=Path(value.proof_path))
                    != value
                ):
                    message = "Qualified evidence changed before authorized use"
                    raise NativeError(message)
            try:
                result = run_serial(coordinator=self)
                retention_pass(coordinator=self)
                return result
            finally:
                if self.context is not None:
                    self.context.close()
