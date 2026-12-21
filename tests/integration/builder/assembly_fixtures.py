"""Create real GPT/FAT/ext4/zstd images in the networkless release builder."""

import argparse
import gzip
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

from batocera_gow.builder import assemble as assembly
from batocera_gow.builder.assemble import (
    Assembler,
    extract_archive,
    package_additions,
    run,
)
from batocera_gow.builder.inventory import (
    Entry,
    Inventory,
    checked_local,
    read_object,
    read_snapshot,
    string,
    verify_derived_archive,
)
from batocera_gow.host.common import (
    ProjectPaths,
    docker_command,
    isolated_environment,
)
from batocera_gow.host.image import ImagePackager
from batocera_gow.host.native_remote import NativeError, storage_observation
from batocera_gow.provenance import project_mounts
from batocera_gow.runtime.selection import profile_selection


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


def test_actual_filesystem_admission_precedes_disk_and_expanded_extraction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Use real GPT/FAT/ext4/SquashFS readers without a complete image build."""
    image, _expected = make_disk(tmp_path / "input")
    output = tmp_path / "output"
    output.mkdir()
    builder = Assembler(image, output, project_root=tmp_path)
    original = image.read_bytes()
    observed = storage_observation(output)
    with monkeypatch.context() as patch:
        patch.setattr(
            assembly,
            "storage_observation",
            lambda _path: {
                **observed,
                "quota": "unknown",
            },
        )
        with pytest.raises(NativeError, match="allowance is unknown"):
            builder.unpack_disk(builder.decompressed_size())
    assert image.read_bytes() == original
    assert not builder.disk.exists()
    builder.unpack_disk(builder.decompressed_size())
    builder.extract_boot()
    assert builder.boot_paths == len(list(builder.boot.rglob("*"))) + 1
    with monkeypatch.context() as patch:
        patch.setattr(
            assembly,
            "storage_observation",
            lambda _path: {
                **storage_observation(output),
                "available_inodes": 4096,
            },
        )
        with pytest.raises(NativeError, match="Insufficient"):
            builder.layer_requirements()
    assert not builder.root.exists()
    assert not (output / "stock-share.tar").exists()
    layers, remaining = builder.layer_requirements()
    assert all(layer["inode_count"] > 0 for layer in layers.values())
    assert remaining > 32 * 1024 * 1024 * 3
    assert len(builder.storage_admissions) == 3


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
    for path in [*runtime.rglob("*"), runtime]:
        os.chown(path, 1000, 1000)
        path.chmod(0o777)
        run(["setfacl", "-m", "u:1000:rwx", path])
    package = directory / "package"
    package.mkdir()
    (directory / "base-layers").mkdir()
    layers = assembly.stock_base_layers(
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


def exercise_current_source_dispatch(
    *, project_root: Path, builder: str, docker: list[str]
) -> dict[str, object]:
    """Reach current storage admission through the real host assembly dispatcher.

    Only the synthetic official input and its read-only release descriptor are
    substituted. Source mounts and the actual already-provisioned builder stay
    real. No copied checkout, new image or production selection is involved.
    """
    original_checked = checked_local
    original_read = read_object
    original_mounts = project_mounts
    fixture = project_root / "tests/integration/builder/assembly_fixtures.py"
    with tempfile.TemporaryDirectory(prefix="gow-admit-") as temporary:
        base = Path(temporary)
        work = base / "tmp"
        work.mkdir()
        (work / "tmp").mkdir()
        common = [
            *docker,
            "run",
            "--rm",
            "--network=none",
            *project_mounts(project_root),
            "--env",
            "PYTHONPATH=/project/src",
        ]
        try:
            run(
                [
                    *common,
                    "--mount",
                    f"type=bind,src={work},dst=/work",
                    "--mount",
                    f"type=bind,src={fixture},dst=/fixture.py,readonly",
                    "--entrypoint",
                    "/opt/batocera-gow-tests/bin/python",
                    builder,
                    "/fixture.py",
                    "--inside",
                    "--prepare-dispatch",
                ]
            )
            image = work / "input/tiny.img.gz"
            release_path = project_root / "build-assets/release.json"
            release = original_read(release_path)
            payload = image.read_bytes()
            release.update(
                compressed_md5=hashlib.md5(payload, usedforsecurity=False).hexdigest(),
                compressed_sha256=hashlib.sha256(payload).hexdigest(),
            )
            descriptor = work / "release.json"
            descriptor.write_text(json.dumps(release), encoding="utf-8")

            def checked_fixture(path: Path, root: Path) -> Path:
                resolved = path.resolve()
                if resolved.is_relative_to(work):
                    return resolved
                return original_checked(path, root)

            def read_fixture(path: Path) -> dict[str, object]:
                return release if path == release_path else original_read(path)

            def fixture_mounts(root: Path) -> list[str]:
                return [
                    *original_mounts(root),
                    "--mount",
                    f"type=bind,src={descriptor},dst=/project/build-assets/release.json,readonly",
                ]

            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(assembly, "checked_local", checked_fixture)
                patch.setattr(assembly, "read_object", read_fixture)
                patch.setattr(assembly, "project_mounts", fixture_mounts)
                result = assembly.assemble_in_builder(
                    image=image,
                    output=work / "assembly",
                    builder=builder,
                    closure_bytes=0,
                    project_root=project_root,
                    docker=docker,
                )
            admissions = result["storage_admissions"]
            assert isinstance(admissions, list)
            assert len(admissions) == 3
            assert result["input_sha256"] == release["compressed_sha256"]
            return {
                "current_source_admissions": len(admissions),
                "official_base_proof": False,
                "source": "real assemble_in_builder and mounted current assembler",
            }
        finally:
            run(
                [
                    *common,
                    "--mount",
                    f"type=bind,src={base},dst=/work",
                    "--entrypoint",
                    "/opt/batocera-gow/bin/python",
                    builder,
                    "-m",
                    "batocera_gow.builder.assemble",
                    "retire",
                    "--output",
                    "/work",
                    "--name",
                    "tmp",
                    "--inside",
                ]
            )


class AssemblyFixtureArguments(argparse.Namespace):
    """Explicit fixture routes and builder selection without import-time cwd."""

    project_root: Path | None = None
    inside: bool = False
    dispatch_admission: bool = False
    prepare_dispatch: bool = False
    builder: str | None = None


def main() -> None:
    """Run real disposable builder assembly and exact Docker-load preservation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--inside", action="store_true")
    parser.add_argument("--dispatch-admission", action="store_true")
    parser.add_argument("--prepare-dispatch", action="store_true")
    parser.add_argument("--builder")
    args = AssemblyFixtureArguments()
    parser.parse_args(namespace=args)
    project_root = (args.project_root or Path.cwd()).resolve()
    builder = args.builder or os.environ.get(
        "GOW_FULL_X86_BUILDER", "batocera-gow-full-experiment-builder:trixie"
    )
    if args.inside:
        if args.prepare_dispatch:
            make_disk(Path("/work/input"))
            return
        exercise(Path("/work"), project_root)
        return
    if args.dispatch_admission:
        result = exercise_current_source_dispatch(
            project_root=project_root,
            builder=builder,
            docker=docker_command(),
        )
        sys.stdout.write(json.dumps(result) + "\n")
        return
    fixture = project_root / "tests/integration/builder/assembly_fixtures.py"
    output = project_root / "output/gow-full-x86/fixtures" / uuid.uuid4().hex
    output.mkdir(parents=True)

    docker = docker_command()
    run(
        [
            *docker,
            "run",
            "--rm",
            "--network",
            "none",
            "--name",
            "batocera-gow-full-experiment-fixtures-" + uuid.uuid4().hex[:12],
            *project_mounts(project_root),
            "--mount",
            f"type=bind,src={fixture},dst=/fixtures/assembly_fixtures.py,readonly",
            "--mount",
            f"type=bind,src={output},dst=/work",
            "--env",
            "PYTHONPATH=/project/src",
            "--entrypoint",
            "/opt/batocera-gow-tests/bin/python",
            builder,
            "/fixtures/assembly_fixtures.py",
            "--project-root",
            "/project",
            "--inside",
        ]
    )
    composition = read_object(output / "composition.json")
    base_names = composition["base_layers"]
    added_names = composition["added_layers"]
    assert isinstance(base_names, list)
    assert isinstance(added_names, list)
    base_layers = [output / string(name) for name in base_names]
    added_layers = [output / string(name) for name in added_names]
    image = "batocera-gow-full-experiment-fixture:metadata-" + uuid.uuid4().hex
    try:
        packager = ImagePackager(
            docker=docker,
            root=project_root,
            env=isolated_environment(ProjectPaths(project_root)),
        )
        labels = {"io.gow.full-x86.fixture": "true"}
        loaded = packager.load_layers(
            layers=[*base_layers, *added_layers],
            tag=image,
            labels=labels,
        )
        packager.verify_loaded(loaded, labels)
        saved = output / "exact-image-save.tar"
        with saved.open("xb") as stream:
            subprocess.run(  # noqa: S603 - Exact owned fixture image and frozen Docker argv.
                [*docker, "image", "save", image], stdout=stream, check=True
            )
        verification = output / "verification"
        verification.mkdir()
        verify_derived_archive(
            archive=saved,
            output=verification,
            expected_image=loaded.image_id,
            expected_layers=loaded.layers,
            base_layers=loaded.layers[: len(base_layers)],
            stock=output / "assembled/stock-manifest.json",
            base_share_layer=base_layers[-1],
        )
    finally:
        run([*docker, "image", "rm", image])


if __name__ == "__main__":
    main()
