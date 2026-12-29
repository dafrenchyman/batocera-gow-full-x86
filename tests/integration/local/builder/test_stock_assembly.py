"""Export complete stock layers through bounded synthetic disk tools."""

import gzip
import hashlib
import json
import sys
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder.inventory import records
from batocera_gow.builder.stock import assembly, cleanup, commands
from tests.integration.local.builder.disk_fixtures import DiskTools


def test_assembly_exports_all_layers_boot_and_share_then_cleans_owned_products(
    disk_case: tuple[assembly.Assembler, DiskTools],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Synthetic disk readers still produce independently inspected real archives."""
    builder, tools = disk_case
    tools.install(monkeypatch)
    compressed = builder.image.read_bytes()
    release = builder.project_root / "build-assets/release.json"
    release.write_text(
        json.dumps(
            {
                "compressed_md5": hashlib.md5(
                    compressed, usedforsecurity=False
                ).hexdigest(),
                "release": "fixture-release",
                "upstream_revision": "fixture-revision",
            }
        ),
        encoding="utf-8",
    )
    input_sha = hashlib.sha256(compressed).hexdigest()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "assemble",
            "--project-root",
            str(builder.project_root),
            "--docker",
            "synthetic-docker",
            "--inside",
            "--image",
            str(builder.image),
            "--output",
            str(builder.output),
            "--input-sha256",
            input_sha,
            "--closure-bytes",
            "13",
        ],
    )
    commands.main()
    result = records.read_object(builder.output / "assembly-manifest.json")
    assert json.loads(capsys.readouterr().out) == result
    assert result["input_sha256"] == input_sha
    assert result["release"] == "fixture-release"
    assert result["upstream_revision"] == "fixture-revision"
    assert result["disk_bytes"] == 8192
    assert result["remaining_space_bound_bytes"] == 176537
    assert result["closure_bytes"] == 13
    stock = records.read_snapshot(builder.output / "stock-manifest.json")
    assert stock["entries"]["/usr/bin/frontend"]["mode"] == 0o751
    assert stock["entries"]["/absolute-link"].get("target") == "/usr/bin/frontend"
    assert stock["entries"]["/boot/firmware.cfg"].get("size") == 18
    with tarfile.open(builder.output / "stock-root.tar") as archive:
        for name, expected in (
            ("./usr/lib/secondary.so", b"secondary layer"),
            ("./usr/bin/frontend", b"main layer"),
            ("./boot/firmware.cfg", b"complete FAT extra"),
        ):
            stream = archive.extractfile(name)
            assert stream is not None
            with stream:
                assert stream.read() == expected
    share = records.read_snapshot(builder.output / "share-manifest.json")
    assert share["entries"]["/system/settings"].get("size") == 25
    assert builder.image.read_bytes() == compressed
    assert not builder.disk.exists()
    for name in (
        "root",
        "fat",
        "batocera",
        "rufomaculata",
        "tmp",
        "guestfs-cache",
        "share-inventory-root",
    ):
        assert not (builder.output / name).exists()
    assert records.read_object(builder.output / "assembly-manifest.json") == result
    with pytest.raises(ValueError, match="fresh empty directory"):
        commands.assemble_in_builder(
            builder.image,
            builder.output,
            "new-tools-selector",
            13,
            project_root=builder.project_root,
            docker=["must-not-execute"],
        )
    assert records.read_object(builder.output / "assembly-manifest.json") == result


@pytest.mark.parametrize(
    "kind", ["file-collision", "reserved-nix", "bad-opt", "bad-boot", "nonempty-boot"]
)
def test_assembly_refuses_stock_collisions_without_exporting_success(
    disk_case: tuple[assembly.Assembler, DiskTools],
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    """Overlaps and unsafe addition/mount roots cannot produce a stock archive."""
    builder, tools = disk_case
    if kind == "file-collision":
        (tools.main / "usr/lib").mkdir()
        (tools.main / "usr/lib/secondary.so").write_bytes(b"conflicting main")
    elif kind == "reserved-nix":
        (tools.main / "nix").symlink_to("/foreign")
    elif kind == "bad-opt":
        (tools.main / "opt").write_bytes(b"not a directory")
    elif kind == "bad-boot":
        (tools.main / "boot").symlink_to("/foreign")
    else:
        (tools.main / "boot").mkdir()
        (tools.main / "boot/foreign").write_bytes(b"must not merge")
    tools.install(monkeypatch)
    with pytest.raises(
        ValueError,
        match=r"collisions|collides|not a real directory|not an empty mountpoint",
    ):
        builder.assemble()
    assert not (builder.output / "assembly-manifest.json").exists()
    assert not (builder.output / "stock-root.tar").exists()
    assert builder.image.is_file()
    cleanup.clean_failed_assembly(builder.output)
    assert list(builder.output.iterdir()) == []
    assert builder.image.is_file()


@pytest.mark.parametrize(
    "failure", ["missing-layer", "wrong-filesystem", "listing-failure"]
)
def test_assembly_failure_retains_verified_input_and_never_commits_manifest(
    disk_case: tuple[assembly.Assembler, DiskTools],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """External-reader failures cannot leave a successful assembly record."""
    builder, tools = disk_case
    if failure == "missing-layer":
        (tools.boot / "boot/rufomaculata").unlink()
    elif failure == "wrong-filesystem":
        tools.filesystem = "xfs"
    elif failure == "listing-failure":
        tools.listing_status = 7
    tools.install(monkeypatch)
    with pytest.raises(
        ValueError,
        match=(r"root layer missing|expected ext4|cannot list complete SquashFS"),
    ):
        builder.assemble()
    assert not (builder.output / "assembly-manifest.json").exists()
    assert builder.image.is_file()
    cleanup.clean_failed_assembly(builder.output)
    assert list(builder.output.iterdir()) == []


def test_empty_compressed_disk_cannot_allocate_extracted_products(
    project: Path,
) -> None:
    """A valid empty gzip stream is refused before any disk output is allocated."""
    image = project / "empty.gz"
    with gzip.open(image, "wb"):
        pass
    output = project / "empty-output"
    output.mkdir()
    builder = assembly.Assembler(image, output, project_root=project)
    with pytest.raises(ValueError, match="empty compressed disk image"):
        builder.decompressed_size()
    assert list(output.iterdir()) == []
