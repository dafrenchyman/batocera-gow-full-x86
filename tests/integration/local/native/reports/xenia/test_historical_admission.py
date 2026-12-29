"""Original historical Xenia reviews cannot supply current qualification."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.legacy_review import (
    GuestReviewInputs,
    review_xenia_artifacts,
)
from batocera_gow.host.native.reports.projection import (
    sanitize,
    selected_probe_evidence,
)
from batocera_gow.host.native.reports.qualified import load_qualification
from batocera_gow.host.native.reports.review_admission import consume_native_review
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.runtime.emulators.media.catalog import emulator_case, load_catalog
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.reports.mrboom.model_fixtures import mutable_receipt
from tests.integration.local.native.reports.xenia.fault_fixtures import (
    apply_session_fault,
    damage_legacy_xenia_argv,
)
from tests.integration.local.native.reports.xenia.publication_fixtures import (
    published_legacy_xenia_files,
    published_xenia_files,
)
from tests.integration.local.native.reports.xenia.session_fixtures import V44
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World
from tests.integration.local.native.validation.xenia_review_fixtures import (
    CASE,
    judgments,
)

PROJECT_ROOT = Path(__file__).resolve().parents[6]


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "unreviewed",
        "false-review",
        "missing-original",
        "missing-observer",
        "other-image",
        "other-build",
        "other-media",
        "overlay",
    ],
)
def test_historical_xenia_review_requires_consumable_independent_exact_proof(
    tmp_path: Path,
    fault: str,
) -> None:
    """Historical specialized proof remains consumable, not current qualification."""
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
    document = json.loads(reviewed.read_bytes())
    if fault == "other-image":
        document["image"] = "sha256:" + "9" * 64
    elif fault == "other-build":
        document["build_id"] = "9" * 32
    if fault == "unreviewed":
        document["cases"][0]["visual_acceptance"] = "unreviewed"
    elif fault == "false-review":
        document["visual_acceptance"]["judgments"]["fresh"]["rendered_content"] = False
    elif fault == "missing-original":
        (directory / "original-report.json").unlink()
    elif fault == "missing-observer":
        (directory / (CASE + "-xenia-cold-windows-observer.json")).unlink()
    elif fault == "overlay":
        document["experimental_overlay"] = True
    reviewed.write_bytes(json.dumps(document).encode())
    if fault == "other-media":
        path = directory / (CASE + "-selection.json")
        selected = json.loads(path.read_bytes())
        selected["identity"] = "9" * 32
        path.write_bytes(json.dumps(selected).encode())
    if fault == "none":
        admitted = consume_native_review(
            report_path=raw,
            reviewed_path=reviewed,
            stock_manifest=stock,
            project_root=PROJECT_ROOT,
            read_current=validate_saved_run,
        )
        assert admitted["acceptance_complete"] is True
        proof = json.loads((directory / (CASE + "-qualification.json")).read_bytes())
        identity = proof["qualification"]["identity"]
        assert identity["case"] == CASE
        assert identity["media"] == "1" * 32
        assert identity["build_id"] == "f" * 32
        assert identity["image_profile"] == "batocera-v44-v3"
        assert (directory / "original-report.json").read_bytes() == raw.read_bytes()
    else:
        with pytest.raises((NativeError, OSError, ValueError, KeyError)):
            consume_native_review(
                report_path=raw,
                reviewed_path=reviewed,
                stock_manifest=stock,
                project_root=PROJECT_ROOT,
                read_current=validate_saved_run,
            )


def test_historical_xenia_review_cannot_be_promoted_to_current_qualification(
    tmp_path: Path,
) -> None:
    """The schema3/settled-context loader does not adopt an old review fixture."""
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
    document = json.loads((directory / "report.json").read_bytes())
    settings = dataclasses.replace(
        config(("xenia/canary",)),
        image=document["image"],
        source=document["source"],
        build_id=document["build_id"],
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=V44,
        ),
        inventory=record(json.loads(stock.read_bytes())["entries"]),
    )
    clock = FakeClock()
    world = World(clock)
    with Artifacts(tmp_path / "next", "3" * 32) as artifacts:
        coordinator = Coordinator(
            config=settings,
            transport=world,
            clock=clock,
            artifacts=artifacts,
            run_id="3" * 32,
        )
        with pytest.raises(
            NativeError, match="Unsupported current integration report contract"
        ):
            load_qualification(
                coordinator=coordinator, path=directory / (CASE + "-qualification.json")
            )
    assert world.requests == []


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "callback",
        "warm",
        "neutral",
        "discovery-only",
        "loader",
        "argv",
        "argv-padding",
        "argv-interior-empty",
        "argv-nontext",
        "argv-all-empty",
        "argv-missing",
        "argv-extra-tail",
        "argv-control",
        "actor-replaced",
        "parent",
        "reader",
    ],
)
def test_selected43_xenia_review_replays_synchronous_fresh_and_cold(
    tmp_path: Path,
    fault: str,
) -> None:
    """Selected43 still needs Linux, Windows and separately reviewed guest facts."""
    record = mutable_receipt
    raw, stock, probe = published_legacy_xenia_files(tmp_path)
    report = record(json.loads(raw.read_bytes()))
    selection = ImageSelection("43.1", "generic", "xwayland-openbox")
    sessions = [record(value) for value in sequence(probe["xenia_sessions"])]
    if fault == "callback":
        record(sessions[1]["stock_completion"])["hook_receipt"] = {"status": "passed"}
    else:
        apply_session_fault(fault, probe)
    if fault in ("loader", "argv", "parent"):
        backend = record(sessions[1]["backend_identity"])
        if fault == "loader":
            backend["wine_loader"] = (
                "/usr/wine/wine-proton/lib/wine/x86_64-unix/wine64-preloader"
            )
        elif fault == "argv":
            record(backend["process"])["argv"] = ["/usr/bin/other"]
        else:
            record(backend["process"])["parent"] = 1
    damage_legacy_xenia_argv(sessions=sessions, selection=selection, fault=fault)
    if fault == "actor-replaced":
        process = record(record(sessions[1]["backend_identity"])["process"])
        process["pid"] = 999
    if fault == "reader":
        forwarding = record(record(sessions[1]["chord"])["ordinary_forwarding"])
        record(forwarding["event_reader"])["node_identity"] = [4, 51, 0]
    row = record(sequence(report["cases"])[0])
    record(row["captures"]).pop(CASE + "-stock-game-stop-receipt.json", None)
    row["report"] = sanitize(probe)
    raw.write_bytes(json.dumps(report).encode())
    (raw.parent / (CASE + "-emulator-probe.json")).write_bytes(
        json.dumps(selected_probe_evidence(probe)).encode(),
    )
    stock.write_bytes(
        json.dumps(
            {
                "entries": {
                    path: {"path": path}
                    for path in emulator_case(CASE).inventory_paths(selection)
                },
            }
        ).encode()
    )
    original = raw.read_bytes()
    if fault in ("none", "argv-padding"):
        reviewed = (
            review_xenia_artifacts(
                inputs=GuestReviewInputs(
                    report_path=raw,
                    stock_manifest=stock,
                    project_root=PROJECT_ROOT,
                    read_current=validate_saved_run,
                ),
                reviewer="legacy-reviewer",
                judgments=judgments(),
            )
            / "report.json"
        )
        consumed = consume_native_review(
            raw,
            reviewed,
            stock,
            project_root=PROJECT_ROOT,
            read_current=validate_saved_run,
        )
        assert consumed["acceptance_complete"] is True
        assert raw.read_bytes() == original
    else:
        with pytest.raises(NativeError):
            review_xenia_artifacts(
                inputs=GuestReviewInputs(
                    report_path=raw,
                    stock_manifest=stock,
                    project_root=PROJECT_ROOT,
                    read_current=validate_saved_run,
                ),
                reviewer="legacy-reviewer",
                judgments=judgments(),
            )
