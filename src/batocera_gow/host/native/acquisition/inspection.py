"""Acquire current container, stock and input-actor admission proof."""

from pathlib import Path

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native.validation.audio_contracts import AudioObservationError
from batocera_gow.host.native.validation.container import (
    validate_container_devices,
    validate_container_environment,
    validate_container_mounts,
    validate_container_process,
)
from batocera_gow.host.native.validation.input import (
    validate_credentials,
    validate_uinput_actors,
)
from batocera_gow.host.native.validation.pulse_routes import (
    require_inspected_pulse_route,
)
from batocera_gow.runtime.emulators.media.roots import EffectiveMount


def inspect(coordinator: CoordinationState, case: NativeCase, deadline: float) -> None:
    """Validate current owned-container isolation and independently live actors."""
    inspection = coordinator.call("inspect", deadline, case)
    container = record(inspection.get("container"))
    config, host = (
        record(container.get("Config")),
        record(container.get("HostConfig")),
    )
    validate_container_process(
        case=case, container=container, settings=coordinator.config
    )
    validate_container_mounts(
        case=case,
        inspection=inspection,
        definition=coordinator.active_definition,
        preflight=coordinator.preflight,
        settings=coordinator.config,
    )
    validate_container_environment(
        case=case, config=config, settings=coordinator.config
    )
    validate_container_devices(host, preflight=coordinator.preflight)
    if case.pulse_inspection is None:
        capture_pulse_inspection(
            coordinator=coordinator, case=case, container=container
        )
    integrity = coordinator.call(
        "integrity", deadline, case, inventory=coordinator.config.inventory
    )
    credentials = validate_credentials(integrity, settings=coordinator.config)
    validate_uinput_actors(
        integrity=integrity, credentials=credentials, settings=coordinator.config
    )
    case.isolation = {
        "private_pid_ipc_network": True,
        "default_seccomp": True,
        "shared_memory_bytes": host.get("ShmSize"),
        "capabilities": host.get("CapAdd"),
        "automatic_home_udev": True,
        "readonly_content": True,
        "effective_mounts": [
            {
                "destination": mount.destination,
                "kind": mount.kind,
                "writable": mount.writable,
            }
            for mount in (
                EffectiveMount.from_docker(value)
                for value in sequence(container.get("Mounts"))
            )
        ],
        "packaged_integrity": integrity,
    }


def capture_pulse_inspection(
    coordinator: CoordinationState, case: NativeCase, container: dict[str, object]
) -> None:
    """Retain the owned container's actual Pulse configuration and bind."""
    target = Path(text(coordinator.preflight.get("runtime_local"))) / "pulse-socket"
    mounts = [
        {key: mount.get(key) for key in ("Source", "Destination", "Type")}
        for value in sequence(container.get("Mounts"))
        if (mount := record(value)).get("Destination") == str(target)
    ]
    config = record(container.get("Config"))
    environment = [
        value
        for value in sequence(config.get("Env"))
        if text(value).partition("=")[0]
        in ("PULSE_SERVER", "PULSE_SINK", "PULSE_SOURCE")
    ]
    observation = {
        "container_id": container.get("Id"),
        "lobby_id": case.lobby_id,
        "environment": environment,
        "mounts": mounts,
        "origin": coordinator.service_health_observations[-1],
    }
    case.pulse_inspection = observation
    try:
        require_inspected_pulse_route(
            proof=observation,
            health=coordinator.service_health,
            preflight=coordinator.preflight,
            identities=(case.lobby_id, case.container_id),
        )
    except AudioObservationError as error:
        message = "Pulse route is unproven for the inspected owned container"
        coordinator.interrupted = message
        raise InterruptedError(message) from error
