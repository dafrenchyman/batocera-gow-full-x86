"""Exact verified stock-base selection and fresh base creation."""

import json
import os
import re
import tarfile
from pathlib import Path, PurePosixPath

from batocera_gow.builder.inventory.archives import validate_tar
from batocera_gow.builder.inventory.records import INVENTORY_SCHEMA, read_snapshot
from batocera_gow.builder.inventory.saved import STOCK_LAYER_BYTES
from batocera_gow.builder.stock.assembly import STOCK_EXTRACTION_SCHEMA
from batocera_gow.builder.stock.layers import STOCK_BASE_FORMAT, stock_base_layers
from batocera_gow.host.build import official, storage, toolchain
from batocera_gow.host.build import verification as image_verification
from batocera_gow.host.build.contracts import (
    BuildContext,
    BuildError,
    build_record,
    build_text,
)
from batocera_gow.host.build.image import ImagePackager
from batocera_gow.host.output.records import atomic_record
from batocera_gow.host.output.retention import OutputRetention
from batocera_gow.host.remote_payload.contracts import SOURCE_URL


def verified_stock_base(
    build: BuildContext, release: dict[str, object]
) -> dict[str, object] | None:
    """Reuse proof only for this exact official input, format and resident OCI.

    Derived builds call this without reading/extracting official image bytes.
    Missing or changed selection/format requires explicit base creation.
    Corrupt evidence or an unavailable exact image refuses, never retries.
    """
    directory = build.paths.assert_local(
        "output/gow-full-x86/stock-bases/" + build.selection.profile
    )
    selected = directory / "base-selection.json"
    if not selected.exists():
        return None
    record = build_record(json.loads(selected.read_text(encoding="utf-8")))
    expected = {
        "schema": 1,
        "role": "stock-base",
        "assembly_format": STOCK_BASE_FORMAT,
        "inventory_schema": INVENTORY_SCHEMA,
        "selection": build.selection.record(),
        "input_md5": release["compressed_md5"],
        "input_sha256": release["compressed_sha256"],
    }
    if any(record.get(key) != value for key, value in expected.items()):
        return None
    image = build_text(record.get("image_id"))
    proof_path = build.paths.assert_local(build_text(record.get("verification")))
    proof = build_record(json.loads(proof_path.read_text(encoding="utf-8")))
    if (
        proof.get("image") != image
        or proof.get("layers") != record.get("layers")
        or proof.get("share_verified") is not True
    ):
        message = "Stock base verification does not identify the selected base"
        raise BuildError(message)
    raw: object = json.loads(
        build.run(
            [*build.docker, "image", "inspect", image],
            capture=True,
        )
    )
    if not isinstance(raw, list) or len(raw) != 1:
        message = "Exact verified stock base is unavailable"
        raise BuildError(message)
    actual = build_record(raw[0])
    labels = build_record(build_record(actual.get("Config")).get("Labels"))
    if (
        actual.get("Id") != image
        or build_record(actual.get("RootFS")).get("Layers") != record.get("layers")
        or labels.get("io.gow.full-x86.role") != "stock-base"
        or labels.get("io.gow.full-x86.base-format") != str(STOCK_BASE_FORMAT)
        or labels.get("io.gow.full-x86.input.sha256") != release["compressed_sha256"]
    ):
        message = "Resident stock base differs from exact verified configuration/layers"
        raise BuildError(message)
    return record


def retained_stock_owner(build: BuildContext, assembly: Path) -> Path:
    """Restrict recovery to canonical owned generations and regular references."""
    candidate = assembly if assembly.is_absolute() else build.root / assembly
    if candidate != candidate.resolve(strict=True) or not candidate.is_dir():
        message = "Retained stock assembly must be a canonical directory"
        raise BuildError(message)
    relative = candidate.relative_to(build.output)
    parts = relative.parts
    owned = False
    match parts:
        case ("stock-bases", profile, generation, _) if (
            profile == build.selection.profile
            and re.fullmatch(r"build-[0-9a-f]{32}", generation)
        ):
            owned = True
        case (generation, _) if re.fullmatch(r"attempt-[0-9a-f]{32}", generation):
            marker = candidate.parent / ".build-owner.json"
            if marker.is_file() and not marker.is_symlink():
                owned = build_record(
                    json.loads(marker.read_text(encoding="utf-8"))
                ) == {
                    "schema": 1,
                    "owner": "batocera-gow-build",
                    "attempt": generation,
                }
    if (
        not owned
        or re.fullmatch(r"assembly-[0-9a-f]{32}", candidate.name) is None
        or candidate.stat().st_uid != os.getuid()
    ):
        message = "Retained stock assembly has no supported output owner"
        raise BuildError(message)
    inputs = [
        candidate.parent / "image-selection.json",
        *(
            candidate / name
            for name in (
                "assembly-manifest.json",
                "stock-manifest.json",
                "share-manifest.json",
                "stock-root.tar",
                "stock-share.tar",
            )
        ),
    ]
    if any(
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_uid not in (0, os.getuid())
        for path in inputs
    ):
        message = "Retained stock assembly references are incomplete"
        raise BuildError(message)
    return candidate


def retained_stock_assembly(
    build: BuildContext, assembly: Path, release: dict[str, object]
) -> Path:
    """Admit explicit complete extraction references, never prior base proof."""
    candidate = retained_stock_owner(build, assembly)
    selection = build_record(
        json.loads(
            (candidate.parent / "image-selection.json").read_text(encoding="utf-8")
        )
    )
    manifest = build_record(
        json.loads((candidate / "assembly-manifest.json").read_text(encoding="utf-8"))
    )
    expected = {
        "input_md5": release["compressed_md5"],
        "input_sha256": release["compressed_sha256"],
        "upstream_revision": release.get("upstream_revision"),
        **{
            key: build.selection.record()[key]
            for key in ("release", "cpu_variant", "display_backend")
        },
    }
    if selection != build.selection.record() or any(
        manifest.get(key) != value for key, value in expected.items()
    ):
        message = "Retained stock assembly differs from the official input"
        raise BuildError(message)
    squashfs = build_record(manifest.get("squashfs"))
    if manifest.get("schema") != STOCK_EXTRACTION_SCHEMA or set(squashfs) != {
        "batocera",
        "rufomaculata",
    }:
        message = "Retained stock extraction contract is incompatible"
        raise BuildError(message)
    for layer in squashfs.values():
        geometry = build_record(layer)
        for field in ("bytes_used", "inode_count", "estimated_expanded_bytes"):
            value = geometry.get(field)
            if type(value) is not int or value <= 0:
                message = "Retained stock extraction geometry is incomplete"
                raise BuildError(message)
    retained_stock_archives(candidate, manifest)
    return candidate


def retained_stock_archives(candidate: Path, manifest: dict[str, object]) -> None:
    """Require complete compatible inventories and canonical archive members."""
    if any(
        (candidate / name).exists() or (candidate / name).is_symlink()
        for name in (
            "release.img",
            "fat",
            "root",
            "batocera",
            "rufomaculata",
            "share-inventory-root",
            "guestfs-cache",
            "tmp",
        )
    ):
        message = "Retained stock extraction is unfinished"
        raise BuildError(message)
    for stem in ("stock", "share"):
        snapshot = read_snapshot(candidate / (stem + "-manifest.json"))
        if snapshot["schema"] != INVENTORY_SCHEMA or "/" not in snapshot["entries"]:
            message = "Retained stock inventory is incompatible"
            raise BuildError(message)
        if stem == "stock" and manifest.get("stock_paths") != len(snapshot["entries"]):
            message = "Retained stock inventory is incomplete"
            raise BuildError(message)
        archive = candidate / (
            "stock-root.tar" if stem == "stock" else "stock-share.tar"
        )
        try:
            validate_tar(archive)
            with tarfile.open(archive, "r:") as stream:
                names = {
                    (
                        "/"
                        if member.name in (".", "./")
                        else "/" + str(PurePosixPath(member.name)).removeprefix("./")
                    )
                    for member in stream
                }
        except tarfile.TarError as error:
            message = "Retained stock archive is incomplete"
            raise BuildError(message) from error
        if names != snapshot["entries"].keys():
            message = "Retained stock archive and inventory disagree"
            raise BuildError(message)


def stock_base(
    build: BuildContext, *, builder: str, assembly: Path | None = None
) -> str:
    """Create or reuse a local verified base without Nix, registry or app effects.

    The explicitly provisioned builder must be an immutable local image ID.
    Existing conservative assembly and verification storage guards still
    apply. Failures retain owned artifacts and never change the selection.
    """
    if re.fullmatch(r"sha256:[0-9a-f]{64}", builder) is None:
        message = "Stock base creation requires an exact provisioned local builder ID"
        raise BuildError(message)
    lifecycle = OutputRetention(build.root, build.docker, build.env)
    with lifecycle.locked():
        release = official.release_input(build)
        image, sha256 = official.download(build=build, release=release, stock_base=True)
        retained = (
            retained_stock_assembly(build=build, assembly=assembly, release=release)
            if assembly is not None
            else None
        )
        reused = verified_stock_base(build, release)
        if reused is not None:
            return build_text(reused.get("image_id"))
        directory = build.paths.assert_local(
            "output/gow-full-x86/stock-bases/" + build.selection.profile
        )
        directory.mkdir(parents=True, exist_ok=True)
        source = build.source_identity()
        build_id = source.build_id
        attempt = directory / ("build-" + build_id)
        attempt.mkdir()
        previous = build.output
        build.output = attempt
        try:
            build.save("image-selection.json", build.selection.record())
            build.storage_admission(
                {
                    "assembly-preflight": {
                        role: {"bytes": 0, "inodes": 0}
                        for role in ("state", "docker", "image_store", "docker_tmp")
                    },
                },
                name="assembly-storage-admission.json",
            )
            if retained is None:
                assembly = toolchain.assemble(
                    build=build, image=image, builder=builder, closure_bytes=0
                )
            else:
                assembly = retained
                build.save(
                    "assembly-recovery.json",
                    {
                        "assembly": assembly.relative_to(build.root).as_posix(),
                        "extraction_schema": STOCK_EXTRACTION_SCHEMA,
                        "input_sha256": sha256,
                        "assembly_format": STOCK_BASE_FORMAT,
                    },
                )
            layers_directory = attempt / "layers"
            layers_directory.mkdir()
            layers = stock_base_layers(
                stock_root=assembly / "stock-root.tar",
                seed=assembly / "stock-share.tar",
                output=layers_directory,
            )
            storage.admit_base_storage(build=build, layers=layers, assembly=assembly)
            tag = "batocera-gow-stock-base:" + build.selection.immutable_tag(build_id)
            labels = {
                "org.opencontainers.image.source": SOURCE_URL,
                "org.opencontainers.image.version": build.selection.release,
                "io.gow.full-x86.role": "stock-base",
                "io.gow.full-x86.base-format": str(STOCK_BASE_FORMAT),
                "io.gow.full-x86.build-id": build_id,
                "org.opencontainers.image.revision": source.revision,
                "io.gow.full-x86.source.kind": source.kind,
                "io.gow.full-x86.input.sha256": sha256,
                "io.gow.full-x86.input.md5": build_text(release.get("compressed_md5")),
            }
            loaded = ImagePackager(
                docker=build.docker,
                root=build.root,
                env=build.env,
            ).load_layers(layers=layers, tag=tag, labels=labels, stock_base=True)
            verification = image_verification.verify_stock_base(
                build=build,
                loaded=loaded,
                assembly=assembly,
                builder=builder,
                layers=layers,
            )
            record = {
                "schema": 1,
                "role": "stock-base",
                "build_id": build_id,
                "adapter_revision": source.revision,
                "source_kind": source.kind,
                "assembly_format": STOCK_BASE_FORMAT,
                "inventory_schema": INVENTORY_SCHEMA,
                "selection": build.selection.record(),
                "input_md5": release["compressed_md5"],
                "input_sha256": sha256,
                "image_id": loaded.image_id,
                "layers": list(loaded.layers),
                "local_image": tag,
                "builder": builder,
                "verification": (verification / "inventory-verification.json")
                .relative_to(build.root)
                .as_posix(),
                "assembly": (assembly / "assembly-manifest.json")
                .relative_to(build.root)
                .as_posix(),
                "stock": (assembly / "stock-manifest.json")
                .relative_to(build.root)
                .as_posix(),
                "share": (assembly / "share-manifest.json")
                .relative_to(build.root)
                .as_posix(),
                "physical_layers": [
                    {
                        "path": layer.relative_to(build.root).as_posix(),
                        "bytes": layer.stat().st_size,
                    }
                    for layer in layers
                ],
                "physical_layer_limit_bytes": STOCK_LAYER_BYTES,
            }
            build.save("base-verification.json", record)
            atomic_record(directory / "base-selection.json", record)
            return loaded.image_id
        finally:
            build.output = previous
