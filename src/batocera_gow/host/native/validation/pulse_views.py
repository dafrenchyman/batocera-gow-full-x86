"""Protected Pulse comparison views and exact owned-route separation."""

import re
from collections.abc import Mapping

from batocera_gow.host.native.validation.audio_contracts import (
    AudioObservationError,
    audio_name,
    audio_object,
    audio_rows,
)
from batocera_gow.host.native.validation.pulse_discovery import (
    discover_audio,
    pulse_endpoint,
    pulse_index_names,
    pulse_link,
    pulse_module_arguments,
    pulse_module_contract,
    require_audio_health,
)
from batocera_gow.host.native.validation.structured_preservation import structured_equal

_PULSE_INVALID_INDEX = (1 << 32) - 1


_PULSE_MAX_USEC = (1 << 64) - 1


_OPEN_PULSE_STATES = ("IDLE", "RUNNING")


_ENDPOINT_ROLES = (("sinks", "abstract"), ("sources", "monitor"))


_PULSE_UNORDERED = frozenset(
    {
        ("raw", "routes"),
        ("raw", "sinks"),
        ("raw", "sources"),
        ("raw", "modules"),
    }
)


def default_pulse_route(info: dict[str, object], server: object) -> dict[str, object]:
    """Read the selected server default route from its original information."""
    return {
        "server": server,
        "sink": audio_name(info.get("default_sink_name")),
        "source": audio_name(info.get("default_source_name")),
    }


def _require_unselected_pair(
    *,
    sink: dict[str, object],
    source: dict[str, object],
    modules: list[dict[str, object]],
    info: dict[str, object],
) -> None:
    """Validate the remaining endpoints after their mounted app route is gone."""
    name = audio_name(sink["name"])
    relations = [
        source[key] for key in ("monitor_of_sink", "monitor_source") if key in source
    ]
    if (
        sink.get("monitor_source") != source["name"]
        or not relations
        or any(relation != name for relation in relations)
    ):
        message = "Configured audio monitor routing differs"
        raise AudioObservationError(message)
    contract = pulse_module_contract(modules=modules, sink=name, idle_sink=None)
    pulse_endpoint(row=sink, role="abstract", contract=contract, information=info)
    pulse_endpoint(row=source, role="monitor", contract=contract, information=info)


def clocked_pulse_module(
    sink: dict[str, object],
    source: dict[str, object],
    modules: list[dict[str, object]],
) -> dict[str, object] | None:
    """Bind a reciprocal clocked pair to one module loaded for that sink."""
    name = sink["name"]
    links = [
        source[key] for key in ("monitor_of_sink", "monitor_source") if key in source
    ]
    if (
        source["name"] != str(name) + ".monitor"
        or sink.get("monitor_source") != source["name"]
        or not links
        or any(link != name for link in links)
        or any(
            row.get("driver") != "module-null-sink.c"
            or audio_object(row.get("properties")).get("device.class") != role
            for row, (_, role) in zip((sink, source), _ENDPOINT_ROLES, strict=True)
        )
    ):
        return None
    owner = sink.get("owner_module")
    if (
        type(owner) is not int
        or not 0 <= owner < _PULSE_INVALID_INDEX
        or type(source.get("owner_module")) is not int
        or source["owner_module"] != owner
    ):
        return None
    matches = [
        module
        for module in modules
        if module.get("name") == "module-null-sink"
        and pulse_module_arguments(module).get("sink_name") == name
    ]
    if len(matches) != 1:
        return None
    (module,) = matches
    # Full pactl 17 JSON omits module.index. Its short listing has it.
    if (
        "index" in module
        and (type(module["index"]) is not int or module["index"] != owner)
    ) or any(row is not module and row.get("index") == owner for row in modules):
        return None
    return module


def _runtime_readings(
    sinks: list[dict[str, object]],
    sources: list[dict[str, object]],
    modules: list[dict[str, object]],
) -> None:
    """Remove only identified Pulse17 telemetry from the comparison copies."""
    monitors = {row["name"]: row for row in sources}
    for sink in sinks:
        source = monitors.get(sink.get("monitor_source"))
        if source is None:
            continue
        module = clocked_pulse_module(sink=sink, source=source, modules=modules)
        if module is None or any(
            row is not sink
            and row is not source
            and row.get("owner_module") == sink["owner_module"]
            for rows in (sinks, sources)
            for row in rows
        ):
            continue
        # module-null-sink's pa__get_n_used uses pa_sink_linked_by, which
        # counts playback and monitor links. pactl renders this uint32 as text.
        counter = module.pop("usage_counter", None)
        if (
            not isinstance(counter, str)
            or re.fullmatch(r"(?:0|[1-9][0-9]{0,9})", counter) is None
            or int(counter) >= _PULSE_INVALID_INDEX
        ):
            message = "Original Pulse null-sink usage counter is invalid"
            raise AudioObservationError(message)
        for endpoint in (sink, source):
            # pactl's "configured" is the negotiated requested latency.
            # "actual" is a clock residual for the sink. core/source.c reads
            # the inverse signed sink residual for its monitor, clamped at 0.
            latency = audio_object(endpoint.get("latency"))
            for key in ("actual", "configured"):
                usec = latency.pop(key, None)
                if (
                    not isinstance(usec, (int, float))
                    or isinstance(usec, bool)
                    or not 0 <= usec <= _PULSE_MAX_USEC
                ):
                    message = "Original Pulse null-sink latency reading is invalid"
                    raise AudioObservationError(message)
            endpoint["latency"] = latency
            # The core derives RUNNING vs IDLE from current stream use.
            # Suspension is a different state and remains in the comparison.
            state = endpoint.get("state")
            if state in _OPEN_PULSE_STATES:
                endpoint["state"] = "IDLE"
            elif state != "SUSPENDED":
                message = "Original Pulse null-sink state is invalid"
                raise AudioObservationError(message)


def split_owned_pulse_audio(
    *,
    raw: dict[str, object],
    sink_name: str,
    default: dict[str, object],
    allow_unselected: bool = False,
) -> tuple[dict[str, object], bool]:
    """Separate the exact owned pair, its module and any route selecting it."""
    source_name = sink_name + ".monitor"
    info = audio_object(raw["info"])
    current_default = default_pulse_route(info, default["server"])
    routes = audio_rows(raw["routes"])
    if not routes or routes[0] != current_default:
        message = "Original Pulse default route is missing or inconsistent"
        raise AudioObservationError(message)
    owned: dict[str, object] = {}
    for key, name in (("sinks", sink_name), ("sources", source_name)):
        rows = audio_rows(raw[key])
        owned[key] = next((row for row in rows if row["name"] == name), None)
        raw[key] = [row for row in rows if row["name"] != name]
    modules = audio_rows(raw["modules"])
    matches = [
        module
        for module in modules
        if pulse_module_arguments(module).get("sink_name") == sink_name
    ]
    apps = [
        row
        for row in routes[1:]
        if row["sink"] == sink_name or row["source"] == source_name
    ]
    is_default = (
        current_default["sink"] == sink_name or current_default["source"] == source_name
    )
    if not (matches or apps or is_default or any(owned.values())):
        return {}, False
    sink, source = audio_object(owned["sinks"]), audio_object(owned["sources"])
    owner = sink.get("owner_module")
    route = {"server": default["server"], "sink": sink_name, "source": source_name}
    if (
        len(matches) != 1
        or matches[0].get("name") != "module-null-sink"
        or type(owner) is not int
        or not 0 <= owner < _PULSE_INVALID_INDEX
        or type(source.get("owner_module")) is not int
        or source["owner_module"] != owner
        or (
            "index" in matches[0]
            and (type(matches[0]["index"]) is not int or matches[0]["index"] != owner)
        )
        or any(
            module.get("index") == owner
            for module in modules
            if module is not matches[0]
        )
        or any(
            row.get("owner_module") == owner
            for key in ("sinks", "sources")
            for row in audio_rows(raw[key])
        )
        or (is_default and current_default != route)
        or len(apps) > 1
        or (apps and apps[0] != route)
        or not (is_default or apps or allow_unselected)
    ):
        message = "Original Pulse lobby route is ambiguous, unowned, or unhealthy"
        raise AudioObservationError(message)
    if not (is_default or apps):
        _require_unselected_pair(sink=sink, source=source, modules=matches, info=info)
    if is_default:
        info.update(
            default_sink_name=default["sink"], default_source_name=default["source"]
        )
    raw["info"] = info
    raw["routes"] = [
        default if is_default else current_default,
        *(row for row in routes[1:] if row != route),
    ]
    raw["modules"] = [module for module in modules if module is not matches[0]]
    return {**owned, "module": matches[0]}, bool(apps)


def normalize_pulse_links(
    raw: dict[str, object],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Rekey endpoint indices and reciprocal links on a private comparison copy."""
    sinks, sources = audio_rows(raw["sinks"]), audio_rows(raw["sources"])
    sink_names, source_names = pulse_index_names(sinks), pulse_index_names(sources)
    raw["sinks"], raw["sources"] = sinks, sources
    for rows, links, keys in (
        (sinks, source_names, ("monitor_source",)),
        (sources, sink_names, ("monitor_source", "monitor_of_sink")),
    ):
        for row in rows:
            row["index"] = row["name"]
            for key in keys:
                if key not in row:
                    continue
                # An ordinary source with no monitor sink keeps its sentinel.
                if (
                    rows is sources
                    and row[key] == "n/a"
                    and audio_object(row.get("properties")).get("device.class")
                    != "monitor"
                ):
                    continue
                row[key] = pulse_link(row[key], links)
    return sinks, sources


def protected_pulse_view(
    value: object,
    *,
    sink: str | None = None,
    default: dict[str, object] | None = None,
    allow_unselected: bool = False,
    withdrawn_sink: str | None = None,
) -> tuple[dict[str, object], dict[str, object], bool]:
    """Validate original proof and separate only admitted owned audio changes."""
    observation = require_audio_health(value)
    raw = audio_object(observation["raw"])
    info = audio_object(raw["info"])
    # PulseAudio 17 pactl's info callback reports pa_context_get_index(c),
    # the querying client's own index, not an audio endpoint or stream.
    client = info.pop("client_index", None)
    if type(client) is not int or not 0 <= client < _PULSE_INVALID_INDEX:
        message = "Original Pulse info client index is invalid"
        raise AudioObservationError(message)
    raw["info"] = info
    if withdrawn_sink is not None:
        for key, name in (
            ("sinks", withdrawn_sink),
            ("sources", withdrawn_sink + ".monitor"),
        ):
            raw[key] = [row for row in audio_rows(raw[key]) if row["name"] != name]
    sinks, sources = normalize_pulse_links(raw)
    modules = audio_rows(raw["modules"])
    if info.get("server_version") == "17.0":
        _runtime_readings(sinks=sinks, sources=sources, modules=modules)
    raw["modules"] = modules
    owned, routed = (
        split_owned_pulse_audio(
            raw=raw, sink_name=sink, default=default, allow_unselected=allow_unselected
        )
        if sink is not None and default is not None
        else ({}, False)
    )
    queries = audio_object(raw["queries"])
    for kind in ("info", "sinks", "sources", "modules"):
        queries[kind] = {
            key: item
            for key, item in audio_object(queries[kind]).items()
            if key != "stdout"
        }
    raw["queries"] = queries
    # Parsed stdout is already in the comparison, authenticated by rediscovery.
    # `required` follows the original default/application selection rather
    # than the protected view.
    return {"server": observation["server"], "raw": raw}, owned, routed


def assess_audio_preservation(before: object, after: object) -> dict[str, object]:
    """Compare original audio proof outside an owned lobby transition."""
    return pulse_preservation_assessment(
        equivalent=pulse_equal(
            protected_pulse_view(before)[0], protected_pulse_view(after)[0]
        )
    )


def pulse_module_withdrawal_preserves_protected(
    before: Mapping[str, object], after: object, *, sink: str
) -> bool:
    """Compare only the readable protected audio in an owned module-first split."""
    raw = audio_object(before["raw"])
    routes = audio_rows(raw["routes"])
    source = sink + ".monitor"
    protected = discover_audio(
        server=audio_name(before["server"]),
        routes=[
            {key: audio_name(row.get(key)) for key in ("server", "sink", "source")}
            for row in routes
            if row.get("sink") != sink and row.get("source") != source
        ],
        query_results=raw["queries"],
    )
    protected_raw = audio_object(protected["raw"])
    if any(
        pulse_module_arguments(row).get("sink_name") == sink
        for row in audio_rows(protected_raw["modules"])
    ):
        return False
    normalized = protected_pulse_view(protected, withdrawn_sink=sink)[0]
    return pulse_equal(normalized, protected_pulse_view(after)[0])


def pulse_equal(left: object, right: object) -> bool:
    """Compare complete protected Pulse views with declared unordered inventories."""
    return structured_equal(left=left, right=right, path=(), unordered=_PULSE_UNORDERED)


def original_pulse_default(value: object) -> dict[str, object]:
    """Read the default route from the original recorded audio proof."""
    audio = audio_object(value)
    info = audio_object(audio_object(audio.get("raw")).get("info"))
    return default_pulse_route(info, audio.get("server"))


def pulse_preservation_assessment(*, equivalent: bool) -> dict[str, object]:
    """Record the unchanged versioned owned-route preservation result."""
    return {"schema": 1, "rule": "pulse-owned-route-v3", "equivalent": equivalent}
