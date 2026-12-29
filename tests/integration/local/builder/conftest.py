"""Provide independent declared inputs, real archives and synthetic disk trees."""

import gzip
import json
import os
import struct
from pathlib import Path

import pytest

from batocera_gow.builder.inventory import snapshot
from batocera_gow.builder.stock import assembly
from batocera_gow.builder.stock.layers import stock_base_layers
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.builder.archive_fixtures import (
    PackageCase,
    create_tar,
    write_members,
)
from tests.integration.local.builder.disk_fixtures import DiskTools


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Create a complete independent set of declared build inputs."""
    root = tmp_path / "project"
    for directory in ("src/batocera_gow", "build-assets/runtime", "tests/assets"):
        (root / directory).mkdir(parents=True)
    for name in (
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        ".dockerignore",
        "LICENSE",
    ):
        (root / name).write_text("independent input\n", encoding="utf-8")
    (root / "src/batocera_gow/__init__.py").write_text("", encoding="utf-8")
    return root


@pytest.fixture
def package_case(project: Path) -> PackageCase:
    """Provide stock hardlinks, raw symlinks, closure and runtime as real archives."""
    source = project / "stock"
    (source / "usr/lib").mkdir(parents=True)
    (source / "opt").mkdir()
    program = source / "usr/lib/core.so"
    program.write_bytes(b"stock core\x00\xff")
    program.chmod(0o640)
    (source / "usr/lib/core-alias.so").hardlink_to(program)
    (source / "core-link").symlink_to("usr//lib/./core.so")
    (source / "stock-fifo").parent.mkdir(exist_ok=True)
    os.mkfifo(source / "stock-fifo", 0o600)
    for path in (source, *source.rglob("*")):
        os.utime(
            path,
            ns=(1_700_000_000_123456789, 1_700_000_000_123456789),
            follow_symlinks=False,
        )
    stock = project / "stock.tar"
    create_tar(source, stock)
    reference = project / "reference.json"
    reference.write_text(
        json.dumps(snapshot.Inventory(source).capture()), encoding="utf-8"
    )
    bridge = project / "bridge.tar"
    write_members(bridge, [("nix/store/fixture/bin/tool", b"isolated closure")])
    runtime = project / "runtime"
    runtime.mkdir()
    (runtime / "image-selection.json").write_text(
        json.dumps(profile_selection("batocera-v43.1-generic").record()),
        encoding="utf-8",
    )
    (runtime / "launcher").write_bytes(b"runtime entrypoint\n")
    (runtime / "launcher").chmod(0o777)
    (runtime / "launcher-link").symlink_to("launcher")
    seed = project / "seed.tar"
    write_members(seed, [("system/settings", b"stock SHARE seed\n")])
    base = project / "base-layers"
    base.mkdir()
    layers = stock_base_layers(
        stock_root=stock, seed=seed, output=base, limit=1_000_000
    )
    layers[-1].rename(project / "base-share.tar")
    output = project / "package"
    output.mkdir()
    return PackageCase(project, source, stock, reference, bridge, runtime, seed, output)


@pytest.fixture
def disk_case(project: Path) -> tuple[assembly.Assembler, DiskTools]:
    """Prepare tiny compressed disk bytes and independent external-tool trees."""
    fixture = project / "devices"
    boot, secondary, main, share = [
        fixture / name for name in ("fat", "secondary", "main", "share")
    ]
    for path in (
        boot / "boot",
        secondary / "usr/lib",
        main / "usr/bin",
        share / "system",
    ):
        path.mkdir(parents=True)
    for name in ("batocera", "rufomaculata"):
        block = bytearray(128)
        block[:4] = b"hsqs"
        struct.pack_into("<I", block, 4, 2)
        struct.pack_into("<H", block, 28, 4)
        struct.pack_into("<Q", block, 40, 128)
        (boot / "boot" / name).write_bytes(block)
    (boot / "firmware.cfg").write_bytes(b"complete FAT extra")
    (secondary / "usr/lib/secondary.so").write_bytes(b"secondary layer")
    (main / "usr/bin/frontend").write_bytes(b"main layer")
    (main / "usr/bin/frontend").chmod(0o751)
    (main / "absolute-link").symlink_to("/usr/bin/frontend")
    (share / "system/settings").write_bytes(b"stock SHARE configuration")
    image = project / "release.img.gz"
    disk = bytearray(b"synthetic disk".ljust(8192, b"\x00"))
    # The declared SHARE partition starts at3072; ext4 superblock at+1024.
    struct.pack_into("<I", disk, 4096, 32)
    struct.pack_into("<I", disk, 4112, 16)
    struct.pack_into("<H", disk, 4152, 0xEF53)
    with gzip.open(image, "wb") as stream:
        stream.write(disk)
    output = project / "assembly"
    output.mkdir()
    return assembly.Assembler(image, output, 13, project_root=project), DiskTools(
        boot, secondary, main, share
    )
