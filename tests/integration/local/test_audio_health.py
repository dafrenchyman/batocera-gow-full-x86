"""Full Pulse JSON and retained-consumer tests without audio input or mutation."""

import copy
import json
from pathlib import Path

import pytest

from batocera_gow.host.audio_health import (
    AudioObservationError,
    PulseSample,
    assess_audio_preservation,
    assess_preservation,
    assess_service_preservation,
    require_audio_health,
    require_pulse_case_preservation,
    require_service_health,
)
from batocera_gow.host.integration_report import public_summary
from batocera_gow.host.native_matrix import review_xenia_report
from batocera_gow.host.native_remote import NativeError, record, sequence

from .audio_fixtures import (
    FIXTURE_PULSE_SERVER,
    LOBBY_ID,
    observe,
    pulse_idle_fallback,
    pulse_replacing_fallback,
    pulse_with_lobby,
)
from .audio_fixtures import pulse_response as full_pulse_response
from .test_xenia_host_review import judgments, review_report


@pytest.fixture
def pulse_response() -> dict[str, object]:
    """Supply complete sanitized selected-server responses."""
    return full_pulse_response()


def mutable_rows(response: dict[str, object], key: str) -> list[dict[str, object]]:
    """Keep typed mutable rows attached to their actual fixture response."""
    rows = [record(value) for value in sequence(response[key])]
    response[key] = rows
    return rows


def test_full_response_discovers_configured_pair_not_first_available(
    pulse_response: dict[str, object],
) -> None:
    """Select configured names even when an unrelated sink appears first."""
    original = copy.deepcopy(pulse_response)
    sinks = mutable_rows(pulse_response, "sinks")
    unrelated = {**sinks[0], "index": 99, "name": "unrelated"}
    sinks.insert(0, unrelated)
    observed = observe(pulse_response)
    assert observed["healthy"] is True
    assert observed["required"] == observe(original)["required"]
    assert require_audio_health(observed) == observed
    assert pulse_response["sinks"] == [unrelated, *sequence(original["sinks"])]


@pytest.mark.parametrize(
    "fault",
    [None, "configured-app", "missing-loader", "wrong-owner", "format", "mute"],
)
def test_idle_default_pair_is_not_a_configured_session(
    pulse_response: dict[str, object], fault: str | None
) -> None:
    """Use the live idle format without accepting an absent app contract."""
    (sink,) = mutable_rows(pulse_response, "sinks")
    (source,) = mutable_rows(pulse_response, "sources")
    sink.update(name="auto_null", monitor_source="auto_null.monitor", state="IDLE")
    source.update(name="auto_null.monitor", monitor_source="auto_null", state="IDLE")
    routes = mutable_rows(pulse_response, "routes")
    (route,) = routes
    route.update(sink="auto_null", source="auto_null.monitor")
    pulse_response["info"] = {
        **record(pulse_response["info"]),
        "default_sink_name": "auto_null",
        "default_source_name": "auto_null.monitor",
    }
    modules = mutable_rows(pulse_response, "modules")
    modules[1]["argument"] = (
        """sink_name=auto_null sink_properties='device.description="Dummy Output"'"""
    )
    if fault != "missing-loader":
        modules.append({"name": "module-always-sink", "argument": ""})
    if fault == "configured-app":
        routes.append(dict(route))
    elif fault == "wrong-owner":
        source["owner_module"] = 13
    elif fault == "format":
        source["sample_specification"] = "s16le 2ch 44100Hz"
    elif fault == "mute":
        sink["mute"] = True
    if fault is not None:
        with pytest.raises(AudioObservationError):
            observe(pulse_response)
        return
    health = observe(pulse_response)
    (required,) = sequence(health["required"])
    observed_sink = record(record(required)["sink"])
    assert observed_sink["sample_specification"] == "s16le 2ch 48000Hz"
    assert require_audio_health(health) == health


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "ambiguous",
        "wrong-role",
        "wrong-route",
        "wrong-format",
        "muted",
        "failed-state",
        "wrong-server",
        "missing-query",
    ],
)
def test_positive_counts_cannot_hide_required_audio_failure(
    pulse_response: dict[str, object], fault: str
) -> None:
    """Reject invalid configured endpoints despite positive endpoint counts."""
    sinks = mutable_rows(pulse_response, "sinks")
    sources = mutable_rows(pulse_response, "sources")
    if fault == "missing":
        sinks[0]["name"] = "unrelated"
    elif fault == "ambiguous":
        sinks.append({**sinks[0], "index": 11})
    elif fault == "wrong-role":
        sources[0]["properties"] = {
            **record(sources[0]["properties"]),
            "device.class": "abstract",
        }
    elif fault == "wrong-route":
        sources[0]["monitor_source"] = "unrelated"
    elif fault == "wrong-format":
        sinks[0]["sample_specification"] = "s16le 2ch 44100Hz"
    elif fault == "muted":
        sinks[0]["mute"] = True
    elif fault == "failed-state":
        sources[0]["state"] = "INVALID"
    elif fault == "wrong-server":
        info = pulse_response["info"]
        assert isinstance(info, dict)
        info["server_string"] = "unix:/other-server"
    else:
        pulse_response["sources"] = None
    with pytest.raises(AudioObservationError):
        observe(pulse_response)


def test_renumbering_and_numeric_monitor_links_preserve_original_failed_report(
    pulse_response: dict[str, object],
) -> None:
    """Assess rekeyed links separately without rewriting the failed origin."""
    sinks = mutable_rows(pulse_response, "sinks")
    sources = mutable_rows(pulse_response, "sources")
    sinks[0]["monitor_source"] = 10
    sources[0]["monitor_source"] = 10
    sinks[0]["future_field"] = {"required_unknown": ["keep", "ordered"]}
    before = observe(pulse_response)
    sinks[0]["index"], sources[0]["index"] = 71, 93
    sinks[0]["monitor_source"], sources[0]["monitor_source"] = 93, 71
    after = observe(pulse_response)
    retained = {
        "status": "failed",
        "comparison": False,
        "before": before,
        "after": after,
    }
    original = copy.deepcopy(retained)
    derived = assess_audio_preservation(retained["before"], retained["after"])
    assert derived == {
        "schema": 1,
        "rule": "pulse-owned-route-v3",
        "equivalent": True,
    }
    assert retained == original
    assert retained["status"] == "failed"


def lobby_scope() -> dict[str, object]:
    """Identify a settled case independently of the Pulse samples."""
    return {
        "ownership": {
            "case_id": "owned-case",
            "lobby_id": LOBBY_ID,
            "container_id": "e" * 64,
            "state_identity": {"home": [1, 2, 16384, 1000, 1000]},
            "create_dispatched": True,
            "startup_resolved": True,
        },
        "cleanup": {
            "status": "passed",
            "errors": [],
            "state_relative": "test-runs/owned-case",
            "known_lobby_id": LOBBY_ID,
            "known_container_id": "e" * 64,
            "startup_resolved": True,
            "container_absent": True,
            "lobby_absent": True,
            "state_removed": True,
        },
    }


def service_sample(response: dict[str, object]) -> dict[str, object]:
    """Build a raw service receipt with complete original query evidence."""
    return {
        "wolf_id": "d" * 64,
        "wolf_started": "fixture-start",
        "wolf_running": True,
        "pulse_socket": True,
        "pulse_audio": observe(response),
    }


@pytest.mark.parametrize("selected", [False, True])
def test_exact_owned_route_can_appear_and_disappear(*, selected: bool) -> None:
    """The mounted lobby route is distinct even when selected as default."""
    settled = full_pulse_response(FIXTURE_PULSE_SERVER)
    active = pulse_with_lobby(default=selected)
    final = copy.deepcopy(settled)
    info = record(final["info"])
    info["client_index"] = 933
    final["info"] = info
    mutable_rows(final, "sinks")[0]["index"] = 84
    mutable_rows(final, "sources")[0]["index"] = 95
    samples = [
        ("preflight", service_sample(settled)),
        ("startup", service_sample(active)),
        ("scenario", service_sample(active)),
        ("cleanup", service_sample(final)),
    ]
    original = copy.deepcopy(samples)
    assert [
        assessment["equivalent"]
        for assessment in assess_service_preservation(samples, case=lobby_scope())
    ] == [True, True, True]
    assert samples == original


@pytest.mark.parametrize(
    "fault",
    [None, "missing", "running", "foreign", "different-origin", "phase", "resumed"],
)
def test_post_exit_pulse_pair_requires_exact_original_exit(fault: str | None) -> None:
    """Allow audio withdrawal to begin after exit, before final lobby removal."""
    live = pulse_with_lobby(default=False)
    exiting = copy.deepcopy(live)
    mutable_rows(exiting, "routes").pop()
    idle = full_pulse_response(FIXTURE_PULSE_SERVER)
    samples = [
        PulseSample("preflight", "before", service_sample(idle)),
        PulseSample("startup", "started", service_sample(live)),
        PulseSample(
            "withdrawal" if fault == "phase" else "scenario",
            "stopped",
            service_sample(exiting),
        ),
        PulseSample("cleanup", "after", service_sample(idle)),
    ]
    if fault == "resumed":
        samples.insert(-1, PulseSample("scenario", "resumed", service_sample(live)))
    sink = f"virtual_sink_{LOBBY_ID}"
    runtime = "/run/fixture-sockets"
    socket = runtime + "/pulse-socket"
    container = "e" * 64
    witnesses = {
        "pulse_inspection": {
            "origin": "started",
            "lobby_id": LOBBY_ID,
            "container_id": container,
            "environment": [
                f"PULSE_SERVER=unix:{socket}",
                f"PULSE_SINK={sink}",
                f"PULSE_SOURCE={sink}.monitor",
            ],
            "mounts": [{"Source": socket, "Destination": socket, "Type": "bind"}],
        },
        "pulse_exits": []
        if fault == "missing"
        else [
            {
                "origin": "started" if fault == "different-origin" else "stopped",
                "lobby_id": LOBBY_ID,
                "container_id": "f" * 64 if fault == "foreign" else container,
                "running": fault == "running",
                "paused": False,
                "status": "exited",
            }
        ],
        "pulse_absence": {
            "origin": "after",
            "lobby_id": LOBBY_ID,
            "container_id": container,
            "lobbies": [],
            "containers": [],
        },
    }
    arguments = {
        "runtime_local": runtime,
        "runtime_host": runtime,
        "wolf_id": "d" * 64,
    }
    if fault is not None:
        with pytest.raises(AudioObservationError):
            require_pulse_case_preservation(
                samples,
                preflight=arguments,
                previous=None,
                case=lobby_scope(),
                witnesses=witnesses,
            )
    else:
        assert [
            assessment["equivalent"]
            for assessment in require_pulse_case_preservation(
                samples,
                preflight=arguments,
                previous=None,
                case=lobby_scope(),
                witnesses=witnesses,
            )
        ] == [True, True, True]


@pytest.mark.parametrize(
    "fault",
    [
        "name-only",
        "duplicate-app",
        "wrong-module-owner",
        "foreign-lobby",
        "lingering",
        "cleanup",
    ],
)
def test_owned_route_needs_complete_lifetime_proof(fault: str) -> None:
    """A matching name, positive health and a passed cleanup label cannot substitute."""
    settled = full_pulse_response(FIXTURE_PULSE_SERVER)
    active = pulse_with_lobby(default=True)
    scope = lobby_scope()
    final = settled
    if fault == "name-only":
        mutable_rows(active, "routes").pop()
    elif fault == "duplicate-app":
        apps = mutable_rows(active, "routes")
        apps.append(apps[-1])
    elif fault == "wrong-module-owner":
        mutable_rows(active, "sources")[-1]["owner_module"] = 99
    elif fault == "foreign-lobby":
        owner, cleanup = record(scope["ownership"]), record(scope["cleanup"])
        foreign_lobby = "bbbbbbbb-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        owner["lobby_id"] = foreign_lobby
        cleanup["known_lobby_id"] = foreign_lobby
        scope.update(ownership=owner, cleanup=cleanup)
    elif fault == "lingering":
        final = active
    else:
        scope["cleanup"] = {**record(scope["cleanup"]), "container_absent": False}
    with pytest.raises(AudioObservationError):
        assess_service_preservation(
            [
                ("preflight", service_sample(settled)),
                ("scenario", service_sample(active)),
                ("cleanup", service_sample(final)),
            ],
            case=scope,
        )


@pytest.mark.parametrize(
    ("row", "field", "value"),
    [
        ("sources", "state", "SUSPENDED"),
        ("sinks", "latency", {"actual": 6593.0, "configured": 10000.0, "other": 1}),
        ("modules", "properties", {"module.description": "Different clocked sink"}),
        ("sinks", "unknown_nested_field", [True, 2]),
    ],
)
@pytest.mark.parametrize("owned", [False, True])
def test_pulse_lifecycle_does_not_waive_measured_change(
    row: str, field: str, value: object, *, owned: bool
) -> None:
    """Compare both the protected route and observed successive owned route rows."""
    settled = service_sample(full_pulse_response(FIXTURE_PULSE_SERVER))
    raw = pulse_with_lobby(default=True)
    active = service_sample(raw)
    rows = mutable_rows(raw, row)
    rows[-1 if owned else 0][field] = value
    changed = service_sample(raw)
    assert [
        assessment["equivalent"]
        for assessment in assess_service_preservation(
            [
                ("preflight", settled),
                ("startup", active),
                ("scenario", changed),
                ("cleanup", settled),
            ],
            case=lobby_scope(),
        )
    ] == [True, False, owned]


@pytest.mark.parametrize("owned", [False, True])
def test_clocked_null_runtime_fields_are_diagnostic(*, owned: bool) -> None:
    """Retain sink/monitor readings and stream-use state without gating on equality."""
    raw = pulse_with_lobby()
    active = service_sample(raw)
    index = -1 if owned else 0
    for kind in ("sinks", "sources"):
        endpoint = mutable_rows(raw, kind)[index]
        endpoint.update(state="IDLE", latency={"actual": 37, "configured": 2000000.0})
    mutable_rows(raw, "modules")[-1 if owned else 1]["usage_counter"] = "0"
    changed = service_sample(raw)
    baseline = service_sample(full_pulse_response(FIXTURE_PULSE_SERVER))
    samples = [
        ("preflight", baseline),
        ("startup", active),
        ("scenario", changed),
        ("cleanup", baseline),
    ]
    original = copy.deepcopy(samples)
    assert all(
        item["equivalent"]
        for item in assess_service_preservation(samples, case=lobby_scope())
    )
    assert samples == original


@pytest.mark.parametrize(
    ("rows", "field", "value"),
    [
        ("sinks", "latency", {"actual": True, "configured": 10000}),
        ("sources", "latency", {"actual": 0, "configured": -1}),
        ("sources", "latency", {"actual": float("inf"), "configured": 10000}),
        ("sinks", "latency", {"actual": 0}),
        ("modules", "usage_counter", "n/a"),
        ("modules", "usage_counter", 3),
    ],
)
def test_null_sink_runtime_samples_must_be_valid(
    rows: str, field: str, value: object
) -> None:
    """Malformed telemetry cannot pass even if both original samples agree."""
    response = full_pulse_response()
    mutable_rows(response, rows)[1 if rows == "modules" else 0][field] = value
    modified = observe(response)
    with pytest.raises(AudioObservationError):
        assess_audio_preservation(modified, modified)


def test_unrelated_module_usage_is_not_null_sink_telemetry() -> None:
    """A usage change is permitted only for the independently bound null module."""
    raw = full_pulse_response()
    before = observe(raw)
    mutable_rows(raw, "modules")[0]["usage_counter"] = "12"
    assert assess_audio_preservation(before, observe(raw))["equivalent"] is False


@pytest.mark.parametrize(
    "fault", [None, "replacement", "loader", "owner", "encoding", "rate-before-start"]
)
def test_only_observed_idle_fallback_restoration_passes(fault: str | None) -> None:
    """A recreated fallback must restore the same protected stable configuration."""
    idle = service_sample(pulse_idle_fallback(rate=44100))
    busy = pulse_replacing_fallback()
    restored = pulse_idle_fallback(owner=34, rate=48000)
    if fault == "replacement":
        mutable_rows(restored, "sinks")[0]["future"] = "changed"
    elif fault == "owner":
        idle = service_sample(pulse_idle_fallback(owner=17, rate=44100))
    elif fault == "loader":
        mutable_rows(busy, "modules")[-1]["argument"] = "sink_name=other"
    elif fault == "encoding":
        for kind in ("sinks", "sources"):
            row = mutable_rows(restored, kind)[0]
            row["sample_specification"] = "s32le 2ch 48000Hz"
    elif fault == "rate-before-start":
        idle = service_sample(pulse_idle_fallback(rate=48000))
    assert all(
        item["equivalent"]
        for item in assess_service_preservation(
            [
                ("preflight", service_sample(pulse_idle_fallback(rate=44100))),
                ("preflight", idle),
                ("startup", service_sample(busy)),
                ("cleanup", service_sample(restored)),
            ],
            case=lobby_scope(),
        )
    ) is (fault is None)


@pytest.mark.parametrize("client_index", [None, True, -1, "124", 4294967295])
def test_malformed_pulse_query_client_index_is_not_waived(client_index: object) -> None:
    """The excluded bookkeeping field must still be a real Pulse client index."""
    raw = full_pulse_response()
    before = observe(raw)
    info = record(raw["info"])
    info["client_index"] = client_index
    raw["info"] = info
    with pytest.raises(AudioObservationError, match="client index"):
        assess_audio_preservation(before, observe(raw))


def test_owned_default_does_not_waive_disappearance_of_protected_pair() -> None:
    """Do not approve an unrelated removal just because the test route is healthy."""
    baseline = service_sample(full_pulse_response(FIXTURE_PULSE_SERVER))
    selected = pulse_with_lobby(default=True)
    mutable_rows(selected, "sinks").pop(0)
    mutable_rows(selected, "sources").pop(0)
    mutable_rows(selected, "modules").pop(1)
    assert [
        assessment["equivalent"]
        for assessment in assess_service_preservation(
            [
                ("preflight", baseline),
                ("scenario", service_sample(selected)),
                ("cleanup", baseline),
            ],
            case=lobby_scope(),
        )
    ] == [False, False]


@pytest.mark.parametrize(
    "fault",
    [
        "unknown-field",
        "unknown-property",
        "missing-proof",
        "forged-health",
        "changed-module",
    ],
)
def test_retained_assessment_never_drops_unknown_changes_or_manufactures_proof(
    pulse_response: dict[str, object], fault: str
) -> None:
    """Reject missing proof and preserve every unknown meaningful difference."""
    before = observe(pulse_response)
    after = copy.deepcopy(before)
    raw = after["raw"]
    assert isinstance(raw, dict)
    if fault == "missing-proof":
        raw.pop("sources")
    elif fault == "forged-health":
        after["healthy"] = False
    elif fault == "unknown-property":
        sources = mutable_rows(raw, "sources")
        sources[0]["properties"] = {
            **record(sources[0]["properties"]),
            "unknown.property": "meaningful",
        }
    elif fault == "changed-module":
        modules = mutable_rows(raw, "modules")
        modules[0]["properties"] = {
            **record(modules[0]["properties"]),
            "new": "not-waived",
        }
    else:
        sinks = mutable_rows(raw, "sinks")
        sinks[0]["future_field"] = {"important": True}
    if fault not in ("missing-proof", "forged-health"):
        after = observe({"server": after["server"], **raw})
    if fault in ("missing-proof", "forged-health"):
        with pytest.raises(AudioObservationError):
            assess_audio_preservation(before, after)
    else:
        assert assess_audio_preservation(before, after)["equivalent"] is False


def test_unordered_fields_keep_complete_items_duplicates_and_nested_order() -> None:
    """Keep duplicates and nested order when comparing declared unordered fields."""
    before: dict[str, object] = {
        "Mounts": [
            {"Source": "/a", "Destination": "/x", "RW": False},
            {"Source": "/a", "Destination": "/x", "RW": False},
        ],
        "argv": ["one", "two"],
        "chord": [1, 2],
        "layers": ["a", "b"],
    }
    unordered = frozenset({("Mounts",)})
    assert (
        assess_preservation(before, copy.deepcopy(before), unordered_paths=unordered)[
            "equivalent"
        ]
        is True
    )
    for key in ("argv", "chord", "layers"):
        after = copy.deepcopy(before)
        after[key] = list(reversed(sequence(after[key])))
        assert (
            assess_preservation(before, after, unordered_paths=unordered)["equivalent"]
            is False
        )
    mounts_before = [record(value) for value in sequence(before["Mounts"])]
    for mounts in (
        [mounts_before[0]],
        [mounts_before[0], {**mounts_before[1], "RW": True}],
    ):
        assert (
            assess_preservation(
                before, {**before, "Mounts": mounts}, unordered_paths=unordered
            )["equivalent"]
            is False
        )
    distinct = {
        "Mounts": [
            {"Source": "/a", "options": [1, 2]},
            {"Source": "/b", "options": [2, 1]},
        ]
    }
    assert (
        assess_preservation(
            distinct,
            {"Mounts": list(reversed(distinct["Mounts"]))},
            unordered_paths=unordered,
        )["equivalent"]
        is True
    )
    assert (
        assess_preservation(
            distinct,
            {"Mounts": [{"Source": "/a", "options": [2, 1]}, distinct["Mounts"][1]]},
            unordered_paths=unordered,
        )["equivalent"]
        is False
    )


@pytest.mark.parametrize("status", [1, 125, True, None])
def test_saved_failed_queries_cannot_become_healthy(status: object) -> None:
    """Refuse retained query failures and non-integer success statuses."""
    observed = observe(full_pulse_response())
    raw = record(observed["raw"])
    queries = record(raw["queries"])
    queries["sources"] = {**record(queries["sources"]), "status": status}
    raw["queries"] = queries
    observed["raw"] = raw
    with pytest.raises(AudioObservationError):
        require_audio_health(observed)


def test_unordered_audio_endpoint_arrays_keep_complete_records() -> None:
    """Ignore endpoint array order without losing unknown record content."""
    response = full_pulse_response()
    sinks, sources = mutable_rows(response, "sinks"), mutable_rows(response, "sources")
    sinks.append(
        {
            **sinks[0],
            "name": "other",
            "index": 11,
            "monitor_source": "other.monitor",
            "unknown": [1, 2],
        }
    )
    sources.append(
        {
            **sources[0],
            "name": "other.monitor",
            "index": 11,
            "monitor_source": "other",
            "unknown": [2, 1],
        }
    )
    before = observe(response)
    sinks.reverse()
    sources.reverse()
    after = observe(response)
    assert assess_audio_preservation(before, after)["equivalent"] is True
    sources[0]["unknown"] = [1, 2]
    assert assess_audio_preservation(before, observe(response))["equivalent"] is False


def test_public_summary_excludes_private_audio_routes_query_bytes_and_cookie() -> None:
    """Keep private Pulse observations out of the public report allowlist."""
    report: dict[str, object] = {
        "schema": 3,
        "cases": [],
        "service_health": observe(full_pulse_response()),
    }
    assert "service_health" not in public_summary(report)


@pytest.mark.parametrize("path", [("argv",), ("chord",), ("layers",), ("unknown",)])
def test_saved_annotations_cannot_declare_arbitrary_preservation_waivers(
    path: tuple[str, ...],
) -> None:
    """Refuse undeclared unordered paths rather than waive ordered differences."""
    with pytest.raises(AudioObservationError, match="Unsupported unordered"):
        assess_preservation(
            {"unknown": [1, 2]}, {"unknown": [2, 1]}, unordered_paths=frozenset({path})
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema", True),
        ("healthy", 1),
        ("required-health", 1),
        ("nested-property", 1),
        ("raw-property", 1),
    ],
)
def test_retained_audio_rejects_type_forgery_at_every_depth(
    field: str, value: object
) -> None:
    """Reject bool/int substitutions throughout recomputed retained proof."""
    response = full_pulse_response()
    sinks = mutable_rows(response, "sinks")
    sinks[0]["properties"] = {
        **record(sinks[0]["properties"]),
        "future": {"levels": [True]},
    }
    observed = observe(response)
    forged = copy.deepcopy(observed)
    if field in ("schema", "healthy"):
        forged[field] = value
    elif field == "raw-property":
        raw = record(forged["raw"])
        rows = mutable_rows(raw, "sinks")
        rows[0]["properties"] = {
            **record(rows[0]["properties"]),
            "future": {"levels": [value]},
        }
        forged["raw"] = raw
    else:
        required = [record(row) for row in sequence(forged["required"])]
        sink = record(required[0]["sink"])
        if field == "required-health":
            sink["healthy"] = value
        else:
            sink["properties"] = {
                **record(sink["properties"]),
                "future": {"levels": [value]},
            }
        required[0]["sink"] = sink
        forged["required"] = required
    with pytest.raises(AudioObservationError, match="Derived audio health"):
        require_audio_health(forged)
    with pytest.raises(AudioObservationError, match="Derived audio health"):
        assess_audio_preservation(observed, forged)
    health = {
        "wolf_id": "a" * 64,
        "wolf_started": "fixture",
        "wolf_running": True,
        "pulse_socket": True,
        "pulse_audio": forged,
    }
    with pytest.raises(AudioObservationError, match="Derived audio health"):
        require_service_health(health)


@pytest.mark.parametrize(
    ("field", "value"), [("schema", True), ("healthy", 1), ("nested-property", 1)]
)
def test_retained_review_refuses_type_forged_audio_without_rewriting_origin(
    tmp_path: Path, field: str, value: object
) -> None:
    """Refuse forged retained audio while preserving original report bytes."""
    report = review_report()
    health = record(report["service_health"])
    audio = record(health["pulse_audio"])
    if field == "nested-property":
        required = [record(row) for row in sequence(audio["required"])]
        sink = record(required[0]["sink"])
        sink["mute"] = 0
        required[0]["sink"] = sink
        audio["required"] = required
    else:
        audio[field] = value
    health["pulse_audio"] = audio
    report["service_health"] = health
    origin = tmp_path / "report.json"
    original = json.dumps(report).encode()
    origin.write_bytes(original)
    origin.chmod(0o600)
    retained = record(json.loads(origin.read_bytes()))
    case = record(sequence(retained["cases"])[0])
    artifacts = {name: str(path) for name, path in record(case["captures"]).items()}
    with pytest.raises(NativeError, match="original audio proof"):
        review_xenia_report(
            report=retained,
            reviewer="independent-reviewer",
            judgments=judgments(),
            artifacts=artifacts,
        )
    assert origin.read_bytes() == original


@pytest.mark.parametrize("key", ["monitor_source", "monitor_of_sink"])
def test_unrelated_nonmonitor_source_preserves_sentinel_and_all_content(
    key: str,
) -> None:
    """Retain ordinary-source sentinels and strict unknown-field scalar types."""
    response = full_pulse_response()
    sinks, sources = mutable_rows(response, "sinks"), mutable_rows(response, "sources")
    sinks[0]["monitor_source"] = 10
    sources[0]["monitor_source"] = 10
    ordinary = {
        **copy.deepcopy(sources[0]),
        "index": 101,
        "name": "unrelated.input",
        "driver": "module-alsa-card.c",
        "properties": {"device.class": "sound"},
        key: "n/a",
        "future": {"levels": [True, {"ordered": [1, 2]}]},
    }
    if key != "monitor_source":
        ordinary.pop("monitor_source")
    sources.append(ordinary)
    before = observe(response)
    original = copy.deepcopy(before)
    assert require_audio_health(before) == before
    assert assess_audio_preservation(before, before)["equivalent"] is True
    sinks[0]["index"], sources[0]["index"], ordinary["index"] = 71, 93, 107
    sinks[0]["monitor_source"], sources[0]["monitor_source"] = 93, 71
    after = observe(response)
    assert assess_audio_preservation(before, after)["equivalent"] is True
    assert before == original
    ordinary["future"] = {"levels": [1, {"ordered": [1, 2]}]}
    assert assess_audio_preservation(before, observe(response))["equivalent"] is False
    ordinary[key] = None
    with pytest.raises(AudioObservationError):
        assess_audio_preservation(before, observe(response))


@pytest.mark.parametrize("relation", [999, "missing.sink", True, "n/a"])
def test_required_monitor_relation_never_inherits_nonmonitor_sentinel_exception(
    relation: object,
) -> None:
    """Require an actual resolvable monitor link for the configured pair."""
    response = full_pulse_response()
    sources = mutable_rows(response, "sources")
    sources[0]["monitor_source"] = relation
    with pytest.raises(AudioObservationError):
        observe(response)


def test_unrelated_monitor_links_resolve_and_unknown_sink_fields_stay_exact() -> None:
    """Resolve real monitor links without normalizing unknown sink fields."""
    response = full_pulse_response()
    sinks, sources = mutable_rows(response, "sinks"), mutable_rows(response, "sources")
    sinks[0]["monitor_of_sink"] = {"unknown": [True]}
    before = observe(response)
    assert assess_audio_preservation(before, before)["equivalent"] is True
    sinks[0]["monitor_of_sink"] = {"unknown": [1]}
    assert assess_audio_preservation(before, observe(response))["equivalent"] is False
    sources.append(
        {**sources[0], "index": 101, "name": "unrelated.monitor", "monitor_source": 999}
    )
    invalid = observe(response)
    with pytest.raises(AudioObservationError, match="unresolved"):
        assess_audio_preservation(invalid, invalid)


def test_unordered_resource_comparison_preserves_nested_scalar_types() -> None:
    """Distinguish nested bools from integers in complete unordered records."""
    before = {"Mounts": [{"Source": "/a", "future": {"levels": [True]}}]}
    after = {"Mounts": [{"Source": "/a", "future": {"levels": [1]}}]}
    assert (
        assess_preservation(before, after, unordered_paths=frozenset({("Mounts",)}))[
            "equivalent"
        ]
        is False
    )
