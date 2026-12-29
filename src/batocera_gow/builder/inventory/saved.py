"""Read exact Docker-save layouts and copy identity-checked physical layers."""

import hashlib
import json
import shutil
import tarfile
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from batocera_gow.builder.inventory.records import mapping, string

# Uncompressed stock layers leave room below GHCR's 10GB compressed-layer cap.
STOCK_LAYER_BYTES = 9_000_000_000


def saved_image_layer(archive: Path, output: Path) -> Path:
    """Copy the sole Docker-save layer byte-for-byte without extracting it."""
    with tarfile.open(archive, "r:*") as saved:
        manifest_file = saved.extractfile("manifest.json")
        if manifest_file is None:
            message = "Docker save archive has no manifest"
            raise ValueError(message)
        with manifest_file:
            manifests = json.load(manifest_file)
        if not isinstance(manifests, list) or len(manifests) != 1:
            message = "inventory requires one flattened filesystem layer"
            raise ValueError(message)
        layers = mapping(manifests[0]).get("Layers")
        if not isinstance(layers, list) or len(layers) != 1:
            message = "inventory requires one flattened filesystem layer"
            raise ValueError(message)
        member = saved.getmember(string(layers[0]))
        if not member.isfile():
            message = "saved filesystem layer is not a regular file"
            raise ValueError(message)
        if shutil.disk_usage(output).free < member.size * 2:
            message = (
                f"inventory needs at least {member.size * 2} additional bytes "
                "for layer and unpack"
            )
            raise ValueError(message)
        source = saved.extractfile(member)
        if source is None:
            message = "saved filesystem layer is missing"
            raise ValueError(message)
        layer = output / "filesystem-layer.tar"
        with source, layer.open("xb") as destination:
            shutil.copyfileobj(source, destination, 8 * 1024 * 1024)
    return layer


def saved_image_layers(
    *, archive: Path, output: Path, expected_image: str, expected_layers: Sequence[str]
) -> list[Path]:
    """Read and verify the actual saved config and every ordered OCI diff ID.

    Only intrinsic image identities are calculated. A filename, tag or layer
    count cannot substitute for config and complete ordered-layer equality.
    """
    with tarfile.open(archive, "r:") as saved:
        config, layer_members = saved_base_layout(
            saved=saved,
            expected_image=expected_image,
            expected_layers=expected_layers,
        )
        needed = sum(member.size for member in layer_members) * 2 + 1024**3
        if shutil.disk_usage(output).free < needed:
            message = f"saved base verification needs {needed} additional bytes"
            raise ValueError(message)
        (output / "image-config.json").write_bytes(config)
        result: list[Path] = []
        for index, (member, identity) in enumerate(
            zip(layer_members, expected_layers, strict=True)
        ):
            path = output / f"filesystem-layer-{index:03d}.tar"
            copy_image_layer(saved=saved, member=member, path=path, identity=identity)
            result.append(path)
    return result


def _saved_bytes(saved: tarfile.TarFile, name: str) -> bytes:
    member = saved.getmember(name)
    if not member.isfile() or member.size > 16 * 1024 * 1024:
        message = "invalid saved image configuration or manifest"
        raise ValueError(message)
    stream = saved.extractfile(member)
    if stream is None:
        message = "saved image configuration or manifest missing"
        raise ValueError(message)
    with stream:
        return stream.read()


def saved_base_layout(
    *, saved: tarfile.TarFile, expected_image: str, expected_layers: Sequence[str]
) -> tuple[bytes, list[tarfile.TarInfo]]:
    """Admit one saved image and its exact config and ordered physical layers."""
    members: list[tarfile.TarInfo] = []
    for member in saved:
        members.append(member)
        # Skip physical bodies without TarFile.next's trailing-byte read.
        saved.fileobj.seek(saved.offset)
    names = [member.name for member in members]
    if len(set(names)) != len(names):
        message = "duplicate saved image member"
        raise ValueError(message)
    for member in members:
        name = PurePosixPath(member.name)
        if name.is_absolute() or ".." in name.parts:
            message = "unsafe saved image path"
            raise ValueError(message)
    manifests: object = json.loads(_saved_bytes(saved, "manifest.json"))
    if not isinstance(manifests, list) or len(manifests) != 1:
        message = "base verification requires exactly one saved image"
        raise ValueError(message)
    manifest = mapping(manifests[0])
    encoded = _saved_bytes(saved, string(manifest.get("Config")))
    if "sha256:" + hashlib.sha256(encoded).hexdigest() != expected_image:
        message = "saved image configuration identity mismatch"
        raise ValueError(message)
    config = mapping(json.loads(encoded))
    identities = mapping(config.get("rootfs")).get("diff_ids")
    if not expected_layers or identities != list(expected_layers):
        message = "saved image ordered layer identity mismatch"
        raise ValueError(message)
    layers = manifest.get("Layers")
    if not isinstance(layers, list) or len(layers) != len(expected_layers):
        message = "saved image ordered layer count mismatch"
        raise ValueError(message)
    layer_members = [saved.getmember(string(name)) for name in layers]
    if any(
        not member.isfile() or member.size > STOCK_LAYER_BYTES
        for member in layer_members
    ):
        message = "saved physical layer is invalid or exceeds publication limit"
        raise ValueError(message)
    return encoded, layer_members


def copy_image_layer(
    *, saved: tarfile.TarFile, member: tarfile.TarInfo, path: Path, identity: str
) -> None:
    """Copy one saved layer exclusively and verify its intrinsic DiffID."""
    source = saved.extractfile(member)
    if source is None:
        message = "saved image layer missing"
        raise ValueError(message)
    digest = hashlib.sha256()
    with source, path.open("xb") as destination:
        for block in iter(lambda: source.read(8 * 1024 * 1024), b""):
            digest.update(block)
            destination.write(block)
    if "sha256:" + digest.hexdigest() != identity:
        message = "saved image ordered layer bytes mismatch"
        raise ValueError(message)
