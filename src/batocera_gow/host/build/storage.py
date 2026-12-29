"""Consuming-filesystem admission for base and derived build phases."""

import json
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.host.build.contracts import BuildContext, BuildError, build_record


def admit_base_storage(
    build: BuildContext, *, layers: Sequence[Path], assembly: Path, loaded: bool = False
) -> None:
    """Admit coexistence and retain the prior floor on every real consumer."""
    payload = sum(layer.stat().st_size for layer in layers)
    stock_paths = build_record(
        json.loads((assembly / "assembly-manifest.json").read_text(encoding="utf-8"))
    ).get("stock_paths")
    if type(stock_paths) is not int or stock_paths <= 0:
        message = "Stock inode admission requires the complete assembly inventory"
        raise BuildError(message)
    share = build_record(
        json.loads((assembly / "share-manifest.json").read_text(encoding="utf-8"))
    )
    share_paths = len(build_record(share.get("entries")))
    if share_paths == 0 or not layers:
        message = "Complete SHARE and physical-layer inventory is unavailable"
        raise BuildError(message)
    copied_paths = stock_paths + share_paths
    # Snapshotters may retain a directory inode per physical layer.
    store_paths = stock_paths * len(layers) + share_paths
    # Match assembly's allowance for block rounding, directories and xattrs.
    unpacked_bytes = payload + copied_paths * 8192
    store_bytes = payload + store_paths * 8192
    # Saved archive, copied physical layers and unpacked stock coexist with
    # the loaded image and daemon import temporary. Existing allocations
    # and recovery images already reduce the observed available allowance.
    phases: dict[str, object] = {
        "load-save-verification": {
            "state": {
                "bytes": payload * 2 + unpacked_bytes,
                "inodes": copied_paths * 3 + len(layers),
            },
            "image_store": {
                "bytes": 0 if loaded else store_bytes,
                "inodes": 0 if loaded else store_paths,
            },
            "docker_tmp": {
                "bytes": 0 if loaded else store_bytes,
                "inodes": 0 if loaded else store_paths,
            },
            "docker": {"bytes": 1024**3, "inodes": 10000},
        },
    }
    # Keep the earlier five-payload + 1GiB and inode floor independently on
    # distinct filesystems without counting that floor four times on aliases.
    if not loaded:
        for role in ("state", "docker", "image_store", "docker_tmp"):
            phases["minimum-" + role] = {
                role: {
                    "bytes": payload * 5 + 1024**3,
                    "inodes": stock_paths * 5 + 10000,
                },
            }
    build.storage_admission(
        phases,
        name="verification-storage-admission.json"
        if loaded
        else "storage-admission.json",
    )


def admit_derived_storage(
    build: BuildContext,
    *,
    layers: Sequence[Path],
    additions: Sequence[Path],
    stock_paths: int,
    added_paths: int,
) -> None:
    """Admit daemon import and temporary peaks, not merely TAR wire bytes."""
    payload = sum(layer.stat().st_size for layer in layers)
    added = sum(layer.stat().st_size for layer in additions)
    import_paths = (stock_paths + added_paths) * len(layers)
    directory_allowance = import_paths * 8192
    phases: dict[str, object] = {
        "load": {
            # Layer TARs and prior recovery allocations already reduce
            # observed free space. This phase creates only compact reports.
            "state": {"bytes": 16 * 1024**2, "inodes": 4096},
            "image_store": {
                "bytes": added + directory_allowance,
                "inodes": import_paths,
            },
            "docker_tmp": {
                "bytes": payload * 2 + directory_allowance,
                "inodes": import_paths,
            },
            "docker": {"bytes": 1024**3, "inodes": 10000},
        },
    }
    for role in ("state", "docker", "image_store", "docker_tmp"):
        phases["minimum-" + role] = {
            role: {
                "bytes": payload * 5 + 1024**3,
                "inodes": stock_paths * 5 + 10000,
            },
        }
    build.storage_admission(phases, name="storage-admission.json")
