"""Independent MrBoom review publication, authority admission and visual limits."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.cli import main
from batocera_gow.host.native.reports.guest_review import review_mrboom_report
from batocera_gow.host.native.reports.legacy_review import review_mrboom_artifacts
from batocera_gow.host.native.reports.matrix_contracts import MRBOOM_CAPTURES
from batocera_gow.host.native.reports.regression import aggregate_regression
from batocera_gow.host.native.reports.review_admission import consume_native_review
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.runtime.emulators.media.catalog import emulator_cases, load_catalog
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from tests.integration.local.native.input.transport_fixtures import NativeTransportWorld
from tests.integration.local.native.reports.mrboom.observation_fixtures import V44
from tests.integration.local.native.reports.mrboom.publication_fixtures import (
    mutate_review_proof,
    published_mrboom_files,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.qualification.parent_fixtures import completed_parent_gate

from .model_fixtures import STOCK_CONTENT


def test_review_requires_all_four_independent_judgments_and_present_files() -> None:
    """A machine pass, one menu image or a missing capture cannot award review."""
    captures = {
        "mrboom-mrboom-" + name: "mrboom-mrboom-" + name for name in MRBOOM_CAPTURES
    }
    report: dict[str, object] = {
        "status": "passed",
        **V44.record(),
        "evidence_complete": True,
        "cleanup_complete": True,
        "cases": [
            {
                "name": "mrboom-mrboom",
                "status": "passed",
                "captures": captures,
                "evidence": {"assertions_validated": True},
                "cleanup": {
                    "status": "passed",
                    "lobby_absent": True,
                    "container_absent": True,
                    "state_removed": True,
                },
            }
        ],
    }
    with pytest.raises(NativeError):
        review_mrboom_report(
            report,
            reviewer="operator",
            accepted=MRBOOM_CAPTURES[:2],
            artifacts=captures,
        )
    changed = dict(captures)
    del changed["mrboom-mrboom-mrboom-menu-open-1.png"]
    with pytest.raises(NativeError):
        review_mrboom_report(
            report, reviewer="operator", accepted=MRBOOM_CAPTURES, artifacts=changed
        )
    reviewed = review_mrboom_report(
        report, reviewer="operator", accepted=MRBOOM_CAPTURES, artifacts=captures
    )
    assert reviewed["acceptance_complete"] is True
    assert record(reviewed["visual_acceptance"])["reviewer"] == "operator"
    assert "visual_acceptance" not in report


@pytest.fixture
def reviewed_mrboom_files(tmp_path: Path) -> tuple[Path, Path, Path, bytes]:
    """Borrow one retained review transaction for behavioral consumer tests."""
    return published_mrboom_files(tmp_path)


def test_review_publishes_separate_bound_proof_and_preserves_original(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
) -> None:
    """Real private-file review never overwrites history or blesses changed bytes."""
    report_path, stock, reviewed_report, original = reviewed_mrboom_files
    root = report_path.parent
    reviewed_path = reviewed_report.parent
    assert report_path.read_bytes() == original
    reviewed_bytes = (reviewed_path / "report.json").read_bytes()
    reviewed = record(json.loads(reviewed_bytes))
    assert reviewed["original_report_path"] == "original-report.json"
    proof = record(
        json.loads((reviewed_path / "mrboom-mrboom-qualification.json").read_bytes())
    )
    assert proof["report"] == "report.json"
    assert record(proof["qualification"])["status"] == "qualified"
    assert (reviewed_path / "original-report.json").read_bytes() == original
    (root / "mrboom-mrboom-mrboom-title.png").unlink()
    with pytest.raises(NativeError):
        review_mrboom_artifacts(
            report_path,
            stock,
            reviewer="operator",
            accepted=MRBOOM_CAPTURES,
            read_current=validate_saved_run,
        )


@pytest.mark.parametrize(
    "damage",
    ["unsafe-reference", "stock-inventory", "missing-geometry", "observer-capture"],
)
@pytest.mark.parametrize("caller", ["api", "cli"])
def test_review_refuses_changed_independent_authorities(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
    capsys: pytest.CaptureFixture[str],
    damage: str,
    caller: str,
) -> None:
    """Human acceptance cannot replace exact inventory, geometry or observer proof."""
    raw, stock, _, _ = reviewed_mrboom_files
    report = json.loads(raw.read_bytes())
    row = report["cases"][0]
    if damage == "unsafe-reference":
        row["captures"]["../foreign.png"] = "a" * 64
    elif damage == "stock-inventory":
        inventory = json.loads(stock.read_bytes())
        del inventory["entries"][STOCK_CONTENT]
        stock.write_text(json.dumps(inventory), encoding="utf-8")
    elif damage == "missing-geometry":
        del report["requested_mode"]["width"]
    else:
        name = "mrboom-mrboom-emulator-probe.json"
        probe_path = raw.parent / name
        probe = json.loads(probe_path.read_bytes())
        probe["transition"]["captures"][0]["path"] = "missing-capture.png"
        probe_path.write_text(json.dumps(probe), encoding="utf-8")
        row["captures"][name] = name
    raw.write_text(json.dumps(report), encoding="utf-8")
    before = {
        path: path.read_bytes() for path in raw.parent.iterdir() if path.is_file()
    }
    directories = set(raw.parent.iterdir())
    if caller == "api":
        with pytest.raises(NativeError):
            review_mrboom_artifacts(
                raw,
                stock,
                reviewer="operator",
                accepted=MRBOOM_CAPTURES,
                read_current=validate_saved_run,
            )
    else:
        arguments = [
            "review",
            "--review-case",
            "mrboom-mrboom",
            "--review-report",
            str(raw),
            "--stock-manifest",
            str(stock),
            "--reviewer",
            "operator",
        ]
        for name in MRBOOM_CAPTURES:
            arguments.extend(["--accept-capture", name])
        assert main(arguments) == 2
        assert capsys.readouterr().out == ""
    assert set(raw.parent.iterdir()) == directories
    assert {path: path.read_bytes() for path in before} == before


@pytest.mark.parametrize(
    "damage",
    [
        "original-copy",
        "capture-copy",
        "review-status",
        "reviewer",
        "judgment",
        "proof-schema",
        "proof-report",
        "proof-profile",
        "proof-qualifier",
        "proof-runtime",
        "proof-identity",
        "proof-observations",
    ],
)
def test_review_consumer_rejects_changed_retained_authority(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
    damage: str,
) -> None:
    """Derived review must match raw bytes and independently recomputed proof."""
    raw, stock, reviewed, original = reviewed_mrboom_files
    assert (
        consume_native_review(raw, reviewed, stock, read_current=validate_saved_run)[
            "acceptance_complete"
        ]
        is True
    )
    proof_path = reviewed.parent / "mrboom-mrboom-qualification.json"
    if damage in ("original-copy", "capture-copy"):
        name = (
            "original-report.json"
            if damage == "original-copy"
            else "mrboom-mrboom-mrboom-title.png"
        )
        path = reviewed.parent / name
        path.write_bytes(path.read_bytes() + b"\n")
    elif damage in ("review-status", "reviewer", "judgment"):
        report = json.loads(reviewed.read_bytes())
        visual = report["visual_acceptance"]
        if damage == "review-status":
            visual["status"] = "unreviewed"
        elif damage == "reviewer":
            visual["reviewer"] = " "
        else:
            visual["judgments"]["mrboom-title.png"] = "unreviewed"
        reviewed.write_text(json.dumps(report), encoding="utf-8")
    else:
        mutate_review_proof(proof_path, damage)
    retained = {
        path: path.read_bytes() for path in reviewed.parent.iterdir() if path.is_file()
    }
    with pytest.raises(NativeError):
        consume_native_review(raw, reviewed, stock, read_current=validate_saved_run)
    assert raw.read_bytes() == original
    assert {path: path.read_bytes() for path in retained} == retained


def test_full_request_pending_review_can_only_change_visual_acceptance(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
    tmp_path: Path,
) -> None:
    """Specialized component review cannot promote missing current native proof."""
    raw_path, _, _, _ = reviewed_mrboom_files
    report = record(json.loads(raw_path.read_bytes()))
    mrboom = record(sequence(report["cases"])[0])
    rows: list[dict[str, object]] = [
        {
            "name": name,
            "status": "passed",
            **(
                {"visual_acceptance": "accepted"}
                if name in ("xbox360-xenia-canary", "xbox-xemu")
                else {}
            ),
        }
        for name in (
            "frontend",
            "receivers",
            *(
                case.identifier
                for case in emulator_cases(V44)
                if case.identifier != "mrboom-mrboom"
            ),
        )
    ]
    rows.append(mrboom)
    settings = dataclasses.replace(
        config(),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=V44,
        ),
    )
    _, transport_report = execute(
        tmp_path,
        NativeTransportWorld("none"),
        native_config=settings,
    )
    assert transport_report["status"] == "visual review pending"
    assert transport_report["acceptance_complete"] is False
    assert transport_report["full_regression_gate"] is False
    frontend, receiver = [
        record(value) for value in sequence(transport_report["cases"])
    ]
    # Isolate missing receiver proof in an otherwise successful legacy matrix.
    rows[:2] = [
        {**frontend, "status": "passed"},
        {**receiver, "native_transport": None},
    ]
    receivers: list[dict[str, object]] = [
        {"name": name, "status": "passed"} for name in RECEIVER_CASES
    ]
    parent, _ = completed_parent_gate(
        tmp_path / "parent-suite",
        image=str(report["image"]),
        build_id=str(report["build_id"]),
    )
    report.update(
        selectors=["all"],
        cases=rows,
        receiver_checks=receivers,
        parent_input=parent,
        **aggregate_regression(
            cases=rows,
            receivers=receivers,
            evidence_complete=True,
            cleanup_complete=True,
            selection=V44,
            parent_input=parent,
            image=str(report["image"]),
            build_id=str(report["build_id"]),
        ),
    )
    assert report["status"] == "failed"
    assert "Eight independent native input diagnostics incomplete" in sequence(
        report["aggregation_errors"]
    )
    captures = {name: str(path) for name, path in record(mrboom["captures"]).items()}
    with pytest.raises(NativeError, match="requires successful machine evidence"):
        review_mrboom_report(
            report=report,
            reviewer="operator",
            accepted=MRBOOM_CAPTURES,
            artifacts=captures,
        )
    assert report["status"] == "failed"
    rows[:2] = [{**frontend, "status": "failed"}, receiver]
    with pytest.raises(NativeError, match="requires successful machine evidence"):
        review_mrboom_report(
            report=report,
            reviewer="operator",
            accepted=MRBOOM_CAPTURES,
            artifacts=captures,
        )


def test_review_cli_publishes_consumable_proof_without_native_authorization(
    reviewed_mrboom_files: tuple[Path, Path, Path, bytes],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The local command publishes a distinct review that the real consumer accepts."""
    raw, stock, previous, original = reviewed_mrboom_files
    arguments = [
        "review",
        "--review-case",
        "mrboom-mrboom",
        "--review-report",
        str(raw),
        "--stock-manifest",
        str(stock),
        "--reviewer",
        "cli-operator",
    ]
    for name in MRBOOM_CAPTURES:
        arguments.extend(["--accept-capture", name])
    assert main(arguments) == 0
    published = Path(capsys.readouterr().out.strip())
    assert published != previous
    assert raw.read_bytes() == original
    consumed = consume_native_review(
        raw, published, stock, read_current=validate_saved_run
    )
    assert consumed["acceptance_complete"] is True
    assert record(consumed["visual_acceptance"])["reviewer"] == "cli-operator"


def test_review_cli_requires_original_stock_and_reviewer_before_io() -> None:
    """A bare review request cannot invent evidence or start native effects."""
    with pytest.raises(SystemExit) as error:
        main(["review"])
    assert error.value.code == 2
