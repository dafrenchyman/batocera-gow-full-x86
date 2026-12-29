"""Saved Pulse admission recomputes original operands and lifecycle ownership."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.saved import compose_saved_runs
from tests.integration.local.native.reports.producer_fixtures import (
    Producer,
    original_bytes,
)
from tests.integration.local.native.validation.audio.fixtures import observe


@pytest.mark.parametrize(
    "change",
    [
        "query-bookkeeping",
        "index-only",
        "nested-bool",
        "failed-query",
        "changed-unknown-field",
    ],
)
def test_saved_audio_assessment_recomputes_complete_original_operands(
    tmp_path: Path,
    retained_producer: Producer,
    change: str,
) -> None:
    """Recompute Pulse equivalence from all retained raw fields and query status."""
    path, _world = retained_producer(tmp_path, ("transport/lifecycle",))
    report = json.loads(path.read_bytes())
    origin = report["service_health_observations"][-1]
    health_path = path.parent / origin
    health = json.loads(health_path.read_bytes())
    raw = health["pulse_audio"]["raw"]
    response = {
        "server": health["pulse_audio"]["server"],
        **{key: raw[key] for key in ("routes", "info", "sinks", "sources", "modules")},
    }
    response["sinks"][0]["index"] = 731
    response["sources"][0]["index"] = 849
    if change == "query-bookkeeping":
        response["info"]["client_index"] = 553
    health["pulse_audio"] = observe(response)
    if change == "nested-bool":
        health["pulse_audio"]["healthy"] = 1
    elif change == "failed-query":
        health["pulse_audio"]["raw"]["queries"]["sinks"]["status"] = 1
    elif change == "changed-unknown-field":
        health["pulse_audio"]["raw"]["sinks"][0]["unknown_observed_property"] = (
            "meaningful"
        )
    health_path.write_bytes(json.dumps(health).encode())
    report["service_health"] = health
    path.write_bytes(json.dumps(report).encode())
    before = original_bytes(path.parent)
    if change in ("index-only", "query-bookkeeping"):
        result = compose_saved_runs((path,), require=("transport/lifecycle",))
        assert result["status"] == "passed"
        assessments = [
            record(value) for value in sequence(result["preservation_assessments"])
        ]
        assert assessments
        assert all(
            value["rule"] == "pulse-owned-route-v3" and value["equivalent"] is True
            for value in assessments
        )
        assert all(
            value["run"] == str(path) and value["image"] == report["image"]
            for value in assessments
        )
    else:
        with pytest.raises(NativeError):
            compose_saved_runs((path,), require=("transport/lifecycle",))
    assert original_bytes(path.parent) == before


@pytest.mark.parametrize(
    "damage", ["ownership", "cleanup", "phase", "foreign-inspection", "absence"]
)
def test_saved_pulse_lifecycle_refuses_unbound_case_proof(
    tmp_path: Path, retained_producer: Producer, damage: str
) -> None:
    """Recompute against original case identity, settled teardown and phase bindings."""
    path, _world = retained_producer(tmp_path, ("transport/lifecycle",))
    report = json.loads(path.read_bytes())
    (case,) = report["cases"]
    if damage == "ownership":
        case["ownership"]["container_id"] = "1" * 64
        case["cleanup"]["known_container_id"] = "1" * 64
    elif damage == "cleanup":
        case["cleanup"]["lobby_absent"] = False
    elif damage == "phase":
        original = next(
            row for row in report["timings"] if row["operation"] == "snapshot"
        )
        original["phase"] = "different-owner:scenario"
    else:
        witness = path.parent / case["artifact_directory"] / "case-observations.json"
        original = json.loads(witness.read_bytes())
        if damage == "foreign-inspection":
            original["pulse_inspection"]["container_id"] = "1" * 64
        else:
            original.pop("pulse_absence")
        witness.write_bytes(json.dumps(original).encode())
    path.write_bytes(json.dumps(report).encode())
    before = original_bytes(path.parent)
    with pytest.raises(NativeError):
        compose_saved_runs((path,), require=("transport/lifecycle",))
    assert original_bytes(path.parent) == before
