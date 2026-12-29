"""Create disposable real GPT, FAT, ext4 and SquashFS filesystem inputs."""

import gzip
import os
import shutil
from pathlib import Path

from batocera_gow.builder.inventory.records import Entry
from batocera_gow.builder.inventory.snapshot import Inventory
from batocera_gow.builder.stock.process import run


def make_layers(directory: Path, *, collision: bool = False) -> Entry:
    """Create both complete roots with hardlinks and shared-directory metadata."""
    main, secondary = directory / "main", directory / "secondary"
    for root in (main, secondary):
        (root / "usr/share").mkdir(parents=True)
    (main / "boot").mkdir()
    (main / "usr/share/main-default.cfg").write_text(
        "official=true\n", encoding="utf-8"
    )
    (secondary / "usr/lib/libretro").mkdir(parents=True)
    (secondary / "usr/lib/libretro/secondary-core.so").write_bytes(
        b"secondary core\x00"
    )
    (secondary / "usr/share/wine").mkdir()
    (secondary / "usr/share/wine/secondary-only.dll").write_bytes(
        b"secondary wine asset"
    )
    (secondary / "absolute-link").symlink_to("/usr/share/wine")
    os.link(
        secondary / "usr/lib/libretro/secondary-core.so", secondary / "hardlinked-core"
    )
    if collision:
        (main / "usr/lib/libretro").mkdir(parents=True)
        (main / "usr/lib/libretro/secondary-core.so").write_bytes(b"must not override")
    shared = main / "usr/share"
    os.chown(shared, 123, 456)
    shared.chmod(0o750)
    run(
        [
            "setfattr",
            "-n",
            "user.gow-fixture",
            "-v",
            "preserved",
            main / "usr/share/main-default.cfg",
        ]
    )
    os.utime(shared, (1700000000, 1700000000))
    expected = Inventory(main).capture()["entries"]["/usr/share"]
    for source, name in ((main, "batocera"), (secondary, "rufomaculata")):
        run(
            [
                "mksquashfs",
                source,
                directory / name,
                "-noappend",
                "-comp",
                "zstd",
                "-processors",
                "1",
                "-quiet",
            ]
        )
    return expected


def make_disk(
    directory: Path, *, collision: bool = False, missing_secondary: bool = False
) -> tuple[Path, Entry]:
    """Create a real GPT disk with complete FAT and ACL-bearing ext4 SHARE."""
    directory.mkdir()
    expected = make_layers(directory, collision=collision)
    fat = directory / "fat-tree"
    (fat / "boot").mkdir(parents=True)
    (fat / "EFI/BOOT").mkdir(parents=True)
    (fat / "empty/nested").mkdir(parents=True)
    (fat / ".hidden-seed").write_bytes(b"hidden FAT seed")
    for name in ("batocera", "rufomaculata"):
        if name != "rufomaculata" or not missing_secondary:
            shutil.copyfile(directory / name, fat / "boot" / name)
    (fat / "boot/linux").write_bytes(b"kernel fixture")
    (fat / "boot/initrd.gz").write_bytes(b"initramfs fixture")
    (fat / "EFI/BOOT/BOOTX64.EFI").write_bytes(b"EFI fixture")
    (fat / "batocera-boot.conf").write_text("stock boot config\n", encoding="utf-8")
    boot = directory / "boot.fat"
    with boot.open("wb") as stream:
        stream.truncate(64 * 1024 * 1024)
    run(["mkfs.vfat", "-F", "32", "-n", "BATOCERA", boot])
    for child in sorted(fat.iterdir()):
        run(["mcopy", "-s", "-i", boot, child, "::/"])
    seed = directory / "seed"
    seed.mkdir()
    (seed / "share-only-seed.cfg").write_text(
        "belongs to complete SHARE\n", encoding="utf-8"
    )
    run(["setfacl", "-m", "u:234:r--", seed / "share-only-seed.cfg"])
    (seed / "roms").mkdir()
    (seed / "roms/shipped-rom-note").write_text(
        "seed defaults retained separately\n", encoding="utf-8"
    )
    share = directory / "share.ext4"
    with share.open("wb") as stream:
        stream.truncate(32 * 1024 * 1024)
    run(["mkfs.ext4", "-q", "-F", "-L", "SHARE", "-d", seed, share])
    disk = directory / "tiny.img"
    with disk.open("wb") as stream:
        stream.truncate(104 * 1024 * 1024)
    run(
        ["sfdisk", disk],
        stdin_text=(
            "label: gpt\nunit: sectors\n\n"
            "start=4096, size=131072, type=U\n"
            "start=135168, size=65536, type=L\n"
        ),
    )
    with disk.open("r+b") as destination:
        for partition_image, offset in ((boot, 4096 * 512), (share, 135168 * 512)):
            destination.seek(offset)
            with partition_image.open("rb") as stream:
                shutil.copyfileobj(stream, destination)
    compressed = directory / "tiny.img.gz"
    with (
        disk.open("rb") as source,
        gzip.open(compressed, "wb", compresslevel=1) as destination,
    ):
        shutil.copyfileobj(source, destination)
    return compressed, expected
