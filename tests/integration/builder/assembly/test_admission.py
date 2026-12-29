"""Admit real disk and expanded filesystem allocation before extraction."""

from pathlib import Path

import pytest

from batocera_gow.builder.stock import assembly
from batocera_gow.builder.stock.assembly import Assembler
from batocera_gow.common.records import NativeError
from batocera_gow.common.storage import storage_observation

from .disk_fixtures import make_disk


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
