"""Observe original resource pulse fixtures."""

import json
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.json_data import Json, decode, record, sequence
from tests.integration.local.native.observations.protocol_fixtures import (
    CASE,
    ProcessTranscript,
    native_container,
)
from tests.integration.local.native.validation.audio.fixtures import (
    fixture_rows,
    pulse_response,
)


def script_withdrawn_pulse_lists(
    first: ProcessTranscript, *, outgoing: str, fault: str
) -> dict[str, tuple[str, ...]]:
    """Keep stale defaults in info while modeling the new endpoint listings."""
    queries = {argv[-1]: argv for argv in first.outputs if "pactl" in argv}
    info = record(decode(first.outputs[queries["info"]]))
    info.update(default_sink_name=outgoing, default_source_name=outgoing + ".monitor")
    first.outputs[queries["info"]] = json.dumps(info)
    (source,) = fixture_rows(
        {"sources": decode(first.outputs[queries["sources"]])}, "sources"
    )
    source["state"] = "RUNNING"
    if fault == "bad-fallback-link":
        source["monitor_source"] = outgoing
    sources = [] if fault == "missing-fallback" else [source]
    if fault == "duplicate-fallback":
        sources.append({**source, "index": 99})
    first.outputs[queries["sources"]] = json.dumps(sources)
    if fault == "query-failed":
        first.failures[queries["modules"]] = 125
    return queries


@pytest.fixture
def pulse_withdrawal_lobby() -> tuple[dict[str, Json], dict[str, Json]]:
    """Give the raw Wolf lobby row and its expected public snapshot row."""
    identity: dict[str, Json] = {
        "id": "12345678-1234-1234-1234-123456789abc",
        "name": CASE,
        "pin_required": True,
        "runner": {"name": "fixture-runner"},
    }
    return (
        {
            **identity,
            "started_by_profile_id": "fixture-profile",
            "connected_sessions": ["fixture-session"],
        },
        {**identity, "profile": "fixture-profile", "connected": 1},
    )


def assert_original_pulse_queries(
    *,
    audio: dict[str, object],
    boundary: ProcessTranscript,
    queries: dict[str, tuple[str, ...]],
) -> None:
    """Require each retained original query byte stream."""
    raw = native_records.record(audio["raw"])
    originals = native_records.record(raw["queries"])
    for kind, argv in queries.items():
        assert originals[kind] == {
            "status": 0,
            "stdout": boundary.outputs[argv],
            "stderr": "",
        }


def assert_admitted_pulse_snapshot(
    *,
    snapshot: dict[str, object],
    lobbies: list[Json],
    boundary: ProcessTranscript,
    queries: dict[str, tuple[str, ...]],
) -> None:
    """Require the admitted withdrawal and original rejected replies."""
    transition = native_records.record(snapshot["pulse_transition"])
    assert transition["admitted"] is True
    assert snapshot["lobbies"] == lobbies
    assert transition["reobserved_owned_lobby_present"] is bool(lobbies)
    assert transition["reobserved_owned_container_running"] is False
    discarded = native_records.record(transition["discarded_health"])
    rejected = native_records.record(discarded["pulse_audio"])
    assert rejected["healthy"] is False
    assert_original_pulse_queries(audio=rejected, boundary=boundary, queries=queries)


def module_first_containers(
    home: Path, wolf: dict[str, Json], outgoing: str, fault: str
) -> list[Json]:
    """Script the Docker observations that accompany the split Pulse read."""
    containers: list[Json] = []
    if fault in ("owned-app", "wrong-app-id", "unrelated-app-route", "multiple-apps"):
        route = "protected_sink" if fault == "unrelated-app-route" else outgoing
        app = native_container(home)
        app.update(
            Config={
                **record(app["Config"]),
                "Env": [
                    "PULSE_SERVER=/socket-root/session/pulse-socket",
                    f"PULSE_SINK={route}",
                    f"PULSE_SOURCE={route}.monitor",
                ],
            },
            State={"Running": True},
            Mounts=[*sequence(app["Mounts"]), *sequence(wolf["Mounts"])],
        )
        if fault in ("owned-app", "multiple-apps"):
            containers.append(app)
        if fault != "owned-app":
            containers.append({**app, "Id": "c" * 64})
    if fault == "lobby-remains":
        stopped = native_container(home)
        stopped["Config"] = {
            **record(stopped["Config"]),
            "Env": [f"PULSE_SINK={outgoing}", f"PULSE_SOURCE={outgoing}.monitor"],
        }
        containers.append(stopped)
    return containers


def script_module_first_pulse_lists(
    first: ProcessTranscript, *, outgoing: str, fault: str
) -> dict[str, tuple[str, ...]]:
    """Keep the old endpoint rows alongside the new module list."""
    queries = script_withdrawn_pulse_lists(first, outgoing=outgoing, fault=fault)
    (sink,) = fixture_rows(pulse_response(), "sinks")
    (source,) = fixture_rows(pulse_response(), "sources")
    sink.update(name=outgoing, monitor_source=outgoing + ".monitor")
    source.update(name=outgoing + ".monitor", monitor_source=outgoing)
    if fault == "bad-link":
        source["owner_module"] = 99
    sinks = [sink, {**sink, "index": 99}] if fault == "duplicate" else [sink]
    first.outputs[queries["sinks"]] = json.dumps(sinks)
    first.outputs[queries["sources"]] = json.dumps([source])
    return queries


def script_nondefault_pulse_split(
    first: ProcessTranscript, outgoing: str, fault: str | None
) -> dict[str, tuple[str, ...]]:
    """Keep the protected replies and script a split in the owned endpoint reads."""
    queries = {argv[-1]: argv for argv in first.outputs if "pactl" in argv}
    if fault in ("pair-withdrawn", "pair-withdrawn-still-running"):
        return queries
    (sink,) = fixture_rows(pulse_response(), "sinks")
    (source,) = fixture_rows(pulse_response(), "sources")
    sink.update(
        name=outgoing, monitor_source=outgoing + ".monitor", owner_module=743, index=741
    )
    source.update(
        name=outgoing + ".monitor", monitor_source=outgoing, owner_module=743, index=742
    )
    if fault == "wrong-surviving-link":
        sink["monitor_source"] = "foreign.monitor"
    absent = {
        "source-withdrawn": "sources",
        "wrong-surviving-link": "sources",
        "sink-withdrawn": "sinks",
    }
    for kind, row in (("sinks", sink), ("sources", source)):
        if absent.get(fault or "") != kind:
            key = queries[kind]
            protected = sequence(decode(first.outputs[key]))
            first.outputs[key] = json.dumps([*protected, row])
    return queries
