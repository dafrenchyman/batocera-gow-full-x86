"""Selected-server Pulse discovery and strict, non-mutating preservation rules.

Raw query responses are private evidence. Assessments never rewrite their operands
or promote an original failed report. Only declared list paths are unordered.
"""

import copy
import json
import re
import shlex
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import PurePosixPath

_SAMPLE_SPECIFICATION_FIELDS = 3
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


class AudioObservationError(ValueError):
    """Configured logical audio or its independently queried proof is invalid."""


class PulseRoutePresentError(AudioObservationError):
    """A valid cleanup sample still contains the exact owned lobby route."""


@dataclass(frozen=True, slots=True)
class PulseSample:
    """An original service observation with its recorded phase and origin."""

    phase: str
    origin: str
    health: dict[str, object]


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(k, str) for k in value):
        message = "Audio observation is not an object"
        raise AudioObservationError(message)
    return {str(key): item for key, item in value.items()}


def _rows(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        message = "Audio observation is not an array"
        raise AudioObservationError(message)
    return [_object(row) for row in value]


def _name(value: object) -> str:
    if not isinstance(value, str) or not value or any(c.isspace() for c in value):
        message = "Audio logical name is unavailable"
        raise AudioObservationError(message)
    return value


def _unique(rows: list[dict[str, object]], name: str) -> dict[str, object]:
    matches = [row for row in rows if row.get("name") == name]
    if len(matches) != 1:
        message = "Configured audio endpoint is missing or ambiguous"
        raise AudioObservationError(message)
    return matches[0]


def _index_names(rows: list[dict[str, object]]) -> dict[int, str]:
    names: dict[int, str] = {}
    seen: set[str] = set()
    for row in rows:
        index, name = row.get("index"), _name(row.get("name"))
        if type(index) is not int or index < 0 or index in names or name in seen:
            message = "Audio endpoint identity is ambiguous"
            raise AudioObservationError(message)
        names[index] = name
        seen.add(name)
    return names


def _link(value: object, names: Mapping[int, str]) -> str:
    if type(value) is int:
        if value not in names:
            message = "Audio endpoint link is unresolved"
            raise AudioObservationError(message)
        return names[value]
    name = _name(value)
    if name not in names.values():
        message = "Audio endpoint link is unresolved"
        raise AudioObservationError(message)
    return name


def _module_arguments(module: dict[str, object]) -> dict[str, str]:
    argument = module.get("argument")
    if not isinstance(argument, str):
        message = "Audio module configuration is unavailable"
        raise AudioObservationError(message)
    arguments: dict[str, str] = {}
    try:
        fields = shlex.split(argument)
    except ValueError as error:
        message = "Audio module configuration is malformed"
        raise AudioObservationError(message) from error
    for item in fields:
        key, separator, value = item.partition("=")
        if not separator or key in arguments:
            message = "Audio module configuration is ambiguous"
            raise AudioObservationError(message)
        arguments[key] = value
    return arguments


def _null_sink_arguments(modules: list[dict[str, object]], sink: str) -> dict[str, str]:
    matches = []
    for module in modules:
        arguments = _module_arguments(module)
        if arguments.get("sink_name") == sink:
            if module.get("name") != "module-null-sink":
                message = "Configured audio endpoint has wrong role"
                raise AudioObservationError(message)
            matches.append(arguments)
    if len(matches) != 1:
        message = "Configured audio module is missing or ambiguous"
        raise AudioObservationError(message)
    return matches[0]


def _idle_format(sink: dict[str, object]) -> dict[str, str]:
    # module-always-sink omits format arguments. Use the actual endpoint,
    # not the daemon default: they can have different sample rates.
    specification = sink.get("sample_specification")
    channel_map = sink.get("channel_map")
    if not isinstance(channel_map, str) or not isinstance(specification, str):
        message = "Idle Pulse endpoint format is unavailable"
        raise AudioObservationError(message)
    fields = re.fullmatch(
        r"(u8|alaw|ulaw|(?:s16|s24|s24-32|s32|float32)(?:le|be)) "
        r"([1-9][0-9]*)ch ([1-9][0-9]*)Hz",
        specification,
    )
    if fields is None:
        message = "Idle Pulse endpoint format is invalid"
        raise AudioObservationError(message)
    sample_format, channels, rate = fields.groups()
    return {
        "format": sample_format,
        "rate": rate,
        "channels": channels,
        "channel_map": channel_map,
    }


def _module_contract(
    modules: list[dict[str, object]],
    sink: str,
    *,
    idle_sink: dict[str, object] | None,
) -> dict[str, str]:
    contract = _null_sink_arguments(modules, sink)
    if idle_sink is not None and set(contract) == {"sink_name", "sink_properties"}:
        contract.update(_idle_format(idle_sink))
    if any(not contract.get(key) for key in ("rate", "channels", "channel_map")):
        message = "Configured audio format is unavailable"
        raise AudioObservationError(message)
    if (
        not contract["rate"].isdecimal()
        or int(contract["rate"]) <= 0
        or not contract["channels"].isdecimal()
        or int(contract["channels"]) <= 0
        or len(contract["channel_map"].split(",")) != int(contract["channels"])
    ):
        message = "Configured audio format is invalid"
        raise AudioObservationError(message)
    return contract


def _successful_queries(queries: dict[str, object]) -> dict[str, object]:
    responses: dict[str, object] = {}
    for kind in ("info", "sinks", "sources", "modules"):
        query = _object(queries.get(kind))
        output = query.get("stdout")
        if (
            type(query.get("status")) is not int
            or query["status"] != 0
            or not isinstance(output, str)
            or not isinstance(query.get("stderr"), str)
        ):
            message = "Audio query failed or its original response is unavailable"
            raise AudioObservationError(message)
        try:
            responses[kind] = json.loads(output)
        except json.JSONDecodeError as error:
            message = "Original audio query response is malformed"
            raise AudioObservationError(message) from error
    return responses


def _endpoint(
    *,
    row: dict[str, object],
    role: str,
    contract: dict[str, str],
    information: dict[str, object],
) -> dict[str, object]:
    specification = row.get("sample_specification")
    default_specification = information.get("default_sample_specification")
    if (
        not isinstance(default_specification, str)
        or len(default_specification.split()) != _SAMPLE_SPECIFICATION_FIELDS
    ):
        message = "Configured server sample format is unavailable"
        raise AudioObservationError(message)
    sample_format = contract.get("format", default_specification.split()[0])
    volume = _object(row.get("volume"))
    if set(volume) != set(contract["channel_map"].split(",")):
        message = "Configured audio channel volume is unavailable"
        raise AudioObservationError(message)
    for channel in volume.values():
        level = _object(channel).get("value")
        if type(level) is not int or level <= 0:
            message = "Configured audio endpoint is silent or invalid"
            raise AudioObservationError(message)
    if (
        row.get("state") not in ("RUNNING", "IDLE", "SUSPENDED")
        or row.get("mute") is not False
        or row.get("driver") != "module-null-sink.c"
        or _object(row.get("properties")).get("device.class") != role
        or row.get("channel_map") != contract["channel_map"]
        or not isinstance(specification, str)
        or specification.split()
        != [sample_format, contract["channels"] + "ch", contract["rate"] + "Hz"]
    ):
        message = "Configured audio endpoint properties or health differ"
        raise AudioObservationError(message)
    return {
        "name": row["name"],
        "role": role,
        "driver": row["driver"],
        "sample_specification": specification,
        "channel_map": row["channel_map"],
        "properties": copy.deepcopy(row["properties"]),
        "mute": False,
        "healthy": True,
    }


def _idle_default_sink(
    *,
    sink: dict[str, object],
    source: dict[str, object],
    modules: list[dict[str, object]],
    information: dict[str, object],
) -> dict[str, object] | None:
    """Recognize PulseAudio's auto-loaded default pair, never an app route."""
    always_sink = [
        row.get("argument")
        for row in modules
        if row.get("name") == "module-always-sink"
    ]
    module = sink.get("owner_module")
    if (
        sink.get("name") == information.get("default_sink_name") == "auto_null"
        and source.get("name") == information.get("default_source_name")
        and always_sink in ([""], ["sink_name=auto_null"])
        and type(module) is int
        and module >= 0
        and type(source.get("owner_module")) is int
        and source["owner_module"] == module
    ):
        return sink
    return None


def discover_audio(
    *,
    server: str,
    routes: Sequence[Mapping[str, str]],
    query_results: object,
) -> dict[str, object]:
    """Validate configured routes on the selected server using full pactl JSON.

    Routes come from independently inspected application PULSE settings, not
    endpoint order or counts. Configured session routes require explicit null-sink
    format arguments. An idle PulseAudio fallback uses its observed endpoint format.
    The returned raw operands are separate from logical health.
    Missing, duplicate, muted, invalid-state or incorrectly linked endpoints refuse.
    This observes server audio, not heard client audio.
    """
    queries = _object(query_results)
    responses = _successful_queries(queries)
    information = _object(responses["info"])
    sink_rows, source_rows, module_rows = (
        _rows(responses[kind]) for kind in ("sinks", "sources", "modules")
    )
    sink_names, source_names = _index_names(sink_rows), _index_names(source_rows)
    if (
        information.get("server_string") != server
        or information.get("server_name") != "pulseaudio"
    ):
        message = "Audio query answered on the wrong server"
        raise AudioObservationError(message)
    if not routes:
        message = "Configured audio routes are unavailable"
        raise AudioObservationError(message)
    required = []
    seen: set[tuple[str, str]] = set()
    for route in routes:
        if route.get("server") != server:
            message = "Configured audio route uses the wrong server"
            raise AudioObservationError(message)
        sink_name, source_name = _name(route.get("sink")), _name(route.get("source"))
        if (sink_name, source_name) in seen:
            continue
        seen.add((sink_name, source_name))
        sink, source = _unique(sink_rows, sink_name), _unique(source_rows, source_name)
        idle_sink = (
            _idle_default_sink(
                sink=sink, source=source, modules=module_rows, information=information
            )
            if len(routes) == len(sink_rows) == len(source_rows) == 1
            else None
        )
        contract = _module_contract(module_rows, sink_name, idle_sink=idle_sink)
        if (
            source_name != sink_name + ".monitor"
            or _link(sink.get("monitor_source"), source_names) != source_name
            or not any(key in source for key in ("monitor_of_sink", "monitor_source"))
            or any(
                _link(source[key], sink_names) != sink_name
                for key in ("monitor_of_sink", "monitor_source")
                if key in source
            )
        ):
            message = "Configured audio monitor routing differs"
            raise AudioObservationError(message)
        required.append(
            {
                "sink": _endpoint(
                    row=sink,
                    role="abstract",
                    contract=contract,
                    information=information,
                ),
                "source": _endpoint(
                    row=source,
                    role="monitor",
                    contract=contract,
                    information=information,
                ),
            }
        )
    return {
        "schema": 1,
        "server": server,
        "healthy": True,
        "required": required,
        "raw": copy.deepcopy({"routes": list(routes), **responses, "queries": queries}),
    }


def require_audio_health(value: object) -> dict[str, object]:
    """Recompute original proof with recursive type-sensitive content equality."""
    observation = _object(value)
    raw = _object(observation.get("raw"))
    routes = _rows(raw.get("routes"))
    validated_routes = [
        {key: _name(route.get(key)) for key in ("server", "sink", "source")}
        for route in routes
    ]
    result = discover_audio(
        server=_name(observation.get("server")),
        routes=validated_routes,
        query_results=raw.get("queries"),
    )
    if not _equal(left=observation, right=result, path=(), unordered=frozenset()):
        message = "Derived audio health differs from its original proof"
        raise AudioObservationError(message)
    return result


def require_service_health(value: object) -> dict[str, object]:
    """Require original logical audio proof and a live pinned Wolf identity."""
    health = _object(value)
    _require_wolf_health(health)
    require_audio_health(health.get("pulse_audio"))
    return health


def _require_wolf_health(health: dict[str, object]) -> None:
    if (
        re.fullmatch(r"[a-f0-9]{64}", str(health.get("wolf_id"))) is None
        or not isinstance(health.get("wolf_started"), str)
        or not str(health["wolf_started"]).strip()
        or health.get("wolf_running") is not True
        or health.get("pulse_socket") is not True
    ):
        message = "Wolf service identity or health is unavailable"
        raise AudioObservationError(message)


def _equal_unordered(
    left: list[object],
    right: list[object],
    path: tuple[str, ...],
    unordered: frozenset[tuple[str, ...]],
) -> bool:
    """Match complete unordered items one to one, preserving multiplicity."""
    if len(left) != len(right):
        return False
    unmatched = list(right)
    for item in left:
        for index, candidate in enumerate(unmatched):
            if _equal(
                left=item, right=candidate, path=(*path, "*"), unordered=unordered
            ):
                unmatched.pop(index)
                break
        else:
            return False
    return True


def _equal(
    left: object,
    right: object,
    path: tuple[str, ...],
    unordered: frozenset[tuple[str, ...]],
) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            _equal(
                left=left[key],
                right=right[key],
                path=(*path, str(key)),
                unordered=unordered,
            )
            for key in left
        )
    if isinstance(left, list) and isinstance(right, list):
        if path in unordered:
            return _equal_unordered(
                left=left, right=right, path=path, unordered=unordered
            )
        return len(left) == len(right) and all(
            _equal(left=a, right=b, path=(*path, "*"), unordered=unordered)
            for a, b in zip(left, right, strict=True)
        )
    return left == right


def assess_preservation(
    before: Mapping[str, object],
    after: Mapping[str, object],
    *,
    unordered_paths: frozenset[tuple[str, ...]] = frozenset(),
) -> dict[str, object]:
    """Compare complete structured facts with only explicitly unordered lists.

    This assessment supplies no waiver. Unknown changed keys, fields and list
    multiplicity refuse. Callers keep original comparisons and failure status.
    Only the inspected Docker Mounts array is a supported resource declaration;
    callers cannot supply arbitrary paths to normalize away meaningful order.
    """
    if not unordered_paths <= frozenset({("Mounts",)}):
        message = "Unsupported unordered preservation declaration"
        raise AudioObservationError(message)
    return {
        "schema": 1,
        "rule": "complete-structured-content-v1",
        "equivalent": _equal(
            left=before, right=after, path=(), unordered=unordered_paths
        ),
    }


def _lobby_sink(lobby: object) -> str:
    if (
        not isinstance(lobby, str)
        or re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", lobby) is None
    ):
        message = "Original Pulse lobby identity is unavailable"
        raise AudioObservationError(message)
    return "virtual_sink_" + lobby


def _owned_sink(ownership: object, cleanup: object) -> str:
    owner, settled = _object(ownership), _object(cleanup)
    lobby, container = owner.get("lobby_id"), owner.get("container_id")
    case = _name(owner.get("case_id"))
    if (
        not isinstance(container, str)
        or re.fullmatch(r"[a-f0-9]{64}", container) is None
        or not _object(owner.get("state_identity"))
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
    return _lobby_sink(lobby)


def _default_route(info: dict[str, object], server: object) -> dict[str, object]:
    return {
        "server": server,
        "sink": _name(info.get("default_sink_name")),
        "source": _name(info.get("default_source_name")),
    }


def _require_unselected_pair(
    *,
    sink: dict[str, object],
    source: dict[str, object],
    modules: list[dict[str, object]],
    info: dict[str, object],
) -> None:
    """Validate the remaining endpoints after their mounted app route is gone."""
    name = _name(sink["name"])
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
    contract = _module_contract(modules, name, idle_sink=None)
    _endpoint(row=sink, role="abstract", contract=contract, information=info)
    _endpoint(row=source, role="monitor", contract=contract, information=info)


def _clocked_module(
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
            or _object(row.get("properties")).get("device.class") != role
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
        and _module_arguments(module).get("sink_name") == name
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
        module = _clocked_module(sink, source, modules)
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
            latency = _object(endpoint.get("latency"))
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


def _split_owned_audio(
    *,
    raw: dict[str, object],
    sink_name: str,
    default: dict[str, object],
    allow_unselected: bool = False,
) -> tuple[dict[str, object], bool]:
    """Separate the exact owned pair, its module and any route selecting it."""
    source_name = sink_name + ".monitor"
    info = _object(raw["info"])
    current_default = _default_route(info, default["server"])
    routes = _rows(raw["routes"])
    if not routes or routes[0] != current_default:
        message = "Original Pulse default route is missing or inconsistent"
        raise AudioObservationError(message)
    owned: dict[str, object] = {}
    for key, name in (("sinks", sink_name), ("sources", source_name)):
        rows = _rows(raw[key])
        owned[key] = next((row for row in rows if row["name"] == name), None)
        raw[key] = [row for row in rows if row["name"] != name]
    modules = _rows(raw["modules"])
    matches = [
        module
        for module in modules
        if _module_arguments(module).get("sink_name") == sink_name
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
    sink, source = _object(owned["sinks"]), _object(owned["sources"])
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
            for row in _rows(raw[key])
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


def _normalize_links(
    raw: dict[str, object],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Rekey endpoint indices and reciprocal links on a private comparison copy."""
    sinks, sources = _rows(raw["sinks"]), _rows(raw["sources"])
    sink_names, source_names = _index_names(sinks), _index_names(sources)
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
                    and _object(row.get("properties")).get("device.class") != "monitor"
                ):
                    continue
                row[key] = _link(row[key], links)
    return sinks, sources


def _pulse_view(
    value: object,
    *,
    sink: str | None = None,
    default: dict[str, object] | None = None,
    allow_unselected: bool = False,
    withdrawn_sink: str | None = None,
) -> tuple[dict[str, object], dict[str, object], bool]:
    observation = require_audio_health(value)
    raw = _object(observation["raw"])
    info = _object(raw["info"])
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
            raw[key] = [row for row in _rows(raw[key]) if row["name"] != name]
    sinks, sources = _normalize_links(raw)
    modules = _rows(raw["modules"])
    if info.get("server_version") == "17.0":
        _runtime_readings(sinks, sources, modules)
    raw["modules"] = modules
    owned, routed = (
        _split_owned_audio(
            raw=raw, sink_name=sink, default=default, allow_unselected=allow_unselected
        )
        if sink is not None and default is not None
        else ({}, False)
    )
    queries = _object(raw["queries"])
    for kind in ("info", "sinks", "sources", "modules"):
        queries[kind] = {
            key: item for key, item in _object(queries[kind]).items() if key != "stdout"
        }
    raw["queries"] = queries
    # Parsed stdout is already in the comparison, authenticated by rediscovery.
    # `required` follows the original default/application selection rather
    # than the protected view.
    return {"server": observation["server"], "raw": raw}, owned, routed


def assess_audio_preservation(before: object, after: object) -> dict[str, object]:
    """Compare original audio proof outside an owned lobby transition."""
    return _audio_assessment(
        equivalent=_pulse_equal(_pulse_view(before)[0], _pulse_view(after)[0])
    )


def pulse_module_withdrawal_preserves_protected(
    before: Mapping[str, object], after: object, *, sink: str
) -> bool:
    """Compare only the readable protected audio in an owned module-first split."""
    raw = _object(before["raw"])
    routes = _rows(raw["routes"])
    source = sink + ".monitor"
    protected = discover_audio(
        server=_name(before["server"]),
        routes=[
            {key: _name(row.get(key)) for key in ("server", "sink", "source")}
            for row in routes
            if row.get("sink") != sink and row.get("source") != source
        ],
        query_results=raw["queries"],
    )
    protected_raw = _object(protected["raw"])
    if any(
        _module_arguments(row).get("sink_name") == sink
        for row in _rows(protected_raw["modules"])
    ):
        return False
    normalized = _pulse_view(protected, withdrawn_sink=sink)[0]
    return _pulse_equal(normalized, _pulse_view(after)[0])


def _pulse_equal(left: object, right: object) -> bool:
    return _equal(left=left, right=right, path=(), unordered=_PULSE_UNORDERED)


def _original_default(value: object) -> dict[str, object]:
    audio = _object(value)
    info = _object(_object(audio.get("raw")).get("info"))
    return _default_route(info, audio.get("server"))


def require_running_pulse_route(health: Mapping[str, object], lobby: object) -> None:
    """Require a unique mounted app route in already validated health evidence."""
    raw = _object(_object(health.get("pulse_audio")).get("raw"))
    routes = _rows(raw.get("routes"))
    sink = _lobby_sink(lobby)
    app_routes = [
        route
        for route in routes[1:]
        if route["sink"] == sink or route["source"] == sink + ".monitor"
    ]
    expected = {
        "server": _object(health["pulse_audio"])["server"],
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
    sink = _lobby_sink(lobby)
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
    host = PurePosixPath(_name(preflight.get("runtime_host")))
    local = PurePosixPath(_name(preflight.get("runtime_local")))
    socket = str(local / "pulse-socket")
    audio = _object(health.get("pulse_audio"))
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
    _split_owned_audio(
        raw=_object(audio.get("raw")), sink_name=sink, default=_original_default(audio)
    )


def require_absent_pulse_route(health: Mapping[str, object], lobby: object) -> None:
    """Require withdrawal in an already validated service observation."""
    audio = _object(health.get("pulse_audio"))
    raw = _object(audio["raw"])
    _normalize_links(raw)
    owned, _ = _split_owned_audio(
        raw=raw,
        sink_name=_lobby_sink(lobby),
        default=_original_default(audio),
        allow_unselected=True,
    )
    if owned:
        message = "Owned Pulse lobby route is still present after teardown"
        raise PulseRoutePresentError(message)


def _audio_assessment(*, equivalent: bool) -> dict[str, object]:
    return {"schema": 1, "rule": "pulse-owned-route-v3", "equivalent": equivalent}


def _separate_idle_fallback(raw: dict[str, object]) -> list[dict[str, object]]:
    """Separate only the singleton default that Pulse17 automatically loads."""
    info = _object(raw["info"])
    sinks, sources, modules, routes = (
        _rows(raw[key]) for key in ("sinks", "sources", "modules", "routes")
    )
    if (
        info.get("server_version") != "17.0"
        or len(sinks) != 1
        or len(sources) != 1
        or len(routes) != 1
        or routes[0] != _default_route(info, routes[0].get("server"))
        or not _idle_default_sink(
            sink=sinks[0], source=sources[0], modules=modules, information=info
        )
    ):
        return []
    sink, source = sinks[0], sources[0]
    module = _clocked_module(sink, source, modules)
    if module is None or _module_arguments(module) != {
        "sink_name": "auto_null",
        "sink_properties": 'device.description="Dummy Output"',
    }:
        return []
    raw.update(
        sinks=[], sources=[], modules=[row for row in modules if row is not module]
    )
    return [sink, source, module]


def _fallback_restored(
    before: list[dict[str, object]], after: list[dict[str, object]], *, replaced: bool
) -> bool:
    """Compare the restored idle fallback; only recreation can change its rate."""
    if not replaced:
        return _equal(before, after, (), frozenset())
    for left, right, identity in zip(
        before, after, ("owner_module", "owner_module", "index"), strict=True
    ):
        if (identity in left) != (identity in right):
            return False
        left_view = {key: value for key, value in left.items() if key != identity}
        right_view = {key: value for key, value in right.items() if key != identity}
        if identity == "owner_module":
            # Discovery validated each reciprocal idle pair at its observed rate.
            # Keep sample encoding and channel count in the comparison.
            for view in (left_view, right_view):
                spec = _idle_format(view)
                view["sample_specification"] = (spec["format"], spec["channels"])
        if not _equal(left_view, right_view, (), frozenset()):
            return False
    return True


def _fallback_hop(
    raw: dict[str, object],
    previous: list[dict[str, object]],
    *,
    owned: bool,
    replaced: bool,
) -> tuple[list[dict[str, object]], bool, bool]:
    current = _separate_idle_fallback(raw)
    if current:
        return (
            current,
            False,
            not previous or _fallback_restored(previous, current, replaced=replaced),
        )
    # The owned pair must be the only replacement. Other modules and
    # default and app routes still participate in comparison.
    replacement = owned and not raw["sinks"] and not raw["sources"]
    return previous, replacement, not previous or replacement


def _service_views(
    samples: Sequence[tuple[str, dict[str, object]]],
    *,
    sink: str | None,
    default: dict[str, object] | None,
) -> tuple[
    list[tuple[dict[str, object], dict[str, object], dict[str, object], bool]], bool
]:
    """Validate ordered phases, retaining the protected and owned audio separately."""
    views: list[
        tuple[dict[str, object], dict[str, object], dict[str, object], bool]
    ] = []
    last_phase = -1
    phases = {
        "preflight": 0,
        "startup": 1,
        "scenario": 2,
        "withdrawal": 2,
        "cleanup": 3,
    }
    live, present, withdrawn, exiting = False, False, False, False
    fallback: list[dict[str, object]] = []
    fallback_replaced = False
    for phase, health in samples:
        order = phases.get(phase, -1)
        if order < 0 or order < last_phase:
            message = "Original Pulse lobby observations are out of phase order"
            raise AudioObservationError(message)
        last_phase = order
        _require_wolf_health(health)
        view, owned, routed = _pulse_view(
            value=health.get("pulse_audio"),
            sink=sink,
            default=default,
            allow_unselected=phase in ("withdrawal", "cleanup"),
        )
        if owned and (phase == "preflight" or withdrawn):
            message = "Original Pulse lobby route existed outside its owned lifetime"
            raise AudioObservationError(message)
        if (phase == "withdrawal" and not live) or (
            (exiting or phase == "withdrawal") and routed
        ):
            message = "Original Pulse app route contradicts owned container exit"
            raise AudioObservationError(message)
        exiting = exiting or phase == "withdrawal"
        if routed and phase in ("startup", "scenario"):
            live = True
        if not owned and present:
            withdrawn = True
        raw = _object(view["raw"])
        fallback_unchanged = True
        if sink is not None and (not views or fallback):
            fallback, fallback_replaced, fallback_unchanged = _fallback_hop(
                raw, fallback, owned=bool(owned), replaced=fallback_replaced
            )
        view["raw"] = raw
        present = bool(owned)
        other = {key: value for key, value in health.items() if key != "pulse_audio"}
        views.append((view, owned, other, fallback_unchanged))
    return views, live


def assess_service_preservation(
    samples: Sequence[tuple[str, dict[str, object]]],
    *,
    case: Mapping[str, object] | None = None,
) -> list[dict[str, object]]:
    """Compare originals in phase order and require complete owned-route proof.

    `case` is the independently bound original ownership and cleanup record.
    Without it no endpoint may appear, disappear or become the default.
    """
    if not samples:
        message = "Original shared service health observations are missing"
        raise AudioObservationError(message)
    sink = (
        _owned_sink(case.get("ownership"), case.get("cleanup"))
        if case is not None
        else None
    )
    default = None
    if sink is not None:
        default = _original_default(samples[0][1].get("pulse_audio"))
        if samples[0][0] != "preflight" or samples[-1][0] != "cleanup":
            message = "Original Pulse lobby observations do not bracket teardown"
            raise AudioObservationError(message)
    views, live = _service_views(samples=samples, sink=sink, default=default)
    if sink is not None and (not live or views[-1][1]):
        message = (
            "Original Pulse lobby route is missing or still present after teardown"
        )
        raise AudioObservationError(message)
    assessments = []
    for left, right in pairwise(views):
        before, owned_before, other_before, _ = left
        after, owned_after, other_after, fallback_unchanged = right
        equivalent = (
            fallback_unchanged
            and _pulse_equal(before, after)
            and _equal(
                left=other_before, right=other_after, path=(), unordered=frozenset()
            )
            and (
                not (owned_before and owned_after)
                or _equal(
                    left=owned_before, right=owned_after, path=(), unordered=frozenset()
                )
            )
        )
        assessments.append(_audio_assessment(equivalent=equivalent))
    return assessments


def require_pulse_case_preservation(
    samples: Sequence[PulseSample],
    *,
    preflight: Mapping[str, object],
    previous: PulseSample | None,
    case: Mapping[str, object] | None,
    witnesses: Mapping[str, object],
) -> list[dict[str, object]]:
    """Adjudicate the live or reopened original case with the same receipts."""
    runtime = PurePosixPath(_name(preflight.get("runtime_local")))
    server = "unix:" + str(runtime / "pulse-socket")
    if not runtime.is_absolute() or any(
        sample.health.get("wolf_id") != preflight.get("wolf_id")
        or _object(sample.health.get("pulse_audio")).get("server") != server
        for sample in samples
    ):
        message = "Original Wolf/Pulse observation used a different selected service"
        raise AudioObservationError(message)
    assessments = assess_service_preservation(
        _with_owned_withdrawal(samples, case=case, witnesses=witnesses), case=case
    )
    if previous is not None:
        assessments[:0] = assess_service_preservation(
            [("preflight", previous.health), ("preflight", samples[0].health)]
        )
    if any(item["equivalent"] is not True for item in assessments):
        message = "Original shared service health meaningfully changed"
        raise AudioObservationError(message)
    if case is not None:
        _require_pulse_witnesses(samples, case, witnesses, preflight)
    return assessments


def _with_owned_withdrawal(
    samples: Sequence[PulseSample],
    *,
    case: Mapping[str, object] | None,
    witnesses: Mapping[str, object],
) -> list[tuple[str, dict[str, object]]]:
    """Use only same-snapshot Docker exit receipts for an early withdrawal."""
    if any(sample.phase == "withdrawal" for sample in samples):
        message = "Original Pulse phase cannot declare owned withdrawal"
        raise AudioObservationError(message)
    exits: set[str] = set()
    rows = _rows(witnesses.get("pulse_exits", []))
    if rows:
        if case is None:
            message = "Original Pulse exit witness has no owned case"
            raise AudioObservationError(message)
        owner = _object(case.get("ownership"))
        scenario = {sample.origin for sample in samples if sample.phase == "scenario"}
        for row in rows:
            origin = _name(row.get("origin"))
            if (
                origin not in scenario
                or origin in exits
                or row.get("lobby_id") != owner.get("lobby_id")
                or row.get("container_id") != owner.get("container_id")
                or row.get("running") is not False
                or row.get("paused") is not False
                or row.get("status") != "exited"
            ):
                message = "Original Pulse exit witness is unbound or not terminal"
                raise AudioObservationError(message)
            exits.add(origin)
    return [
        ("withdrawal" if sample.origin in exits else sample.phase, sample.health)
        for sample in samples
    ]


def _require_pulse_witnesses(
    samples: Sequence[PulseSample],
    case: Mapping[str, object],
    witnesses: Mapping[str, object],
    preflight: Mapping[str, object],
) -> None:
    if not isinstance(witnesses.get("pulse_inspection"), dict) or not isinstance(
        witnesses.get("pulse_absence"), dict
    ):
        message = "Original Pulse Docker inspection or owned absence is unavailable"
        raise AudioObservationError(message)
    owner = _object(case.get("ownership"))
    lobby, container = owner.get("lobby_id"), owner.get("container_id")
    inspection = _object(witnesses["pulse_inspection"])
    absence = _object(witnesses["pulse_absence"])
    for sample in samples:
        if sample.phase == "startup" and inspection.get("origin") == sample.origin:
            require_inspected_pulse_route(
                proof=inspection,
                health=sample.health,
                preflight=preflight,
                identities=(lobby, container),
            )
            break
    else:
        message = "Original Pulse route lacks the owned Docker inspection"
        raise AudioObservationError(message)
    if (
        samples[-1].phase != "cleanup"
        or absence.get("origin") != samples[-1].origin
        or absence.get("lobby_id") != lobby
        or absence.get("container_id") != container
        or absence.get("lobbies") != []
        or absence.get("containers") != []
    ):
        message = "Original Pulse absence lacks independent owned teardown evidence"
        raise AudioObservationError(message)
