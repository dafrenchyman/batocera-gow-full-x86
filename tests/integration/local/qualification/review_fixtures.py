"""Original qualification bindings and explicit review component construction."""

import json
import os
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

import batocera_gow.host.native.session as native_session
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.session_review import ReviewBuild
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification import workflow
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.host.qualification.local import LocalChecks
from batocera_gow.host.qualification.packaged import PackagedChecks
from batocera_gow.host.qualification.workflow import (
    Qualification,
    preservation_evidence,
)
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.session.session_fixtures import (
    native_receiver_config,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)
from tests.integration.local.qualification.build_fixtures import (
    REVIEW_SELECTION,
    ReviewImages,
    selected44_checkout,
)
from tests.integration.local.qualification.native_fixtures import (
    REVIEW_CASE_IDS,
    ReviewWorld,
    finite_case_inventory,
)
from tests.integration.local.qualification.packaged_fixtures import (
    ContainerBoundary,
    use_packaged_component_result,
)


def qualification_session_path(original: Path) -> Path:
    """Follow the original qualification's current private native binding."""
    document = json.loads(original.read_bytes())
    return original.parent / str(document["phases"]["native"]["evidence"])


def retained_case_path(original: Path, identifier: str) -> Path:
    """Follow one whole current case origin without assuming a flat artifact tree."""
    path = qualification_session_path(original)
    session = json.loads(path.read_bytes())
    return path.parent / str(session["report_evidence"][identifier]["path"])


def review_resume_tree(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[BuildSnapshot, Path, Path, Path, dict[str, object]]:
    """Model resumption outcomes, never current native acceptance.

    Real qualification barriers, retention and promotion execute. Schema0
    component outcomes cannot pass the strict current native reader.
    """
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = selected44_checkout(checkout)
    base = native_receiver_config()
    finite_case_inventory(monkeypatch, *REVIEW_CASE_IDS)
    configuration = replace(
        base,
        image=snapshot.image,
        build_id=snapshot.build_id,
        project_root=snapshot.root,
        selectors=("all",),
    )
    world = ReviewWorld(configuration.inventory, snapshot.build_id)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "workflow", uuid.uuid4().hex)
    component = {
        "schema": 0,
        "fixture_only": True,
        "status": "visual review pending",
        "image": snapshot.image,
        "build_id": snapshot.build_id,
        **REVIEW_SELECTION.record(),
        "cleanup_complete": True,
        "evidence_complete": True,
        "acceptance_complete": False,
        "full_regression_gate": False,
    }
    artifacts.put("native-component.json", json.dumps(component).encode())
    artifacts.put(
        "review-component.json",
        json.dumps(
            {
                "schema": 0,
                "fixture_only": True,
                "original": "native-component.json",
                "outcome": "accepted-component",
                "not_native_evidence": True,
            }
        ).encode(),
    )
    reviewed = artifacts.path / "review-component.json"

    def run_component(_self: NativeSession, *selectors: str) -> dict[str, object]:
        assert selectors == ("all",)
        return dict(component)

    def native_component(_self: Qualification) -> dict[str, object]:
        return {**component, "evidence": "native-component.json"}

    def resume_component(
        *,
        build: ReviewBuild,
        session_path: Path,
        reviewed_paths: Sequence[Path],
        stock_manifest: Path,
        artifacts: Artifacts,
    ) -> dict[str, object]:
        assert build.snapshot.image == component["image"]
        assert build.build_id == component["build_id"]
        assert build.selection == REVIEW_SELECTION
        assert stock_manifest.is_file()
        assert tuple(reviewed_paths) == (reviewed,)
        result: dict[str, object] = {
            **component,
            "status": "passed",
            "acceptance_complete": True,
            "full_regression_gate": True,
            "original_session_path": str(session_path.resolve()),
            "review_resumption": "component-only-not-native-proof",
        }
        artifacts.put(
            "original-session-report.json", read_private_artifact(session_path)
        )
        artifacts.put("session-report.json", json.dumps(result).encode())
        return result

    monkeypatch.setattr(NativeSession, "run", run_component)
    monkeypatch.setattr(Qualification, "_native_evidence", native_component)
    monkeypatch.setattr(workflow, "apply_session_reviews", resume_component)

    @contextmanager
    def native() -> Iterator[NativeSession]:
        with (
            Artifacts(artifacts.path / "native", uuid.uuid4().hex) as owned,
            NativeSession(
                snapshot,
                configuration,
                FixtureTransport(world),
                ReviewImages(snapshot.build_id),
                owned,
            ) as session,
        ):
            yield session

    try:
        boundary = ContainerBoundary()
        result = Qualification(
            snapshot,
            lambda: preservation_evidence(snapshot, manifest, stock),
            LocalChecks(snapshot.root, boundary, os.environ),
            PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native,
            artifacts=artifacts,
        ).run()
        assert result["status"] == "visual review pending"
        assert result["full_qualification"] is False
        return (
            snapshot,
            artifacts.path / "qualification-report.json",
            reviewed,
            stock,
            preservation_evidence(snapshot, manifest, stock),
        )
    finally:
        artifacts.close()


def resume_review_attempt(
    inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    artifacts: Artifacts,
) -> dict[str, object]:
    """Use the real local reducer with the fixture's independent current identity."""
    snapshot, original, reviewed, stock, preservation = inputs
    return Qualification.resume_review(
        snapshot=snapshot,
        report_path=original,
        reviewed_paths=(reviewed,),
        stock_manifest=stock,
        preservation=preservation,
        build_id=snapshot.build_id,
        selection=ImageSelection("44", "v3", "stock-labwc"),
        artifacts=artifacts,
    )
