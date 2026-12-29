"""Selected-server Pulse discovery and original query proof admission."""

import copy
import json
import re
import shlex
from collections.abc import Mapping, Sequence

from batocera_gow.host.native.validation.audio_contracts import (
    AudioObservationError,
    audio_name,
    audio_object,
    audio_rows,
)
from batocera_gow.host.native.validation.structured_preservation import structured_equal

_SAMPLE_SPECIFICATION_FIELDS = 3


def _unique(rows: list[dict[str, object]], name: str) -> dict[str, object]:
    matches = [row for row in rows if row.get("name") == name]
    if len(matches) != 1:
        message = "Configured audio endpoint is missing or ambiguous"
        raise AudioObservationError(message)
    return matches[0]


def pulse_index_names(rows: list[dict[str, object]]) -> dict[int, str]:
    """Bind unique Pulse endpoint indices to their original logical names."""
    names: dict[int, str] = {}
    seen: set[str] = set()
    for row in rows:
        index, name = row.get("index"), audio_name(row.get("name"))
        if type(index) is not int or index < 0 or index in names or name in seen:
            message = "Audio endpoint identity is ambiguous"
            raise AudioObservationError(message)
        names[index] = name
        seen.add(name)
    return names


def pulse_link(value: object, names: Mapping[int, str]) -> str:
    """Resolve a recorded endpoint link against its admitted endpoint inventory."""
    if type(value) is int:
        if value not in names:
            message = "Audio endpoint link is unresolved"
            raise AudioObservationError(message)
        return names[value]
    name = audio_name(value)
    if name not in names.values():
        message = "Audio endpoint link is unresolved"
        raise AudioObservationError(message)
    return name


def pulse_module_arguments(module: dict[str, object]) -> dict[str, str]:
    """Parse unambiguous original Pulse module configuration arguments."""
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
        arguments = pulse_module_arguments(module)
        if arguments.get("sink_name") == sink:
            if module.get("name") != "module-null-sink":
                message = "Configured audio endpoint has wrong role"
                raise AudioObservationError(message)
            matches.append(arguments)
    if len(matches) != 1:
        message = "Configured audio module is missing or ambiguous"
        raise AudioObservationError(message)
    return matches[0]


def idle_pulse_format(sink: dict[str, object]) -> dict[str, str]:
    # module-always-sink omits format arguments. Use the actual endpoint,
    # not the daemon default: they can have different sample rates.
    """Read the observed idle endpoint encoding, channels and rate."""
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


def pulse_module_contract(
    modules: list[dict[str, object]],
    sink: str,
    *,
    idle_sink: dict[str, object] | None,
) -> dict[str, str]:
    """Admit the configured null-sink format or observed idle fallback format."""
    contract = _null_sink_arguments(modules, sink)
    if idle_sink is not None and set(contract) == {"sink_name", "sink_properties"}:
        contract.update(idle_pulse_format(idle_sink))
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
        query = audio_object(queries.get(kind))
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


def pulse_endpoint(
    *,
    row: dict[str, object],
    role: str,
    contract: dict[str, str],
    information: dict[str, object],
) -> dict[str, object]:
    """Validate the configured endpoint role, format, volume and health."""
    specification = row.get("sample_specification")
    default_specification = information.get("default_sample_specification")
    if (
        not isinstance(default_specification, str)
        or len(default_specification.split()) != _SAMPLE_SPECIFICATION_FIELDS
    ):
        message = "Configured server sample format is unavailable"
        raise AudioObservationError(message)
    sample_format = contract.get("format", default_specification.split()[0])
    volume = audio_object(row.get("volume"))
    if set(volume) != set(contract["channel_map"].split(",")):
        message = "Configured audio channel volume is unavailable"
        raise AudioObservationError(message)
    for channel in volume.values():
        level = audio_object(channel).get("value")
        if type(level) is not int or level <= 0:
            message = "Configured audio endpoint is silent or invalid"
            raise AudioObservationError(message)
    if (
        row.get("state") not in ("RUNNING", "IDLE", "SUSPENDED")
        or row.get("mute") is not False
        or row.get("driver") != "module-null-sink.c"
        or audio_object(row.get("properties")).get("device.class") != role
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


def idle_default_pulse_sink(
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
    queries = audio_object(query_results)
    responses = _successful_queries(queries)
    information = audio_object(responses["info"])
    sink_rows, source_rows, module_rows = (
        audio_rows(responses[kind]) for kind in ("sinks", "sources", "modules")
    )
    sink_names, source_names = (
        pulse_index_names(sink_rows),
        pulse_index_names(source_rows),
    )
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
        sink_name, source_name = (
            audio_name(route.get("sink")),
            audio_name(route.get("source")),
        )
        if (sink_name, source_name) in seen:
            continue
        seen.add((sink_name, source_name))
        sink, source = _unique(sink_rows, sink_name), _unique(source_rows, source_name)
        idle_sink = (
            idle_default_pulse_sink(
                sink=sink, source=source, modules=module_rows, information=information
            )
            if len(routes) == len(sink_rows) == len(source_rows) == 1
            else None
        )
        contract = pulse_module_contract(
            modules=module_rows, sink=sink_name, idle_sink=idle_sink
        )
        if (
            source_name != sink_name + ".monitor"
            or pulse_link(sink.get("monitor_source"), source_names) != source_name
            or not any(key in source for key in ("monitor_of_sink", "monitor_source"))
            or any(
                pulse_link(source[key], sink_names) != sink_name
                for key in ("monitor_of_sink", "monitor_source")
                if key in source
            )
        ):
            message = "Configured audio monitor routing differs"
            raise AudioObservationError(message)
        required.append(
            {
                "sink": pulse_endpoint(
                    row=sink,
                    role="abstract",
                    contract=contract,
                    information=information,
                ),
                "source": pulse_endpoint(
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
    observation = audio_object(value)
    raw = audio_object(observation.get("raw"))
    routes = audio_rows(raw.get("routes"))
    validated_routes = [
        {key: audio_name(route.get(key)) for key in ("server", "sink", "source")}
        for route in routes
    ]
    result = discover_audio(
        server=audio_name(observation.get("server")),
        routes=validated_routes,
        query_results=raw.get("queries"),
    )
    if not structured_equal(
        left=observation, right=result, path=(), unordered=frozenset()
    ):
        message = "Derived audio health differs from its original proof"
        raise AudioObservationError(message)
    return result


def require_service_health(value: object) -> dict[str, object]:
    """Require original logical audio proof and a live pinned Wolf identity."""
    health = audio_object(value)
    require_wolf_health(health)
    require_audio_health(health.get("pulse_audio"))
    return health


def require_wolf_health(health: dict[str, object]) -> None:
    """Require the original live Wolf identity and selected Pulse socket."""
    if (
        re.fullmatch(r"[a-f0-9]{64}", str(health.get("wolf_id"))) is None
        or not isinstance(health.get("wolf_started"), str)
        or not str(health["wolf_started"]).strip()
        or health.get("wolf_running") is not True
        or health.get("pulse_socket") is not True
    ):
        message = "Wolf service identity or health is unavailable"
        raise AudioObservationError(message)
