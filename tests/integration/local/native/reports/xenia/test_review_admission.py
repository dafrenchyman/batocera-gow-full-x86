"""Fresh/cold guest judgment and original-artifact review admission."""

import copy
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.guest_review import review_xenia_report
from batocera_gow.host.native.reports.legacy_review import (
    GuestReviewInputs,
    review_xenia_artifacts,
)
from batocera_gow.host.native.reports.projection import sanitize
from batocera_gow.host.native.reports.review_admission import consume_native_review
from batocera_gow.host.native.reports.saved import validate_saved_run
from tests.integration.local.native.reports.xenia.fault_fixtures import (
    apply_artifact_fault,
    apply_judgment_fault,
    apply_session_fault,
)
from tests.integration.local.native.reports.xenia.publication_fixtures import (
    published_xenia_files,
)
from tests.integration.local.native.validation.xenia_review_fixtures import (
    CASE,
    judgments,
    review_report,
)

PROJECT_ROOT = Path(__file__).resolve().parents[6]


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "missing-cold",
        "render-false",
        "response-false",
        "truthy-response",
        "empty-response",
        "missing-frame",
        "machine-failed",
        "cleanup-failed",
        "health-failed",
        "audio-proof-missing",
        "overlay",
        "blank-reviewer",
    ],
)
def test_review_requires_independent_fresh_and_cold_render_and_response(
    fault: str,
) -> None:
    """Recognition and producer flags cannot fill missing or false judgments."""
    report = review_report()
    decisions = judgments()
    reviewer = "independent-reviewer"
    row = record(sequence(report["cases"])[0])
    captures = dict(record(row["captures"]))
    artifacts = {name: str(path) for name, path in captures.items()}
    apply_judgment_fault(fault, decisions)
    if fault == "missing-frame":
        artifacts.pop(CASE + "-xenia-cold-after-input.png")
    elif fault == "machine-failed":
        report["status"] = "failed"
    elif fault == "cleanup-failed":
        report["cleanup_complete"] = False
    elif fault == "health-failed":
        report["service_health"] = {"status": "failed"}
    elif fault == "audio-proof-missing":
        health = record(report["service_health"])
        health.pop("pulse_audio")
        report["service_health"] = {**health, "pulse_sinks": 1, "pulse_sources": 1}
    elif fault == "overlay":
        report["experimental_overlay"] = True
    elif fault == "blank-reviewer":
        reviewer = " "
    original = copy.deepcopy(report)
    if fault != "none":
        with pytest.raises(NativeError):
            review_xenia_report(
                report=report,
                reviewer=reviewer,
                judgments=decisions,
                artifacts=artifacts,
            )
    else:
        reviewed = review_xenia_report(
            report=report, reviewer=reviewer, judgments=decisions, artifacts=artifacts
        )
        assert reviewed["acceptance_complete"] is True
        assert record(reviewed["visual_acceptance"])["judgments"] == decisions
        assert record(sequence(reviewed["cases"])[0])["visual_acceptance"] == "accepted"
    assert report == original


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "missing-frame",
        "same-prefix",
        "missing-cold",
        "discovery-only",
        "observer-copy",
        "observer-missing-count",
        "observer-count-mismatch",
        "observer-open-stream",
        "observer-still-draining",
        "callback",
        "warm",
        "gpu",
        "process-open",
        "neutral",
        "overlay",
        "health",
        "forced",
        "summary",
        "same-process",
        "schema",
    ],
)
def test_artifact_review_replays_complete_native_proof_before_publication(
    tmp_path: Path,
    fault: str,
) -> None:
    """An accepted title description cannot repair a causal machine failure."""
    raw, stock = published_xenia_files(tmp_path)
    report = json.loads(raw.read_bytes())
    probe_path = raw.parent / (CASE + "-emulator-probe.json")
    probe = json.loads(probe_path.read_bytes())
    apply_session_fault(fault, probe)
    apply_artifact_fault(fault, raw.parent)
    if fault == "overlay":
        report["cases"][0]["isolation"]["effective_mounts"].append(
            {
                "destination": "/opt/gow-full-x86/batocera_gow",
                "kind": "bind",
                "writable": False,
            }
        )
    elif fault == "health":
        report["service_health"]["pulse_socket"] = False
    elif fault == "forced":
        probe["cleanup"]["forced_emulator_teardown"] = True
    elif fault == "schema":
        report["schema"] = 2
    if fault != "summary":
        report["cases"][0]["report"] = sanitize(probe)
    else:
        report["cases"][0]["report"]["backend_identity"]["executable"] = "/wrong"
    probe_path.write_bytes(json.dumps(probe).encode())
    raw.write_bytes(json.dumps(report).encode())
    original = raw.read_bytes()
    if fault == "none":
        reviewed = review_xenia_artifacts(
            inputs=GuestReviewInputs(
                report_path=raw,
                stock_manifest=stock,
                project_root=PROJECT_ROOT,
                read_current=validate_saved_run,
            ),
            reviewer="independent",
            judgments=judgments(),
        )
        consumed = consume_native_review(
            report_path=raw,
            reviewed_path=reviewed / "report.json",
            stock_manifest=stock,
            project_root=PROJECT_ROOT,
            read_current=validate_saved_run,
        )
        assert consumed["acceptance_complete"] is True
        proof = json.loads((reviewed / (CASE + "-qualification.json")).read_bytes())
        assert proof["qualification"]["identity"]["media"] == "1" * 32
        assert proof["qualification"]["identity"]["build_id"] == "f" * 32
        assert proof["qualification"]["identity"]["backend"] == "xenia-canary"
    else:
        with pytest.raises((NativeError, OSError, ValueError, KeyError)):
            review_xenia_artifacts(
                inputs=GuestReviewInputs(
                    report_path=raw,
                    stock_manifest=stock,
                    project_root=PROJECT_ROOT,
                    read_current=validate_saved_run,
                ),
                reviewer="independent",
                judgments=judgments(),
            )
    assert raw.read_bytes() == original


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "judgment-false",
        "frame-copy",
        "probe-copy",
        "proof-image",
        "proof-build",
        "proof-media",
        "proof-observation",
        "raw-copy",
    ],
)
def test_xenia_review_consumption_rejects_changed_authority(
    tmp_path: Path,
    damage: str,
) -> None:
    """The real consumer recomputes review and exact qualification from raw bytes."""
    raw, stock = published_xenia_files(tmp_path)
    directory = review_xenia_artifacts(
        inputs=GuestReviewInputs(
            report_path=raw,
            stock_manifest=stock,
            project_root=PROJECT_ROOT,
            read_current=validate_saved_run,
        ),
        reviewer="independent",
        judgments=judgments(),
    )
    reviewed = directory / "report.json"
    if damage == "judgment-false":
        document = json.loads(reviewed.read_bytes())
        document["visual_acceptance"]["judgments"]["cold"]["controller_response"] = (
            False
        )
        reviewed.write_bytes(json.dumps(document).encode())
    elif damage in ("frame-copy", "probe-copy", "raw-copy"):
        name = {
            "frame-copy": CASE + "-xenia-cold-after-input.png",
            "probe-copy": CASE + "-emulator-probe.json",
            "raw-copy": "original-report.json",
        }[damage]
        path = directory / name
        path.write_bytes(path.read_bytes() + b"\\n")
    elif damage.startswith("proof-"):
        path = directory / (CASE + "-qualification.json")
        proof = json.loads(path.read_bytes())
        if damage == "proof-observation":
            proof["observations"]["cleanup_complete"] = False
        else:
            key = damage.removeprefix("proof-")
            proof["qualification"]["identity"][
                "build_id" if key == "build" else key
            ] = "other"
        path.write_bytes(json.dumps(proof).encode())
    if damage == "none":
        assert (
            consume_native_review(
                report_path=raw,
                reviewed_path=reviewed,
                stock_manifest=stock,
                project_root=PROJECT_ROOT,
                read_current=validate_saved_run,
            )["acceptance_complete"]
            is True
        )
    else:
        with pytest.raises((NativeError, OSError, ValueError, KeyError)):
            consume_native_review(
                report_path=raw,
                reviewed_path=reviewed,
                stock_manifest=stock,
                project_root=PROJECT_ROOT,
                read_current=validate_saved_run,
            )


@pytest.mark.parametrize(
    ("field", "value"),
    [("identity", "9" * 32), ("system", "psx"), ("schema", 2)],
)
def test_stale_selection_refuses_review_before_publication(
    tmp_path: Path, field: str, value: object
) -> None:
    """Independent judgments cannot authorize media other than the observed disc."""
    raw, stock = published_xenia_files(tmp_path)
    selection_path = raw.parent / (CASE + "-selection.json")
    selected = json.loads(selection_path.read_bytes())
    selected[field] = value
    selection_path.write_bytes(json.dumps(selected).encode())
    before = set(raw.parent.iterdir())
    with pytest.raises(NativeError, match="selection differs"):
        review_xenia_artifacts(
            inputs=GuestReviewInputs(
                report_path=raw,
                stock_manifest=stock,
                project_root=PROJECT_ROOT,
                read_current=validate_saved_run,
            ),
            reviewer="independent",
            judgments=judgments(),
        )
    assert set(raw.parent.iterdir()) == before
