"""Nonbootable XDVDFS metadata, extent and access-refusal fixtures."""

import os
import struct
from pathlib import Path

import pytest

from batocera_gow.runtime.emulators.media.discovery import inspect_media
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.emulators.media.selection import select_media
from batocera_gow.runtime.emulators.media.xiso import inspect_xiso
from tests.integration.local.runtime.emulators.media.library_fixtures import (
    MEDIA_CATALOG,
    library,
)


def xiso_metadata(
    path: Path,
    *,
    root_sector: int = 34,
    root_size: int = 28,
    image_size: int = 73728,
    partition_offset: int = 0,
) -> Path:
    """Write only public XDVDFS metadata and an empty data-file directory entry.

    The layout follows antangelo/xdvdfs at
    6b05af7fba79d567ef8c9698c8702b8d782248b8:
    xdvdfs-core/src/layout/{volume,disk_node,disk_data,region}.rs.
    Sector 32 has matching 20-byte signatures at offsets 0 and 0x7ec,
    followed by little-endian root-sector and byte-length fields at 0x14.
    No executable, firmware, guest program or private-media bytes are present.
    A shifted fixture models extraction-tool input, not supported xemu media.

    Args:
        path: Owned temporary image destination.
        root_sector: Root-directory sector relative to the partition start.
        root_size: Declared root-directory length in bytes.
        image_size: Sparse partition length in bytes.
        partition_offset: Leading sparse padding for unsupported shifted images.

    Returns:
        The created metadata-only image path.
    """
    volume = bytearray(b"\xa5" * 2048)
    volume[:20] = b"MICROSOFT*XBOX*MEDIA"
    volume[0x7EC:] = b"MICROSOFT*XBOX*MEDIA"
    struct.pack_into("<IIQ", volume, 0x14, root_sector, root_size, 123456789)
    with path.open("wb") as stream:
        stream.truncate(partition_offset + image_size)
        stream.seek(partition_offset + 65536)
        stream.write(volume)
        if root_size:
            stream.seek(partition_offset + root_sector * 2048)
            # One zero-length ordinary file. Its name is not exported evidence.
            stream.write(struct.pack("<HHIIBB", 0, 0, 0, 0, 0x20, 12) + b"metadata.txt")
    return path


@pytest.mark.parametrize(
    ("root_sector", "root_size", "image_size"),
    [
        (33, 28, 71680),
        (34, 28, 73728),
        (264, 2048, 544768),
        (47, 4097, 102400),
        (0, 0, 67584),
        (10, 0, 67584),
        (33, 0, 67584),
        (34, 28, 69660),
    ],
)
def test_xiso_structure_accepts_supported_root_offsets_without_mutation(
    tmp_path: Path, root_sector: int, root_size: int, image_size: int
) -> None:
    """Format evidence is descriptor/extent validation, not a bootability claim."""
    path = xiso_metadata(
        tmp_path / "private-disc.iso",
        root_sector=root_sector,
        root_size=root_size,
        image_size=image_size,
    )
    path.chmod(0o444)
    before = path.stat()
    original = path.read_bytes()
    evidence = inspect_xiso(path)
    assert evidence == {
        "format": "xdvdfs",
        "sector_size": 2048,
        "volume_offset": 65536,
        "image_size": image_size,
        "root_directory_sector": root_sector,
        "root_directory_size": root_size,
    }
    assert path.read_bytes() == original
    after = path.stat()
    assert (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mode,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ) == (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mode,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )
    assert sorted(item.name for item in tmp_path.iterdir()) == ["private-disc.iso"]


@pytest.mark.parametrize(
    "damage",
    [
        "empty",
        "truncated-volume",
        "conventional-iso",
        "renamed-executable",
        "missing-leading-signature",
        "missing-trailing-signature",
        "root-start-outside-image",
        "root-end-outside-image",
        "maximum-root-sector",
        "maximum-root-size",
        "big-endian-root",
    ],
)
def test_xiso_structure_rejects_invalid_selected_media_without_mutation(
    tmp_path: Path, damage: str
) -> None:
    """A selected .iso stays an error, never a successful no-media disposition."""
    root = library(tmp_path, "xbox")
    path = xiso_metadata(root / "xbox/private-invalid.iso")
    with path.open("r+b") as stream:
        if damage == "empty":
            stream.truncate(0)
        elif damage == "truncated-volume":
            stream.truncate(67583)
        elif damage in ("conventional-iso", "renamed-executable"):
            stream.truncate(0)
            stream.truncate(73728)
            stream.seek(32768 if damage == "conventional-iso" else 0)
            stream.write(b"\x01CD001\x01" if damage == "conventional-iso" else b"XBEH")
        elif damage.startswith("missing-"):
            stream.seek(65536 if damage == "missing-leading-signature" else 67564)
            stream.write(b"not-an-xbox-signature")
        else:
            stream.seek(65556)
            if damage == "root-start-outside-image":
                stream.write(struct.pack("<II", 36, 28))
            elif damage == "root-end-outside-image":
                stream.write(struct.pack("<II", 35, 2049))
            elif damage == "maximum-root-sector":
                stream.write(struct.pack("<II", 0xFFFFFFFF, 28))
            elif damage == "maximum-root-size":
                stream.write(struct.pack("<II", 34, 0xFFFFFFFF))
            elif damage == "big-endian-root":
                stream.write(struct.pack(">II", 34, 28))
    path.chmod(0o444)
    before = path.stat()
    original = path.read_bytes()
    eligible = inspect_media(MEDIA_CATALOG.system("xbox"), root)
    assert eligible.disposition == "eligible"
    assert select_media(eligible, lambda _count: 0).entry == "xbox/private-invalid.iso"
    with pytest.raises(MediaError, match=r"(?i)xiso|xdvdfs") as caught:
        inspect_xiso(path)
    assert "private-invalid" not in str(caught.value)
    assert "Skipped: no compatible mounted media" not in str(caught.value)
    assert path.read_bytes() == original
    after = path.stat()
    assert (after.st_size, after.st_mode, after.st_mtime_ns, after.st_ctime_ns) == (
        before.st_size,
        before.st_mode,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )
    assert sorted(item.name for item in path.parent.iterdir()) == [
        "private-invalid.iso"
    ]


@pytest.mark.parametrize("partition_offset", [405798912, 265879552, 34078720])
def test_xiso_structure_does_not_reinterpret_shifted_full_disc_dumps(
    tmp_path: Path, partition_offset: int
) -> None:
    """Xdvdfs extraction offsets are not xemu raw-CD partition remapping.

    https://xemu.app/docs/disc-images/ explicitly excludes full redump images.
    Pinned xemu hw/ide/atapi.c reads LBA * 2048 without a partition offset.
    Keep these fixtures sparse and never read their large padding into memory.
    """
    path = xiso_metadata(
        tmp_path / "private-full-dump.iso", partition_offset=partition_offset
    )
    path.chmod(0o444)
    before = path.stat()
    with pytest.raises(MediaError, match=r"(?i)xiso|xdvdfs"):
        inspect_xiso(path)
    after = path.stat()
    assert (after.st_size, after.st_mode, after.st_mtime_ns, after.st_ctime_ns) == (
        before.st_size,
        before.st_mode,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )
    with path.open("rb") as stream:
        stream.seek(partition_offset + 65536)
        assert stream.read(20) == b"MICROSOFT*XBOX*MEDIA"


@pytest.mark.parametrize(
    "state", ["missing", "directory", "fifo", "symlink", "unreadable"]
)
def test_xiso_structure_unreadable_or_nonregular_image_has_private_safe_error(
    tmp_path: Path, state: str
) -> None:
    """Inspection refuses nonregular inputs without blocking or exposing paths."""
    path = tmp_path / "private-inaccessible.iso"
    target = xiso_metadata(tmp_path / "private-original.iso")
    original = target.read_bytes()
    if state == "directory":
        path.mkdir()
    elif state == "fifo":
        os.mkfifo(path)
    elif state == "symlink":
        path.symlink_to(target)
    elif state == "unreadable":
        path = target
        path.chmod(0o000)
    try:
        with pytest.raises(MediaError, match="XISO") as caught:
            inspect_xiso(path)
        assert "private-" not in str(caught.value)
        assert str(tmp_path) not in str(caught.value)
    finally:
        target.chmod(0o600)
    assert target.read_bytes() == original
