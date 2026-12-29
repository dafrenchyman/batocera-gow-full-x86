"""Preserve original output lifecycle behavior with disposable owned payloads."""

import errno
import json
from pathlib import Path

import pytest

from batocera_gow.host.output.records import atomic_record
from tests.integration.local.cleanup.manual_fixtures import tree
from tests.integration.local.output.retention_fixtures import (
    attempt,
    payloads,
    record,
    retention,
)


def test_both_selected_outputs_survive_canonical_rollover_and_preview_creates_nothing(
    tmp_path: Path,
) -> None:
    """Both actual working roles survive rollover without preview mutations."""
    owner = retention(tmp_path)
    first, legacy = attempt(owner, release="43.1")
    second, native = attempt(owner, release="44")
    with owner.locked():
        owner.promotion.promote(first, legacy)
        owner.promotion.promote(second, native)
    before = tree(tmp_path)
    preview = owner.preview()
    assert tree(tmp_path) == before
    assert {value["release"] for value in owner.selections.retained_selections()} == {
        "43.1",
        "44",
    }
    assert all(
        value["disposition"] in ("current", "selected-dependency", "absent")
        for value in payloads(preview).values()
    )
    with owner.locked():
        assert owner.settle()["status"] == "complete"
    assert (first / "packaging-tiny/project.tar").exists()
    assert (second / "packaging-tiny/project.tar").exists()


def test_interrupted_promotion_preserves_previous_and_candidate_roles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed canonical commit protects both the old and candidate archives."""
    owner = retention(tmp_path)
    first, previous = attempt(owner, release="44")
    with owner.locked():
        owner.promotion.promote(first, previous)
    second, candidate = attempt(owner, release="44")
    original = Path.replace
    canonical = owner.output / "build-manifest.json"
    failed = False

    def replace(path: Path, target: Path | str) -> Path:
        nonlocal failed
        result = original(path, target)
        if Path(target) == canonical and not failed:
            failed = True
            raise OSError(errno.EIO, "fixture post-replacement durability failure")
        return result

    monkeypatch.setattr(Path, "replace", replace)
    with owner.locked(), pytest.raises(OSError, match="durability"):
        owner.promotion.promote(second, candidate)
    selections = owner.selections.retained_selections()
    assert {item["image_id"] for item in selections} == {
        previous["image_id"],
        candidate["image_id"],
    }
    assert json.loads(canonical.read_bytes())["image_id"] == previous["image_id"]
    with owner.locked():
        owner.settle()
    assert (first / "packaging-tiny/project.tar").exists()
    assert (second / "packaging-tiny/project.tar").exists()


def test_first_cross_profile_upgrade_preserves_previous_canonical(
    tmp_path: Path,
) -> None:
    """Bootstrap records the actual previous profile before canonical overwrite."""
    owner = retention(tmp_path)
    first, previous = attempt(owner, release="44")
    previous["evidence_root"] = str(first.relative_to(tmp_path))
    atomic_record(first / "build-manifest.json", previous)
    atomic_record(owner.output / "build-manifest.json", previous)
    second, candidate = attempt(owner, release="43.1")
    with owner.locked():
        owner.promotion.promote(second, candidate)
        assert {
            value["image_id"] for value in owner.selections.retained_selections()
        } == {
            previous["image_id"],
            candidate["image_id"],
        }
        assert owner.settle()["status"] == "complete"
    assert (first / "packaging-tiny/project.tar").is_file()
    assert (second / "packaging-tiny/project.tar").is_file()


@pytest.mark.parametrize("failure", ["canonical", "role"])
def test_new_promotion_reconciles_only_canonically_proven_pending_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """A later promotion reconciles only an actual committed or rolled-back result."""
    owner = retention(tmp_path)
    first, previous = attempt(owner, release="44")
    with owner.locked():
        owner.promotion.promote(first, previous)
    second, candidate = attempt(owner, release="44")
    target = owner.output / (
        "build-manifest.json"
        if failure == "canonical"
        else "selections/batocera-v44-v3.json"
    )
    original = Path.replace
    failed = False

    def interrupt(path: Path, destination: Path | str) -> Path:
        nonlocal failed
        result = original(path, destination)
        if Path(destination) == target and not failed:
            failed = True
            raise OSError(errno.EIO, "fixture durable promotion interruption")
        return result

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupt)
        with owner.locked(), pytest.raises(OSError, match="interruption"):
            owner.promotion.promote(second, candidate)
    if failure == "canonical":
        # The failed Build records this status after the canonical rollback.
        atomic_record(
            second / "build-manifest.json", {**candidate, "status": "not-promoted"}
        )
    assert {value["image_id"] for value in owner.selections.retained_selections()} == {
        previous["image_id"],
        candidate["image_id"],
    }
    third, other_profile = attempt(owner, release="43.1")
    with owner.locked():
        owner.promotion.promote(third, other_profile)
        assert owner.settle()["status"] == "complete"
    required, retired = (first, second) if failure == "canonical" else (second, first)
    assert (required / "packaging-tiny/project.tar").is_file()
    assert not (retired / "packaging-tiny/project.tar").exists()
    assert (third / "packaging-tiny/project.tar").is_file()
    assert not list((owner.output / "selections").glob("*.pending.json"))


def test_staged_dependency_pointer_cannot_adopt_or_obsolete_unknown_legacy_working_role(
    tmp_path: Path,
) -> None:
    """A prepromotion runtime pointer cannot relabel unknown legacy recovery."""
    owner = retention(tmp_path)
    old, legacy = attempt(owner, release="43.1")
    staged, candidate = attempt(owner, release="43.1")
    images = owner.output / "images"
    images.mkdir()
    for directory, manifest in ((old, legacy), (staged, candidate)):
        manifest["evidence_root"] = str(directory.relative_to(tmp_path))
        atomic_record(directory / "build-manifest.json", manifest)
        atomic_record(
            images / (str(manifest["image_id"]).removeprefix("sha256:") + ".json"),
            manifest,
        )
    dependencies = owner.output / "dependencies"
    dependencies.mkdir()
    atomic_record(
        dependencies / "batocera-v43.1-generic.json",
        {
            "schema": 1,
            **record(candidate["composition"]),
            "runtime": str((staged / "runtime").relative_to(tmp_path)),
        },
    )
    current, native = attempt(owner, release="44")
    with owner.locked():
        owner.promotion.promote(current, native)
        assert {
            value["release"] for value in owner.selections.retained_selections()
        } == {"44"}
        assert owner.settle()["status"] == "complete"
    assert (old / "packaging-tiny/project.tar").is_file()
    assert (staged / "packaging-tiny/project.tar").is_file()
