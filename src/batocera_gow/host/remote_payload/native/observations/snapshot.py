"""Bounded native snapshot observation."""

import re
from pathlib import Path

from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
    text,
)
from batocera_gow.host.native.validation.audio_contracts import AudioObservationError
from batocera_gow.host.native.validation.pulse_views import (
    pulse_module_withdrawal_preserves_protected,
)
from batocera_gow.host.remote_payload.native.observations import (
    pulse as observation_pulse,
)
from batocera_gow.host.remote_payload.native.observations import (
    pulse_pairs as observation_pulse_pairs,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)


def snapshot(context: ObservationContext) -> dict[str, object]:
    """Return minimal discovery fields, never raw session/config/env records."""
    original, observed = _snapshot_once(context)
    health = record(original["health"])
    vanished = _split_pulse_default(context, record(health["pulse_audio"]))
    nondefault = vanished is None
    if nondefault:
        vanished = _split_pulse_app(context=context, health=health, observed=observed)
    owned = _pulse_transition_owner(context=context, observed=observed, sink=vanished)
    if owned is None:
        return original
    # Reobserve the entire read-only snapshot once, within the existing
    # operation budget. Docker app routes can disappear with the sink.
    fresh, current = _snapshot_once(context)
    after = record(fresh["health"])
    audio = record(after["pulse_audio"])
    container_running = any(
        row.get("Id") == owned and record(row.get("State")).get("Running") is True
        for row in current
    )
    lobby_present = any(
        record(row).get("id") == context.request.get("lobby_id")
        for row in sequence(fresh["lobbies"])
    )
    # Pulse can withdraw before Wolf removes the lobby. Keep the fresh
    # lobby rows intact so callers still have to verify owned absence.
    admitted = (
        audio.get("healthy") is True
        and not container_running
        and all(
            after.get(key) == value
            for key, value in health.items()
            if key != "pulse_audio"
        )
        and not any(
            record(row).get("name") == vanished
            for row in sequence(record(audio["raw"])["sinks"])
        )
    )
    if admitted and nondefault and vanished is not None:
        remaining = any(row.get("Id") == owned for row in current)
        admitted = not remaining or observation_pulse_pairs.observed_pulse_app_exit(
            current, owned
        )
        try:
            admitted = admitted and pulse_module_withdrawal_preserves_protected(
                record(health["pulse_audio"]), audio, sink=vanished
            )
        except AudioObservationError:
            admitted = False
    selected = fresh if admitted else original
    selected["pulse_transition"] = {
        "admitted": admitted,
        "discarded_health": health if admitted else after,
        "reobserved_owned_lobby_present": lobby_present,
        "reobserved_owned_container_running": container_running,
    }
    return selected


def _split_pulse_app(
    context: ObservationContext,
    health: dict[str, object],
    observed: list[dict[str, object]],
) -> str | None:
    """Identify an owned app whose endpoint reads precede module removal."""
    audio = record(health["pulse_audio"])
    healthy = audio.get("healthy") is True
    if not healthy and record(audio["failure"]).get("message") not in (
        "Configured audio module is missing or ambiguous",
        "Configured audio endpoint is missing or ambiguous",
    ):
        return None
    lobby = context.request.get("lobby_id")
    container = context.request.get("container_id")
    if not isinstance(lobby, str) or not isinstance(container, str):
        return None
    if healthy and not observation_pulse_pairs.observed_pulse_app_exit(
        observed, container
    ):
        return None
    sink = "virtual_sink_" + lobby
    source = sink + ".monitor"
    raw = record(audio["raw"])
    routes = [record(row) for row in sequence(raw["routes"])]
    positions = [
        index
        for index, row in enumerate(routes)
        if row.get("sink") == sink or row.get("source") == source
    ]
    if healthy:
        if positions or any(
            isinstance(argument := record(row).get("argument"), str)
            and "sink_name=" + sink in argument.split()
            for row in sequence(raw["modules"])
        ):
            return None
    elif not _split_pulse_app_route(
        context=context,
        audio=audio,
        routes=routes,
        positions=positions,
        sink=sink,
    ):
        return None
    responses = raw if healthy else record(raw["responses"])
    sinks = [record(row) for row in sequence(responses["sinks"])]
    sources = [record(row) for row in sequence(responses["sources"])]
    pair = [row for row in sinks if row.get("name") == sink]
    monitors = [row for row in sources if row.get("name") == source]
    if not pair and not monitors:
        # Only an exact, stale app route can identify a fully withdrawn pair.
        eligible = not healthy
    else:
        eligible = observation_pulse_pairs.listed_withdrawing_pulse_pair(
            sinks=pair, sources=monitors, name=sink
        ) and not any(
            row.get("name") not in (sink, source)
            and row.get("owner_module") == (pair or monitors)[0]["owner_module"]
            for rows in (sinks, sources)
            for row in rows
        )
    return sink if eligible else None


def _split_pulse_app_route(
    context: ObservationContext,
    audio: dict[str, object],
    routes: list[dict[str, object]],
    positions: list[int],
    sink: str,
) -> bool:
    """Join the stale non-default app route to the exact inspected actor."""
    raw = record(audio["raw"])
    apps = sequence(raw["app_containers"])
    return (
        len(positions) == 1
        and positions[0] != 0
        and len(routes) == len(apps) + 1
        and apps[positions[0] - 1] == context.request.get("container_id")
        and routes[positions[0]]
        == {"server": audio["server"], "sink": sink, "source": sink + ".monitor"}
    )


def _pulse_transition_owner(
    context: ObservationContext, observed: list[dict[str, object]], sink: str | None
) -> str | None:
    """Only a pinned case container may account for disappearing audio."""
    container = context.request.get("container_id")
    token = context.request.get("token")
    case = context.request.get("case_id")
    if (
        not sink
        or not isinstance(container, str)
        or not token
        or not isinstance(case, str)
    ):
        return None
    home = str(Path(text(context.request.get("host_root"))) / "test-runs" / case)
    for row in observed:
        if row.get("Id") != container:
            continue
        if row.get("Image") != context.request.get("image"):
            return None
        config = record(row.get("Config"))
        labels = record(config.get("Labels") or {})
        homes = [
            mount.get("Source")
            for value in sequence(row.get("Mounts"))
            if (mount := record(value)).get("Destination") == "/home/retro"
        ]
        env = observation_pulse.pulse_environment(row)
        if (
            labels.get("io.gow.integration.owner") == token
            and homes == [home]
            and env.get("PULSE_SINK") == sink
            and env.get("PULSE_SOURCE") == sink + ".monitor"
        ):
            return container
        return None
    # Wolf can remove the owned container before Pulse finishes removing
    # the lobby's independently named null sink. In that order use the
    # original case request's already-pinned lobby and container IDs.
    lobby = context.request.get("lobby_id")
    if (
        isinstance(lobby, str)
        and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", lobby)
        and isinstance(context.request.get("runner"), dict)
        and sink == "virtual_sink_" + lobby
    ):
        return container
    return None


def _split_pulse_default(
    context: ObservationContext, audio: dict[str, object]
) -> str | None:
    """Recognize a split read of the test-owned default during withdrawal."""
    if audio.get("healthy") is not False:
        return None
    try:
        failure = record(audio["failure"]).get("message")
        if failure not in (
            "Configured audio endpoint is missing or ambiguous",
            "Configured audio module is missing or ambiguous",
        ):
            return None
        raw = record(audio["raw"])
        responses = record(raw["responses"])
        info = record(responses["info"])
        sink = info.get("default_sink_name")
        source = info.get("default_source_name")
        sinks = [record(row) for row in sequence(responses["sinks"])]
        sources = [record(row) for row in sequence(responses["sources"])]
        if not (
            isinstance(sink, str)
            and sink != "auto_null"
            and source == sink + ".monitor"
        ):
            return None
        if failure == "Configured audio module is missing or ambiguous":
            # The later module query saw only the restored fallback.
            # snapshot() still has to prove this lobby's withdrawal.
            split = (
                len(sinks) == len(sources) == 1
                and _only_owned_pulse_routes(context=context, audio=audio, sink=sink)
                and observation_pulse_pairs.listed_pulse_pair(
                    sink=sinks[0], source=sources[0], name=sink
                )
                and observation_pulse_pairs.listed_pulse_idle_modules(
                    sequence(responses["modules"])
                )
            )
        else:
            split = _split_pulse_endpoints(
                context=context, audio=audio, sink=sink, sinks=sinks, sources=sources
            )
    except (KeyError, NativeError):
        return None
    else:
        return sink if split else None


def _only_owned_pulse_routes(
    context: ObservationContext, audio: dict[str, object], sink: str
) -> bool:
    """Require the default alone or one identical route from the exact case app."""
    raw = record(audio["raw"])
    routes = sequence(raw["routes"])
    apps = raw["app_containers"]
    container = context.request.get("container_id")
    route = {"server": audio["server"], "sink": sink, "source": sink + ".monitor"}
    return (routes == [route] and apps == []) or (
        routes == [route, route] and isinstance(container, str) and apps == [container]
    )


def _split_pulse_endpoints(
    context: ObservationContext,
    audio: dict[str, object],
    sink: str,
    sinks: list[dict[str, object]],
    sources: list[dict[str, object]],
) -> bool:
    """Recognize a stale default whose monitor or whole pair vanished."""
    source = sink + ".monitor"
    if any(row.get("name") == source for row in sources):
        return False
    remaining_count = sum(row.get("name") == sink for row in sinks)
    if remaining_count == 0:
        # A missing default can mask another missing configured route.
        raw = record(audio["raw"])
        return (
            _only_owned_pulse_routes(context=context, audio=audio, sink=sink)
            and len(sinks) == len(sources) == 1
            and observation_pulse_pairs.listed_pulse_idle_pair(
                sink=sinks[0],
                source=sources[0],
                modules=sequence(record(raw["responses"])["modules"]),
            )
        )
    if remaining_count != 1:
        return False
    remaining = {text(row.get("name")) for row in sinks}
    remaining.discard(sink)
    remaining.add("auto_null")
    return any(
        isinstance(link := row.get("monitor_source"), str) and link in remaining
        for row in sources
    )


def _snapshot_once(
    context: ObservationContext,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    sessions = sequence(context.api("sessions").get("sessions"))
    lobbies = [record(v) for v in sequence(context.api("lobbies").get("lobbies"))]
    selected = []
    for lobby in lobbies:
        runner = record(lobby.get("runner"))
        # Keep the exact runner for owned-lobby comparisons.
        selected.append(
            {
                "id": text(lobby.get("id")),
                "name": text(lobby.get("name")),
                "profile": text(lobby.get("started_by_profile_id")),
                "pin_required": lobby.get("pin_required"),
                "connected": len(sequence(lobby.get("connected_sessions"))),
                "runner": runner,
            }
        )
    containers = []
    observed = context.inspect_all()
    for container in observed:
        config = record(container.get("Config"))
        state = record(container.get("State"))
        mounts = [record(v) for v in sequence(container.get("Mounts"))]
        labels = record(config.get("Labels") or {})
        containers.append(
            {
                "id": text(container.get("Id")),
                "name": text(container.get("Name")),
                "image": text(container.get("Image")),
                "running": state.get("Running"),
                "paused": state.get("Paused"),
                "status": state.get("Status"),
                "owner": labels.get("io.gow.integration.owner"),
                "home": [
                    m.get("Source")
                    for m in mounts
                    if str(m.get("Destination", "")).rstrip("/") == "/home/retro"
                ],
                "native": any(
                    str(m.get("Destination", "")).rstrip("/")
                    in ("/home/retro", "/run/udev")
                    for m in mounts
                )
                or bool(
                    re.search(
                        r"_(?:[0-9]+|[0-9a-fA-F-]{36})$",
                        str(container.get("Name", "")),
                    )
                ),
            }
        )
    return (
        {
            "health": observation_pulse.service_health(context, observed),
            "session_count": len(sessions),
            "lobbies": selected,
            "containers": containers,
        },
        observed,
    )
