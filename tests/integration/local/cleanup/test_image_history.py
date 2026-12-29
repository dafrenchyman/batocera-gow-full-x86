"""Original native histories and reconciliation protection during image cleanup."""

import os
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.output.image_target import rows
from batocera_gow.host.output.images import ImageCleanup
from batocera_gow.host.output.records import atomic_record
from tests.integration.local.cleanup.image_fixtures import (
    ImageStore,
    actual_image,
    image_build,
    image_cleanup,
)
from tests.integration.local.cleanup.image_history_fixtures import (
    publish_fixture_reconciliation as _publish_fixture_reconciliation,
)
from tests.integration.local.output.reference_fixtures import scanner, synthetic_proc


@pytest.mark.parametrize("original", [True, False])
def test_active_original_context_is_protected_with_explicit_history_union(
    tmp_path: Path, *, original: bool
) -> None:
    """Real registered foreground producers protect both history roots."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    explicit = tmp_path / "private-history"
    history = tmp_path / "output/diagnostics/integration" if original else explicit
    with Artifacts(history, uuid.uuid4().hex) as artifacts:
        RunContext(
            artifacts,
            {
                "image": old["image_id"],
                "build_id": old["build_id"],
                "target_kind": "local",
                "target": "isolated",
                "host_root": None,
            },
        )
        cleanup = image_cleanup(tmp_path, store, history_root=explicit)
        before = sorted(str(path) for path in tmp_path.rglob("*"))
        preview = cleanup.preview()
        assert sorted(str(path) for path in tmp_path.rglob("*")) == before
        protected = next(
            row for row in rows(preview["resources"]) if row["image"] == old["image_id"]
        )
        assert protected["reason"] == "unsettled-native-operation"
        result = cleanup.apply()
        assert result["status"] == "deferred"
        assert str(old["image_id"]) in store.images
        assert not (tmp_path / "output/gow-full-x86/image-retirement").exists()


@pytest.mark.parametrize(
    "unknown",
    ["foreign-image", "unknown-profile", "redirected-history", "foreign-history"],
)
def test_unknown_ownership_or_history_never_authorizes_removal(
    tmp_path: Path, unknown: str
) -> None:
    """Unproven roles and redirected or unregistered contexts preserve images."""
    old = image_build(
        tmp_path,
        ordinal="a",
        selection="43.1" if unknown == "unknown-profile" else "44",
    )
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    identifier = str(old["image_id"])
    if unknown == "foreign-image":
        (tmp_path / "output/gow-full-x86/images" / ("a" * 64 + ".json")).unlink()
    history = tmp_path / "output/diagnostics/integration"
    if unknown in ("redirected-history", "foreign-history"):
        history.mkdir(parents=True)
        foreign = tmp_path / "operator-context"
        foreign.mkdir()
        atomic_record(foreign / "run-context.json", {"image": identifier})
        if unknown == "redirected-history":
            (history / "run").symlink_to(foreign, target_is_directory=True)
        else:
            foreign.rename(history / "run")
    cleanup = image_cleanup(tmp_path, store)
    if unknown in ("redirected-history", "foreign-history"):
        with pytest.raises(ValueError, match="history"):
            cleanup.apply()
    else:
        decisions = {row["image"]: row for row in rows(cleanup.apply()["resources"])}
        assert decisions[identifier]["reason"] == (
            "foreign-or-unproven-ownership"
            if unknown == "foreign-image"
            else "unknown-current-selection-role"
        )
    assert identifier in store.images
    assert not (tmp_path / "output/gow-full-x86/image-retirement").exists()


@pytest.fixture
def recovered_image_history(
    tmp_path: Path,
) -> tuple[Path, Path, Path, ImageStore]:
    """Return the independent cleanup and its unchanged original context."""
    return _publish_fixture_reconciliation(tmp_path, operation="cleanup")


def test_completed_collection_does_not_settle_an_interrupted_original(
    tmp_path: Path,
) -> None:
    """A collection receipt does not prove its original no longer uses its image."""
    history, _operation, _original, store = _publish_fixture_reconciliation(
        tmp_path, operation="collect"
    )
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    decisions = {row["image"]: row for row in rows(cleanup.apply()["resources"])}
    assert decisions["sha256:" + "a" * 64]["reason"] == "unsettled-native-operation"
    assert len(store.images) == 2


@pytest.mark.parametrize("used", [False, True])
def test_image_preview_admits_maintained_reconciliation_and_checks_actual_use(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
    *,
    used: bool,
) -> None:
    """A genuine separate operation is neither a forged run nor a permanent role."""
    history, operation, original, store = recovered_image_history
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    if used:
        visibility = tmp_path / "operation-consumer"
        visibility.mkdir()
        proc, system = synthetic_proc(visibility, cwd=operation)
        cleanup.output.references = scanner(
            root=visibility, proc=proc, system=system, containers=[]
        )
    before = sorted(tmp_path.rglob("*"))
    original_bytes = original.read_bytes()
    decisions = {row["image"]: row for row in rows(cleanup.preview()["resources"])}
    old = decisions["sha256:" + "a" * 64]
    assert old["status"] == ("protected" if used else "eligible")
    assert sorted(tmp_path.rglob("*")) == before
    assert original.read_bytes() == original_bytes


@pytest.mark.parametrize(
    "filename",
    [
        ".foreground-owner",
        "reconciliation-report.json",
        "reconciliation-resources.json",
        "run-context.json",
    ],
)
def test_image_discovery_refuses_replaced_reconciliation_and_original_members(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
    filename: str,
) -> None:
    """Identical bytes at a replacement inode cannot supply original operation proof."""
    history, operation, original, store = recovered_image_history
    path = original if filename == "run-context.json" else operation / filename
    replaced = path.with_suffix(".replaced")
    path.rename(replaced)
    path.touch(mode=0o600)
    path.write_bytes(replaced.read_bytes())
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    with pytest.raises(NativeError, match=r"[Oo]riginal|[Rr]econciliation"):
        cleanup.apply()
    assert len(store.images) == 2
    assert not (cleanup.output.output / "image-retirement").exists()


def test_unowned_reconciliation_cannot_be_skipped_as_history(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
) -> None:
    """Report-shaped files do not make an unregistered history member safe to skip."""
    history, operation, _original, store = recovered_image_history
    (operation / "reconciliation-owner.json").unlink()
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    with pytest.raises((NativeError, ValueError), match=r"history|[Rr]econciliation"):
        cleanup.preview()
    assert len(store.images) == 2


def test_unfinished_reconciliation_still_protects_its_original_image(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
) -> None:
    """Visible report bytes without the final original binding do not settle use."""
    history, operation, _original, store = recovered_image_history
    (operation / "reconciliation-settlement.json").unlink()
    cleanup = image_cleanup(tmp_path, store, history_root=history)
    decisions = {row["image"]: row for row in rows(cleanup.apply()["resources"])}
    assert decisions["sha256:" + "a" * 64]["reason"] == "unsettled-native-operation"
    assert len(store.images) == 2


def test_uploader_exact_publisher_handles_do_not_hide_an_independent_reader(
    tmp_path: Path,
    recovered_image_history: tuple[Path, Path, Path, ImageStore],
) -> None:
    """Exempt the publisher's own shared history descriptor, not another open."""
    history, _operation, _original, store = recovered_image_history
    output = image_cleanup(tmp_path, store, history_root=history).output
    (output.references.proc_root / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    intent = output.output / "image-retirement" / ("a" * 64 + ".intent.json")
    store.intent = intent
    old = "sha256:" + "a" * 64
    incoming = "sha256:" + "b" * 64
    with Artifacts(history, uuid.uuid4().hex) as active:
        RunContext(active, {"image": incoming})
        cleanup = ImageCleanup(
            output=output,
            endpoint=store,
            history_root=history,
            upload_image_id=incoming,
            active_artifacts=active,
        )
        reader = os.open(history, os.O_RDONLY | os.O_DIRECTORY)
        try:
            result = cleanup.apply()
            decisions = {row["image"]: row for row in rows(result["resources"])}
            assert decisions[old]["reason"] == "actual-or-unknown-native-consumer"
            assert old in store.images
            assert not intent.exists()
        finally:
            os.close(reader)
        assert cleanup.apply()["status"] == "complete"
        assert set(store.images) == {incoming}
