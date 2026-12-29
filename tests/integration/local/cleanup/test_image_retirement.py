"""Exact owned image retirement, retained selections and durable outcomes."""

import errno
import json
import os
import stat
import uuid
from collections.abc import Mapping
from pathlib import Path

import pytest

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.output.image_target import object_record, read_record, rows
from batocera_gow.host.output.records import atomic_record
from tests.integration.local.cleanup.image_fixtures import (
    ImageStore,
    actual_image,
    image_build,
    image_cleanup,
    stock_base,
)


def test_preview_keeps_current_and_apply_only_retires_obsolete_exact_owned_image(
    tmp_path: Path,
) -> None:
    """Preview is read-only and apply retains current image and original evidence."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    cleanup = image_cleanup(tmp_path, store)
    before = sorted(str(path) for path in tmp_path.rglob("*"))
    plan = cleanup.preview()
    assert [row["status"] for row in rows(plan["resources"])] == [
        "eligible",
        "protected",
    ]
    assert sorted(str(path) for path in tmp_path.rglob("*")) == before
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    result = cleanup.apply()
    assert result["status"] == "complete"
    assert str(old["image_id"]) not in store.images
    assert str(current["image_id"]) in store.images
    assert (tmp_path / str(old["evidence_root"]) / "build-manifest.json").exists()
    assert result["allocated_bytes_reclaimed"] is None


@pytest.mark.parametrize(
    "protection",
    [
        "stopped",
        "configuration",
        "foreign-tag",
        "layers",
        "required-recovery",
        "incomplete",
    ],
)
def test_references_and_unknown_originals_survive(
    tmp_path: Path, protection: str
) -> None:
    """Every actual reference or identity uncertainty prevents retirement."""
    manifest = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    image = actual_image(tmp_path, manifest)
    store.images[str(current["image_id"])] = actual_image(tmp_path, current)
    identifier = str(manifest["image_id"])
    store.images[identifier] = image
    if protection == "stopped":
        store.containers = [{"Image": identifier, "State": {"Running": False}}]
    elif protection == "configuration":
        store.configured = {"production": identifier}
    elif protection == "foreign-tag":
        image["RepoTags"] = ["other:operator-owned"]
    elif protection == "layers":
        image["RootFS"] = {"Type": "layers", "Layers": ["sha256:" + "c" * 64]}
    elif protection == "required-recovery":
        del store.images[str(current["image_id"])]
    else:
        store.complete = False
    cleanup = image_cleanup(tmp_path, store)
    if protection == "incomplete":
        with pytest.raises(ValueError, match="incomplete"):
            cleanup.apply()
    else:
        result = cleanup.apply()
        protected = next(
            row for row in rows(result["resources"]) if row["image"] == identifier
        )
        assert protected["status"] == "protected"
        assert (
            protected["reason"]
            == {
                "stopped": "running-or-stopped-container",
                "configuration": "configuration-or-recovery",
                "foreign-tag": "foreign-or-recovery-reference",
                "layers": "configuration-or-ordered-layers-differ",
                "required-recovery": "missing-required-exact-recovery",
            }[protection]
        )
    assert identifier in store.images
    assert not (tmp_path / "output/gow-full-x86/image-retirement").exists()


def test_partial_deletion_keeps_truthful_intent_and_outcome(tmp_path: Path) -> None:
    """Partial daemon removal cannot be reported as complete cleanup."""
    manifest = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images[str(manifest["image_id"])] = actual_image(tmp_path, manifest)
    store.images[str(current["image_id"])] = actual_image(tmp_path, current)
    store.failure = True
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    result = cleanup.apply()
    assert result["status"] == "deferred"
    assert store.intent.exists()
    outcome = json.loads(
        store.intent.with_name("a" * 64 + ".outcome.json").read_bytes()
    )
    assert outcome["status"] == "partial"
    assert outcome["available"] is True


def test_each_selection_keeps_its_actual_working_role_after_global_rollover(
    tmp_path: Path,
) -> None:
    """Successful producer promotion retains a separate role for each selection."""
    old = image_build(tmp_path, ordinal="a", selection="43.1")
    legacy = image_build(tmp_path, ordinal="c", selection="43.1")
    native = image_build(tmp_path, ordinal="b")
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, legacy, native)
    }
    cleanup = image_cleanup(tmp_path, store)
    with cleanup.output.locked():
        cleanup.output.promotion.promote(
            tmp_path / str(legacy["evidence_root"]), legacy
        )
        cleanup.output.promotion.promote(
            tmp_path / str(native["evidence_root"]), native
        )
    decisions = {row["image"]: row for row in rows(cleanup.preview()["resources"])}
    assert decisions[legacy["image_id"]]["reason"] == "current-selection"
    assert decisions[native["image_id"]]["reason"] == "current-selection"
    assert decisions[old["image_id"]]["status"] == "eligible"


def test_crash_intent_requires_fresh_explicit_absence_reconciliation(
    tmp_path: Path,
) -> None:
    """An absent image with unfinished intent stays pending until explicit apply."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    store.failure = True
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    assert cleanup.apply()["status"] == "deferred"
    intent = store.intent.read_bytes()
    outcome = store.intent.with_name("a" * 64 + ".outcome.json")
    outcome.unlink()
    del store.images[str(old["image_id"])]
    preview = cleanup.preview()
    pending = next(
        row for row in rows(preview["resources"]) if row["image"] == old["image_id"]
    )
    assert pending["status"] == "incomplete-retirement"
    assert not outcome.exists()
    assert cleanup.apply()["status"] == "complete"
    assert json.loads(outcome.read_bytes())["status"] == "absent"
    assert store.intent.read_bytes() == intent


def test_identical_image_intent_must_be_recommitted_before_removal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A visible rename after failed directory fsync is not durable intent."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    output = tmp_path / "output/gow-full-x86"
    atomic_record(output / "build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    directory = output / "image-retirement"
    store.intent = directory / ("a" * 64 + ".intent.json")
    cleanup = image_cleanup(tmp_path, store)
    fsync = os.fsync

    def refuse_directory_sync(descriptor: int) -> None:
        info = os.fstat(descriptor)
        if (
            stat.S_ISDIR(info.st_mode)
            and directory.exists()
            and os.path.samestat(info, directory.stat())
        ):
            assert store.intent is not None
            assert store.intent.is_file()
            message = "fixture directory fsync"
            raise OSError(errno.EIO, message)
        fsync(descriptor)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", refuse_directory_sync)
        for _attempt in range(2):
            with pytest.raises(OSError, match="fixture directory fsync"):
                cleanup.apply()
            assert old["image_id"] in store.images
            assert not (directory / ("a" * 64 + ".outcome.json")).exists()
    assert cleanup.apply()["status"] == "complete"
    assert old["image_id"] not in store.images


def test_original_format2_base_retires_but_selected_base_and_compact_proof_survive(
    tmp_path: Path,
) -> None:
    """Historical bases need no project revision/source-kind labels."""
    obsolete = stock_base(tmp_path, ordinal="a")
    selected = stock_base(tmp_path, ordinal="b")
    profile = tmp_path / "output/gow-full-x86/stock-bases/batocera-v44-v3"
    atomic_record(profile / "base-selection.json", selected)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (obsolete, selected)
    }
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    preview = {row["image"]: row for row in rows(cleanup.preview()["resources"])}
    assert preview[obsolete["image_id"]]["status"] == "eligible"
    assert preview[selected["image_id"]]["reason"] == "required-selected-base"
    assert cleanup.apply()["status"] == "complete"
    assert str(obsolete["image_id"]) not in store.images
    assert str(selected["image_id"]) in store.images
    assert (
        read_record(
            (tmp_path / str(obsolete["verification"])).parent.parent
            / "base-verification.json"
        )
        == obsolete
    )
    assert read_record(profile / "base-selection.json") == selected


def test_upload_scope_only_retires_obsolete_test_images(tmp_path: Path) -> None:
    """Keep the incoming exact image, the working role and even obsolete stock bases."""
    retired = image_build(tmp_path, ordinal="a")
    incoming = image_build(tmp_path, ordinal="b")
    working = image_build(tmp_path, ordinal="c")
    obsolete_base = stock_base(tmp_path, ordinal="d")
    output = tmp_path / "output/gow-full-x86"
    atomic_record(output / "build-manifest.json", working)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (retired, incoming, working, obsolete_base)
    }
    store.intent = output / "image-retirement" / ("a" * 64 + ".intent.json")
    history = tmp_path / "output/diagnostics/integration"
    with Artifacts(history, uuid.uuid4().hex) as active:
        RunContext(active, {"image": incoming["image_id"]})
        cleanup = image_cleanup(
            tmp_path, store, upload_image_id=str(incoming["image_id"])
        )
        result = cleanup.apply()
    assert result["status"] == "complete"
    decisions = {row["image"]: row for row in rows(result["resources"])}
    assert decisions[retired["image_id"]]["status"] == "retired"
    assert decisions[incoming["image_id"]]["reason"] == "selected-upload-image"
    assert decisions[working["image_id"]]["reason"] == "current-selection"
    assert decisions[obsolete_base["image_id"]]["reason"] == "outside-upload-scope"
    assert set(store.images) == {
        incoming["image_id"],
        working["image_id"],
        obsolete_base["image_id"],
    }


@pytest.mark.parametrize("mismatch", ["schema", "image", "identity", "target"])
def test_absent_retirement_requires_exact_original_outcome_and_target(
    tmp_path: Path, mismatch: str
) -> None:
    """A mismatched durable outcome cannot certify absence as completed cleanup."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    assert cleanup.apply()["status"] == "complete"
    outcome_path = store.intent.with_name("a" * 64 + ".outcome.json")
    outcome = read_record(outcome_path)
    if mismatch == "schema":
        outcome["schema"] = 2
    elif mismatch == "image":
        outcome["image"] = current["image_id"]
    elif mismatch == "identity":
        identity = object_record(outcome["identity"])
        identity["Config"] = {}
        outcome["identity"] = identity
    else:
        store.binding["daemon_start"] = 2
    atomic_record(outcome_path, outcome)
    before = outcome_path.read_bytes()
    with pytest.raises(ValueError, match=r"outcome|target lifetime"):
        cleanup.apply()
    assert outcome_path.read_bytes() == before


def test_failed_image_retirement_keeps_private_cause_and_safe_console(
    tmp_path: Path,
) -> None:
    """Retain full original failure privately while publishing only safe cause facts."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    private_marker = "private-operator-error-fixture"

    class FailedRemoval(ImageStore):
        """Report a bounded endpoint refusal after checking the genuine host intent."""

        def remove(self, expected: Mapping[str, object]) -> dict[str, object]:
            """Preserve the original OS failure without deleting its fixture image."""
            assert self.intent is not None
            assert self.intent.is_file()
            assert expected["Id"] in self.images
            try:
                raise PermissionError(errno.EACCES, private_marker, private_marker)
            except OSError as error:
                raise RuntimeError(private_marker) from error

    store = FailedRemoval()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    result = cleanup.apply()
    assert result["status"] == "deferred"
    assert private_marker not in json.dumps(result)
    assert str(old["image_id"]) in store.images
    outcome = store.intent.with_name("a" * 64 + ".outcome.json")
    private = read_record(outcome)
    original = object_record(private["failure"])
    assert private_marker in str(original["message"])
    assert rows(original["causes"])[0]["errno"] == errno.EACCES
    assert outcome.stat().st_mode & 0o777 == 0o600
    public = next(
        row for row in rows(result["resources"]) if row["image"] == old["image_id"]
    )
    assert rows(object_record(public["failure"])["causes"])[0]["errno"] == errno.EACCES
    assert Path(str(public["artifact_directory"])) == outcome.parent
