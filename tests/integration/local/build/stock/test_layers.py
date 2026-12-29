"""Stock-base fixture and behavior contracts."""

import json
import os
import sys
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder.inventory.cli import verify_base_command
from batocera_gow.builder.inventory.snapshot import Inventory
from batocera_gow.builder.inventory.verification import verify_base_archive
from batocera_gow.builder.stock.layers import extract_archive, stock_base_layers
from batocera_gow.builder.stock.process import run
from batocera_gow.host.build.image import ImagePackager
from tests.integration.local.build.executable_fixtures import FIXTURES


def test_stock_layers_preserve_complete_bytes_and_metadata(
    stock_archives: Path,
) -> None:
    """Splitting stock does not flatten ACLs, links, boot files or parent metadata."""
    output = stock_archives / "layers"
    output.mkdir()
    layers = stock_base_layers(
        stock_root=stock_archives / "stock-root.tar",
        seed=stock_archives / "stock-share.tar",
        output=output,
        limit=80_000,
    )
    assert len(layers) >= 3
    assert all(layer.stat().st_size <= 80_000 for layer in layers)
    loaded = stock_archives / "unpacked"
    loaded.mkdir()
    # Hardlinks may refer to files in an earlier physical stock layer.
    for layer in layers:
        run(
            [
                "tar",
                "-xpf",
                str(layer),
                "-C",
                str(loaded),
                "--numeric-owner",
                "--same-permissions",
                "--acls",
                "--xattrs",
                "--xattrs-include=*",
                "--delay-directory-restore",
            ],
        )
    reference = Inventory(stock_archives / "stock").capture()
    Inventory.compare_archive(
        archive=stock_archives / "stock-root.tar",
        reference=reference,
        root=loaded,
    )
    assert (loaded / "usr/share/program").read_bytes() == bytes(range(256)) * 192
    assert (loaded / "usr/share/program").stat().st_ino == (
        loaded / "usr/share/program-link"
    ).stat().st_ino
    # Path.readlink normalizes separators and dot segments, losing stock text.
    assert os.readlink(loaded / "absolute-link") == "/usr//share/./program"  # noqa: PTH115
    assert (loaded / "opt/gow-full-x86/stock-share.tar").read_bytes() == (
        stock_archives / "stock-share.tar"
    ).read_bytes()


def test_exact_saved_base_verification_rejects_reordered_layers(
    stock_archives: Path,
) -> None:
    """Actual config/layer identities bind preservation, not a tag or count."""
    output = stock_archives / "layers"
    output.mkdir()
    layers = stock_base_layers(
        stock_root=stock_archives / "stock-root.tar",
        seed=stock_archives / "stock-share.tar",
        output=output,
        limit=80_000,
    )
    saved = stock_archives / "saved.tar"
    image = ImagePackager(
        docker=[sys.executable, str(FIXTURES / "image_loader.py"), str(saved)],
        root=stock_archives,
        env=dict(os.environ),
    ).load_layers(layers=layers, tag="fixture:stock", labels={}, stock_base=True)
    verification = stock_archives / "verification"
    verification.mkdir()
    result = verify_base_command(
        [
            "--archive",
            str(saved),
            "--stock-root",
            str(stock_archives / "stock-root.tar"),
            "--stock-share",
            str(stock_archives / "stock-share.tar"),
            "--reference",
            str(stock_archives / "stock-manifest.json"),
            "--share-reference",
            str(stock_archives / "share-manifest.json"),
            "--output",
            str(verification),
            "--expected-image",
            image.image_id,
            "--expected-layers",
            json.dumps(image.layers),
        ]
    )
    assert result["share_verified"] is True
    assert result["image"] == image.image_id
    assert result["layers"] == list(image.layers)
    refused = stock_archives / "refused"
    refused.mkdir()
    with pytest.raises(ValueError, match="ordered layer"):
        verify_base_archive(
            archive=saved,
            stock_root=stock_archives / "stock-root.tar",
            stock_share=stock_archives / "stock-share.tar",
            reference=stock_archives / "stock-manifest.json",
            share_reference=stock_archives / "share-manifest.json",
            output=refused,
            expected_image=image.image_id,
            expected_layers=tuple(reversed(image.layers)),
        )
    assert not (refused / "inventory-verification.json").exists()
    with tarfile.open(saved) as archive:
        manifest = archive.extractfile("manifest.json")
        assert manifest is not None
        config_name = json.load(manifest)[0]["Config"]
        config_file = archive.extractfile(config_name)
        assert config_file is not None
        config_bytes = config_file.read()
        config = json.loads(config_bytes)
    assert (verification / "image-config.json").read_bytes() == config_bytes
    assert not (refused / "image-config.json").exists()
    assert config["config"]["Entrypoint"] == []
    assert config["config"]["Cmd"] == []


def test_oversized_stock_member_refuses_without_discarding_stock(
    stock_archives: Path,
) -> None:
    """A physical-layer cap cannot be met by truncating an indivisible stock file."""
    output = stock_archives / "too-small"
    output.mkdir()
    with pytest.raises(ValueError, match="physical layer"):
        stock_base_layers(
            stock_root=stock_archives / "stock-root.tar",
            seed=stock_archives / "stock-share.tar",
            output=output,
            limit=16_384,
        )
    assert not list(output.iterdir())
    root = stock_archives / "still-readable"
    root.mkdir()
    extract_archive(stock_archives / "stock-root.tar", root)
    assert (root / "boot/EFI/boot.bin").read_bytes() == b"official boot" * 4096


def test_saved_base_rejects_changed_stock_bytes_even_with_matching_oci(
    stock_archives: Path,
) -> None:
    """An internally valid image still fails if its stock payload was changed."""
    output = stock_archives / "changed-layers"
    output.mkdir()
    layers = stock_base_layers(
        stock_root=stock_archives / "stock-root.tar",
        seed=stock_archives / "stock-share.tar",
        output=output,
        limit=80_000,
    )
    changed = False
    for layer in layers:
        with tarfile.open(layer) as archive:
            for member in archive:
                if member.isfile() and Path(member.name).name in (
                    "program",
                    "program-link",
                ):
                    with layer.open("r+b") as stream:
                        stream.seek(member.offset_data)
                        stream.write(b"X")
                    changed = True
    assert changed, "fixture must alter the real hardlink group's payload"
    saved = stock_archives / "changed-image.tar"
    loaded = ImagePackager(
        docker=[sys.executable, str(FIXTURES / "image_loader.py"), str(saved)],
        root=stock_archives,
        env=dict(os.environ),
    ).load_layers(layers=layers, tag="fixture:changed", labels={}, stock_base=True)
    verification = stock_archives / "changed-verification"
    verification.mkdir()
    with pytest.raises(ValueError, match="changed stock content"):
        verify_base_archive(
            archive=saved,
            stock_root=stock_archives / "stock-root.tar",
            stock_share=stock_archives / "stock-share.tar",
            reference=stock_archives / "stock-manifest.json",
            share_reference=stock_archives / "share-manifest.json",
            output=verification,
            expected_image=loaded.image_id,
            expected_layers=loaded.layers,
        )
    assert not (verification / "inventory-verification.json").exists()
