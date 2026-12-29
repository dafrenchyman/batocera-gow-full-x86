"""Saved admission preserves original shared proof at every public consumer."""

import json
import os
import shutil
import struct
import uuid
import zlib
from dataclasses import replace
from pathlib import Path
from typing import NoReturn

import pytest

import batocera_gow.host.native.session as native_session
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.reports.case_reduction import reduce_case
from batocera_gow.host.native.reports.case_review import review_saved_case
from batocera_gow.host.native.reports.probe import validate_retained_probe
from batocera_gow.host.native.reports.review_judgments import validate_case_judgments
from batocera_gow.host.native.reports.review_origins import compare_review_captures
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.native.validation.captures import png_identity
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.host.qualification.local import LocalChecks
from batocera_gow.host.qualification.packaged import PackagedChecks
from batocera_gow.host.qualification.workflow import (
    Qualification,
    preservation_evidence,
)
from batocera_gow.runtime import integration_cases
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.delivery.preparation_fixtures import (
    session_inputs as session_inputs,  # noqa: PLC0414 - pytest fixture re-export.
)
from tests.integration.local.native.reports.producer_fixtures import produced
from tests.integration.local.native.session.session_fixtures import (
    SessionWorld,
    native_receiver_config,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)
from tests.integration.local.qualification.build_fixtures import (
    checkout_tree,
    selected44_checkout,
)
from tests.integration.local.qualification.packaged_fixtures import ContainerBoundary


@pytest.fixture(scope="module")
def complete_transport(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Retain actual Coordinator/control-child output, not a passing dictionary."""
    path, _world = produced(
        tmp_path_factory.mktemp("shared-proof"), ("transport/lifecycle",)
    )
    return path


@pytest.fixture
def saved_transport(tmp_path: Path, complete_transport: Path) -> Path:
    """Copy the full original producer tree before each isolated mutation."""
    destination = tmp_path / "retained"
    shutil.copytree(complete_transport.parent, destination)
    return destination / complete_transport.name


@pytest.mark.parametrize(
    "damage", ["missing", "count-only", "failed-query", "ownership"]
)
def test_direct_reader_refuses_unavailable_original_shared_proof(
    saved_transport: Path, damage: str
) -> None:
    """Reject missing health operands and unresolved ownership at direct intake."""
    report = json.loads(saved_transport.read_bytes())
    if damage == "missing":
        report.pop("service_health_observations")
    elif damage == "count-only":
        report["service_health"] = {
            "wolf_running": True,
            "pulse_socket": True,
            "pulse_sinks": 2,
            "pulse_sources": 2,
        }
    elif damage == "ownership":
        context_path = saved_transport.parent / "run-context.json"
        context = json.loads(context_path.read_bytes())
        context["secondary_failures"] = [
            {"operation": "owned-resource-collision", "class": "NativeError"}
        ]
        context_path.write_bytes(json.dumps(context).encode())
    else:
        health_path = saved_transport.parent / report["service_health_observations"][-1]
        health = json.loads(health_path.read_bytes())
        health["pulse_audio"]["raw"]["queries"]["sinks"]["status"] = 1
        health_path.write_bytes(json.dumps(health).encode())
        report["service_health"] = health
    saved_transport.write_bytes(json.dumps(report).encode())
    with pytest.raises(NativeError):
        validate_saved_run(saved_transport)


def test_valid_direct_reader_and_composition_preserve_whole_case(
    saved_transport: Path,
) -> None:
    """Read and compose one complete case without rewriting its source report."""
    original = saved_transport.read_bytes()
    assert validate_saved_run(saved_transport)["status"] == "passed"
    assert (
        compose_saved_runs((saved_transport,), require=("transport/lifecycle",))[
            "status"
        ]
        == "passed"
    )
    assert saved_transport.read_bytes() == original


def test_self_parent_refuses_without_unbounded_recursion(saved_transport: Path) -> None:
    """Reject a run naming itself as its shared prerequisite."""
    context_path = saved_transport.parent / "run-context.json"
    context = json.loads(context_path.read_bytes())
    context["shared_run_report"] = str(saved_transport)
    context_path.write_bytes(json.dumps(context).encode())
    with pytest.raises(NativeError, match=r"[Cc]yclic"):
        validate_saved_run(saved_transport)


def test_review_entry_refuses_missing_shared_proof_before_recording_any_review(
    saved_transport: Path,
) -> None:
    """Refuse missing shared observations before creating any review records."""
    report = json.loads(saved_transport.read_bytes())
    report.pop("service_health_observations")
    saved_transport.write_bytes(json.dumps(report).encode())
    before = set(saved_transport.parent.iterdir())
    with pytest.raises(NativeError, match=r"array|observations"):
        review_saved_case(
            report_path=saved_transport,
            case_id="transport/lifecycle",
            reviewer="agent:fixture",
            judgments={"capture.png": "not reviewed"},
        )
    assert set(saved_transport.parent.iterdir()) == before


@pytest.mark.parametrize("length", [2, 34])
def test_parent_cycles_and_excessive_depth_refuse_with_controlled_error(
    saved_transport: Path,
    tmp_path: Path,
    length: int,
) -> None:
    """Bound cyclic and excessively deep shared-parent admission."""
    paths = [saved_transport]
    for index in range(1, length):
        destination = tmp_path / ("ancestor-" + str(index))
        shutil.copytree(saved_transport.parent, destination)
        paths.append(destination / saved_transport.name)
    for index, path in enumerate(paths):
        context_path = path.parent / "run-context.json"
        context = json.loads(context_path.read_bytes())
        if index + 1 < len(paths):
            context["shared_run_report"] = str(paths[index + 1])
        elif length == 2:
            context["shared_run_report"] = str(paths[0])
        context_path.write_bytes(json.dumps(context).encode())
    with pytest.raises(NativeError, match=r"[Cc]yclic|excessive"):
        validate_saved_run(saved_transport)


def test_original_shared_parent_is_a_dag_not_a_false_case_cycle(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Admit complete siblings that share the same valid original parent."""
    snapshot, initial, images, artifacts = session_inputs
    selectors = ("receivers/stock_context_pointer_button", "transport/lifecycle")
    config = replace(
        native_receiver_config(),
        selectors=selectors,
        image=snapshot.image,
        source=initial.source,
        build_id=snapshot.build_id,
        stock_sha256=initial.stock_sha256,
    )
    world = SessionWorld(native=True, build_id=snapshot.build_id)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=config,
        transport=FixtureTransport(world),
        images=images,
        artifacts=artifacts,
    )
    try:
        with session:
            for identifier in selectors:
                session.run(identifier)
        original = session.finish()
        parent = artifacts.path / "session-report.json"
        assert original["status"] == "passed"
        assert validate_saved_run(parent) == original
        for binding in record(original["report_evidence"]).values():
            child = parent.parent / text(record(binding)["path"])
            assert validate_saved_run(child)["status"] == "passed"
    finally:
        artifacts.close()


@pytest.mark.parametrize("reference", ["absolute", "traversal"])
def test_optional_evidence_escape_never_opens_outside_private_file(
    saved_transport: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reference: str,
) -> None:
    """Reject optional path escapes before any outside private file can open."""
    foreign = tmp_path / "outside-private.json"
    foreign.write_bytes(b'{"private-media":"must-never-be-read"}')
    foreign.chmod(0o600)
    report = record(json.loads(saved_transport.read_bytes()))
    row = record(sequence(report["cases"])[0])
    directory = saved_transport.parent / text(row["artifact_directory"])
    files = record(record(row["evidence"])["files"])
    files["native-transport-consumers.json"] = (
        str(foreign) if reference == "absolute" else os.path.relpath(foreign, directory)
    )
    row["evidence"] = {**record(row["evidence"]), "files": files}
    report["cases"] = [row]
    original_open = os.open

    def guarded_open(
        path: str | bytes | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        if os.fsdecode(path).endswith("outside-private.json"):
            pytest.fail("Consumer attempted to open outside private evidence")
        return original_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", guarded_open)
    probe_name = files["transport-probe.json"]
    probe = record(json.loads((directory / text(probe_name)).read_bytes()))
    definition = integration_cases.get_case("transport/lifecycle")
    with pytest.raises(NativeError, match="escapes"):
        validate_retained_probe(definition, row, probe, directory=directory)
    reduced = reduce_case(
        definition,
        row,
        selection=ImageSelection.from_record(report),
        directory=directory,
    )
    assert reduced["status"] == "failed"
    saved_transport.write_bytes(json.dumps(report).encode())
    with pytest.raises(NativeError):
        validate_saved_run(saved_transport)


def test_direct_qualifier_refuses_missing_full_original_pulse_proof(
    saved_transport: Path,
    tmp_path: Path,
) -> None:
    """Require full original Pulse operands at the qualifier's native reader."""

    class SavedQualification(Qualification):
        """Read selected evidence without running the independent phases."""

        def read_native_evidence(self, path: Path) -> dict[str, object]:
            """Use the qualifier's exact-build admission for the saved report."""
            return self._read_native_evidence(path)

    snapshot, manifest, stock = selected44_checkout(
        checkout_tree(tmp_path / "qualified")
    )
    boundary = ContainerBoundary()

    def no_effects() -> NoReturn:
        pytest.fail("Saved admission must not execute independent phases")

    with Artifacts(tmp_path / "qualification", uuid.uuid4().hex) as artifacts:
        destination = artifacts.path / "native-case"
        shutil.copytree(saved_transport.parent, destination)
        path = destination / saved_transport.name
        report = json.loads(path.read_bytes())
        report.pop("service_health_observations")
        path.write_bytes(json.dumps(report).encode())
        qualifier = SavedQualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, {}),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=no_effects,
            artifacts=artifacts,
        )
        with pytest.raises(NativeError, match=r"array|observations"):
            qualifier.read_native_evidence(path)


@pytest.mark.parametrize(
    ("identifier", "judgments"),
    [
        ("frontend/full", {"frontend-ready.png": "not reviewed"}),
        (
            "frontend/full",
            {
                "frontend-ready.png": {
                    "accepted": False,
                    "content": "frontend menu",
                    "description": "Not reviewed",
                }
            },
        ),
        (
            "xemu/stock",
            {"selected_guest": False, "bios_only": True, "description": "BIOS only"},
        ),
        (
            "xenia/canary",
            {
                "fresh": {
                    "rendered_content": True,
                    "controller_response": True,
                    "before": "title",
                    "after": "menu",
                    "response": "Start",
                },
                "cold": {
                    "rendered_content": True,
                    "controller_response": False,
                    "before": "title",
                    "after": "title",
                    "response": "no response",
                },
            },
        ),
    ],
)
def test_case_specific_review_requires_explicit_content_and_input_decisions(
    identifier: str,
    judgments: dict[str, object],
) -> None:
    """Require each case's actual content and controller-response attestations."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    definition = integration_cases.get_case(identifier)
    captures = {
        item.name
        for item in definition.evidence(selection)
        if item.name.endswith(".png")
    }
    with pytest.raises(NativeError):
        validate_case_judgments(
            definition=definition,
            selection=selection,
            judgments=judgments,
            captures=captures,
        )


def test_full_capture_comparison_refuses_same_geometry_same_size_replacement(
    tmp_path: Path,
) -> None:
    """Compare all original capture bytes, not geometry or file size alone."""
    # Deliberately lose resolution transfer, keeping the original case failed.
    # These retained PNG bytes independently exercise full capture integrity.
    original, _world = produced(
        root=tmp_path / "original",
        selectors=("frontend/full",),
        missing_resolution=True,
    )
    original_report_bytes = original.read_bytes()
    report = record(json.loads(original.read_bytes()))
    assert report["status"] == "failed"
    destination = tmp_path / "review-child"
    shutil.copytree(original.parent, destination)
    child = destination / original.name
    compare_review_captures(reviewed_path=child, original_path=original, report=report)
    row = record(sequence(report["cases"])[0])
    capture = (
        destination
        / text(row["artifact_directory"])
        / text(record(record(row["evidence"])["files"])["frontend-ready.png"])
    )
    before = capture.read_bytes()
    # Swap the solid fixture's red/blue channels in the actual compressed image
    # and emit the PNG's ordinary intrinsic CRC, not a project fingerprint.
    offset = before.index(b"IDAT") - 4
    length = struct.unpack(">I", before[offset : offset + 4])[0]
    pixels = zlib.decompress(before[offset + 8 : offset + 8 + length])
    compressed = zlib.compress(pixels.replace(b"\x12\x34\x56", b"\x56\x34\x12"))
    assert len(compressed) == length
    chunk = b"IDAT" + compressed
    after = (
        before[: offset + 4]
        + chunk
        + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)
        + before[offset + length + 12 :]
    )
    assert after != before
    assert len(after) == len(before)
    assert png_identity(after) == png_identity(before)
    capture.write_bytes(after)
    with pytest.raises(NativeError, match="capture bytes"):
        compare_review_captures(
            reviewed_path=child, original_path=original, report=report
        )
    assert original.read_bytes() == original_report_bytes
    assert (original.parent / capture.relative_to(destination)).read_bytes() == before
    # An attacker may annotate a retained child, but cannot substitute its PNG
    # even before the reader checks whether the original was reviewable.
    shutil.copyfile(original, destination / "original-report.json")
    shutil.copyfile(
        original.parent / "run-context.json", destination / "original-run-context.json"
    )
    (destination / "original-report.json").chmod(0o600)
    (destination / "original-run-context.json").chmod(0o600)
    review = {
        "schema": 2,
        "status": "accepted",
        "case": "frontend/full",
        "reviewer": "agent:adversarial-fixture",
        "run_id": report["run_id"],
        "image": report["image"],
        "build_id": report["build_id"],
        "captures": {
            "frontend-ready.png": record(record(row["evidence"])["files"])[
                "frontend-ready.png"
            ]
        },
        "judgments": {
            "frontend-ready.png": {
                "accepted": True,
                "content": "frontend menu",
                "description": "Adversarial claimed menu",
            }
        },
    }
    claimed = {
        **report,
        "cases": [{**row, "visual_acceptance": "accepted", "visual_review": review}],
        "review_origin": {
            "case_id": "frontend/full",
            "report": "original-report.json",
            "review": "visual-review.json",
            "source_report": str(original),
        },
    }
    review_path = destination / "visual-review.json"
    review_path.write_bytes(json.dumps(review).encode())
    review_path.chmod(0o600)
    child.write_bytes(json.dumps(claimed).encode())
    with pytest.raises(NativeError, match="capture bytes"):
        validate_saved_run(child)


def test_real_frontend_reducer_rejects_nonattested_review_without_repairing_failure(
    tmp_path: Path,
) -> None:
    """Keep missing resolution proof failed despite a nonattested approval."""
    path, _world = produced(
        root=tmp_path, selectors=("frontend/full",), missing_resolution=True
    )
    report = record(json.loads(path.read_bytes()))
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    files = record(record(row["evidence"])["files"])
    claimed = {
        **row,
        "visual_acceptance": "accepted",
        "visual_review": {
            "schema": 2,
            "status": "accepted",
            "case": "frontend/full",
            "image": row["image"],
            "build_id": row["build_id"],
            "reviewer": "agent:fixture",
            "captures": {"frontend-ready.png": files["frontend-ready.png"]},
            "judgments": {"frontend-ready.png": "not reviewed"},
        },
    }
    reduced = reduce_case(
        definition=integration_cases.get_case("frontend/full"),
        row=claimed,
        selection=ImageSelection.from_record(report),
        directory=path.parent / text(row["artifact_directory"]),
    )
    assert reduced["status"] == "failed"
    assert any(
        record(failure)["operation"] == "admit-visual-review"
        for failure in sequence(reduced["diagnostic_failures"])
    )
    assert (
        record(sequence(record(json.loads(path.read_bytes()))["cases"])[0])[
            "visual_acceptance"
        ]
        != "accepted"
    )
