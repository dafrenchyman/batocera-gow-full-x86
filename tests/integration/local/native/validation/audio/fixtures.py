"""Complete sanitized Pulse17 responses shared by real protocol consumers."""

import copy
import json

from batocera_gow.common.records import record
from batocera_gow.host.native.validation.pulse_discovery import discover_audio

LOBBY_ID = "08f8b9e8-591e-457c-9fa7-6f136130d5b1"
FIXTURE_PULSE_SERVER = "unix:/run/fixture-sockets/pulse-socket"


def pulse_with_lobby(
    server: str = FIXTURE_PULSE_SERVER, *, default: bool = False
) -> dict[str, object]:
    """Add Wolf's distinct null sink and mounted app route to the shared pair."""
    response = pulse_response(server)
    owned = pulse_response(server)
    sink = "virtual_sink_" + LOBBY_ID
    for key, values in (
        ("sinks", {"name": sink, "monitor_source": sink + ".monitor"}),
        ("sources", {"name": sink + ".monitor", "monitor_source": sink}),
    ):
        (original,) = fixture_rows(owned, key)
        fixture_rows(response, key).append(
            {**original, **values, "index": 31, "owner_module": 33}
        )
    modules = fixture_rows(response, "modules")
    modules.append(
        {
            **modules[1],
            "argument": str(modules[1]["argument"]).replace("virtual_sink_owned", sink),
        }
    )
    route: dict[str, object] = {
        "server": server,
        "sink": sink,
        "source": sink + ".monitor",
    }
    routes = fixture_rows(response, "routes")
    routes.append(route)
    if default:
        routes[0] = route.copy()
        info = record(response["info"])
        info.update(default_sink_name=sink, default_source_name=sink + ".monitor")
        response["info"] = info
    return response


def pulse_idle_fallback(
    *, server: str = FIXTURE_PULSE_SERVER, owner: int = 12, rate: int = 48000
) -> dict[str, object]:
    """Report the singleton Pulse17 default created by module-always-sink."""
    raw = pulse_response(server)
    (sink,) = fixture_rows(raw, "sinks")
    (source,) = fixture_rows(raw, "sources")
    sink.update(name="auto_null", monitor_source="auto_null.monitor")
    source.update(name="auto_null.monitor", monitor_source="auto_null")
    for row in (sink, source):
        row.update(state="IDLE", owner_module=owner, index=owner + 10)
        row["sample_specification"] = f"s16le 2ch {rate}Hz"
    (route,) = fixture_rows(raw, "routes")
    route.update(sink="auto_null", source="auto_null.monitor")
    raw["info"] = {
        **record(raw["info"]),
        "default_sink_name": "auto_null",
        "default_source_name": "auto_null.monitor",
    }
    modules = fixture_rows(raw, "modules")
    modules[1].update(
        argument=(
            "sink_name=auto_null "
            """sink_properties='device.description="Dummy Output"'"""
        ),
        usage_counter="0",
    )
    modules.append(always_sink_module())
    return raw


def always_sink_module() -> dict[str, object]:
    """Retain the loader even when its fallback pair is gone."""
    return {
        "name": "module-always-sink",
        "argument": "",
        "usage_counter": "n/a",
        "properties": {"module.version": "17.0"},
    }


def pulse_replacing_fallback() -> dict[str, object]:
    """Report the exact Wolf pair as the sole sink while the test is active."""
    raw = pulse_with_lobby(default=True)
    fixture_rows(raw, "sinks").pop(0)
    fixture_rows(raw, "sources").pop(0)
    modules = fixture_rows(raw, "modules")
    modules.pop(1)
    modules.append(always_sink_module())
    return raw


def fixture_rows(response: dict[str, object], key: str) -> list[dict[str, object]]:
    """Return the fixture's mutable JSON rows."""
    values = response[key]
    if not isinstance(values, list):
        message = "Fixture Pulse response must contain JSON rows"
        raise TypeError(message)
    rows = [record(value) for value in values]
    response[key] = rows
    return rows


def pulse_response(server: str = "unix:/tmp/sockets/pulse-socket") -> dict[str, object]:
    """Return full null-sink/monitor responses with non-private logical names."""
    volume = {
        "front-left": {"value": 65536, "value_percent": "100%", "db": "0.00 dB"},
        "front-right": {"value": 65536, "value_percent": "100%", "db": "0.00 dB"},
    }
    sink: dict[str, object] = {
        "index": 10,
        "state": "RUNNING",
        "name": "virtual_sink_owned",
        "description": "Null Output",
        "driver": "module-null-sink.c",
        "sample_specification": "s16le 2ch 48000Hz",
        "channel_map": "front-left,front-right",
        "owner_module": 12,
        "mute": False,
        "volume": volume,
        "balance": 0.0,
        "base_volume": {"value": 65536, "value_percent": "100%", "db": "0.00 dB"},
        "monitor_source": "virtual_sink_owned.monitor",
        "latency": {"actual": 6593.0, "configured": 10000.0},
        "flags": ["DECIBEL_VOLUME", "LATENCY", "SET_FORMATS"],
        "properties": {
            "device.description": "Null Output",
            "device.class": "abstract",
            "device.icon_name": "audio-card",
        },
        "ports": [],
        "active_port": None,
        "formats": ["pcm"],
    }
    source: dict[str, object] = {
        **copy.deepcopy(sink),
        "name": "virtual_sink_owned.monitor",
        "description": "Monitor of Null Output",
        "monitor_source": "virtual_sink_owned",
        "latency": {"actual": 0.0, "configured": 10000.0},
        "flags": ["DECIBEL_VOLUME", "LATENCY"],
        "properties": {
            "device.description": "Monitor of Null Output",
            "device.class": "monitor",
            "device.icon_name": "audio-input-microphone",
        },
    }
    return {
        "server": server,
        "routes": [
            {
                "server": server,
                "sink": "virtual_sink_owned",
                "source": "virtual_sink_owned.monitor",
            }
        ],
        "info": {
            "server_string": server,
            "library_protocol_version": 35,
            "server_protocol_version": 35,
            "is_local": "yes",
            "client_index": 107,
            "tile_size": "65472",
            "user_name": "root",
            "host_name": "selected-server",
            "server_name": "pulseaudio",
            "server_version": "17.0",
            "default_sample_specification": "s16le 2ch 44100Hz",
            "default_channel_map": "front-left,front-right",
            "default_sink_name": "virtual_sink_owned",
            "default_source_name": "virtual_sink_owned.monitor",
            "cookie": "test:only",
        },
        "sinks": [sink],
        "sources": [source],
        "modules": [
            {
                "name": "module-native-protocol-unix",
                "argument": "auth-anonymous=1 socket=" + server.removeprefix("unix:"),
                "usage_counter": "n/a",
                "properties": {"module.description": "Native protocol (UNIX sockets)"},
            },
            {
                "name": "module-null-sink",
                "argument": (
                    "rate=48000 sink_name=virtual_sink_owned channels=2 "
                    "channel_map=front-left,front-right"
                ),
                "usage_counter": "2",
                "properties": {"module.description": "Clocked NULL sink"},
            },
        ],
    }


def observe(response: dict[str, object]) -> dict[str, object]:
    """Pass complete original successful query responses through public discovery."""
    routes = response["routes"]
    if not isinstance(routes, list):
        message = "Fixture route array required"
        raise TypeError(message)
    return discover_audio(
        server=str(response["server"]),
        routes=[
            {key: str(value) for key, value in record(route).items()}
            for route in routes
        ],
        query_results={
            kind: {"status": 0, "stdout": json.dumps(response[kind]), "stderr": ""}
            for kind in ("info", "sinks", "sources", "modules")
        },
    )


def audio_health(server: str = "unix:/tmp/sockets/pulse-socket") -> dict[str, object]:
    """Supply genuine full query proof rather than a replacement pass flag."""
    return observe(pulse_response(server))
