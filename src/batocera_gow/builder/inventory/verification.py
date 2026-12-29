"""Verify saved stock bases or derived additions with their original evidence."""

import json
import shutil
import tarfile
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.builder.inventory.additive import admit_additive_layers
from batocera_gow.builder.inventory.archives import (
    admit_stock_layer,
    extract_layer,
    validate_tar,
)
from batocera_gow.builder.inventory.records import mapping, read_snapshot
from batocera_gow.builder.inventory.saved import (
    copy_image_layer,
    saved_base_layout,
    saved_image_layers,
)
from batocera_gow.builder.inventory.snapshot import Inventory, compare_file


def verify_base_archive(  # noqa: PLR0913
    *,
    archive: Path,
    stock_root: Path,
    stock_share: Path,
    reference: Path,
    share_reference: Path,
    output: Path,
    expected_image: str,
    expected_layers: Sequence[str],
) -> dict[str, object]:
    """Verify complete saved stock/boot/SHARE bytes and metadata in isolation.

    The caller owns the fresh destination and retains the official extraction
    archives until this comparison succeeds. No application image is admitted
    as a base: the only additions are the complete SHARE seed and its parents.
    """
    if any(output.iterdir()):
        message = "base verification output must be fresh"
        raise ValueError(message)
    layers = saved_image_layers(
        archive=archive,
        output=output,
        expected_image=expected_image,
        expected_layers=expected_layers,
    )
    root = output / "unpacked"
    root.mkdir()
    entries: dict[str, tarfile.TarInfo] = {}
    for layer in layers:
        admit_stock_layer(layer=layer, entries=entries)
        extract_layer(archive=layer, root=root)
    stock = read_snapshot(reference)
    candidate = Inventory(root).capture()
    allowed = {"/opt", "/opt/gow-full-x86", "/opt/gow-full-x86/stock-share.tar"}
    if candidate["entries"].keys() - stock["entries"].keys() - allowed:
        message = "stock base contains non-stock project or dependency content"
        raise ValueError(message)
    result: dict[str, object] = dict(
        Inventory.compare_archive(
            archive=stock_root,
            reference=stock,
            root=root,
        )
    )
    seed = root / "opt/gow-full-x86/stock-share.tar"
    compare_file(stock_share, seed)
    seed_root = output / "share"
    seed_root.mkdir()
    validate_tar(seed)
    extract_layer(archive=seed, root=seed_root)
    share = read_snapshot(share_reference)
    if Inventory(seed_root).capture() != share:
        message = "complete SHARE metadata changed"
        raise ValueError(message)
    Inventory.compare_archive(archive=stock_share, reference=share, root=seed_root)
    result.update(
        image=expected_image, layers=list(expected_layers), share_verified=True
    )
    (output / "inventory-verification.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    shutil.rmtree(root)
    shutil.rmtree(seed_root)
    for layer in layers:
        layer.unlink()
    return result


def verify_derived_archive(  # noqa: PLR0913
    *,
    archive: Path,
    output: Path,
    expected_image: str,
    expected_layers: Sequence[str],
    base_layers: Sequence[str],
    stock: Path,
    base_share_layer: Path,
) -> dict[str, object]:
    """Verify an actual Docker save while borrowing unchanged base-layer proof.

    Only added layer bodies are copied and hashed. The caller owns a fresh
    output directory and the saved archive; neither is extracted. Retained
    config and report bind admission to the complete ordered image identity.

    Raises:
        ValueError: If the exact base prefix, physical layout, added bytes,
            normal startup configuration or additive admission is invalid.
    """
    if (
        not base_layers
        or len(base_layers) >= len(expected_layers)
        or list(expected_layers[: len(base_layers)]) != list(base_layers)
    ):
        message = "derived image requires an exact nonempty base layer prefix"
        raise ValueError(message)
    if any(output.iterdir()):
        message = "derived verification output must be fresh"
        raise ValueError(message)
    with (
        archive.open("rb", buffering=0) as source,
        tarfile.open(fileobj=source, mode="r:") as saved,
    ):
        encoded, members = saved_base_layout(
            saved=saved, expected_image=expected_image, expected_layers=expected_layers
        )
        config = mapping(json.loads(encoded))
        startup = mapping(config.get("config"))
        if (
            config.get("architecture") != "amd64"
            or config.get("os") != "linux"
            or mapping(config.get("rootfs")).get("type") != "layers"
            or startup.get("User") != "0"
            or startup.get("WorkingDir") != "/"
            or startup.get("Env")
            != [
                "GOW_FULL_X86_EXPERIMENT=1",
                "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            ]
            or startup.get("Entrypoint")
            != [
                "/usr/bin/python3",
                "/opt/gow-full-x86/startup.py",
                "--",
                "/opt/gow-full-x86/entrypoint.sh",
            ]
            or startup.get("Cmd") != ["/opt/gow-full-x86/frontend.sh"]
            or startup.get("Volumes")
            or startup.get("OnBuild")
        ):
            message = "derived image configuration does not preserve normal startup"
            raise ValueError(message)
        added = members[len(base_layers) :]
        needed = sum(member.size for member in added) + len(encoded) + 1024**2
        if shutil.disk_usage(output).free < needed:
            message = f"derived verification needs {needed} additional bytes"
            raise ValueError(message)
        layers: list[Path] = []
        for index in range(len(base_layers), len(members)):
            path = output / f"filesystem-layer-{index:03d}.tar"
            copy_image_layer(
                saved=saved,
                member=members[index],
                path=path,
                identity=expected_layers[index],
            )
            layers.append(path)
    result = admit_additive_layers(
        layers=layers, stock=stock, base_share_layer=base_share_layer
    )
    metadata = mapping(result["archive_metadata"])
    metadata.update(
        image=expected_image, diff_ids=list(expected_layers[len(base_layers) :])
    )
    result["archive_metadata"] = metadata
    result.update(
        image=expected_image,
        layers=list(expected_layers),
        base_layers=list(base_layers),
    )
    (output / "image-config.json").write_bytes(encoded)
    (output / "inventory-verification.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    return result
