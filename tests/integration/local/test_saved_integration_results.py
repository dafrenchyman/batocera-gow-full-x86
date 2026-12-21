"""Saved consumers reopen actual foreground producer artifacts without effects."""

import fcntl
import json
import os
import shutil
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import NoReturn, Self, override

import pytest

from batocera_gow.host import native_preparation
from batocera_gow.host.integration_report import (
    compose_saved_runs,
    export_public_summary,
    public_summary,
    validate_saved_run,
)
from batocera_gow.host.integration_results import RunContext, reduce_case
from batocera_gow.host.integration_retention import (
    DEFAULT_EXPIRY_SECONDS,
    DiagnosticEvidenceExpiredError,
    DiagnosticRetention,
    RetentionPolicy,
    UseObservation,
    protect_evidence,
)
from batocera_gow.host.integration_review_session import review_saved_case
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_freshness import DockerImages
from batocera_gow.host.native_integration import SSHTransport, main
from batocera_gow.host.native_preparation import NativeSession
from batocera_gow.host.native_remote import NativeError, record, sequence
from batocera_gow.host.qualification import Qualification, preservation_evidence
from batocera_gow.host.qualification_checks import LocalChecks, PackagedChecks
from batocera_gow.runtime import integration_cases
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.audio_fixtures import (
    FIXTURE_PULSE_SERVER,
    fixture_rows,
    observe,
    pulse_response,
)
from tests.integration.local.test_image_qualification import (
    ContainerBoundary,
    ReviewImages,
    ReviewWorld,
    checkout_tree,
    selected44_checkout,
    use_packaged_component_result,
)
from tests.integration.local.test_native_integration import (
    FakeClock,
    FixtureTransport,
    World,
    execute,
)
from tests.integration.local.test_native_transfer import (
    SessionWorld,
    native_receiver_config,
)
from tests.integration.local.test_output_references import scanner, synthetic_proc

Producer = Callable[[Path, tuple[str, ...]], tuple[Path, World]]


@pytest.fixture(scope="module")
def producer_inputs(
    tmp_path_factory: pytest.TempPathFactory,
) -> dict[tuple[str, ...], tuple[Path, World]]:
    """Execute each real producer once; every refusal mutates a private copy."""
    result: dict[tuple[str, ...], tuple[Path, World]] = {}
    for selectors in (
        ("transport/lifecycle",),
        ("frontend/full",),
        ("receivers/stock_context_pointer_button",),
    ):
        result[selectors] = produced(
            tmp_path_factory.mktemp("saved-producer"), selectors
        )
    return result


@pytest.fixture
def retained_producer(
    producer_inputs: dict[tuple[str, ...], tuple[Path, World]],
) -> Producer:
    """Copy complete immutable retained trees, not reconstructed passing rows."""

    def copied(root: Path, selectors: tuple[str, ...]) -> tuple[Path, World]:
        source, world = producer_inputs[selectors]
        destination = root / "retained"
        shutil.copytree(source.parent, destination)
        return destination / source.name, world

    return copied


def produced(
    root: Path,
    selectors: tuple[str, ...],
    *,
    missing_resolution: bool = False,
    pulse_cleanup_measurements: bool = False,
) -> tuple[Path, World]:
    """Publish modeled observations through the real foreground producer."""

    class SavedProducerWorld(SessionWorld):
        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            if missing_resolution and value["action"] == "collect":
                contents = record(result["files"])
                contents.pop("resolution-contract.json", None)
                result["files"] = contents
            if (
                pulse_cleanup_measurements
                and value["action"] == "snapshot"
                and self.current is not None
                and self.current.leased
                and not result["lobbies"]
                and not result["containers"]
            ):
                response = pulse_response(FIXTURE_PULSE_SERVER)
                fixture_rows(response, "sinks")[0]["latency"] = {
                    "actual": 5,
                    "configured": 7000,
                }
                fixture_rows(response, "modules")[1]["usage_counter"] = "8"
                health = record(result["health"])
                health["pulse_audio"] = observe(response)
                result["health"] = health
            return result

    world = SavedProducerWorld(native=True, build_id="f" * 32)
    coordinator, _report = execute(
        root,
        world,
        native_config=replace(
            native_receiver_config(), selectors=selectors, build_id="f" * 32
        ),
    )
    return coordinator.artifacts.path / "report.json", world


def original_bytes(root: Path) -> dict[Path, bytes]:
    """Detect any consumer write to original artifacts, including mutable context."""
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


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


def test_missing_current_resolution_proof_cannot_be_approved_as_visual_review(
    tmp_path: Path,
) -> None:
    """A captured frontend alone is not current output/stock-resolution acceptance."""
    path, _world = produced(
        root=tmp_path, selectors=("frontend/full",), missing_resolution=True
    )
    original = json.loads(path.read_bytes())
    row = original["cases"][0]
    assert row["behavior"] == "passed"
    assert row["status"] == "failed"
    assert any(
        failure.get("evidence") == "resolution-contract.json"
        for failure in row["diagnostic_failures"]
    )
    before = original_bytes(path.parent)
    with pytest.raises(NativeError):
        review_saved_case(
            report_path=path,
            case_id="frontend/full",
            reviewer="agent:fixture",
            judgments={
                "frontend-ready.png": "Expected frontend menu content is visible."
            },
        )
    assert original_bytes(path.parent) == before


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


@pytest.mark.parametrize("changed_route", [False, True])
def test_saved_review_uses_shared_pulse_measurements(
    tmp_path: Path, *, changed_route: bool
) -> None:
    """Accept a valid runtime reading, but never let visual review repair drift."""
    path, _world = produced(
        root=tmp_path, selectors=("frontend/full",), pulse_cleanup_measurements=True
    )
    report = json.loads(path.read_bytes())
    origins = report["service_health_observations"]
    initial = json.loads((path.parent / origins[0]).read_bytes())
    health_path = path.parent / origins[-1]
    health = json.loads(health_path.read_bytes())
    audio = health["pulse_audio"]
    latency = audio["raw"]["sinks"][0]["latency"]
    assert latency == {"actual": 5, "configured": 7000}
    assert latency != initial["pulse_audio"]["raw"]["sinks"][0]["latency"]
    if changed_route:
        response = {
            "server": audio["server"],
            **{
                key: audio["raw"][key]
                for key in ("routes", "info", "sinks", "sources", "modules")
            },
        }
        response["sinks"][0]["description"] = "Unexpected protected sink configuration"
        health["pulse_audio"] = observe(response)
        health_path.write_bytes(json.dumps(health).encode())
        report["service_health"] = health
        path.write_bytes(json.dumps(report).encode())
    before = original_bytes(path.parent)
    descriptions = {
        "frontend-ready.png": "EmulationStation shows the Atari system carousel.",
        "frontend-keyboard-before.png": "The carousel is visible before the keypress.",
        "frontend-keyboard-after-1.png": "The first capture shows Main Menu open.",
        "frontend-keyboard-after-2.png": "The next capture still shows Main Menu.",
        "frontend-returned.png": "EmulationStation is visible after RetroArch exits.",
        "retroarch-x11.png": "The X11 RetroArch menu shows Load Core.",
        "retroarch-wayland.png": "The Wayland RetroArch menu shows Load Core.",
    }
    judgments: dict[str, object] = {
        name: {"accepted": True, "content": "frontend menu", "description": description}
        for name, description in descriptions.items()
    }

    def review_case() -> Path:
        return review_saved_case(
            report_path=path,
            case_id="frontend/full",
            reviewer="agent:fixture",
            judgments=judgments,
        )

    if changed_route:
        with pytest.raises(NativeError, match="meaningfully changed"):
            review_case()
        assert original_bytes(path.parent) == before
    else:
        reviewed = review_case()
        assert validate_saved_run(reviewed)["status"] == "passed"
        assert path.read_bytes() == before[path]
        assert health_path.read_bytes() == before[health_path]
        _retain_approved_review_without_original_captures(
            tmp_path, reviewed=reviewed, original=path
        )


def _retain_approved_review_without_original_captures(
    tmp_path: Path, *, reviewed: Path, original: Path
) -> None:
    visibility = tmp_path / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    context = json.loads((reviewed.parent / "run-context.json").read_bytes())
    retention = DiagnosticRetention(
        policy=RetentionPolicy(),
        references=scanner(visibility, proc, system, []),
        observe=lambda _directory, _context: UseObservation(complete=True),
        now=lambda: context["last_activity_utc"] + DEFAULT_EXPIRY_SECONDS + 1,
    )
    approved = validate_saved_run(reviewed)
    review_record = (reviewed.parent / "visual-review.json").read_bytes()
    with protect_evidence((reviewed,)):
        assert retention.retire(reviewed.parent)["reason"] == "active-owner"
        assert retention.retire(original.parent)["reason"] == "active-owner"
    assert retention.retire(reviewed.parent)["status"] == "retired"
    assert not tuple(reviewed.parent.rglob("*.png"))
    assert retention.retire(original.parent)["status"] == "retired"
    assert not tuple(original.parent.rglob("*.png"))
    with pytest.raises(DiagnosticEvidenceExpiredError):
        validate_saved_run(original)
    assert validate_saved_run(reviewed) == approved
    assert (reviewed.parent / "visual-review.json").read_bytes() == review_record
    composed = compose_saved_runs((reviewed,), require=("frontend/full",))
    assert composed["acceptance_complete"] is True


@pytest.mark.parametrize("capture_lost", [False, True])
def test_reducer_reports_each_required_capture_loss_without_erasing_behavior(
    tmp_path: Path,
    *,
    capture_lost: bool,
) -> None:
    """Keep passed behavior separate from every missing required artifact."""
    path, _world = produced(
        root=tmp_path, selectors=("frontend/full",), missing_resolution=True
    )
    original = json.loads(path.read_bytes())
    row = record(original["cases"][0])
    directory = path.parent / str(row["artifact_directory"])
    if capture_lost:
        files = record(record(row["evidence"])["files"])
        (directory / str(files["frontend-ready.png"])).unlink()
    before = original_bytes(path.parent)
    reduced = reduce_case(
        definition=integration_cases.get_case("frontend/full"),
        row=row,
        selection=ImageSelection.from_record(original),
        directory=directory,
    )
    assert reduced["behavior"] == "passed"
    assert reduced["status"] == "failed"
    missing = {
        record(item).get("evidence")
        for item in sequence(reduced["diagnostic_failures"])
    }
    assert "resolution-contract.json" in missing
    assert ("frontend-ready.png" in missing) is capture_lost
    assert original_bytes(path.parent) == before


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


class FailedFrontendWorld(World):
    """Fail a real producer predicate in one case without poisoning its sibling."""

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        if value["action"] == "allocate":
            self.bad_report = str(value["case_id"]).endswith("-frontend")
        return super().request(value, timeout)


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
    retained = record(record(result["original_runs"])[str(path)])
    assert retained["status"] == "failed"
    assert record(sequence(retained["cases"])[0])["errors"]
    assert original_bytes(path.parent) == before


def test_explicit_export_is_only_the_public_allowlist_and_never_overwrites(
    tmp_path: Path,
    retained_producer: Producer,
) -> None:
    """Export only public fields without touching or overwriting retained input."""
    path, _world = retained_producer(tmp_path / "private", ("transport/lifecycle",))
    report = compose_saved_runs((path,), require=("transport/lifecycle",))
    report["private_error"] = "private-media-and-cookie-marker"
    row = record(sequence(report["cases"])[0])
    row["visual_acceptance"] = {"private": "private-media-and-cookie-marker"}
    before = original_bytes(path.parent)
    output = tmp_path / "shareable.json"
    export_public_summary(output, report)
    public = json.loads(output.read_bytes())
    assert public == public_summary(report)
    assert "private-media-and-cookie-marker" not in output.read_text(encoding="utf-8")
    assert "original_runs" not in public
    assert "case_origins" not in public
    assert original_bytes(path.parent) == before
    with pytest.raises(FileExistsError):
        export_public_summary(output, report)


def test_saved_full_inventory_qualifier_keeps_independent_checks_without_native_replay(
    tmp_path: Path,
    retained_producer: Producer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reuse exact saved cases while retaining independent qualification phases."""
    left, _world = retained_producer(tmp_path / "left", ("transport/lifecycle",))
    right, _world = retained_producer(
        tmp_path / "right", ("receivers/stock_context_pointer_button",)
    )
    selected = {"receivers/stock_context_pointer_button", "transport/lifecycle"}
    monkeypatch.setattr(
        integration_cases,
        "CASES",
        tuple(case for case in integration_cases.CASES if case.id in selected),
    )
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "qualified")
    )
    use_packaged_component_result(monkeypatch)
    boundary = ContainerBoundary()

    def no_native_replay() -> NoReturn:
        pytest.fail("Explicit saved qualification must not open a native session")

    with Artifacts(tmp_path / "qualification", uuid.uuid4().hex) as artifacts:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native_replay,
            artifacts=artifacts,
            saved_runs=(left, right),
        ).run()
        assert result["full_qualification"] is True
        assert record(record(result["phases"])["local"])["status"] == "passed"
        assert record(record(result["phases"])["packaged"])["status"] == "passed"
        assert (
            validate_saved_run(
                artifacts.path / "saved-native-composition.json", require_all=True
            )["full_regression_gate"]
            is True
        )


@pytest.mark.parametrize("changed", ["target", "target_kind", "target_identity"])
def test_foreground_target_binding_cannot_change_after_original_commit(
    tmp_path: Path, changed: str
) -> None:
    """Reject target rebinding without changing the committed original context."""
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "target": "local",
                "target_kind": "local",
                "target_identity": {"machine_id": "a" * 32},
            },
        )
        path = artifacts.path / "run-context.json"
        original = path.read_bytes()
        try:
            if changed == "target_identity":
                identity = context.state["target_identity"]
                assert isinstance(identity, dict)
                identity["machine_id"] = "b" * 32
            else:
                context.state[changed] = "replacement"
            with pytest.raises(NativeError, match="target binding"):
                context.commit()
            assert path.read_bytes() == original
        finally:
            context.close()


def test_report_list_and_refused_review_cli_never_open_native_or_image_effects(
    tmp_path: Path,
    retained_producer: Producer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep list, report, export and refused review away from live boundaries."""
    transport, _world = retained_producer(
        tmp_path / "transport", ("transport/lifecycle",)
    )
    receiver, _world = retained_producer(
        tmp_path / "receiver", ("receivers/stock_context_pointer_button",)
    )
    frontend, _world = retained_producer(tmp_path / "frontend", ("frontend/full",))

    def unexpected_effect(*_args: object, **_kwargs: object) -> NoReturn:
        pytest.fail("Read-only saved operations must not contact SSH or Docker")

    monkeypatch.setattr(SSHTransport, "request", unexpected_effect)
    monkeypatch.setattr(DockerImages, "inspect", unexpected_effect)
    with Artifacts(tmp_path / "judgments", uuid.uuid4().hex) as artifacts:
        artifacts.put(
            "judgments.json",
            json.dumps(
                {"frontend-ready.png": "Expected frontend menu is visible."}
            ).encode(),
        )
        before_review = original_bytes(frontend.parent)
        assert (
            main(
                [
                    "review",
                    "--from-run",
                    str(frontend),
                    "--review-case",
                    "frontend/full",
                    "--reviewer",
                    "agent:cli-fixture",
                    "--judgments",
                    str(artifacts.path / "judgments.json"),
                ]
            )
            == 2
        )
        assert original_bytes(frontend.parent) == before_review
        assert capsys.readouterr().out == ""
    before = original_bytes(tmp_path)
    assert (
        main(["list", "receivers/stock_context_pointer_button", "transport/lifecycle"])
        == 0
    )
    assert json.loads(capsys.readouterr().out)["native_effects"] is False
    assert (
        main(
            [
                "report",
                "--from-run",
                str(transport),
                "--from-run",
                str(receiver),
                "--require",
                "receivers/stock_context_pointer_button",
                "transport/lifecycle",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "passed"
    assert original_bytes(tmp_path) == before
    output = tmp_path / "summary.json"
    assert (
        main(
            [
                "report",
                "--from-run",
                str(transport),
                "--require",
                "transport/lifecycle",
                "--export-summary",
                str(output),
            ]
        )
        == 0
    )
    assert json.loads(output.read_bytes()) == json.loads(capsys.readouterr().out)


def assert_original_owner_busy(directory: Path) -> None:
    """Observe the real original flock through an independent open description."""
    descriptor = os.open(directory / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
    try:
        with pytest.raises(BlockingIOError):
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(descriptor)


class PinnedQualificationArtifacts(Artifacts):
    """Require source ownership to survive the final qualification publication."""

    sources: tuple[Path, ...] = ()
    published_with_pins: bool = False

    @override
    def __enter__(self) -> Self:
        super().__enter__()
        return self

    @override
    def put(self, name: str, data: bytes) -> None:
        if name == "qualification-report.json":
            assert self.sources
            for directory in self.sources:
                assert_original_owner_busy(directory)
            self.published_with_pins = True
        super().put(name, data)


def test_saved_qualification_pins_original_evidence_through_checks_and_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real saved producer bytes remain protected until the aggregate is durable."""
    path, world = produced(tmp_path / "original", ("transport/lifecycle",))
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("transport/lifecycle"),)
    )
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    use_packaged_component_result(monkeypatch)
    before = original_bytes(path.parent)
    requests = len(world.requests)
    calls = 0

    def preservation() -> dict[str, object]:
        nonlocal calls
        calls += 1
        if calls > 1:
            assert_original_owner_busy(path.parent)
        return preservation_evidence(snapshot, manifest, stock)

    def no_native() -> NoReturn:
        pytest.fail("Saved qualification must not open a target")

    boundary = ContainerBoundary()
    with PinnedQualificationArtifacts(
        tmp_path / "qualification", uuid.uuid4().hex
    ) as artifacts:
        artifacts.sources = (path.parent,)
        result = Qualification(
            snapshot=snapshot,
            preservation=preservation,
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native,
            artifacts=artifacts,
            saved_runs=(path,),
        ).run()
        assert result["full_qualification"] is True
        assert artifacts.published_with_pins is True
    assert calls >= 5
    assert len(world.requests) == requests
    assert original_bytes(path.parent) == before
    descriptor = os.open(path.parent / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Public saved readers never open a consumer lock, even while exclusive.
        assert validate_saved_run(path)["status"] == "passed"
        assert (
            compose_saved_runs((path,), require=("transport/lifecycle",))["status"]
            == "passed"
        )
    finally:
        os.close(descriptor)
    assert original_bytes(path.parent) == before


def test_live_native_publisher_survives_session_close_until_qualification_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Final native raw reads retain the original open owner description."""
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    use_packaged_component_result(monkeypatch)
    configuration = replace(
        native_receiver_config(),
        image=snapshot.image,
        build_id=snapshot.build_id,
        project_root=snapshot.root,
        selectors=("all",),
    )
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("transport/lifecycle"),)
    )
    world = ReviewWorld(configuration.inventory, snapshot.build_id)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    boundary = ContainerBoundary()
    with PinnedQualificationArtifacts(
        tmp_path / "qualification", uuid.uuid4().hex
    ) as artifacts:

        @contextmanager
        def native() -> Iterator[NativeSession]:
            with Artifacts(artifacts.path / "native", uuid.uuid4().hex) as owned:
                artifacts.sources = (owned.path,)
                with NativeSession(
                    snapshot=snapshot,
                    config=configuration,
                    transport=FixtureTransport(world),
                    images=ReviewImages(snapshot.build_id),
                    artifacts=owned,
                ) as session:
                    yield session

        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=native,
            artifacts=artifacts,
        ).run()
        assert result["full_qualification"] is True
        assert artifacts.published_with_pins is True
        source = artifacts.sources[0]
        descriptor = os.open(source / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(descriptor)


@pytest.mark.parametrize("changed_image", [False, True])
def test_qualification_reuses_only_exact_prior_retired_original(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    changed_image: bool,
) -> None:
    """Retain exact original identity, not copied receipt authority."""
    path, world = produced(tmp_path / "original", ("transport/lifecycle",))
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("transport/lifecycle"),)
    )
    visibility = tmp_path / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    context = json.loads((path.parent / "run-context.json").read_bytes())
    retention = DiagnosticRetention(
        policy=RetentionPolicy(),
        references=scanner(root=visibility, proc=proc, system=system, containers=[]),
        observe=lambda _directory, _context: UseObservation(complete=True),
        now=lambda: float(context["last_activity_utc"]) + 1,
    )
    assert retention.retire(path.parent, report_path=path)["status"] == "retired"
    before = original_bytes(path.parent)
    requests = len(world.requests)
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    current = (
        replace(snapshot, image="sha256:" + "0" * 64) if changed_image else snapshot
    )
    use_packaged_component_result(monkeypatch)
    boundary = ContainerBoundary()

    def no_native() -> NoReturn:
        pytest.fail("Prior completion cannot authorize a new native query")

    with Artifacts(tmp_path / "qualification", uuid.uuid4().hex) as artifacts:
        result = Qualification(
            snapshot=current,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native,
            artifacts=artifacts,
            saved_runs=(path,),
        ).run()
        assert result["full_qualification"] is (not changed_image)
        if not changed_image:
            saved = validate_saved_run(artifacts.path / "saved-native-composition.json")
            assert record(saved["composition"])["from_runs"] == [str(path.resolve())]
            assert record(saved["case_origins"]) == {
                "transport/lifecycle": {"run": str(path), "case_report": str(path)}
            }
            assert sequence(saved["cases"]) == [
                {
                    "case_id": "transport/lifecycle",
                    "status": "passed",
                    "behavior": "passed",
                    "diagnostics": "passed",
                    "visual_acceptance": "not-required",
                    "reached_stages": [
                        "preparation",
                        "startup",
                        "scenario",
                        "cleanup",
                        "rendered",
                    ],
                    "cleanup": {"status": "passed"},
                }
            ]
        assert not list(artifacts.path.rglob("retention-completion.json"))
        assert not list(artifacts.path.rglob("artifact-owner.json"))
    assert original_bytes(path.parent) == before
    assert len(world.requests) == requests


def test_resume_refuses_busy_original_before_use_without_writing_sources(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A held original review consumer cannot race effectful qualification reuse."""
    path, _world = produced(tmp_path / "original", ("transport/lifecycle",))
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("transport/lifecycle"),)
    )
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    use_packaged_component_result(monkeypatch)
    boundary = ContainerBoundary()

    def no_native() -> NoReturn:
        pytest.fail("Qualification must not contact a target")

    with Artifacts(tmp_path / "original-qualification", uuid.uuid4().hex) as artifacts:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native,
            artifacts=artifacts,
            saved_runs=(path,),
        ).run()
        assert result["full_qualification"] is True
        report_path = artifacts.path / "qualification-report.json"
    original = original_bytes(path.parent)
    qualification = original_bytes(report_path.parent)
    descriptor = os.open(path.parent / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with Artifacts(tmp_path / "resumed", uuid.uuid4().hex) as artifacts:
            with pytest.raises(NativeError, match="active exclusive owner"):
                Qualification.resume_review(
                    snapshot=snapshot,
                    report_path=report_path,
                    reviewed_paths=(path,),
                    stock_manifest=stock,
                    preservation=preservation_evidence(snapshot, manifest, stock),
                    build_id=snapshot.build_id,
                    selection=ImageSelection.from_record(json.loads(path.read_bytes())),
                    artifacts=artifacts,
                )
            assert not (artifacts.path / "qualification-report.json").exists()
        assert validate_saved_run(path)["status"] == "passed"
    finally:
        os.close(descriptor)
    assert original_bytes(path.parent) == original
    assert original_bytes(report_path.parent) == qualification


def test_expired_failed_original_cannot_be_promoted_by_qualification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expiry never supplies the original frontend's missing machine proof."""
    path, world = produced(
        root=tmp_path / "failed", selectors=("frontend/full",), missing_resolution=True
    )
    assert json.loads(path.read_bytes())["status"] == "failed"
    monkeypatch.setattr(
        integration_cases, "CASES", (integration_cases.get_case("frontend/full"),)
    )
    visibility = tmp_path / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    context = json.loads((path.parent / "run-context.json").read_bytes())
    retention = DiagnosticRetention(
        policy=RetentionPolicy(),
        references=scanner(root=visibility, proc=proc, system=system, containers=[]),
        observe=lambda _directory, _context: UseObservation(complete=True),
        now=lambda: float(context["last_activity_utc"]) + 259201,
    )
    assert retention.retire(path.parent)["status"] == "retired"
    before = original_bytes(path.parent)
    requests = len(world.requests)
    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "checkout")
    )
    use_packaged_component_result(monkeypatch)
    boundary = ContainerBoundary()

    def no_native() -> NoReturn:
        pytest.fail("Expired diagnostics cannot authorize native effects")

    with Artifacts(tmp_path / "qualification", uuid.uuid4().hex) as artifacts:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_native,
            artifacts=artifacts,
            saved_runs=(path,),
        ).run()
        assert result["status"] == "failed"
        assert result["full_qualification"] is False
        assert (
            record(record(result["phases"])["native"])["failure"]
            == "invalid-explicit-saved-native"
        )
    assert original_bytes(path.parent) == before
    assert len(world.requests) == requests
