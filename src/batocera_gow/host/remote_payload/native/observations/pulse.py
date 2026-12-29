"""Bounded native pulse observation."""

import json
from pathlib import Path

from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
    text,
)
from batocera_gow.host.native.validation.audio_contracts import AudioObservationError
from batocera_gow.host.native.validation.pulse_discovery import discover_audio
from batocera_gow.host.remote_payload.native.observations import (
    failures as observation_failures,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)


def service_health(
    context: ObservationContext, observed: list[dict[str, object]]
) -> dict[str, object]:
    """Query the pinned running Wolf and its real embedded Pulse protocol."""
    wolves = [
        c
        for c in observed
        if c.get("Id") == text(context.wolf)
        or c.get("Name") == "/" + text(context.wolf)
    ]
    if len(wolves) != 1:
        msg = "Expected one independently observed Wolf service"
        raise NativeError(msg)
    wolf = wolves[0]
    state = record(wolf.get("State"))
    environment = sequence(record(wolf.get("Config")).get("Env"))
    env = dict(text(v).split("=", 1) for v in environment if "=" in text(v))
    local, host, _driver = context.runtime_mounts(
        env, [record(m) for m in sequence(wolf.get("Mounts"))]
    )
    identifier = text(wolf.get("Id"))
    healthy: dict[str, object] = {
        "wolf_id": identifier,
        "wolf_started": state.get("StartedAt"),
        "wolf_running": state.get("Running") is True
        and state.get("Paused") is not True
        and state.get("Restarting") is not True,
        "pulse_socket": (host / "pulse-socket").is_socket(),
    }
    healthy["pulse_audio"] = _pulse_health(
        context=context,
        identifier=identifier,
        local=local,
        host=host,
        observed=observed,
    )
    return healthy


def _pulse_health(
    context: ObservationContext,
    *,
    identifier: str,
    local: Path,
    host: Path,
    observed: list[dict[str, object]],
) -> dict[str, object]:
    """Keep complete private query responses even when later discovery fails."""
    server = "unix:" + str(local / "pulse-socket")
    queries: dict[str, object] = {}
    responses: dict[str, object] = {}
    routes: list[dict[str, str]] = []
    app_containers: list[object] = []
    try:
        for kind in ("info", "sinks", "sources", "modules"):
            completed = context.command_result(
                [
                    "docker",
                    "exec",
                    identifier,
                    "timeout",
                    "5",
                    "pactl",
                    "--server=" + server,
                    "--format=json",
                    *(["info"] if kind == "info" else ["list", kind]),
                ]
            )
            queries[kind] = {
                "status": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
            if completed.returncode != 0:
                message = "Required Pulse query failed"
                raise AudioObservationError(message)
            responses[kind] = json.loads(completed.stdout)
        routes, app_containers = _pulse_routes(
            server=server,
            socket=host / "pulse-socket",
            information=record(responses["info"]),
            observed=observed,
        )
        return discover_audio(
            server=server,
            routes=routes,
            query_results=queries,
        )
    except (NativeError, OSError, ValueError) as error:
        return {
            "schema": 1,
            "server": server,
            "healthy": False,
            "raw": {
                "queries": queries,
                "responses": responses,
                "routes": routes,
                "app_containers": app_containers,
            },
            "failure": observation_failures.private_error("pulse-health", error),
        }


def pulse_environment(container: dict[str, object]) -> dict[str, str]:
    """Reject duplicate configured Pulse variables before resolving routes."""
    environment: dict[str, str] = {}
    for value in sequence(record(container.get("Config")).get("Env", [])):
        key, separator, item = text(value).partition("=")
        if separator and key.startswith("PULSE_"):
            if key in environment:
                message = "Configured Pulse route is ambiguous"
                raise AudioObservationError(message)
            environment[key] = item
    return environment


def _pulse_routes(
    *,
    server: str,
    socket: Path,
    information: dict[str, object],
    observed: list[dict[str, object]],
) -> tuple[list[dict[str, str]], list[object]]:
    """Bind defaults and configured apps to this socket, retaining app IDs."""
    routes = [
        {
            "server": server,
            "sink": text(information.get("default_sink_name")),
            "source": text(information.get("default_source_name")),
        }
    ]
    app_containers: list[object] = []
    for container in observed:
        if record(container.get("State")).get("Running") is not True:
            continue
        environment = pulse_environment(container)
        address = environment.get("PULSE_SERVER", "").removeprefix("unix:")
        if not address.startswith("/"):
            continue
        candidate = Path(address)
        bindings = []
        for value in sequence(container.get("Mounts")):
            mount = record(value)
            destination = Path(text(mount.get("Destination")))
            if candidate.is_relative_to(destination):
                bindings.append((destination, Path(text(mount.get("Source")))))
        if not bindings:
            continue
        destination, source = max(bindings, key=lambda pair: len(pair[0].parts))
        if source / candidate.relative_to(destination) != socket:
            continue
        app_containers.append(container.get("Id"))
        routes.append(
            {
                "server": server,
                "sink": text(environment.get("PULSE_SINK")),
                "source": text(environment.get("PULSE_SOURCE")),
            }
        )
    return routes, app_containers
