"""Configured Pulse discovery and reciprocal endpoint identity proofs."""

import copy

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.validation.audio_contracts import AudioObservationError
from batocera_gow.host.native.validation.pulse_discovery import require_audio_health
from batocera_gow.host.native.validation.pulse_views import assess_audio_preservation
from tests.integration.local.native.validation.audio.fixtures import observe
from tests.integration.local.native.validation.audio.fixtures import (
    pulse_response as full_pulse_response,
)

from .service_fixtures import mutable_rows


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
