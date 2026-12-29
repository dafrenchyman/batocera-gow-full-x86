"""Original retained Pulse proof admission and private report preservation."""

import copy
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.guest_review import review_xenia_report
from batocera_gow.host.native.reports.public_summary import public_summary
from batocera_gow.host.native.validation.audio_contracts import AudioObservationError
from batocera_gow.host.native.validation.pulse_discovery import (
    require_audio_health,
    require_service_health,
)
from batocera_gow.host.native.validation.pulse_views import assess_audio_preservation
from tests.integration.local.native.validation.audio.fixtures import observe
from tests.integration.local.native.validation.audio.fixtures import (
    pulse_response as full_pulse_response,
)
from tests.integration.local.native.validation.xenia_review_fixtures import (
    judgments,
    review_report,
)

from .service_fixtures import mutable_rows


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
