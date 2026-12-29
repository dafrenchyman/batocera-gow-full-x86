"""Selected-guest review controls over synthetic files, not native acceptance."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.cli import main
from batocera_gow.host.native.reports.legacy_review import (
    GuestReviewInputs,
    review_xemu_artifacts,
)
from batocera_gow.host.native.reports.review_admission import consume_native_review
from batocera_gow.host.native.reports.saved import validate_saved_run
from tests.integration.local.native.reports.xemu.guest_publication_fixtures import (
    CASE,
    damage_retained_xemu,
    guest_judgments,
    published_xemu_files,
)

PROJECT_ROOT = Path(__file__).resolve().parents[6]


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "missing",
        "bios-only",
        "truthy",
        "empty-description",
        "missing-frame",
        "missing-receipt",
        "changed-stock-callback",
        "source-overlay",
        "failed-cleanup",
    ],
)
def test_xemu_review_requires_selected_guest_and_all_machine_gates(
    tmp_path: Path, fault: str
) -> None:
    """Neither BIOS pixels nor review replace actor, stock or cleanup proof."""
    raw, stock = published_xemu_files(tmp_path)
    judgments = guest_judgments()
    if fault == "missing":
        judgments = {}
    elif fault == "bios-only":
        judgments.update(
            selected_guest=False, bios_only=True, description="Xbox boot animation"
        )
    elif fault == "truthy":
        judgments["selected_guest"] = 1
    elif fault == "empty-description":
        judgments["description"] = " "
    damage_retained_xemu(raw, fault)
    original = raw.read_bytes()
    if fault != "none":
        with pytest.raises((NativeError, OSError)):
            review_xemu_artifacts(
                inputs=GuestReviewInputs(
                    report_path=raw,
                    stock_manifest=stock,
                    project_root=PROJECT_ROOT,
                    read_current=validate_saved_run,
                ),
                reviewer="independent",
                judgments=judgments,
            )
    else:
        reviewed = review_xemu_artifacts(
            inputs=GuestReviewInputs(
                report_path=raw,
                stock_manifest=stock,
                project_root=PROJECT_ROOT,
                read_current=validate_saved_run,
            ),
            reviewer="independent",
            judgments=judgments,
        )
        consumed = consume_native_review(
            raw,
            reviewed / "report.json",
            stock,
            project_root=PROJECT_ROOT,
            read_current=validate_saved_run,
        )
        assert consumed["acceptance_complete"] is True
        assert record(consumed["visual_acceptance"])["judgments"] == judgments
        assert (reviewed / (CASE + "-qualification.json")).exists()
    assert raw.read_bytes() == original
    assert record(json.loads(raw.read_bytes()))["acceptance_complete"] is False


def test_xemu_review_cli_and_consumer_refuse_changed_retained_frame(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Public CLI and replay share exact bytes, not a copied success marker."""
    raw, stock = published_xemu_files(tmp_path)
    judgments_path = tmp_path / "judgments.json"
    judgments_path.write_bytes(json.dumps(guest_judgments()).encode())
    judgments_path.chmod(0o600)
    assert (
        main(
            [
                "review",
                "--review-report",
                str(raw),
                "--stock-manifest",
                str(stock),
                "--review-case",
                CASE,
                "--reviewer",
                "cli-reviewer",
                "--judgments",
                str(judgments_path),
                "--project-root",
                str(PROJECT_ROOT),
            ]
        )
        == 0
    )
    reviewed = Path(capsys.readouterr().out.strip())
    consumed = consume_native_review(
        raw, reviewed, stock, project_root=PROJECT_ROOT, read_current=validate_saved_run
    )
    assert consumed["acceptance_complete"] is True
    (reviewed.parent / (CASE + "-emulator-before-exit.png")).write_bytes(b"changed")
    with pytest.raises(NativeError):
        consume_native_review(
            raw,
            reviewed,
            stock,
            project_root=PROJECT_ROOT,
            read_current=validate_saved_run,
        )
