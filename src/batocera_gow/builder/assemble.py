"""Assemble both complete official root layers, the complete FAT tree, and SHARE."""

import argparse
import gzip
import hashlib
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tarfile
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

from batocera_gow.builder.inventory import (
    STOCK_LAYER_BYTES,
    Inventory,
    checked_local,
    compare_file,
    mapping,
    read_object,
    string,
    validate_tar,
)
from batocera_gow.host.native_remote import admit_storage, storage_observation
from batocera_gow.host.output_retention import atomic_record
from batocera_gow.provenance import project_mounts
from batocera_gow.runtime.selection import ImageSelection, profile_selection

EFI_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
BASIC_TYPE = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"
LINUX_TYPE = "0fc63daf-8483-4772-8e79-3d69d8477de4"
STOCK_PARTITION_COUNT = 2
SQUASHFS_SUPERBLOCK_BYTES = 96
SQUASHFS_MAJOR_VERSION = 4
EXT4_SUPERBLOCK_OFFSET = 1024
EXT4_SUPERBLOCK_BYTES = 1024
EXT4_MAGIC = 0xEF53

# Bump when extraction, metadata preservation or stock layer layout changes.
STOCK_BASE_FORMAT = 2
# Version of the complete extraction/inventory contract, not physical ordering.
STOCK_EXTRACTION_SCHEMA = 2


class Partition(TypedDict):
    """Validated partition geometry, with offsets and lengths in bytes."""

    number: int
    start: int
    sectors: int
    offset: int
    bytes: int
    type: str
    name: str


def positive_integer(value: object, field: str) -> int:
    """Require a positive JSON integer, excluding booleans."""
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        msg = f"{field} must be a positive integer"
        raise ValueError(msg)
    return value


def validate_partitions(table: object, disk_size: int) -> list[Partition]:
    """Validate two GPT partitions using reported sector geometry and bounds."""
    positive_integer(disk_size, "disk size")
    table = mapping(mapping(table).get("partitiontable"))
    if table.get("label") != "gpt" or table.get("unit") != "sectors":
        msg = "expected a GPT table measured in sectors"
        raise ValueError(msg)
    sector = positive_integer(table.get("sectorsize"), "sector size")
    if sector not in (512, 1024, 2048, 4096):
        msg = "unsupported sector size"
        raise ValueError(msg)
    first = positive_integer(table.get("firstlba"), "first usable GPT sector")
    last = positive_integer(table.get("lastlba"), "last usable GPT sector")
    if first > last or (last + 1) * sector > disk_size:
        msg = "GPT usable bounds exceed disk"
        raise ValueError(msg)
    partitions = table.get("partitions")
    if not isinstance(partitions, list) or len(partitions) != STOCK_PARTITION_COUNT:
        msg = "expected exactly FAT boot and ext4 SHARE partitions"
        raise ValueError(msg)
    result: list[Partition] = []
    for index, raw_partition in enumerate(partitions, 1):
        partition = mapping(raw_partition)
        start = positive_integer(partition.get("start"), "partition start")
        size = positive_integer(partition.get("size"), "partition size")
        end = start + size
        if start < first or end - 1 > last or end * sector > disk_size:
            msg = "partition exceeds GPT/disk bounds"
            raise ValueError(msg)
        result.append(
            {
                "number": index,
                "start": start,
                "sectors": size,
                "offset": start * sector,
                "bytes": size * sector,
                "type": str(partition.get("type", "")).lower(),
                "name": string(partition.get("name", "")),
            }
        )
    ordered = sorted(result, key=lambda part: part["offset"])
    if ordered[0]["offset"] + ordered[0]["bytes"] > ordered[1]["offset"]:
        msg = "overlapping partitions"
        raise ValueError(msg)
    if result[0]["type"] not in (EFI_TYPE, BASIC_TYPE) or result[1]["type"] not in (
        LINUX_TYPE,
        BASIC_TYPE,
    ):
        msg = "unexpected boot/SHARE GPT partition types"
        raise ValueError(msg)
    return result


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


def squashfs_superblock(path: Path) -> dict[str, int]:
    """Read SquashFS v4 sizing without extraction or stock code execution."""
    with path.open("rb") as stream:
        block = stream.read(SQUASHFS_SUPERBLOCK_BYTES)
    if len(block) != SQUASHFS_SUPERBLOCK_BYTES or block[:4] != b"hsqs":
        msg = f"not a SquashFS image: {path}"
        raise ValueError(msg)
    inode_count = struct.unpack_from("<I", block, 4)[0]
    major = struct.unpack_from("<H", block, 28)[0]
    used = struct.unpack_from("<Q", block, 40)[0]
    if (
        major != SQUASHFS_MAJOR_VERSION
        or inode_count == 0
        or used < SQUASHFS_SUPERBLOCK_BYTES
        or used > path.stat().st_size
    ):
        msg = f"invalid SquashFS superblock: {path}"
        raise ValueError(msg)
    return {"bytes_used": used, "inode_count": inode_count}


def require_space(directory: Path, needed: int) -> None:
    """Refuse insufficient storage while retaining verified inputs."""
    free = shutil.disk_usage(directory).free
    if free < needed:
        msg = (
            f"insufficient storage: need {needed} remaining bytes, have {free}; "
            f"add {needed - free} bytes; verified input retained"
        )
        raise ValueError(msg)


def run(
    command: Sequence[str | Path],
    *,
    stdin_text: str | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute argv without a shell and propagate failures to its owner."""
    # Trusted tool argv is supplied by the builder/fixture boundary, never a shell.
    return subprocess.run(  # noqa: S603
        [str(arg) for arg in command], check=True, input=stdin_text, env=env, text=True
    )


class Assembler:
    """Own disposable stock extraction products within one fresh output."""

    def __init__(
        self, image: Path, output: Path, closure_bytes: int = 0, *, project_root: Path
    ) -> None:
        """Configure a fresh output, compressed disk and explicit input root."""
        self.image: Path = image
        self.output: Path = output
        self.project_root: Path = project_root
        self.closure_bytes: int = closure_bytes
        self.disk: Path = self.output / "release.img"
        self.boot: Path = self.output / "fat"
        self.root: Path = self.output / "root"
        self.partitions: list[Partition] = []
        self.boot_paths: int = 0
        self.storage_admissions: list[dict[str, object]] = []

    def _admit_storage(self, *, phase: str, needed: int, inodes: int) -> None:
        """Retain byte floors and check the actual builder writer's allowance."""
        require_space(self.output, needed)
        observed = storage_observation(self.output)
        demand = {phase: {"assembly": {"bytes": needed, "inodes": inodes}}}
        admitted = admit_storage({"assembly": observed}, demand)
        self.storage_admissions.append(
            {
                "observation": observed,
                "phases": demand,
                "admission": admitted,
            }
        )

    def decompressed_size(self) -> int:
        """Measure the complete decompressed disk before allocating products."""
        total = 0
        with gzip.open(self.image, "rb") as stream:
            for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                total += len(block)
        if total == 0:
            msg = "empty compressed disk image"
            raise ValueError(msg)
        return total

    def unpack_disk(self, disk_size: int) -> None:
        """Decompress and validate GPT geometry and both filesystem kinds."""
        # The first bound includes the decompressed image and one full FAT copy.
        # Expanded layer sizes are measured before either layer is extracted.
        self._admit_storage(
            phase="disk",
            needed=disk_size * 2 + self.closure_bytes * 3,
            inodes=16,
        )
        with gzip.open(self.image, "rb") as source, self.disk.open("xb") as destination:
            shutil.copyfileobj(source, destination, 8 * 1024 * 1024)
        table = json.loads(
            # A declared owned disk is data for Debian's fixed sfdisk executable.
            subprocess.check_output(  # noqa: S603
                ["/usr/sbin/sfdisk", "--json", str(self.disk)], text=True
            )
        )
        self.partitions = validate_partitions(table, self.disk.stat().st_size)
        for partition, expected in zip(self.partitions, ("vfat", "ext4"), strict=True):
            # Partition offsets were validated against the complete disk bounds.
            filesystem = subprocess.check_output(  # noqa: S603
                [
                    "/usr/sbin/blkid",
                    "-p",
                    "-O",
                    str(partition["offset"]),
                    "-S",
                    str(partition["bytes"]),
                    "-s",
                    "TYPE",
                    "-o",
                    "value",
                    str(self.disk),
                ],
                text=True,
            ).strip()
            if filesystem != expected:
                msg = (
                    f"partition {partition['number']}: expected {expected}, "
                    f"found {filesystem}"
                )
                raise ValueError(msg)
        (self.output / "partitions.json").write_text(
            json.dumps(table, indent=2) + "\n", encoding="utf-8"
        )

    def extract_boot(self) -> None:
        """Copy the complete FAT tree and require both root images."""
        # Bare recursive listing includes hidden/system entries and performs no
        # extraction. An unfamiliar transcript cannot establish an inode bound.
        listing = subprocess.check_output(  # noqa: S603
            [
                "/usr/bin/mdir",
                "-a",
                "-b",
                "-/",
                "-i",
                f"{self.disk}@@{self.partitions[0]['offset']}",
                "::*",
            ],
            text=True,
        ).splitlines()
        if not listing or any(not line.startswith("::/") for line in listing):
            message = "Complete FAT inode inventory is unavailable"
            raise ValueError(message)
        # Recursive mdir can omit ancestor directory rows. Every listed path
        # still consumes all its parents, including empty-directory entries.
        paths = {Path("/")}
        for line in listing:
            path = Path(line.removeprefix("::"))
            if ".." in path.parts:
                message = "Complete FAT inode inventory is unavailable"
                raise ValueError(message)
            paths.add(path)
            paths.update(path.parents)
        self.boot_paths = len(paths)
        self._admit_storage(
            phase="boot",
            needed=self.partitions[0]["bytes"],
            inodes=self.boot_paths * 2 + 16,
        )
        self.boot.mkdir()
        run(
            [
                "mcopy",
                "-s",
                "-p",
                "-m",
                "-i",
                f"{self.disk}@@{self.partitions[0]['offset']}",
                "::*",
                self.boot,
            ]
        )
        for filename in ("batocera", "rufomaculata"):
            image = self.boot / "boot" / filename
            if not image.is_file() or image.is_symlink():
                msg = f"required complete root layer missing: boot/{filename}"
                raise ValueError(msg)

    def layer_requirements(self) -> tuple[dict[str, dict[str, int]], int]:
        """Bound expanded archive and extraction storage for both full roots."""
        metadata: dict[str, dict[str, int]] = {}
        expanded = 0
        for name in ("batocera", "rufomaculata"):
            image = self.boot / "boot" / name
            superblock = squashfs_superblock(image)
            # Listing does not unpack, execute, or follow any release symlink.
            size = 0
            # The fixed listing tool reads only the declared stock layer image.
            with subprocess.Popen(  # noqa: S603
                ["/usr/bin/unsquashfs", "-lln", "-UTC", str(image)],
                stdout=subprocess.PIPE,
                text=True,
            ) as listing:
                if listing.stdout is None:
                    listing.kill()
                    message = "cannot open SquashFS listing pipe"
                    raise ValueError(message)
                with listing.stdout:
                    for line in listing.stdout:
                        match = re.match(
                            r"^[bcdlps-][rwxStTs-]{9}\s+\d+/\d+\s+(\d+)\s+", line
                        )
                        if match:
                            size += int(match.group(1))
                if listing.wait() != 0:
                    message = f"cannot list complete SquashFS: {name}"
                    raise ValueError(message)
            # Account for block rounding, xattrs, directory inodes and tar headers.
            size += superblock["inode_count"] * 8192
            metadata[name] = dict(superblock, estimated_expanded_bytes=size)
            expanded += size
        if expanded == 0:
            msg = "empty root layers"
            raise ValueError(msg)
        # Existing disk/FAT are already allocated. Allow extracted layers, merged
        # root, stock archive, SHARE archive and OCI packaging copies together.
        remaining = (
            expanded * 5 + self.partitions[1]["bytes"] * 3 + self.closure_bytes * 3
        )
        # Count allocated SHARE inodes directly from its validated ext4
        # superblock. Reserved inodes overcount rather than hide real objects.
        if self.partitions[1]["bytes"] < EXT4_SUPERBLOCK_OFFSET + EXT4_SUPERBLOCK_BYTES:
            message = "SHARE partition cannot contain its ext4 superblock"
            raise ValueError(message)
        with self.disk.open("rb") as stream:
            stream.seek(self.partitions[1]["offset"] + EXT4_SUPERBLOCK_OFFSET)
            block = stream.read(EXT4_SUPERBLOCK_BYTES)
        if (
            len(block) != EXT4_SUPERBLOCK_BYTES
            or struct.unpack_from("<H", block, 56)[0] != EXT4_MAGIC
        ):
            message = "SHARE inode allowance requires an ext4 superblock"
            raise ValueError(message)
        total = struct.unpack_from("<I", block, 0)[0]
        free = struct.unpack_from("<I", block, 16)[0]
        if total <= free or self.boot_paths <= 0:
            message = "Complete SHARE and FAT inode inventory is unavailable"
            raise ValueError(message)
        share_inodes = total - free
        root_inodes = sum(layer["inode_count"] for layer in metadata.values())
        self._admit_storage(
            phase="expanded-stock-and-share",
            needed=remaining,
            inodes=root_inodes * 5 + share_inodes * 3 + self.boot_paths * 2 + 10000,
        )
        return metadata, remaining

    def extract_layers(self) -> None:
        """Merge complete roots, allowing shared real directories only."""
        for name in ("rufomaculata", "batocera"):
            destination = self.output / name
            run(
                [
                    "unsquashfs",
                    "-strict-errors",
                    "-no-progress",
                    "-xattrs",
                    "-d",
                    destination,
                    self.boot / "boot" / name,
                ]
            )
        secondary, main = self.output / "rufomaculata", self.output / "batocera"
        conflicts = path_conflicts(walk_types(secondary), walk_types(main))
        if conflicts:
            raise ValueError(
                "root-layer non-directory collisions: " + ", ".join(conflicts)
            )
        self.root.mkdir()
        for source in (secondary, main):
            run(
                [
                    "rsync",
                    "-aHAX",
                    "--numeric-ids",
                    str(source) + "/",
                    str(self.root) + "/",
                ]
            )
        for reserved in ("nix", "opt/gow-full-x86"):
            path = self.root / reserved
            if os.path.lexists(path):
                msg = f"stock path collides with isolated additions: /{reserved}"
                raise ValueError(msg)
        opt = self.root / "opt"
        if os.path.lexists(opt) and (opt.is_symlink() or not opt.is_dir()):
            msg = "stock /opt is not a real directory"
            raise ValueError(msg)
        boot = self.root / "boot"
        if os.path.lexists(boot) and (boot.is_symlink() or not boot.is_dir()):
            msg = "stock /boot is not a real directory"
            raise ValueError(msg)
        if boot.exists() and any(boot.iterdir()):
            msg = "stock root /boot is not an empty mountpoint"
            raise ValueError(msg)
        boot.mkdir(exist_ok=True)
        run(["rsync", "-aHAX", "--numeric-ids", str(self.boot) + "/", str(boot) + "/"])

    def export_share(self) -> None:
        """Export the entire read-only SHARE filesystem with xattrs and ACLs."""
        share = self.partitions[1]
        # guestfish assigns this explicitly attached raw drive /dev/sda. Validate
        # the selected filesystem again inside the read-only guestfs appliance.
        device = f"/dev/sda{share['number']}"
        environment = dict(
            os.environ,
            LIBGUESTFS_BACKEND="direct",
            LIBGUESTFS_BACKEND_SETTINGS="force_tcg",
            LIBGUESTFS_CACHEDIR=str(self.output / "guestfs-cache"),
            LIBGUESTFS_TMPDIR=str(self.output / "tmp"),
        )
        (self.output / "guestfs-cache").mkdir()
        # The read-only appliance consumes only the explicitly owned raw disk.
        filesystem = subprocess.check_output(  # noqa: S603
            [
                "/usr/bin/guestfish",
                "--ro",
                "--format=raw",
                "-a",
                str(self.disk),
                "run",
                ":",
                "vfs-type",
                device,
            ],
            env=environment,
            text=True,
        ).strip()
        if filesystem != "ext4":
            msg = f"guestfs SHARE partition type is not ext4: {filesystem}"
            raise ValueError(msg)
        run(
            [
                "guestfish",
                "--ro",
                "--format=raw",
                "-a",
                self.disk,
                "-m",
                device + ":/:ro",
                "tar-out",
                "/",
                self.output / "stock-share.tar",
                "numericowner:true",
                "xattrs:true",
                "acls:true",
            ],
            env=environment,
        )
        # Seed is inventoried separately, including filesystem-created entries.
        validate_tar(self.output / "stock-share.tar")
        seed = self.output / "share-inventory-root"
        seed.mkdir()
        run(
            [
                "tar",
                "-xf",
                self.output / "stock-share.tar",
                "-C",
                seed,
                "--numeric-owner",
                "--same-owner",
                "--same-permissions",
                "--acls",
                "--xattrs",
                "--xattrs-include=*",
                "--delay-directory-restore",
            ]
        )
        (self.output / "share-manifest.json").write_text(
            json.dumps(Inventory(seed).capture(), indent=2) + "\n", encoding="utf-8"
        )

    def assemble(self) -> dict[str, object]:
        """Export complete stock roots and SHARE into a fresh attempt."""
        if any(self.output.iterdir()):
            msg = "assembly output must be a fresh empty directory"
            raise ValueError(msg)
        (self.output / "tmp").mkdir()
        disk_size = self.decompressed_size()
        self.unpack_disk(disk_size)
        self.extract_boot()
        layers, remaining = self.layer_requirements()
        self.extract_layers()
        self.export_share()
        manifest = Inventory(self.root).capture()
        (self.output / "stock-manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        run(
            [
                "tar",
                "--create",
                "--file",
                self.output / "stock-root.tar",
                "--directory",
                self.root,
                "--format=posix",
                "--numeric-owner",
                "--acls",
                "--xattrs",
                "--xattrs-include=*",
                "--pax-option=delete=atime,delete=ctime",
                ".",
            ]
        )
        result: dict[str, object] = {
            "schema": STOCK_EXTRACTION_SCHEMA,
            "disk_bytes": disk_size,
            "partitions": self.partitions,
            "squashfs": layers,
            "remaining_space_bound_bytes": remaining,
            "closure_bytes": self.closure_bytes,
            "stock_paths": len(manifest["entries"]),
            "storage_admissions": self.storage_admissions,
        }
        package_list = Path("/builder-packages.tsv")
        if package_list.is_file():
            shutil.copyfile(package_list, self.output / "builder-packages.tsv")
        (self.output / "assembly-manifest.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
        # These are disposable products created by this assembly only. Keep
        # the verified compressed input and all archives/manifests.
        for temporary in (
            self.boot,
            self.root,
            self.output / "batocera",
            self.output / "rufomaculata",
            self.output / "share-inventory-root",
            self.output / "guestfs-cache",
            self.output / "tmp",
        ):
            shutil.rmtree(temporary)
        self.disk.unlink()
        return result


# Keep independently owned input/output paths and execution configuration explicit.
def assemble_in_builder(  # noqa: PLR0913
    image: Path,
    output: Path,
    builder: str,
    closure_bytes: int,
    *,
    project_root: Path,
    docker: list[str],
    profile: str = "batocera-v43.1-generic",
    environment: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Check official bytes and run installed assembly without networking."""
    image = checked_local(image, project_root)
    output = checked_local(output, project_root)
    if not image.is_file():
        msg = "verified compressed input is missing"
        raise ValueError(msg)
    selection = profile_selection(profile)
    release = read_object(
        project_root
        / "build-assets"
        / ("release.json" if selection.release == "43.1" else "release-v44-v3.json")
    )
    md5, sha256 = hashlib.md5(usedforsecurity=False), hashlib.sha256()
    with image.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            md5.update(chunk)
            sha256.update(chunk)
    if md5.hexdigest() != release["compressed_md5"] or (
        release.get("compressed_sha256") is not None
        and sha256.hexdigest() != release["compressed_sha256"]
    ):
        msg = "official compressed image checksum mismatch"
        raise ValueError(msg)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        msg = "assembly output must be a fresh empty directory"
        raise ValueError(msg)
    # Docker configuration and validated mounts stay argv data without a shell.
    subprocess.run(  # noqa: S603
        [
            *docker,
            "run",
            "--rm",
            "--network",
            "none",
            "--name",
            "batocera-gow-full-experiment-assembly-" + uuid.uuid4().hex[:12],
            "--mount",
            f"type=bind,src={image},dst=/inputs/release.img.gz,readonly",
            *project_mounts(project_root.resolve()),
            "--mount",
            f"type=bind,src={output},dst=/work",
            "--env",
            "PYTHONPATH=/project/src",
            builder,
            "--project-root",
            "/project",
            "--profile",
            profile,
            "--inside",
            "--image",
            "/inputs/release.img.gz",
            "--output",
            "/work",
            "--input-sha256",
            sha256.hexdigest(),
            "--closure-bytes",
            str(closure_bytes),
        ],
        check=True,
        env=environment,
    )
    manifest = read_object(output / "assembly-manifest.json")
    manifest["builder"] = builder
    return manifest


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
    directory_bytes = sum(_member_bytes(member) for member in directories)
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


def _member_bytes(member: tarfile.TarInfo) -> int:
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
    allowance = limit - sum(_member_bytes(member) for member in directories) - 10240
    if allowance <= 0 or any(_member_bytes(member) > allowance for member in files):
        message = "stock member or directory metadata exceeds physical layer limit"
        raise ValueError(message)
    groups: list[list[tarfile.TarInfo]] = [[]]
    used = 0
    for member in files:
        size = _member_bytes(member)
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
            remaining = _member_bytes(member)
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


def compile_parent_pointer(destination: Path) -> None:
    """Compile only the declared native44 addition in the networkless builder.

    The staged source, public headers, notices and build instructions remain
    beside the library. SDK/compiler versions describe this actual build, not
    the unknown stock binary build identity.
    """
    # Parse the generated selection while packaging owns this staging tree.
    # Immutable root-owned runtime admission applies after installation.
    selection = ImageSelection.from_record(
        read_object(destination / "image-selection.json")
    )
    library = destination / "native-parent-input"
    if selection.display_backend != "stock-labwc":
        if library.exists():
            message = "Legacy runtime must not contain native parent-input additions"
            raise ValueError(message)
        return
    for name in (
        "parent-pointer.c",
        "build.sh",
        "NOTICE",
        "BUILDING",
        "COPYING.LGPL-2.1",
        "COPYING.GPL-2.0",
        "COPYING.wlroots",
    ):
        if not (library / name).is_file():
            message = "Native parent-input source/license input missing: " + name
            raise ValueError(message)
    run(["/bin/sh", library / "build.sh", library / "parent-pointer.so"])
    for name in ("parent-pointer.so", "build-info.txt"):
        (library / name).chmod(0o644)


def compile_parent_receiver(destination: Path) -> None:
    """Compile the installed actual Wayland consumer with the existing builder."""
    selection = ImageSelection.from_record(
        read_object(destination / "image-selection.json")
    )
    if selection.display_backend != "stock-labwc":
        return
    source = destination / "parent-input"
    for name in ("receiver.c", "build.sh"):
        if not (source / name).is_file() or (source / name).is_symlink():
            raise ValueError("Installed parent receiver build input missing: " + name)
    run(["/bin/sh", source / "build.sh", source / "native-receiver"])
    (source / "native-receiver").chmod(0o755)
    (source / "build-info.txt").chmod(0o644)


def _additive_tar(*, root: Path, destination: Path, parents: Path) -> None:
    """Write GNU metadata records and restore exact retained parent headers."""
    payload = destination.with_suffix(".payload.tar")
    retained = {".", "opt", "opt/gow-full-x86"}
    paths = sorted(
        str(path.relative_to(root))
        for path in root.rglob("*")
        if str(path.relative_to(root)) not in retained
    )
    run(
        [
            "tar",
            "--create",
            "--file",
            payload,
            "--directory",
            root,
            "--format=posix",
            "--numeric-owner",
            "--acls",
            "--xattrs",
            "--xattrs-include=*",
            "--pax-option=delete=atime,delete=ctime",
            "--no-recursion",
            "--null",
            "--files-from=-",
        ],
        stdin_text="\0".join(paths) + ("\0" if paths else ""),
    )
    with tarfile.open(parents) as archive:
        headers = {
            str(Path(member.name)): member for member in archive if member.isdir()
        }
    required = [".", "opt", "opt/gow-full-x86"] if (root / "opt").exists() else ["."]
    if any(name not in headers for name in required):
        message = "base SHARE layer lacks required stock parent metadata"
        raise ValueError(message)
    with payload.open("rb") as source, destination.open("wb") as target:
        # GNU tar defers directory restoration and traversal-bearing symlinks.
        # Emit retained parents first, matching the verified format2 stock rule.
        with parents.open("rb") as parent_stream:
            for name in required:
                member = headers[name]
                parent_stream.seek(member.offset)
                target.write(parent_stream.read(_member_bytes(member)))
        with tarfile.open(payload) as archive:
            end = max(
                (member.offset + _member_bytes(member) for member in archive),
                default=0,
            )
        remaining = end
        while remaining:
            block = source.read(min(remaining, 1024 * 1024))
            if not block:
                message = "additive archive changed during packaging"
                raise ValueError(message)
            target.write(block)
            remaining -= len(block)
        target.write(b"\0" * 1024)
    payload.unlink()


def _reuse_parent_receiver(*, source: Path, destination: Path) -> None:
    """Admit the existing compiler export against staged source and SDK record."""
    installed = destination / "parent-input"
    for name in ("receiver.c", "build.sh", "PROJECT-LICENSE"):
        expected = installed / name
        if name == "PROJECT-LICENSE" and not expected.exists():
            expected = destination / "LICENSE"
        compare_file(expected, source / name)
    binary = source / "native-receiver"
    info = source / "build-info.txt"
    minimum_elf_bytes = 64
    if (
        binary.is_symlink()
        or not binary.is_file()
        or not minimum_elf_bytes <= binary.stat().st_size <= 16 * 1024 * 1024
    ):
        message = "parent receiver export has invalid ELF bounds"
        raise ValueError(message)
    with binary.open("rb") as stream:
        header = stream.read(20)
    if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\x3e\x00":
        message = "parent receiver export is not x86_64 ELF"
        raise ValueError(message)
    maximum_build_info_bytes = 16384
    if (
        info.is_symlink()
        or not info.is_file()
        or not 1 <= info.stat().st_size <= maximum_build_info_bytes
    ):
        message = "parent receiver export has invalid build-info bounds"
        raise ValueError(message)
    record = info.read_text(encoding="utf-8")
    for field in (
        "artifact=native-receiver",
        "compiler=cc (Debian 14.2.0-19) 14.2.0",
        "compiler_target=x86_64-linux-gnu",
        "wayland_client_sdk=1.23.1",
        "wayland_protocols=1.44",
    ):
        if field not in record.splitlines():
            message = "parent receiver export has incompatible build-info"
            raise ValueError(message)
    run(
        [
            "rsync",
            "-aHAX",
            "--numeric-ids",
            "--chown=0:0",
            "--chmod=a+rX,go-w",
            str(source) + "/",
            str(installed) + "/",
        ]
    )


def _package_dependency(
    *, bridge: Path | None, work: Path, output: Path, base_share_layer: Path
) -> None:
    """Validate and package the declared closure without touching stock bodies."""
    if bridge is None:
        message = "bridge is required without dependency_layer"
        raise ValueError(message)
    with tarfile.open(bridge, "r:*") as archive:
        for member in archive:
            name = member.name.rstrip("/").removeprefix("./")
            if name not in ("nix", "nix/store") and not name.startswith("nix/store/"):
                message = f"closure path outside /nix/store: {name}"
                raise ValueError(message)
            if ".." in Path(name).parts or name.startswith("/"):
                message = f"unsafe closure path: {name}"
                raise ValueError(message)
            if any(part in ("", ".", "..") for part in name.split("/")):
                message = f"closure path outside /nix/store: {name}"
                raise ValueError(message)
    dependency = work / "dependency"
    dependency.mkdir()
    extract_archive(bridge, dependency)
    _additive_tar(
        root=dependency, destination=output / "dependency.tar", parents=base_share_layer
    )


def package_additions(  # noqa: PLR0913
    *,
    runtime: Path,
    bridge: Path | None = None,
    base_share_layer: Path,
    output: Path,
    compiled_layer: Path | None = None,
    dependency_layer: Path | None = None,
    parent_support: Path | None = None,
) -> dict[str, object]:
    """Package only additions, reusing exact stable archives when supplied.

    Inputs are a coherent runtime stage, a declared Nix closure and the tiny
    retained SHARE layer. No complete stock archive is consumed or extracted.
    Output must be fresh. Returned counts describe staged runtime input inodes
    and regular-file bytes, not stock or expanded closure sizes.
    """
    if any(output.iterdir()):
        message = "packaging output must be fresh"
        raise ValueError(message)
    stable = ("windows-support", "native-parent-input", "parent-input")
    paths = [runtime, *runtime.rglob("*")]
    result: dict[str, object] = {
        "dependency_layer": "dependency.tar",
        "compiled_layer": "compiled.tar",
        "project_layer": "project.tar",
        "input_inodes": len(paths),
        "input_bytes": sum(
            path.lstat().st_size
            for path in paths
            if path.is_file() and not path.is_symlink()
        ),
    }
    work = output / "staging"
    work.mkdir()
    try:
        if dependency_layer is not None:
            result["dependency_layer"] = str(dependency_layer.resolve())
        else:
            _package_dependency(
                bridge=bridge,
                work=work,
                output=output,
                base_share_layer=base_share_layer,
            )
        owned = work / "owned"
        destination = owned / "opt/gow-full-x86"
        destination.mkdir(parents=True)
        run(
            [
                "rsync",
                "-aHAX",
                "--numeric-ids",
                "--chown=0:0",
                "--chmod=a+rX,go-w",
                str(runtime) + "/",
                str(destination) + "/",
            ]
        )
        if (destination / "stock-share.tar").exists():
            message = "runtime stage must not duplicate the stock SHARE seed"
            raise ValueError(message)
        if compiled_layer is None:
            compile_parent_pointer(destination)
            if parent_support is None:
                compile_parent_receiver(destination)
            else:
                _reuse_parent_receiver(source=parent_support, destination=destination)
        run(["setfacl", "--recursive", "--remove-all", "--remove-default", destination])
        # Parent headers come only from the retained base, never the staging FS.
        compiled = work / "compiled"
        compiled_destination = compiled / "opt/gow-full-x86"
        compiled_destination.mkdir(parents=True)
        for name in stable:
            source = destination / name
            if source.exists() or source.is_symlink():
                source.rename(compiled_destination / name)
        if compiled_layer is None:
            _additive_tar(
                root=compiled,
                destination=output / "compiled.tar",
                parents=base_share_layer,
            )
        else:
            result["compiled_layer"] = str(compiled_layer.resolve())
        _additive_tar(
            root=owned, destination=output / "project.tar", parents=base_share_layer
        )
        (output / "package-manifest.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
    finally:
        shutil.rmtree(work)
    return result


class PackageArguments(argparse.Namespace):
    """Explicit paths at the package CLI boundary."""

    runtime: Path | None = None
    bridge: Path | None = None
    base_share_layer: Path | None = None
    output: Path | None = None
    compiled_layer: Path | None = None
    dependency_layer: Path | None = None
    parent_support: Path | None = None
    builder: str | None = None
    inside: bool = False


def _finalize_package_manifest(
    *,
    compiled_layer: Path | None,
    dependency_layer: Path | None,
    output: Path,
    project_root: Path,
) -> dict[str, object]:
    """Durably record host paths for the networkless builder's package result."""
    result = read_object(output / "package-manifest.json")
    for name, value in (
        ("compiled_layer", compiled_layer),
        ("dependency_layer", dependency_layer),
    ):
        if value is not None:
            result[name] = str(checked_local(value, project_root).resolve())
    # The networkless builder owns the original record. Replace it through the
    # host-owned output directory instead of reopening its root-owned inode.
    atomic_record(output / "package-manifest.json", result)
    return result


def package_command(
    argv: Sequence[str], *, project_root: Path, docker: list[str]
) -> dict[str, object]:
    """Dispatch additive packaging to the installed networkless builder."""
    parser = argparse.ArgumentParser(description="Create additive runtime archives")
    required = ("runtime", "base_share_layer")
    optional = ("bridge", "compiled_layer", "dependency_layer", "parent_support")
    for name in (*required, "output"):
        parser.add_argument("--" + name.replace("_", "-"), required=True, type=Path)
    for name in optional:
        parser.add_argument("--" + name.replace("_", "-"), type=Path)
    parser.add_argument("--builder")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = PackageArguments()
    parser.parse_args(argv, namespace=args)
    if args.runtime is None or args.base_share_layer is None or args.output is None:
        parser.error("runtime, base-share-layer and output are required")
    if args.inside:
        return package_additions(
            runtime=args.runtime,
            bridge=args.bridge,
            base_share_layer=args.base_share_layer,
            output=args.output,
            compiled_layer=args.compiled_layer,
            dependency_layer=args.dependency_layer,
            parent_support=args.parent_support,
        )
    if not args.builder:
        parser.error("--builder is required")
    output = checked_local(args.output, project_root)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        message = "packaging output must be fresh"
        raise ValueError(message)
    command = [
        *docker,
        "run",
        "--rm",
        "--network",
        "none",
        "--name",
        "batocera-gow-full-experiment-package-" + uuid.uuid4().hex[:12],
        *project_mounts(project_root.resolve()),
        "--mount",
        f"type=bind,src={output},dst=/work",
        "--env",
        "PYTHONPATH=/project/src",
    ]
    inner = ["--project-root", "/project", "package", "--inside", "--output", "/work"]
    for name in (*required, *optional):
        value = getattr(args, name)
        if value is None:
            continue
        source = checked_local(value, project_root)
        target = "/inputs/" + name
        command.extend(["--mount", f"type=bind,src={source},dst={target},readonly"])
        inner.extend(["--" + name.replace("_", "-"), target])
    run([*command, args.builder, *inner])
    return _finalize_package_manifest(
        compiled_layer=args.compiled_layer,
        dependency_layer=args.dependency_layer,
        output=output,
        project_root=project_root,
    )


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


@dataclass(frozen=True)
class AssemblyInput:
    """Isolated assembly values copied from the authoritative CLI parser."""

    image: Path
    output: Path
    closure_bytes: int
    input_sha256: str | None
    profile: str


def _assemble_inside(args: AssemblyInput, project_root: Path) -> dict[str, object]:
    """Verify original compressed bytes and record isolated assembly metadata."""
    if args.input_sha256:
        digest = hashlib.sha256()
        with args.image.open("rb") as stream:
            for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != args.input_sha256:
            msg = "verified input changed before isolated assembly"
            raise ValueError(msg)
    result = Assembler(
        image=args.image,
        output=args.output,
        closure_bytes=args.closure_bytes,
        project_root=project_root,
    ).assemble()
    if args.input_sha256:
        selection = profile_selection(args.profile)
        release = read_object(
            project_root
            / "build-assets"
            / ("release.json" if selection.release == "43.1" else "release-v44-v3.json")
        )
        result.update(
            input_sha256=args.input_sha256,
            input_md5=release["compressed_md5"],
            release=release["release"],
            upstream_revision=release["upstream_revision"],
            cpu_variant=selection.cpu_variant,
            display_backend=selection.display_backend,
        )
        (args.output / "assembly-manifest.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
    return result


def main() -> None:
    """Parse explicit build roots and invoke installed assembly commands."""
    root_parser = argparse.ArgumentParser(add_help=False)
    root_parser.add_argument("--project-root", type=Path, default=Path.cwd())
    root_parser.add_argument("--docker", default=os.environ.get("DOCKER", "docker"))
    root_parser.add_argument("--profile", default="batocera-v43.1-generic")
    root_args, remaining = root_parser.parse_known_args()
    parser = argparse.ArgumentParser(description=__doc__, parents=[root_parser])
    docker = shlex.split(root_args.docker)
    if not docker:
        parser.error("--docker requires a nonempty executable argv")
    project_root = root_args.project_root.resolve()
    # Docker selection belongs to host entry points. Builder execution never
    # imports host orchestration or its optional parser dependencies.
    if remaining and remaining[0] == "retire":
        retirement = argparse.ArgumentParser(
            description=retire_assembly_product.__doc__
        )
        retirement.add_argument("--output", type=Path, required=True)
        retirement.add_argument("--name", required=True)
        retirement.add_argument("--inside", action="store_true", required=True)
        retirement_args = retirement.parse_args(remaining[1:])
        retire_assembly_product(retirement_args.output, retirement_args.name)
        return
    if remaining and remaining[0] == "cleanup":
        cleanup = argparse.ArgumentParser(description=clean_failed_assembly.__doc__)
        cleanup.add_argument("--output", type=Path, required=True)
        cleanup.add_argument("--inside", action="store_true", required=True)
        cleanup_args = cleanup.parse_args(remaining[1:])
        clean_failed_assembly(cleanup_args.output)
        return
    if remaining and remaining[0] == "package":
        sys.stdout.write(
            json.dumps(
                package_command(
                    remaining[1:], project_root=project_root, docker=docker
                ),
                indent=2,
            )
            + "\n"
        )
        return
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--builder")
    parser.add_argument("--closure-bytes", type=int, default=0)
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--input-sha256", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.closure_bytes < 0:
        parser.error("closure size must not be negative")
    if args.inside:
        result = _assemble_inside(
            AssemblyInput(
                image=args.image,
                output=args.output,
                closure_bytes=args.closure_bytes,
                input_sha256=args.input_sha256,
                profile=args.profile,
            ),
            project_root,
        )
    else:
        if not args.builder:
            parser.error("--builder is required for isolated processing")
        result = assemble_in_builder(
            args.image,
            args.output,
            args.builder,
            args.closure_bytes,
            project_root=project_root,
            docker=docker,
            profile=args.profile,
        )
    sys.stdout.write(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
