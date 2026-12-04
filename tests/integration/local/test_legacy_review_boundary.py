"""Exercise selected retained reviews without inventing native44 parent proof."""

import json
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_integration import (
    review_mrboom_artifacts,
    review_xenia_artifacts,
)
from batocera_gow.host.native_matrix import (
    MRBOOM_CAPTURES,
    review_mrboom_report,
    review_xenia_report,
)
from batocera_gow.host.native_preparation import NativeSession
from batocera_gow.host.native_remote import NativeError, record, sequence, text
from batocera_gow.runtime.media_catalog import emulator_cases
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from tests.integration.local.test_image_qualification import (
    checkout_tree,
    review_resume_tree,
)
from tests.integration.local.test_mrboom_host import published_legacy_mrboom_files
from tests.integration.local.test_native_integration import (
    MatrixWorld,
    execute,
    matrix_config,
)
from tests.integration.local.test_xenia_host_review import (
    judgments,
    published_legacy_xenia_files,
)


def test_selected43_retained_reviews_complete_session_without_parent_input(
    tmp_path: Path,
) -> None:
    """Both required visual reviews replay actual private files before aggregation."""
    snapshot, _, _ = checkout_tree(tmp_path)
    mrboom_dir = tmp_path / "mrboom"
    mrboom_dir.mkdir(mode=0o700)
    raw_mrboom, stock, reviewed_mrboom = published_legacy_mrboom_files(mrboom_dir)
    xenia_dir = tmp_path / "xenia"
    xenia_dir.mkdir(mode=0o700)
    raw_xenia, xenia_stock, _ = published_legacy_xenia_files(xenia_dir)
    snapshot = replace(snapshot, image=json.loads(raw_mrboom.read_bytes())["image"])
    stock_document = json.loads(stock.read_bytes())
    stock_document["entries"].update(json.loads(xenia_stock.read_bytes())["entries"])
    stock.write_bytes(json.dumps(stock_document).encode())
    # Publications bind stock metadata, so publish both against the same inventory.
    reviewed_mrboom = (
        review_mrboom_artifacts(
            raw_mrboom,
            stock,
            reviewer="legacy-reviewer",
            accepted=MRBOOM_CAPTURES,
        )
        / "report.json"
    )
    reviewed_xenia = (
        review_xenia_artifacts(
            raw_xenia,
            stock,
            reviewer="legacy-reviewer",
            judgments=judgments(),
            project_root=Path(__file__).resolve().parents[3],
        )
        / "report.json"
    )
    receiver_dir = tmp_path / "receivers"
    receiver_dir.mkdir(mode=0o700)
    _, receiver = execute(
        tmp_path=receiver_dir,
        world=MatrixWorld(),
        native_config=replace(matrix_config(), tier="receiver-smoke"),
    )
    reports: dict[str, dict[str, object]] = {
        case.identifier: {
            "status": "passed",
            "evidence_complete": True,
            "cleanup_complete": True,
            "cases": [{"name": case.identifier, "status": "passed"}],
        }
        for case in emulator_cases(LEGACY_SELECTION)
    }
    reports["frontend"] = {
        "status": "passed",
        "cases": [{"name": "frontend", "status": "passed"}],
    }
    reports["receivers"] = receiver
    receiver_path = receiver_dir / "output" / ("1" * 32) / "report.json"
    bindings: dict[str, dict[str, str]] = {
        "receivers": {"path": str(receiver_path.relative_to(tmp_path))}
    }
    for name, path in (
        ("mrboom-mrboom", raw_mrboom),
        ("xbox360-xenia-canary", raw_xenia),
    ):
        reports[name] = record(json.loads(path.read_bytes()))
        bindings[name] = {"path": str(path.relative_to(tmp_path))}
    session: dict[str, object] = {
        "image": snapshot.image,
        "build_id": snapshot.build_id,
        **LEGACY_SELECTION.record(),
        "reports": reports,
        "report_evidence": bindings,
        "evidence_complete": True,
        "cleanup_complete": True,
        "frontend_scope": "full",
        "selection_status": "passed",
    }
    direct: dict[str, object] = {
        **reports["mrboom-mrboom"],
        "tier": "regression",
        "cases": [
            row for report in reports.values() for row in sequence(report["cases"])
        ],
        "receiver_checks": receiver["receiver_checks"],
        "service_health": reports["xbox360-xenia-canary"]["service_health"],
    }
    mrboom_case = record(sequence(reports["mrboom-mrboom"]["cases"])[0])
    xenia_case = record(sequence(reports["xbox360-xenia-canary"]["cases"])[0])
    direct_reviewed = review_mrboom_report(
        direct,
        reviewer="legacy-reviewer",
        accepted=MRBOOM_CAPTURES,
        artifacts={
            name: text(path) for name, path in record(mrboom_case["captures"]).items()
        },
    )
    assert record(direct_reviewed["visual_acceptance"])["status"] == "accepted"
    direct_reviewed = review_xenia_report(
        direct_reviewed,
        reviewer="legacy-reviewer",
        judgments=judgments(),
        artifacts={
            name: text(path) for name, path in record(xenia_case["captures"]).items()
        },
    )
    assert direct_reviewed["full_regression_gate"] is True
    path = tmp_path / "session-report.json"
    path.write_bytes(json.dumps(session).encode())
    path.chmod(0o600)
    before = {p: p.read_bytes() for p in (path, raw_mrboom, raw_xenia)}
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        result = NativeSession.resume_review(
            snapshot=snapshot,
            session_path=path,
            reviewed_paths=(reviewed_mrboom, reviewed_xenia),
            stock_manifest=stock,
            build_id=snapshot.build_id,
            selection=LEGACY_SELECTION,
            artifacts=artifacts,
        )
        assert result["full_regression_gate"] is True
        assert result["acceptance_complete"] is True
        assert set(record(result["reviewed_reports"])) == {
            "mrboom-mrboom",
            "xbox360-xenia-canary",
        }
        assert all(p.read_bytes() == value for p, value in before.items())
    finally:
        artifacts.close()


def test_native44_retained_review_still_refuses_missing_parent_input(
    tmp_path: Path,
) -> None:
    """A successful visual publication cannot replace native44 parent evidence."""
    snapshot, original, reviewed, stock, _ = review_resume_tree(
        checkout_tree(tmp_path), tmp_path
    )
    path = original.parent / "session-report.json"
    session = json.loads(path.read_bytes())
    session["reports"].pop("parent-input")
    session["report_evidence"].pop("parent-input")
    path.write_bytes(json.dumps(session).encode())
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        with pytest.raises(NativeError):
            NativeSession.resume_review(
                snapshot=snapshot,
                session_path=path,
                reviewed_paths=(reviewed,),
                stock_manifest=stock,
                build_id=snapshot.build_id,
                selection=ImageSelection("44", "v3", "stock-labwc"),
                artifacts=artifacts,
            )
    finally:
        artifacts.close()
