"""Guarded retirement of exactly owned assembly products."""

import shutil
from pathlib import Path


def clean_failed_assembly(output: Path) -> None:
    """Remove only recognized generated products from a failed fresh assembly.

    The host must establish ownership and freshness before mounting this output.
    Success records, unknown members and symlinked roots refuse all deletion.
    Symlink children are unlinked without traversing their targets.
    """
    if output.is_symlink() or not output.is_dir():
        message = "failed assembly cleanup requires a real owned directory"
        raise ValueError(message)
    generated = {
        "tmp",
        "release.img",
        "fat",
        "partitions.json",
        "rufomaculata",
        "batocera",
        "root",
        "guestfs-cache",
        "stock-share.tar",
        "share-inventory-root",
        "share-manifest.json",
        "stock-manifest.json",
        "stock-root.tar",
        "builder-packages.tsv",
    }
    children = list(output.iterdir())
    if not {child.name for child in children} <= generated:
        message = "refusing cleanup of successful or unrecognized staging content"
        raise ValueError(message)
    for child in children:
        if child.is_symlink() or not child.is_dir():
            child.unlink()
        else:
            shutil.rmtree(child)


def retire_assembly_product(output: Path, name: str) -> None:
    """Remove one host-authorized generated payload without touching siblings.

    The host must prove generation ownership and non-use before invoking this
    privileged fallback. Unknown names, symlink roots and symlink payloads
    refuse deletion. Missing payloads are already retired.
    """
    generated = {
        "stock-root.tar",
        "stock-share.tar",
        "final-root.tar",
        "dependency.tar",
        "compiled.tar",
        "project.tar",
        "staging",
        "image-save.tar",
        "filesystem-layer.tar",
        "release.img",
        "fat",
        "root",
        "batocera",
        "rufomaculata",
        "share-inventory-root",
        "guestfs-cache",
        "tmp",
        "unpacked",
        "bridge.tar",
    }
    if output.is_symlink() or not output.is_dir():
        message = "retirement requires a real owned directory"
        raise ValueError(message)
    if name not in generated:
        message = "refusing retirement of unrecognized payload"
        raise ValueError(message)
    payload = output / name
    if payload.is_symlink():
        message = "refusing retirement of symlink payload"
        raise ValueError(message)
    if not payload.exists():
        return
    if payload.is_file():
        payload.unlink()
    elif payload.is_dir():
        shutil.rmtree(payload)
    else:
        message = "refusing retirement of nonregular payload"
        raise ValueError(message)
