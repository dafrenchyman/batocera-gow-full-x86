"""Single lifetime for complete official root, FAT and SHARE extraction."""

import gzip
import json
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

from batocera_gow.builder.inventory.archives import validate_tar
from batocera_gow.builder.inventory.snapshot import Inventory
from batocera_gow.builder.stock.geometry import (
    EXT4_MAGIC,
    EXT4_SUPERBLOCK_BYTES,
    EXT4_SUPERBLOCK_OFFSET,
    Partition,
    squashfs_superblock,
    validate_partitions,
)
from batocera_gow.builder.stock.layers import path_conflicts, walk_types
from batocera_gow.builder.stock.process import require_space, run
from batocera_gow.common.storage import admit_storage, storage_observation

# Version of the complete extraction/inventory contract, not physical ordering.
STOCK_EXTRACTION_SCHEMA = 2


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
