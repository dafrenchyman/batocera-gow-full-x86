"""Saved base and loaded additive-composition preservation."""

import hashlib
import json
import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.builder.inventory.additive import admit_additive_layers
from batocera_gow.builder.inventory.saved import STOCK_LAYER_BYTES
from batocera_gow.host.build import storage
from batocera_gow.host.build.contracts import (
    BuildContext,
    BuildError,
    BuildSource,
    VerifiedImage,
    build_record,
    build_text,
)
from batocera_gow.host.build.image import LoadedImage
from batocera_gow.host.output.records import atomic_record
from batocera_gow.provenance import PRESERVATION_SCHEMA, project_mounts


def verify_stock_base(
    build: BuildContext,
    *,
    loaded: LoadedImage,
    assembly: Path,
    builder: str,
    layers: Sequence[Path],
) -> Path:
    """Compare the actual loaded configuration/layers with original stock."""
    storage.admit_base_storage(
        build=build, layers=layers, assembly=assembly, loaded=True
    )
    verification = build.output / "verification"
    verification.mkdir()
    saved = build.output / "image-save.tar"
    with saved.open("xb") as stream:
        subprocess.run(  # noqa: S603
            [*build.docker, "image", "save", loaded.image_id],
            cwd=build.root,
            env=build.env,
            stdout=stream,
            check=True,
        )
    command = [
        *build.docker,
        "run",
        "--rm",
        "--network=none",
        *project_mounts(build.root),
        "--mount",
        f"type=bind,src={build.output},dst=/base",
        "--mount",
        f"type=bind,src={assembly},dst=/assembly,readonly",
        "--env",
        "PYTHONPATH=/project/src",
        "--entrypoint",
        "/opt/batocera-gow/bin/python",
        builder,
        "-m",
        "batocera_gow.builder.inventory.cli",
        "verify-base",
        "--archive",
        "/base/image-save.tar",
        "--stock-root",
        "/assembly/stock-root.tar",
        "--stock-share",
        "/assembly/stock-share.tar",
        "--reference",
        "/assembly/stock-manifest.json",
        "--share-reference",
        "/assembly/share-manifest.json",
        "--output",
        "/base/verification",
        "--expected-image",
        loaded.image_id,
        "--expected-layers",
        json.dumps(loaded.layers),
    ]
    build.run(command)
    proof = build_record(
        json.loads(
            (verification / "inventory-verification.json").read_text(encoding="utf-8")
        )
    )
    if (
        proof.get("image") != loaded.image_id
        or proof.get("layers") != list(loaded.layers)
        or proof.get("share_verified") is not True
    ):
        message = "Loaded stock base verification is incomplete"
        raise BuildError(message)
    saved.unlink()
    return verification


def selected_base_layers(
    build: BuildContext, base: dict[str, object]
) -> tuple[list[Path], tuple[str, ...]]:
    """Check retained physical bounds and saved base configuration metadata."""
    identities = base.get("layers")
    physical = base.get("physical_layers")
    if (
        not isinstance(identities, list)
        or not identities
        or not all(isinstance(item, str) for item in identities)
        or not isinstance(physical, list)
        or len(physical) != len(identities)
        or base.get("physical_layer_limit_bytes") != STOCK_LAYER_BYTES
    ):
        message = "Verified base physical-layer contract is incomplete"
        raise BuildError(message)
    paths: list[Path] = []
    for raw in physical:
        item = build_record(raw)
        path = build.paths.assert_local(build_text(item.get("path")))
        if (
            path.is_symlink()
            or not path.is_file()
            or path.stat().st_size != item.get("bytes")
            or not 0 < path.stat().st_size <= STOCK_LAYER_BYTES
        ):
            message = "Verified base physical layer is unavailable or changed"
            raise BuildError(message)
        paths.append(path)
    proof = build.paths.assert_local(build_text(base.get("verification")))
    encoded = (proof.parent / "image-config.json").read_bytes()
    if "sha256:" + hashlib.sha256(encoded).hexdigest() != base.get("image_id"):
        message = "Retained base configuration identity differs"
        raise BuildError(message)
    config = build_record(json.loads(encoded))
    if build_record(config.get("rootfs")).get("diff_ids") != identities:
        message = "Retained base configuration ordered layers differ"
        raise BuildError(message)
    return paths, tuple(build_text(item) for item in identities)


def verify_composition(  # noqa: PLR0913 - Borrowed context and exact image/layer bindings remain explicit.
    build: BuildContext,
    *,
    verified: VerifiedImage,
    source: BuildSource,
    base: dict[str, object],
    added_layers: Sequence[Path],
    base_share_layer: Path,
) -> dict[str, object]:
    """Bind protected-base proof and admitted additions to the loaded image."""
    loaded = verified.loaded
    prefix = base.get("layers")
    if (
        not isinstance(prefix, list)
        or list(loaded.layers[: len(prefix)]) != prefix
        or len(loaded.layers) != len(prefix) + len(added_layers)
    ):
        message = "Derived image does not preserve the exact base prefix"
        raise BuildError(message)
    verification = Path(tempfile.mkdtemp(prefix="verification-", dir=build.output))
    if (
        not loaded.configuration
        or "sha256:" + hashlib.sha256(loaded.configuration).hexdigest()
        != loaded.image_id
    ):
        message = "Derived configuration bytes do not identify the loaded image"
        raise BuildError(message)
    (verification / "image-config.json").write_bytes(loaded.configuration)
    result = admit_additive_layers(
        layers=added_layers,
        stock=build.output / "stock-manifest.json",
        base_share_layer=base_share_layer,
    )
    metadata = build_record(result["archive_metadata"])
    metadata.update(
        image=loaded.image_id,
        build_id=source.build_id,
        diff_ids=list(loaded.layers[len(prefix) :]),
    )
    result["archive_metadata"] = metadata
    result.update(
        verified.actual,
        share_verified=True,
        stock_proof_reused=True,
        base_image=base["image_id"],
        base_verification=base["verification"],
    )
    report = verification / "inventory-verification.json"
    atomic_record(report, result)
    return {
        "schema": PRESERVATION_SCHEMA,
        "image": loaded.image_id,
        "build_id": source.build_id,
        "stock": "stock-manifest.json",
        "report": report.relative_to(build.output).as_posix(),
        "result": result,
    }
