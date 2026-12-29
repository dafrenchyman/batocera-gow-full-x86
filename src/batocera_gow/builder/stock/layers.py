"""Complete stock archives and physical metadata-preserving layer writes."""

import os
import tarfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.builder.inventory.archives import validate_tar
from batocera_gow.builder.inventory.saved import STOCK_LAYER_BYTES
from batocera_gow.builder.stock.process import require_space, run
from batocera_gow.common.storage import admit_storage, storage_observation

# Bump when extraction, metadata preservation or stock layer layout changes.
STOCK_BASE_FORMAT = 2


def walk_types(root: Path) -> dict[str, bool]:
    """List path kinds without following absolute or relative stock symlinks."""
    entries: dict[str, bool] = {}
    pending = [(Path(root), "")]
    while pending:
        directory, prefix = pending.pop()
        with os.scandir(directory) as children:
            for child in children:
                relative = prefix + child.name
                is_directory = child.is_dir(follow_symlinks=False)
                entries[relative] = is_directory
                if is_directory:
                    pending.append((Path(child.path), relative + "/"))
    return entries


def path_conflicts(
    secondary: Mapping[str, bool], main: Mapping[str, bool]
) -> list[str]:
    """Only real directories may be shared by the two whole-root layers."""
    return sorted(
        name
        for name in secondary.keys() & main.keys()
        if not (secondary[name] and main[name])
    )


def extract_archive(archive: Path, root: Path) -> None:
    """Extract a validated archive while retaining stock metadata."""
    validate_tar(archive)
    run(
        [
            "tar",
            "-xf",
            archive,
            "-C",
            root,
            "--numeric-owner",
            "--same-owner",
            "--same-permissions",
            "--acls",
            "--xattrs",
            "--xattrs-include=*",
            "--delay-directory-restore",
        ]
    )


def stock_base_layers(
    *, stock_root: Path, seed: Path, output: Path, limit: int = STOCK_LAYER_BYTES
) -> list[Path]:
    """Split complete stock at member boundaries without rewriting PAX metadata.

    Original directory records precede each layer's children so extraction can
    defer their metadata restoration until traversal-bearing symlinks settle.
    Hardlinks retain their order and may target an earlier stock layer.
    The final seed layer contains no project code or dependency binaries.
    """
    if any(output.iterdir()):
        message = "stock layer output must be fresh"
        raise ValueError(message)
    validate_tar(stock_root)
    validate_tar(seed)
    directories, groups = _stock_layer_groups(stock_root=stock_root, limit=limit)
    directory_bytes = sum(member_bytes(member) for member in directories)
    if seed.stat().st_size + directory_bytes + 20480 > limit:
        message = "complete SHARE exceeds physical layer limit"
        raise ValueError(message)
    needed = (
        stock_root.stat().st_size
        + seed.stat().st_size
        + directory_bytes * (len(groups) + 1)
        + 40960
    )
    require_space(output, needed)
    admit_storage(
        {"layers": storage_observation(output)},
        {"physical-layers": {"layers": {"bytes": needed, "inodes": len(groups) + 1}}},
    )
    layers: list[Path] = []
    for index, group in enumerate(groups):
        path = output / f"stock-{index:03d}.tar"
        _write_stock_layer(
            stock_root=stock_root,
            destination=path,
            members=[*directories, *group],
        )
        layers.append(path)
    path = output / "stock-share.tar"
    _write_share_layer(seed=seed, destination=path, directories=directories)
    layers.append(path)
    if any(layer.stat().st_size > limit for layer in layers):
        message = "exported stock layer exceeds physical layer limit"
        raise ValueError(message)
    return layers


def member_bytes(member: tarfile.TarInfo) -> int:
    """Include the original extended headers and padded payload."""
    return member.offset_data - member.offset + ((member.size + 511) // 512) * 512


def _stock_layer_groups(
    *, stock_root: Path, limit: int
) -> tuple[list[tarfile.TarInfo], list[list[tarfile.TarInfo]]]:
    directories: list[tarfile.TarInfo] = []
    files: list[tarfile.TarInfo] = []
    with tarfile.open(stock_root, "r:") as archive:
        for member in archive:
            if member.sparse is not None or archive.pax_headers:
                message = "stock splitting requires ordinary local-PAX archive records"
                raise ValueError(message)
            (directories if member.isdir() else files).append(member)
    allowance = limit - sum(member_bytes(member) for member in directories) - 10240
    if allowance <= 0 or any(member_bytes(member) > allowance for member in files):
        message = "stock member or directory metadata exceeds physical layer limit"
        raise ValueError(message)
    groups: list[list[tarfile.TarInfo]] = [[]]
    used = 0
    for member in files:
        size = member_bytes(member)
        if used + size > allowance:
            groups.append([])
            used = 0
        groups[-1].append(member)
        used += size
    return directories, groups


def _write_stock_layer(
    *, stock_root: Path, destination: Path, members: Sequence[tarfile.TarInfo]
) -> None:
    """Copy each complete original header/payload record in bounded memory."""
    with stock_root.open("rb") as source, destination.open("xb") as stream:
        for member in members:
            source.seek(member.offset)
            remaining = member_bytes(member)
            while remaining:
                block = source.read(min(remaining, 8 * 1024 * 1024))
                if not block:
                    message = "stock archive changed during layer construction"
                    raise ValueError(message)
                stream.write(block)
                remaining -= len(block)
        stream.write(b"\0" * 1024)


def _write_share_layer(
    *, seed: Path, destination: Path, directories: Sequence[tarfile.TarInfo]
) -> None:
    """Add only the complete SHARE archive and restore original stock parents."""
    stock_parents = {str(Path(member.name)): member for member in directories}
    root_member = stock_parents.get(".")
    if root_member is None:
        message = "complete stock archive requires its root metadata"
        raise ValueError(message)
    with tarfile.open(destination, "w", format=tarfile.PAX_FORMAT) as archive:
        for name in ("opt", "opt/gow-full-x86"):
            if name in stock_parents:
                continue
            member = tarfile.TarInfo(name)
            member.uid, member.gid = root_member.uid, root_member.gid
            member.type, member.mode = tarfile.DIRTYPE, 0o755
            archive.addfile(member)
        member = tarfile.TarInfo("opt/gow-full-x86/stock-share.tar")
        member.uid, member.gid = root_member.uid, root_member.gid
        member.mode, member.size = 0o644, seed.stat().st_size
        with seed.open("rb") as source:
            archive.addfile(member, source)
        for name in (".", "opt"):
            if name in stock_parents:
                archive.addfile(stock_parents[name])
