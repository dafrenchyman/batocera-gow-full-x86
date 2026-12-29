"""Resume qualification review without replay or forged native acceptance."""

import json
import uuid
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.native.reports.session_review import ReviewBuild
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification import cli, workflow
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from batocera_gow.host.qualification.local import LocalChecks
from batocera_gow.host.qualification.packaged import PackagedChecks
from batocera_gow.host.qualification.workflow import preservation_evidence
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.delivery.preparation_fixtures import Images
from tests.integration.local.qualification.build_fixtures import REVIEW_SELECTION
from tests.integration.local.qualification.review_fixtures import (
    qualification_session_path,
    resume_review_attempt,
)


def test_review_resumes_qualification_without_replaying_any_phase(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Promote component outcomes without replay or native-proof forgery."""
    snapshot, original, _reviewed, _stock, _preservation = review_resume_inputs
    (snapshot.root / "uv.lock").write_text("later worktree edit", encoding="utf-8")
    before = {
        path: path.read_bytes() for path in original.parent.rglob("*") if path.is_file()
    }

    def no_replay(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Resumption must not execute any qualification phase")

    monkeypatch.setattr(NativeSession, "run", no_replay)
    monkeypatch.setattr(LocalChecks, "run", no_replay)
    monkeypatch.setattr(PackagedChecks, "run", no_replay)
    with Artifacts(tmp_path / "derived", uuid.uuid4().hex) as artifacts:
        result = resume_review_attempt(review_resume_inputs, artifacts)
        assert result["status"] == "passed"
        assert result["full_qualification"] is True
        assert result["review_resumption"] == "local-only-no-phase-replay"
        assert (
            artifacts.path / "original-qualification-report.json"
        ).read_bytes() == before[original]
        assert result["phase_evidence_origins"] == {
            **{
                name: str(original.parent.resolve())
                for name in ("preservation", "local", "packaged")
            },
            "native": str(artifacts.path.resolve()),
        }
        assert all(path.read_bytes() == data for path, data in before.items())
        derived = json.loads((artifacts.path / "session-report.json").read_bytes())
        assert derived["fixture_only"] is True
        assert derived["schema"] == 0
        with pytest.raises(NativeError, match="Unsupported"):
            validate_saved_run(artifacts.path / "session-report.json")


@pytest.mark.parametrize("failure", ["native-component", "local-phase"])
def test_review_keeps_unrelated_component_or_local_failures_blocking(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    failure: str,
) -> None:
    """Preserve unrelated native or local failures through review resumption."""
    _, original, _, _, _ = review_resume_inputs
    document = json.loads(original.read_bytes())
    if failure == "local-phase":
        document["phases"]["local"]["status"] = "failed"
        original.write_bytes(json.dumps(document).encode())
    else:
        path = qualification_session_path(original)
        component = json.loads(path.read_bytes())
        component["status"] = "failed"
        path.write_bytes(json.dumps(component).encode())
    with Artifacts(tmp_path / "derived", uuid.uuid4().hex) as artifacts:
        if failure == "native-component":
            with pytest.raises(NativeError):
                resume_review_attempt(review_resume_inputs, artifacts)
        else:
            result = resume_review_attempt(review_resume_inputs, artifacts)
            assert result["status"] == "failed"
            assert result["full_qualification"] is False


def test_installed_qualification_cli_resumes_review_without_phase_replay(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The actual command validates current build evidence without native consent."""
    snapshot, original, reviewed, review_stock, _ = review_resume_inputs
    build_path = snapshot.root / "output/build.json"
    stock_path = snapshot.root / "output/stock-manifest.json"
    stock_path.write_bytes(review_stock.read_bytes())
    build = json.loads(build_path.read_bytes())
    build.update(
        adapter_revision="worktree",
        local_image=(
            "batocera-gow-full-experiment:"
            + ImageSelection("44", "v3", "stock-labwc").immutable_tag(snapshot.build_id)
        ),
        **ImageSelection("44", "v3", "stock-labwc").record(),
    )
    build_path.write_bytes(json.dumps(build).encode())
    original_document = json.loads(original.read_bytes())
    original_document["phases"]["preservation"] = preservation_evidence(
        snapshot=snapshot,
        manifest=build_path,
        stock=stock_path,
    )
    original.write_bytes(json.dumps(original_document).encode())

    def inspected_image(_self: object, image: str) -> dict[str, object]:
        observed = Images(snapshot.build_id).inspect(image)
        labels = record(record(observed["Config"])["Labels"])
        labels.update(
            {
                "org.opencontainers.image.revision": "worktree",
                "org.opencontainers.image.version": "44",
                "io.gow.full-x86.cpu-variant": "v3",
                "io.gow.full-x86.display-backend": "stock-labwc",
            }
        )
        observed["Config"] = {**record(observed["Config"]), "Labels": labels}
        return observed

    def no_phase_replay(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Review resumption must not execute a local/packaged/native phase")

    monkeypatch.setattr(DockerImages, "inspect", inspected_image)
    monkeypatch.setattr(cli, "open_native_session", no_phase_replay)
    monkeypatch.setattr(LocalChecks, "run", no_phase_replay)
    monkeypatch.setattr(PackagedChecks, "run", no_phase_replay)
    output = tmp_path / "cli-derived"
    assert (
        cli.main(
            [
                "--project-root",
                str(snapshot.root),
                "--build-manifest",
                str(build_path),
                "--stock-manifest",
                str(stock_path),
                "--runtime-root",
                str(snapshot.runtime),
                "--output",
                str(output),
                "--resume-review",
                str(original),
                "--reviewed-native",
                str(reviewed),
            ]
        )
        == 0
    )
    reports = list(output.glob("*/qualification-report.json"))
    assert len(reports) == 1
    accepted = record(json.loads(reports[0].read_bytes()))
    assert accepted["full_qualification"] is True
    assert accepted["review_resumption"] == "local-only-no-phase-replay"


def test_review_rejects_chained_derived_qualification(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
) -> None:
    """Require an immutable qualification origin rather than a derived chain."""
    _, original, _, _, _ = review_resume_inputs
    document = json.loads(original.read_bytes())
    document["review_resumption"] = "local-only-no-phase-replay"
    original.write_bytes(json.dumps(document).encode())
    with Artifacts(tmp_path / "derived", uuid.uuid4().hex) as artifacts:
        with pytest.raises(NativeError):
            resume_review_attempt(review_resume_inputs, artifacts)
        assert not (artifacts.path / "qualification-report.json").exists()


@pytest.mark.parametrize(
    "damage",
    [
        "image",
        "build_id",
        "preservation",
        "failed-behavior",
        "missing-behavior",
        "missing-behavior-exit",
        "local-cleanup",
        "packaged-cleanup",
        "native-traversal",
        "native-absolute",
        "native-outcome",
    ],
)
def test_review_revalidates_original_qualification_phase_authorities(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    damage: str,
) -> None:
    """A valid visual review cannot replace any original build or phase authority."""
    _, original, reviewed, stock, _ = review_resume_inputs
    document = json.loads(original.read_bytes())
    if damage in ("image", "build_id"):
        document[damage] = "different"
    elif damage == "preservation":
        document["phases"]["preservation"]["image"] = "sha256:" + "9" * 64
    elif damage == "failed-behavior":
        document["phases"]["local"]["pytest"] = {"status": "failed", "exit_code": 1}
    elif damage == "missing-behavior":
        document["phases"]["local"].pop("pytest")
    elif damage == "missing-behavior-exit":
        document["phases"]["local"]["pytest"].pop("exit_code")
    elif damage == "local-cleanup":
        document["phases"]["local"]["cleanup_complete"] = False
    elif damage == "packaged-cleanup":
        document["phases"]["packaged"]["cleanup_complete"] = False
    else:
        native = document["phases"]["native"]
        if damage == "native-outcome":
            native["cleanup_complete"] = False
        else:
            native["evidence"] = (
                "../session-report.json"
                if damage == "native-traversal"
                else str(qualification_session_path(original))
            )
    original.write_bytes(json.dumps(document).encode())
    before = {path: path.read_bytes() for path in (original, reviewed, stock)}
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        with pytest.raises(NativeError):
            resume_review_attempt(review_resume_inputs, artifacts)
        assert not (artifacts.path / "qualification-report.json").exists()
        assert all(path.read_bytes() == data for path, data in before.items())
    finally:
        artifacts.close()


def test_pending_resumption_component_never_promotes_full_qualification(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep pending component review nonpassing at the qualification boundary."""
    _, original, reviewed, _, _ = review_resume_inputs
    component_path = qualification_session_path(original)

    def pending(
        *,
        build: ReviewBuild,
        session_path: Path,
        reviewed_paths: Sequence[Path],
        stock_manifest: Path,
        artifacts: Artifacts,
    ) -> dict[str, object]:
        assert tuple(reviewed_paths) == (reviewed,)
        assert stock_manifest.is_file()
        assert build.snapshot.build_id == build.build_id
        assert build.selection == REVIEW_SELECTION
        assert session_path == component_path
        component = record(json.loads(read_private_artifact(component_path)))
        artifacts.put("session-report.json", json.dumps(component).encode())
        return component

    monkeypatch.setattr(workflow, "apply_session_reviews", pending)
    with Artifacts(tmp_path / "pending-derived", uuid.uuid4().hex) as artifacts:
        result = resume_review_attempt(review_resume_inputs, artifacts)
        assert result["full_qualification"] is False
        assert (
            record(record(result["phases"])["native"])["status"]
            == "visual review pending"
        )
