"""Exact owned Pulse lifetime, clocked telemetry and idle fallback proofs."""

import copy

import pytest

from batocera_gow.common.records import record
from batocera_gow.host.native.validation.audio_contracts import (
    AudioObservationError,
    PulseSample,
)
from batocera_gow.host.native.validation.pulse_preservation import (
    assess_service_preservation,
    require_pulse_case_preservation,
)
from batocera_gow.host.native.validation.pulse_views import assess_audio_preservation
from tests.integration.local.native.validation.audio.fixtures import (
    FIXTURE_PULSE_SERVER,
    LOBBY_ID,
    observe,
    pulse_idle_fallback,
    pulse_replacing_fallback,
    pulse_with_lobby,
)
from tests.integration.local.native.validation.audio.fixtures import (
    pulse_response as full_pulse_response,
)

from .service_fixtures import lobby_scope, mutable_rows, service_sample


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
