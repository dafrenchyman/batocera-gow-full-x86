"""Admit original owned image configurations and retained publication metadata."""

import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.output.image_target import (
    image_identity,
    object_record,
    read_record,
)
from batocera_gow.host.output.records import evidence_directory
from batocera_gow.host.publication.policy import validate_base_receipt, validate_receipt
from batocera_gow.host.remote_payload.contracts import SOURCE_URL

_BASE_FORMAT = 2
_INVENTORY_SCHEMA = 2
_BUILD_SCHEMA = 2


def owned_image_path(root: Path, raw: object) -> Path:
    """Resolve a retained image input strictly within the owned project output."""
    if not isinstance(raw, str):
        message = "Required retained image path is unavailable"
        raise TypeError(message)
    relative = Path(raw)
    path = root / relative
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not path.is_relative_to(root / "output/gow-full-x86")
        or path.resolve() != path
    ):
        message = "Retained image path escapes owned output"
        raise ValueError(message)
    return path


def _expected_base(root: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    """Admit original complete base configuration without rehashing stock bytes."""
    proof_path = owned_image_path(root, manifest.get("verification"))
    proof = read_record(proof_path)
    configuration = read_record(proof_path.parent / "image-config.json")
    config = object_record(configuration.get("config"))
    labels = object_record(config.get("Labels"))
    selection = object_record(manifest.get("selection"))
    layers = manifest.get("layers")
    if (
        manifest.get("schema") != 1
        or manifest.get("assembly_format") != _BASE_FORMAT
        or manifest.get("inventory_schema") != _INVENTORY_SCHEMA
        or not isinstance(layers, list)
        or not layers
        or proof.get("image") != manifest.get("image_id")
        or proof.get("layers") != layers
        or proof.get("share_verified") is not True
        or object_record(configuration.get("rootfs")).get("diff_ids") != layers
        or proof_path.parent.parent.name != "build-" + str(manifest.get("build_id"))
        or read_record(proof_path.parent.parent / "base-verification.json") != manifest
    ):
        message = "Original verified stock base binding is unavailable"
        raise ValueError(message)
    # Earlier format2 producers have no project revision or source-kind labels.
    expected_labels = {
        "org.opencontainers.image.source": SOURCE_URL,
        "org.opencontainers.image.version": selection.get("release"),
        "io.gow.full-x86.role": "stock-base",
        "io.gow.full-x86.base-format": "2",
        "io.gow.full-x86.build-id": manifest.get("build_id"),
        "io.gow.full-x86.input.sha256": manifest.get("input_sha256"),
        "io.gow.full-x86.input.md5": manifest.get("input_md5"),
    }
    if any(
        not isinstance(value, str) or labels.get(key) != value
        for key, value in expected_labels.items()
    ):
        message = "Stock base source/build labels disagree"
        raise ValueError(message)
    return image_identity(
        {
            "Id": manifest.get("image_id"),
            "Config": config,
            "RootFS": {"Type": "layers", "Layers": manifest.get("layers")},
            "Architecture": configuration.get("architecture"),
            "Os": configuration.get("os"),
        }
    )


def expected_image(root: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    """Join the build, original preservation and full saved configuration."""
    if manifest.get("role") == "stock-base":
        return _expected_base(root, manifest)
    image = manifest.get("image_id")
    build_id = manifest.get("build_id")
    if (
        manifest.get("schema") != _BUILD_SCHEMA
        or manifest.get("status") != "success"
        or manifest.get("inventory_verified") is not True
        or not isinstance(build_id, str)
        or re.fullmatch(r"[a-f0-9]{32}", build_id) is None
    ):
        message = "Unsupported image ownership/build record"
        raise ValueError(message)
    selected = (
        root
        / "output/gow-full-x86/images"
        / (str(image).removeprefix("sha256:") + ".json")
    )
    directory = evidence_directory(root, selected)
    if read_record(directory / "build-manifest.json") != manifest:
        message = "Retained build index and original evidence disagree"
        raise ValueError(message)
    preservation = object_record(manifest.get("preservation"))
    report_name = preservation.get("report")
    if (
        not isinstance(report_name, str)
        or Path(report_name).is_absolute()
        or ".." in Path(report_name).parts
    ):
        message = "Required preservation origin is unavailable"
        raise ValueError(message)
    report_path = directory / report_name
    proof = read_record(report_path)
    original = object_record(preservation.get("result"))
    if (
        proof != original
        or proof.get("configuration_verified") is not True
        or proof.get("protected_content_preserved") is not True
        or proof.get("image") != image
        or preservation.get("image") != image
        or preservation.get("build_id") != build_id
    ):
        message = "Original exact image preservation binding is unavailable"
        raise ValueError(message)
    configuration = read_record(report_path.parent / "image-config.json")
    rootfs = object_record(configuration.get("rootfs"))
    layers = rootfs.get("diff_ids")
    composition = object_record(manifest.get("composition"))
    base = object_record(manifest.get("base"))
    base_layers = base.get("layers")
    if (
        layers != proof.get("layers")
        or layers != composition.get("layers")
        or not isinstance(layers, list)
        or not layers
        or not isinstance(base_layers, list)
        or not base_layers
        or layers[: len(base_layers)] != base_layers
        or proof.get("base_image") != base.get("image_id")
    ):
        message = "Ordered composition and original base records disagree"
        raise ValueError(message)
    config = object_record(configuration.get("config"))
    labels = object_record(config.get("Labels"))
    expected_labels = {
        "org.opencontainers.image.source": SOURCE_URL,
        "org.opencontainers.image.revision": manifest.get("adapter_revision"),
        "org.opencontainers.image.version": manifest.get("release"),
        "io.gow.full-x86.experimental": "true",
        "io.gow.full-x86.build-id": build_id,
        "io.gow.full-x86.source.kind": manifest.get("source_kind"),
        "io.gow.full-x86.cpu-variant": manifest.get("cpu_variant"),
        "io.gow.full-x86.display-backend": manifest.get("display_backend"),
        "io.gow.full-x86.input.sha256": manifest.get("input_sha256"),
        "io.gow.full-x86.input.md5": manifest.get("input_md5"),
    }
    if any(
        not isinstance(value, str) or labels.get(key) != value
        for key, value in expected_labels.items()
    ):
        message = "Source/build/selection labels do not establish ownership"
        raise ValueError(message)
    return image_identity(
        {
            "Id": image,
            "Config": config,
            "RootFS": {"Type": "layers", "Layers": layers},
            "Architecture": configuration.get("architecture"),
            "Os": configuration.get("os"),
        }
    )


def publication_metadata(manifest: Mapping[str, object], directory: Path) -> None:
    """Validate retained operation metadata without inventing a working role."""
    base = manifest.get("role") == "stock-base"
    name = "base-publication-manifest.json" if base else "publication-manifest.json"
    path = directory / name
    if not path.exists() and not path.is_symlink():
        return
    receipt = read_record(path)
    selection = object_record(manifest.get("selection")) if base else manifest
    expected = {
        key: selection.get(key) for key in ("release", "cpu_variant", "display_backend")
    }
    expected.update(
        {
            key: manifest.get(key)
            for key in ("image_id", "build_id", "input_sha256", "input_md5")
        }
    )
    if not base:
        expected.update(
            {key: manifest.get(key) for key in ("adapter_revision", "source_kind")}
        )
    if (
        type(receipt.get("schema")) is not int
        or receipt.get("schema") != (1 if base else _BUILD_SCHEMA)
        or receipt.get("status") not in ("success", "failed", "in-progress")
        or any(receipt.get(key) != value for key, value in expected.items())
    ):
        message = "Retained publication metadata disagrees with its original build"
        raise ValueError(message)
    if receipt["status"] == "success":
        if base:
            validate_base_receipt(receipt)
        else:
            validate_receipt(receipt)
