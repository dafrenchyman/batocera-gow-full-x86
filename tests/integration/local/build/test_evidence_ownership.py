"""Exercise evidence containment, legacy migration and exclusive build ownership."""

import json
import shutil
from pathlib import Path

import pytest

from batocera_gow.host.build.operation import Build
from batocera_gow.host.output import records as output_retention
from batocera_gow.host.output.records import evidence_directory, read_record
from batocera_gow.host.output.retention import OutputRetention


@pytest.mark.parametrize(
    "selected",
    ["/etc", "../escape", "output/gow-full-x86/../../escape", 7],
)
def test_selected_evidence_refuses_out_of_scope_records(
    build_project: Build,
    selected: object,
) -> None:
    """On-disk selection cannot redirect consumer defaults outside owned evidence."""
    manifest = build_project.output / "build-manifest.json"
    manifest.write_text(json.dumps({"evidence_root": selected}), encoding="utf-8")
    with pytest.raises(ValueError, match="evidence"):
        evidence_directory(build_project.root, manifest)


def test_selected_evidence_refuses_symlink_ancestors(build_project: Build) -> None:
    """Even a lexically local evidence path must not follow an operator escape."""
    external = build_project.root / "external-evidence"
    external.mkdir()
    link = build_project.output / "attempt-escape"
    link.symlink_to(external, target_is_directory=True)
    manifest = build_project.output / "build-manifest.json"
    manifest.write_text(
        json.dumps({"evidence_root": "output/gow-full-x86/attempt-escape"}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="symlink"):
        evidence_directory(build_project.root, manifest)


def test_concurrent_build_lock_preserves_in_progress_owner(
    build_project: Build,
) -> None:
    """Another attempt refuses before it can touch the active owner's output."""
    lifecycle = OutputRetention(
        build_project.root, build_project.docker, build_project.env
    )
    with lifecycle.locked():
        attempt = lifecycle.attempt()
        sentinel = attempt / "operator"
        sentinel.write_bytes(b"active generation")
        with pytest.raises(RuntimeError, match="owns"), lifecycle.locked():
            pytest.fail("A second build acquired the active owner's lock")
        assert sentinel.read_bytes() == b"active generation"
    with lifecycle.locked():
        assert sentinel.is_file()


def test_legacy_evidence_snapshot_recovers_after_copy_failure(
    build_project: Build,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retired legacy archives stay absent while compact migration retries safely."""
    output = build_project.output
    manifest = output / "build-manifest.json"
    original = {"status": "success", "image_id": "sha256:" + "a" * 64}
    manifest.write_text(json.dumps(original), encoding="utf-8")
    previous = manifest.read_bytes()
    stock = output / "stock-manifest.json"
    stock.write_bytes(b"compact stock evidence")
    lifecycle = OutputRetention(
        build_project.root, build_project.docker, build_project.env
    )
    copy = shutil.copyfile

    def fail_copy(source: Path, target: Path) -> Path:
        del source, target
        message = "fixture evidence copy failed"
        raise OSError(message)

    with monkeypatch.context() as isolated:
        isolated.setattr(shutil, "copyfile", fail_copy)
        with pytest.raises(OSError, match="evidence copy"):
            lifecycle.promotion.preserve_previous()
    assert manifest.read_bytes() == previous
    assert not list((output / "images").glob(".evidence-*"))
    assert shutil.copyfile is copy
    lifecycle.promotion.preserve_previous()
    retained = output / "images" / ("a" * 64)
    assert (retained / "stock-manifest.json").read_bytes() == stock.read_bytes()
    index = output / "images" / ("a" * 64 + ".json")
    assert evidence_directory(build_project.root, index) == retained
    assert "artifact" not in read_record(index)
    assert not list(output.rglob("*.tar"))
    assert manifest.read_bytes() == previous


@pytest.mark.parametrize(
    "mismatch", [None, "image_id", "evidence_root", "source", "status"]
)
def test_existing_legacy_evidence_must_match_before_reindexing_or_publication(
    build_project: Build, mismatch: str | None
) -> None:
    """Unrelated compact records never become another image's consumer inputs."""
    output = build_project.output
    image = "a" * 64
    directory = output / "images" / image
    directory.mkdir(parents=True)
    original = {
        "status": "success",
        "image_id": "sha256:" + image,
        "source": "original-source",
    }
    canonical = output / "build-manifest.json"
    canonical.write_text(json.dumps(original), encoding="utf-8")
    retained = {
        **original,
        "evidence_root": directory.relative_to(build_project.root).as_posix(),
    }
    if mismatch is not None:
        retained[mismatch] = "unrelated-record"
    selected = directory / "build-manifest.json"
    selected.write_text(json.dumps(retained), encoding="utf-8")
    publication = {"image_id": original["image_id"], "status": "success"}
    (output / "publication-manifest.json").write_text(
        json.dumps(publication), encoding="utf-8"
    )
    previous = canonical.read_bytes()
    previous_retained = selected.read_bytes()
    index = output / "images" / (image + ".json")
    lifecycle = OutputRetention(
        build_project.root, build_project.docker, build_project.env
    )
    if mismatch is None:
        lifecycle.promotion.preserve_previous()
        assert read_record(index) == retained
        assert evidence_directory(build_project.root, index) == directory
        assert read_record(directory / "publication-manifest.json") == publication
    else:
        with pytest.raises(ValueError, match="does not match canonical"):
            lifecycle.promotion.preserve_previous()
        assert not index.exists()
        assert not (directory / "publication-manifest.json").exists()
    assert canonical.read_bytes() == previous
    assert selected.read_bytes() == previous_retained


def test_atomic_evidence_preserves_operator_symlink(build_project: Build) -> None:
    """Publishing generated metadata must not replace a foreign operator link."""
    foreign = build_project.root / "operator-evidence"
    foreign.write_bytes(b"preserve operator metadata")
    destination = build_project.output / "artifact-availability.json"
    destination.symlink_to(foreign)
    with pytest.raises(ValueError, match="symlink"):
        output_retention.atomic_record(destination, {"schema": 1})
    assert destination.is_symlink()
    assert foreign.read_bytes() == b"preserve operator metadata"


@pytest.mark.parametrize(
    "escape", ["image-directory", "image-parent", "preservation-report"]
)
def test_legacy_snapshot_refuses_evidence_symlink_escape(
    build_project: Build,
    escape: str,
) -> None:
    """Legacy migration cannot read or write beyond its owned evidence scope."""
    image = "b" * 64
    manifest: dict[str, object] = {"status": "success", "image_id": "sha256:" + image}
    foreign = build_project.root / "operator-directory"
    foreign.mkdir()
    sentinel = foreign / "inventory-verification.json"
    sentinel.write_bytes(b"private operator evidence")
    images = build_project.output / "images"
    if escape == "image-parent":
        images.symlink_to(foreign, target_is_directory=True)
    else:
        images.mkdir()
    if escape == "image-directory":
        (images / image).symlink_to(foreign, target_is_directory=True)
    else:
        (build_project.output / "verification-operator").symlink_to(
            foreign,
            target_is_directory=True,
        )
        manifest["preservation"] = {
            "report": "verification-operator/inventory-verification.json",
        }
    canonical = build_project.output / "build-manifest.json"
    canonical.write_text(json.dumps(manifest), encoding="utf-8")
    previous = canonical.read_bytes()
    lifecycle = OutputRetention(
        build_project.root,
        build_project.docker,
        build_project.env,
    )
    with pytest.raises(ValueError, match=r"symlinks|escapes"):
        lifecycle.promotion.preserve_previous()
    assert canonical.read_bytes() == previous
    assert sentinel.read_bytes() == b"private operator evidence"
    assert list(foreign.iterdir()) == [sentinel]
    assert not (images / (image + ".json")).exists()
