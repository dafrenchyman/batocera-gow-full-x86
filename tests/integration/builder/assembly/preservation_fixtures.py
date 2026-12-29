"""Verify complete stock, separate SHARE and immutable additive packaging."""

import json
import os
import stat
import sys
from pathlib import Path

import pytest

from batocera_gow.builder.additions.packaging import package_additions
from batocera_gow.builder.inventory.records import Entry, read_snapshot
from batocera_gow.builder.inventory.snapshot import Inventory
from batocera_gow.builder.stock.assembly import Assembler
from batocera_gow.builder.stock.layers import extract_archive, stock_base_layers
from batocera_gow.builder.stock.process import run
from batocera_gow.runtime.selection import profile_selection

from .disk_fixtures import make_disk


def exercise(directory: Path, project_root: Path) -> None:
    """Exercise whole-root preservation and immutable additive packaging."""
    (directory / "tmp").mkdir(exist_ok=True)
    image, expected = make_disk(directory / "good-input")
    output = directory / "assembled"
    output.mkdir()
    result = Assembler(image, output, project_root=project_root).assemble()
    _verify_stock(directory, output, expected)
    _verify_package(directory, output)
    _verify_refusals(directory, project_root)
    sys.stdout.write(
        json.dumps(
            {
                "fixture": "complete GPT/FAT/ext4/zstd assembly",
                "stock_paths": result["stock_paths"],
                "result": "passed",
            }
        )
        + "\n"
    )


def _verify_stock(directory: Path, output: Path, expected: Entry) -> None:
    """Check both complete roots, FAT assets and separate SHARE metadata."""
    root = directory / "archive-root"
    root.mkdir()
    extract_archive(output / "stock-root.tar", root)
    actual = Inventory(root).capture()
    reference = read_snapshot(output / "stock-manifest.json")
    Inventory.compare(reference, actual)
    assert actual["entries"]["/usr/share"] == expected, (
        "main shared-directory metadata was lost"
    )
    assert (
        root / "usr/lib/libretro/secondary-core.so"
    ).read_bytes() == b"secondary core\x00"
    assert (
        root / "usr/share/wine/secondary-only.dll"
    ).read_bytes() == b"secondary wine asset"
    assert (root / "absolute-link").readlink() == Path("/usr/share/wine")
    assert (root / "hardlinked-core").stat().st_ino == (
        root / "usr/lib/libretro/secondary-core.so"
    ).stat().st_ino
    for name in (
        "boot/batocera",
        "boot/rufomaculata",
        "boot/linux",
        "boot/initrd.gz",
        "EFI/BOOT/BOOTX64.EFI",
        "batocera-boot.conf",
    ):
        assert (root / "boot" / name).is_file(), f"complete FAT asset absent: {name}"
    assert (
        "user.gow-fixture" in actual["entries"]["/usr/share/main-default.cfg"]["xattrs"]
    )
    seed = directory / "seed-root"
    seed.mkdir()
    extract_archive(output / "stock-share.tar", seed)
    assert (seed / "share-only-seed.cfg").read_text(
        encoding="utf-8"
    ) == "belongs to complete SHARE\n"
    assert (
        "system.posix_acl_access"
        in Inventory(seed).capture()["entries"]["/share-only-seed.cfg"]["xattrs"]
    )
    assert (seed / "roms/shipped-rom-note").is_file()
    Inventory.compare(
        read_snapshot(output / "share-manifest.json"),
        Inventory(seed).capture(),
    )


def _verify_package(directory: Path, output: Path) -> None:
    """Exercise nested additive ownership hardening and exact stock preservation."""
    reference = read_snapshot(output / "stock-manifest.json")
    closure = directory / "closure"
    (closure / "nix/store/fixture-bridge/bin").mkdir(parents=True)
    (closure / "nix/store/fixture-bridge/bin/Xwayland").write_bytes(
        b"isolated closure fixture"
    )
    run(["tar", "-cf", directory / "bridge.tar", "-C", closure, "nix"])
    runtime = directory / "runtime"
    runtime.mkdir()
    (runtime / "image-selection.json").write_text(
        json.dumps(profile_selection("batocera-v43.1-generic").record()),
        encoding="utf-8",
    )
    (runtime / "entrypoint.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    os.chown(runtime, 1000, 1000)
    os.chown(runtime / "entrypoint.sh", 1000, 1000)
    runtime.chmod(0o777)
    (runtime / "entrypoint.sh").chmod(0o777)
    run(["setfacl", "-m", "u:1000:rwx,d:u:1000:rwx", runtime])
    run(["setfacl", "-m", "u:1000:rwx", runtime / "entrypoint.sh"])
    # Package-shaped hostile input exercises recursive module/asset hardening.
    module_directory = runtime / "batocera_gow/runtime"
    module_directory.mkdir(parents=True)
    (module_directory / "runtime.py").write_text(
        '"""Fixture runtime."""\n', encoding="utf-8"
    )
    (runtime / "alsa.conf").write_text("# fixture asset\n", encoding="utf-8")
    # Normal builds stage support binaries before packaging. Keep this tiny
    # fixture's compiled layer nonempty without requiring the Windows toolchain.
    support = runtime / "windows-support"
    support.mkdir()
    (support / "fixture.bin").write_bytes(b"fixture support bytes\x00")
    for path in [*runtime.rglob("*"), runtime]:
        os.chown(path, 1000, 1000)
        path.chmod(0o777)
        run(["setfacl", "-m", "u:1000:rwx", path])
    package = directory / "package"
    package.mkdir()
    (directory / "base-layers").mkdir()
    layers = stock_base_layers(
        stock_root=output / "stock-root.tar",
        seed=output / "stock-share.tar",
        output=directory / "base-layers",
    )
    package_additions(
        runtime=runtime,
        bridge=directory / "bridge.tar",
        base_share_layer=layers[-1],
        output=package,
    )
    packaged = directory / "packaged-root"
    packaged.mkdir()
    for layer in [
        *layers,
        package / "dependency.tar",
        package / "compiled.tar",
        package / "project.tar",
    ]:
        extract_archive(layer, packaged)
    (directory / "composition.json").write_text(
        json.dumps(
            {
                "base_layers": [
                    layer.relative_to(directory).as_posix() for layer in layers
                ],
                "added_layers": [
                    "package/dependency.tar",
                    "package/compiled.tar",
                    "package/project.tar",
                ],
            }
        ),
        encoding="utf-8",
    )
    Inventory.compare(reference, Inventory(packaged).capture())
    assert (packaged / "opt/gow-full-x86/stock-share.tar").read_bytes() == (
        output / "stock-share.tar"
    ).read_bytes()
    assert (packaged / "opt/gow-full-x86/windows-support/fixture.bin").read_bytes() == (
        b"fixture support bytes\x00"
    )
    for path in [
        packaged / "opt/gow-full-x86",
        *(packaged / "opt/gow-full-x86").rglob("*"),
    ]:
        info = path.stat()
        assert (info.st_uid, info.st_gid) == (0, 0), (
            "application owns privileged runtime code"
        )
        assert not stat.S_IMODE(info.st_mode) & 0o022, (
            "application can modify privileged runtime code"
        )
        assert not any(
            name.startswith("system.posix_acl_") for name in os.listxattr(path)
        ), "runtime inherited a writable ACL"
    (packaged / "usr/lib/libretro/secondary-core.so").unlink()
    with pytest.raises(ValueError, match="removed stock path"):
        Inventory.compare(reference, Inventory(packaged).capture())


def _verify_refusals(directory: Path, project_root: Path) -> None:
    """Missing roots and collisions cannot leave an assembly success record."""
    for name, options, expected_error in (
        ("collision", {"collision": True}, "non-directory collisions"),
        (
            "missing",
            {"missing_secondary": True},
            "required complete root layer missing",
        ),
    ):
        image, _ = make_disk(directory / (name + "-input"), **options)
        failed_output = directory / (name + "-output")
        failed_output.mkdir()
        with pytest.raises(ValueError, match=expected_error):
            Assembler(image, failed_output, project_root=project_root).assemble()
        assert not (failed_output / "assembly-manifest.json").exists()
