"""Saved whole-case composition preserves original bindings and refusals."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.saved import compose_saved_runs
from tests.integration.local.native.reports.producer_fixtures import (
    FailedFrontendWorld,
    Producer,
    original_bytes,
)
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import FakeClock


def test_explicit_complete_case_union_preserves_origins_and_is_read_only(
    tmp_path: Path, retained_producer: Producer
) -> None:
    """Whole independent recipes cover their declared subset without new requests."""
    receiver = "receivers/stock_context_pointer_button"
    left, left_world = retained_producer(tmp_path / "left", ("transport/lifecycle",))
    right, right_world = retained_producer(tmp_path / "right", (receiver,))
    before = original_bytes(tmp_path)
    requests = (len(left_world.requests), len(right_world.requests))
    result = compose_saved_runs(
        (left, right), require=("transport/lifecycle", receiver)
    )
    assert result["status"] == "passed"
    assert result["acceptance_complete"] is True
    assert result["full_regression_gate"] is False
    assert [record(row)["case_id"] for row in sequence(result["cases"])] == [
        receiver,
        "transport/lifecycle",
    ]
    assert {
        record(value)["run"] for value in record(result["case_origins"]).values()
    } == {str(left.absolute()), str(right.absolute())}
    assert original_bytes(tmp_path) == before
    assert requests == (len(left_world.requests), len(right_world.requests))


def test_missing_required_case_remains_visible_and_nonpassing(
    tmp_path: Path, retained_producer: Producer
) -> None:
    """Keep the requested absent case explicit rather than accepting a subset."""
    path, _world = retained_producer(tmp_path, ("transport/lifecycle",))
    result = compose_saved_runs(
        (path,), require=("transport/lifecycle", "frontend/full")
    )
    assert result["status"] == "incomplete"
    missing = next(
        record(row)
        for row in sequence(result["cases"])
        if record(row)["case_id"] == "frontend/full"
    )
    assert missing["status"] == "not-run"
    assert result["acceptance_complete"] is False


def test_saved_composition_rederives_session_requirement(
    tmp_path: Path, retained_producer: Producer
) -> None:
    """Equal saved toggles cannot remove a session requirement from either case."""
    selectors = ("transport/lifecycle", "receivers/stock_context_pointer_button")
    origins = tuple(
        retained_producer(tmp_path / str(index), (selector,))[0]
        for index, selector in enumerate(selectors)
    )
    for origin in origins:
        context_path = origin.parent / "run-context.json"
        context = json.loads(context_path.read_bytes())
        context["configuration"]["session_required"] = False
        context_path.write_bytes(json.dumps(context).encode())
    with pytest.raises(NativeError, match="Saved session requirement"):
        compose_saved_runs(origins, require=selectors)


@pytest.mark.parametrize(
    "damage",
    [
        "duplicate",
        "target",
        "target-kind",
        "old-context",
        "case-contract-type",
        "manifest-type",
        "dependencies",
        "override",
        "health",
        "annotation",
        "unknown-health",
        "missing-log",
    ],
)
def test_saved_composition_refuses_conflicts_or_unavailable_original_proof(
    tmp_path: Path, retained_producer: Producer, damage: str
) -> None:
    """Refuse conflicting context and lost original proof without repairing it."""
    left, _world = retained_producer(tmp_path / "left", ("transport/lifecycle",))
    right, _world = retained_producer(
        tmp_path / "right", ("receivers/stock_context_pointer_button",)
    )
    if damage == "duplicate":
        with pytest.raises(NativeError, match="Duplicate"):
            compose_saved_runs((left, left), require=("transport/lifecycle",))
        return
    context_path = right.parent / "run-context.json"
    context = json.loads(context_path.read_bytes())
    report = json.loads(right.read_bytes())
    context.update(
        {
            "target": {"target": "other-explicit-target"},
            "target-kind": {"target_kind": "unknown"},
            "old-context": {"schema": 1},
        }.get(damage, {})
    )
    if damage == "case-contract-type":
        report["cases"][0]["contract_version"] = True
    elif damage == "manifest-type":
        row = report["cases"][0]
        manifest_path = (
            right.parent
            / row["artifact_directory"]
            / row["evidence"]["files"]["integration-manifest.json"]
        )
        manifest = json.loads(manifest_path.read_bytes())
        manifest["version"] = True
        manifest_path.write_bytes(json.dumps(manifest).encode())
    elif damage == "dependencies":
        context["configuration"]["inventory"]["/unobserved-dependency"] = {
            "type": "file"
        }
    elif damage == "override":
        context["configuration"]["development_mounts"] = [
            {"Source": "/private", "Destination": "/opt/gow-full-x86/runtime.py"}
        ]
    elif damage == "health":
        report["service_health"] = {
            "wolf_running": True,
            "pulse_socket": True,
            "pulse_sinks": 2,
            "pulse_sources": 2,
        }
    elif damage == "annotation":
        report["preservation_assessments"] = [{"rule": "anything", "equivalent": True}]
    elif damage == "unknown-health":
        origins = report["service_health_observations"]
        health_path = right.parent / origins[-1]
        health = json.loads(health_path.read_bytes())
        health["new-unknown-field"] = "meaningful-change"
        health_path.write_bytes(json.dumps(health).encode())
        report["service_health"] = health
    elif damage == "missing-log":
        row = report["cases"][0]
        (
            right.parent
            / row["artifact_directory"]
            / row["evidence"]["files"]["selected.log"]
        ).unlink()
    context_path.write_bytes(json.dumps(context).encode())
    right.write_bytes(json.dumps(report).encode())
    with pytest.raises(NativeError):
        compose_saved_runs(
            (left, right),
            require=("transport/lifecycle", "receivers/stock_context_pointer_button"),
        )


def test_meaningful_configuration_order_is_not_an_unordered_mount_exception(
    tmp_path: Path, retained_producer: Producer
) -> None:
    """Preserve ordered dependencies while admitting unordered mount records."""
    left, _world = retained_producer(tmp_path / "left", ("transport/lifecycle",))
    right, _world = retained_producer(
        tmp_path / "right", ("receivers/stock_context_pointer_button",)
    )
    for path, layers in ((left, ["first", "second"]), (right, ["second", "first"])):
        context_path = path.parent / "run-context.json"
        context = json.loads(context_path.read_bytes())
        context["configuration"]["ordered_dependency_layers"] = layers
        context_path.write_bytes(json.dumps(context).encode())
    with pytest.raises(NativeError, match="context"):
        compose_saved_runs((left, right), require=("transport/lifecycle",))


def test_saved_review_annotation_cannot_replace_immutable_original_review(
    tmp_path: Path, retained_producer: Producer
) -> None:
    """Reject a carried approval that contradicts the immutable source review."""
    path, _world = retained_producer(tmp_path, ("frontend/full",))
    offered = json.loads(path.read_bytes())
    offered["cases"][0]["visual_acceptance"] = "accepted"
    offered["cases"][0]["visual_review"] = {
        "status": "accepted",
        "reviewer": "forged",
        "judgments": {"frontend-ready.png": "approved"},
    }
    path.write_bytes(json.dumps(offered).encode())
    before = original_bytes(path.parent)
    with pytest.raises(NativeError, match="immutable original"):
        compose_saved_runs((path,), require=("frontend/full",))
    assert original_bytes(path.parent) == before


def test_complete_case_from_failed_run_keeps_original_failure_and_origin(
    tmp_path: Path,
) -> None:
    """Retain an unrelated failed case while contributing its complete sibling."""
    world = FailedFrontendWorld(FakeClock())
    coordinator, original = execute(
        tmp_path,
        world,
        selectors=("frontend/full", "transport/lifecycle"),
    )
    path = coordinator.artifacts.path / "report.json"
    assert original["status"] == "failed"
    before = original_bytes(path.parent)
    result = compose_saved_runs((path,), require=("transport/lifecycle",))
    assert result["status"] == "passed"
    assert record(result["case_origins"]) == {
        "transport/lifecycle": {"run": str(path), "case_report": str(path)}
    }
    retained = record(json.loads(path.read_bytes()))
    assert retained["status"] == "failed"
    failed = next(
        row
        for value in sequence(retained["cases"])
        if (row := record(value))["case_id"] == "frontend/full"
    )
    assert failed["status"] == "failed"
    assert failed["errors"]
    assert original_bytes(path.parent) == before
