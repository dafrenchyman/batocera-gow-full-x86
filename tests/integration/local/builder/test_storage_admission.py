"""Refuse unknown capacity before allocating expanded assembly products."""

import shutil
import subprocess
from pathlib import Path

import pytest

from batocera_gow.builder.stock import assembly
from batocera_gow.common.records import NativeError
from batocera_gow.common.storage import storage_observation
from tests.integration.local.builder.archive_fixtures import AvailableStorage
from tests.integration.local.builder.disk_fixtures import DiskTools


def test_assembly_storage_refusal_preserves_compressed_input(
    disk_case: tuple[assembly.Assembler, DiskTools],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Capacity refusal cannot create a decompressed disk or destroy its input."""
    builder, _tools = disk_case
    compressed = builder.image.read_bytes()

    def constrained(_path: Path) -> AvailableStorage:
        return AvailableStorage()

    monkeypatch.setattr(shutil, "disk_usage", constrained)
    with pytest.raises(
        ValueError, match=r"insufficient storage.*verified input retained"
    ):
        builder.unpack_disk(8192)
    assert builder.image.read_bytes() == compressed
    assert list(builder.output.iterdir()) == []


@pytest.mark.parametrize("fault", ["quota", "inodes"])
def test_assembly_inode_or_quota_refusal_precedes_disk_allocation(
    disk_case: tuple[assembly.Assembler, DiskTools],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Large byte allowance cannot hide an unknown quota or exhausted inode pool."""
    builder, _tools = disk_case
    compressed = builder.image.read_bytes()
    observed = storage_observation(builder.output)
    observed["quota" if fault == "quota" else "available_inodes"] = (
        "unknown" if fault == "quota" else 0
    )
    monkeypatch.setattr(assembly, "storage_observation", lambda _path: observed)
    with pytest.raises(NativeError, match="allowance is unknown"):
        builder.unpack_disk(8192)
    assert builder.image.read_bytes() == compressed
    assert list(builder.output.iterdir()) == []


def test_expanded_inode_admission_includes_both_roots_boot_and_share(
    disk_case: tuple[assembly.Assembler, DiskTools],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refuse the measured expanded coexistence before extracting either root."""
    builder, tools = disk_case
    tools.install(monkeypatch)
    builder.unpack_disk(8192)
    builder.extract_boot()
    observed = storage_observation(builder.output)
    # The declared counts need10078 inodes plus the shared4096 reserve.
    observed["available_inodes"] = 14173
    monkeypatch.setattr(assembly, "storage_observation", lambda _path: observed)
    with pytest.raises(NativeError, match="Insufficient"):
        builder.layer_requirements()
    assert not builder.root.exists()
    assert not (builder.output / "stock-share.tar").exists()
    assert not (builder.output / "batocera").exists()


def test_unknown_share_inode_metadata_refuses_before_root_extraction(
    disk_case: tuple[assembly.Assembler, DiskTools],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A filesystem type claim cannot replace actual allocated SHARE inodes."""
    builder, tools = disk_case
    tools.install(monkeypatch)
    builder.unpack_disk(8192)
    builder.extract_boot()
    with builder.disk.open("r+b") as stream:
        stream.seek(4152)
        stream.write(b"\0\0")
    with pytest.raises(ValueError, match="ext4 superblock"):
        builder.layer_requirements()
    assert not builder.root.exists()
    assert not (builder.output / "stock-share.tar").exists()


def test_unknown_fat_inode_inventory_refuses_before_boot_copy(
    disk_case: tuple[assembly.Assembler, DiskTools],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unexpected listing output cannot authorize an unmeasured FAT expansion."""
    builder, tools = disk_case
    tools.install(monkeypatch)
    builder.unpack_disk(8192)
    monkeypatch.setattr(
        subprocess, "check_output", lambda *_args, **_kwargs: "unavailable\n"
    )
    with pytest.raises(ValueError, match="FAT inode inventory"):
        builder.extract_boot()
    assert not builder.boot.exists()
