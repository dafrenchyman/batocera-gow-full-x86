"""Capture review retains independent automated proof and exact original bytes."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.case_reduction import reduce_case
from batocera_gow.host.native.reports.case_review import review_saved_case
from batocera_gow.host.native.reports.retired import DiagnosticEvidenceExpiredError
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.retention.observation import UseObservation
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.native.retention.policy import (
    DEFAULT_EXPIRY_SECONDS,
    RetentionPolicy,
)
from batocera_gow.host.native.retention.protection import protect_evidence
from batocera_gow.runtime import integration_cases
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.reports.producer_fixtures import (
    original_bytes,
    produced,
)
from tests.integration.local.native.validation.audio.fixtures import observe
from tests.integration.local.output.reference_fixtures import scanner, synthetic_proc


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
