"""Independent owned-resource observations and Pulse preservation."""

import json
import uuid
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.live import case_ownership
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native.validation.audio_contracts import (
    AudioObservationError,
    PulseRoutePresentError,
    PulseSample,
)
from batocera_gow.host.native.validation.pulse_discovery import require_service_health
from batocera_gow.host.native.validation.pulse_preservation import (
    require_pulse_case_preservation,
)
from batocera_gow.host.native.validation.pulse_routes import require_absent_pulse_route


def snapshot_rows(
    coordinator: CoordinationState, deadline: float, case: NativeCase | None
) -> tuple[dict[str, object], list[dict[str, object]], list[dict[str, object]]]:
    """Require complete independently observed session, lobby and container rows."""
    snapshot = coordinator.call("snapshot", deadline, case)
    if type(snapshot.get("session_count")) is not int:
        msg = "Incomplete session discovery"
        raise NativeError(msg)
    lobbies = [record(v) for v in sequence(snapshot.get("lobbies"))]
    containers = [record(v) for v in sequence(snapshot.get("containers"))]
    health = record(snapshot.get("health"))
    transition = snapshot.get("pulse_transition")
    if transition is not None:
        coordinator.artifacts.put(
            "pulse-transition-" + uuid.uuid4().hex + ".json",
            json.dumps(record(transition)).encode("utf-8") + b"\n",
        )
    observation = "service-health-" + uuid.uuid4().hex + ".json"
    coordinator.artifacts.put(observation, json.dumps(health).encode("utf-8") + b"\n")
    origin = (
        (coordinator.artifacts.path / observation)
        .relative_to(coordinator.report_artifact_root)
        .as_posix()
    )
    coordinator.service_health_observations.append(origin)
    if (
        coordinator.active_definition is not None
        and coordinator.active_definition.adapter == "session"
    ):
        phase = coordinator.phase.removeprefix(
            coordinator.active_definition.legacy_name + ":"
        )
        coordinator.pulse_samples.append(PulseSample(phase, origin, health))
    try:
        require_service_health(health)
    except AudioObservationError as error:
        message = "Native Wolf/Pulse health or service identity failed"
        raise NativeError(message) from error
    if health.get("wolf_id") != coordinator.wolf_id or (
        coordinator.service_health
        and any(
            health.get(key) != coordinator.service_health.get(key)
            for key in ("wolf_id", "wolf_started")
        )
    ):
        msg = "Native Wolf/Pulse health or service identity failed"
        raise NativeError(msg)
    coordinator.service_health = health
    return snapshot, lobbies, containers


def find_owned_containers(
    coordinator: CoordinationState,
    containers: list[dict[str, object]],
    case: NativeCase | None,
) -> list[dict[str, object]]:
    """Match independent container owner, immutable image and home identities."""
    owned_containers: list[dict[str, object]] = []
    for container in containers:
        if (
            case is not None
            and container.get("owner") == case.token
            and container.get("image") == coordinator.config.image
            and container.get("home")
            == [str(Path(coordinator.config.host_root) / "test-runs" / case.case_id)]
        ):
            owned_containers.append(container)
        elif case is not None and (
            container.get("owner") == case.token
            or container.get("id") == case.container_id
        ):
            msg = "Observed owned container identity changed"
            raise InterruptedError(msg)
    return owned_containers


def bind_observed_resources(
    case: NativeCase,
    owned_lobbies: list[dict[str, object]],
    owned_containers: list[dict[str, object]],
) -> None:
    """Bind discovered identities and require observed actual startup."""
    if owned_lobbies:
        observed = text(owned_lobbies[0].get("id"))
        if case.lobby_id is not None and case.lobby_id != observed:
            msg = "Lobby identity changed"
            raise NativeError(msg)
        case.lobby_id = observed
    if owned_containers:
        observed = text(owned_containers[0].get("id"))
        if case.container_id is not None and case.container_id != observed:
            msg = "Container identity changed"
            raise NativeError(msg)
        case.container_id = observed
        if owned_containers[0].get("running") is True:
            # Observing actual startup resolves a lost create response,
            # but an absent instantaneous scan never cancels dispatch.
            case.startup_resolved = True


def validate_container_activity(containers: list[dict[str, object]]) -> None:
    """Require complete discovery even when foreign activity is permitted."""
    for container in containers:
        if (
            type(container.get("running")) is not bool
            or type(container.get("paused")) is not bool
        ):
            msg = "Incomplete Docker activity discovery"
            raise NativeError(msg)


def record_pulse_exit(
    coordinator: CoordinationState,
    case: NativeCase | None,
    owned_lobbies: list[dict[str, object]],
    owned_containers: list[dict[str, object]],
) -> None:
    """Retain exact Docker exit state from the paired Pulse snapshot."""
    if (
        case is not None
        and coordinator.phase == case.name + ":scenario"
        and owned_lobbies
        and owned_containers
        and (actor := owned_containers[0]).get("running") is False
        and actor.get("paused") is False
        and actor.get("status") == "exited"
    ):
        case.pulse_exits.append(
            {
                "origin": coordinator.service_health_observations[-1],
                "lobby_id": owned_lobbies[0]["id"],
                "container_id": actor["id"],
                "running": actor["running"],
                "paused": actor["paused"],
                "status": actor["status"],
            }
        )


def admit_session_pulse(coordinator: CoordinationState, case: NativeCase) -> None:
    """Apply the common preservation gate once, after owned cleanup settles."""
    samples, coordinator.pulse_samples = coordinator.pulse_samples, []
    if coordinator.interrupted or case.cleanup.get("status") != "passed":
        return
    if not samples and not case.create_dispatched:
        return
    try:
        require_pulse_case_preservation(
            samples,
            preflight=coordinator.preflight,
            previous=coordinator.previous_pulse_sample,
            case={"ownership": case_ownership(case=case), "cleanup": case.cleanup}
            if case.create_dispatched
            else None,
            witnesses={
                "pulse_inspection": case.pulse_inspection,
                "pulse_absence": case.pulse_absence,
                "pulse_exits": case.pulse_exits,
            },
        )
    except AudioObservationError as error:
        coordinator.interrupted = str(error)
        case.diagnostic_failures.append(failure_record("service-preservation", error))
    else:
        coordinator.previous_pulse_sample = samples[-1]


def execute_preflight(coordinator: CoordinationState) -> None:
    """Admit shared session infrastructure before each independent case."""
    coordinator.phase = "preflight"
    coordinator.preflight = coordinator.call(
        "preflight",
        coordinator.clock.now() + coordinator.config.budgets.call,
        protected=[
            str(Path(coordinator.config.host_root) / "profile-data"),
            *(
                [coordinator.config.roots.roms, coordinator.config.roots.bios]
                if coordinator.config.roots is not None
                else []
            ),
        ],
    )
    coordinator.wolf_id = text(coordinator.preflight.get("wolf_id"))
    coordinator.discover(
        coordinator.clock.now() + coordinator.config.budgets.call, None
    )


def settle_service_case(
    coordinator: CoordinationState, case: NativeCase, deadline: float
) -> bool:
    """Observe withdrawal using only the remaining owned-absence budget."""
    absent = True
    failure: Exception | None = None
    try:
        while True:
            try:
                require_absent_pulse_route(coordinator.service_health, case.lobby_id)
            except PulseRoutePresentError:
                # Wolf can unload the sink after Docker and the lobby are gone.
                if coordinator.clock.now() < deadline:
                    coordinator.pause(deadline)
                if coordinator.clock.now() >= deadline:
                    raise
            else:
                break
            observed = coordinator.discover(deadline, case, enforce_ownership=False)
            absent = not (observed.get("lobbies") or observed.get("containers"))
            if not absent:
                failure = NativeError(
                    "Owned native resources reappeared during Pulse withdrawal"
                )
                break
    except (NativeError, OSError, ValueError, InterruptedError) as error:
        failure = error
    if failure is not None:
        coordinator.interrupted = coordinator.interrupted or str(failure)
        case.diagnostic_failures.append(failure_record("service-preservation", failure))
    else:
        case.pulse_absence = {
            "origin": coordinator.service_health_observations[-1],
            "lobby_id": case.lobby_id,
            "container_id": case.container_id,
            "lobbies": [],
            "containers": [],
        }
    # Audio failure does not invalidate independent Docker and lobby absence.
    return absent
