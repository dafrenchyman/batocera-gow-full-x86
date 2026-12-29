"""Exact owned Pulse route, inspection and withdrawal proof."""

import re
from collections.abc import Mapping
from pathlib import PurePosixPath

from batocera_gow.host.native.validation.audio_contracts import (
    AudioObservationError,
    PulseRoutePresentError,
    audio_name,
    audio_object,
    audio_rows,
)
from batocera_gow.host.native.validation.pulse_views import (
    normalize_pulse_links,
    original_pulse_default,
    split_owned_pulse_audio,
)


def lobby_pulse_sink(lobby: object) -> str:
    """Derive the exact owned sink from a valid original lobby identity."""
    if (
        not isinstance(lobby, str)
        or re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", lobby) is None
    ):
        message = "Original Pulse lobby identity is unavailable"
        raise AudioObservationError(message)
    return "virtual_sink_" + lobby


def owned_pulse_sink(ownership: object, cleanup: object) -> str:
    """Require settled original ownership and cleanup before separating its sink."""
    owner, settled = audio_object(ownership), audio_object(cleanup)
    lobby, container = owner.get("lobby_id"), owner.get("container_id")
    case = audio_name(owner.get("case_id"))
    if (
        not isinstance(container, str)
        or re.fullmatch(r"[a-f0-9]{64}", container) is None
        or not audio_object(owner.get("state_identity"))
        or not all(
            owner.get(key) is True for key in ("create_dispatched", "startup_resolved")
        )
        or settled.get("status") != "passed"
        or settled.get("errors") != []
        or settled.get("known_lobby_id") != lobby
        or settled.get("known_container_id") != container
        or settled.get("state_relative") != "test-runs/" + case
        or not all(
            settled.get(key) is True
            for key in (
                "lobby_absent",
                "container_absent",
                "state_removed",
                "startup_resolved",
            )
        )
    ):
        message = "Original Pulse lobby ownership or cleanup is incomplete"
        raise AudioObservationError(message)
    return lobby_pulse_sink(lobby)


def require_running_pulse_route(health: Mapping[str, object], lobby: object) -> None:
    """Require a unique mounted app route in already validated health evidence."""
    raw = audio_object(audio_object(health.get("pulse_audio")).get("raw"))
    routes = audio_rows(raw.get("routes"))
    sink = lobby_pulse_sink(lobby)
    app_routes = [
        route
        for route in routes[1:]
        if route["sink"] == sink or route["source"] == sink + ".monitor"
    ]
    expected = {
        "server": audio_object(health["pulse_audio"])["server"],
        "sink": sink,
        "source": sink + ".monitor",
    }
    if app_routes != [expected]:
        message = "Running owned lobby has no unique original configured Pulse route"
        raise AudioObservationError(message)


def require_inspected_pulse_route(
    *,
    proof: Mapping[str, object],
    health: Mapping[str, object],
    preflight: Mapping[str, object],
    identities: tuple[object, object],
) -> None:
    """Join a healthy aggregate observation to the exact inspected Docker app."""
    lobby, container = identities
    sink = lobby_pulse_sink(lobby)
    environment: dict[str, str] = {}
    values = proof.get("environment")
    if not isinstance(values, list):
        message = "Original inspected Pulse environment is unavailable"
        raise AudioObservationError(message)
    for item in values:
        if not isinstance(item, str):
            message = "Original inspected Pulse environment is malformed"
            raise AudioObservationError(message)
        key, separator, value = item.partition("=")
        if not separator or key in environment:
            message = "Original inspected Pulse environment is ambiguous"
            raise AudioObservationError(message)
        environment[key] = value
    host = PurePosixPath(audio_name(preflight.get("runtime_host")))
    local = PurePosixPath(audio_name(preflight.get("runtime_local")))
    socket = str(local / "pulse-socket")
    audio = audio_object(health.get("pulse_audio"))
    if (
        proof.get("container_id") != container
        or proof.get("lobby_id") != lobby
        or not host.is_absolute()
        or not local.is_absolute()
        or audio["server"] != "unix:" + socket
        or set(environment) != {"PULSE_SERVER", "PULSE_SINK", "PULSE_SOURCE"}
        or environment["PULSE_SERVER"].removeprefix("unix:") != socket
        or environment["PULSE_SINK"] != sink
        or environment["PULSE_SOURCE"] != sink + ".monitor"
        or proof.get("mounts")
        != [
            {
                "Source": str(host / "pulse-socket"),
                "Destination": socket,
                "Type": "bind",
            }
        ]
    ):
        message = "Original inspected container does not own its selected Pulse route"
        raise AudioObservationError(message)
    require_running_pulse_route(health, lobby)
    split_owned_pulse_audio(
        raw=audio_object(audio.get("raw")),
        sink_name=sink,
        default=original_pulse_default(audio),
    )


def require_absent_pulse_route(health: Mapping[str, object], lobby: object) -> None:
    """Require withdrawal in an already validated service observation."""
    audio = audio_object(health.get("pulse_audio"))
    raw = audio_object(audio["raw"])
    normalize_pulse_links(raw)
    owned, _ = split_owned_pulse_audio(
        raw=raw,
        sink_name=lobby_pulse_sink(lobby),
        default=original_pulse_default(audio),
        allow_unselected=True,
    )
    if owned:
        message = "Owned Pulse lobby route is still present after teardown"
        raise PulseRoutePresentError(message)
