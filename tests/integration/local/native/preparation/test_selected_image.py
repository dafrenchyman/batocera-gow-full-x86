"""Admit immutable selected image provenance before native effects."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.qualification.admission import BuildSnapshot
from tests.integration.local.native.preparation.image_fixtures import LocalImage


@pytest.mark.parametrize("source", ["b" * 40, "worktree"])
def test_selected_image_accepts_descriptive_source(
    built_checkout: tuple[Path, Path, Path],
    source: str,
) -> None:
    """Source describes the selected build rather than the current checkout."""
    root, manifest, stage = built_checkout
    document = json.loads(manifest.read_text(encoding="utf-8"))
    document["adapter_revision"] = source
    document["source_kind"] = "worktree" if source == "worktree" else "git"
    manifest.write_text(json.dumps(document), encoding="utf-8")
    local = LocalImage("sha256:" + "a" * 64, source=source)
    snapshot = BuildSnapshot.verify(root, manifest, stage, local)
    assert snapshot == BuildSnapshot(root, stage, "sha256:" + "a" * 64, "f" * 32)
    assert local.calls == [snapshot.image]


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "invalid",
        "schema",
        "unverified",
        "build_id",
        "source",
        "local_image",
        "image_id",
    ],
)
def test_malformed_selection_refuses_before_local_image_or_transport(
    built_checkout: tuple[Path, Path, Path],
    damage: str,
) -> None:
    """Invalid selected build records cannot authorize remote activity."""
    root, manifest, stage = built_checkout
    if damage == "missing":
        manifest.unlink()
    elif damage == "invalid":
        manifest.write_text("not JSON", encoding="utf-8")
    else:
        document = json.loads(manifest.read_text(encoding="utf-8"))
        key, value = {
            "schema": ("schema", 1),
            "unverified": ("inventory_verified", False),
            "build_id": ("build_id", "invalid"),
            "source": ("adapter_revision", "invalid"),
            "local_image": ("local_image", "unselected:latest"),
            "image_id": ("image_id", "unselected:latest"),
        }[damage]
        document[key] = value
        manifest.write_text(json.dumps(document), encoding="utf-8")
    local = LocalImage("sha256:" + "a" * 64)
    with pytest.raises(NativeError, match=r"explicit.*build|build.*explicit"):
        BuildSnapshot.verify(root, manifest, stage, local)
    assert local.calls == []


@pytest.mark.parametrize(
    "edit", ["module", "added", "deleted", "mode", "asset", "dependency", "stage"]
)
def test_selected_image_remains_testable_after_checkout_and_stage_edits(
    built_checkout: tuple[Path, Path, Path],
    edit: str,
) -> None:
    """Reopening the public selection seam keeps the existing immutable image."""
    root, manifest, stage = built_checkout
    local = LocalImage("sha256:" + "a" * 64)
    selected = BuildSnapshot.verify(root, manifest, stage, local)
    module = root / "src/batocera_gow/runtime/example.py"
    if edit == "module":
        module.write_bytes(b"changed")
    elif edit == "added":
        (root / "src/added.py").write_bytes(b"added")
    elif edit == "deleted":
        module.unlink()
    elif edit == "mode":
        module.chmod(0o700)
    elif edit == "asset":
        (root / "build-assets/runtime/new.conf").write_bytes(b"new")
    elif edit == "dependency":
        (root / "uv.lock").write_bytes(b"changed")
    else:
        (stage / "batocera_gow/runtime/example.py").write_bytes(b"swapped")
    assert BuildSnapshot.verify(root, manifest, stage, local) == selected
    assert local.calls == [selected.image, selected.image]


def test_wrong_local_image_is_rejected(
    built_checkout: tuple[Path, Path, Path],
) -> None:
    """A mutable tag cannot substitute a different Docker image ID."""
    root, manifest, stage = built_checkout
    with pytest.raises(NativeError, match=r"explicit.*build|build.*explicit"):
        BuildSnapshot.verify(root, manifest, stage, LocalImage("sha256:" + "e" * 64))


@pytest.mark.parametrize(
    "label",
    [
        "org.opencontainers.image.revision",
        "org.opencontainers.image.version",
        "io.gow.full-x86.cpu-variant",
        "io.gow.full-x86.display-backend",
        "io.gow.full-x86.experimental",
        "io.gow.full-x86.input.sha256",
        "io.gow.full-x86.source.kind",
        "io.gow.full-x86.build-id",
    ],
)
@pytest.mark.parametrize("disposition", ["missing", "mismatched"])
def test_local_image_metadata_must_bind_selected_build(
    built_checkout: tuple[Path, Path, Path],
    label: str,
    disposition: str,
) -> None:
    """Exact Docker identity also requires the selected build's labels."""
    root, manifest, stage = built_checkout
    image = "sha256:" + "a" * 64
    local = LocalImage(image)
    if disposition == "missing":
        del local.labels[label]
    else:
        local.labels[label] = "unrelated"
    with pytest.raises(NativeError, match=r"explicit.*build|build.*explicit"):
        BuildSnapshot.verify(root, manifest, stage, local)
    assert local.calls == [image]
