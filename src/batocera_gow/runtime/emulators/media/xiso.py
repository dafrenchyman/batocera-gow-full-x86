"""Read-only raw XISO volume-descriptor and root-extent inspection."""

import os
import stat
from pathlib import Path

from batocera_gow.runtime.emulators.media.models import MediaError

XISO_SECTOR_SIZE = 2048
XISO_VOLUME_OFFSET = 32 * XISO_SECTOR_SIZE


def inspect_xiso(path: Path) -> dict[str, object]:
    """Inspect raw XISO volume metadata without reading the filesystem tree.

    Args:
        path: Actual selected ISO, including stock's resolved squashfs member.

    Returns:
        Public descriptor and root-extent fields, with no paths or media bytes.
        These establish structure only, not bootability or title rendering.

    Raises:
        MediaError: If the image is unreadable, changes during inspection, or
            lacks a complete sector-32 XDVDFS descriptor and in-image root extent.
    """
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb", buffering=0) as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or not before.st_mode & 0o444:
                msg = "XISO metadata requires a readable regular image"
                raise MediaError(msg)
            if before.st_size < XISO_VOLUME_OFFSET + XISO_SECTOR_SIZE:
                msg = "XISO volume descriptor is truncated"
                raise MediaError(msg)
            stream.seek(XISO_VOLUME_OFFSET)
            volume = stream.read(XISO_SECTOR_SIZE)
            after = os.fstat(stream.fileno())
    except OSError:
        # OS exceptions can contain private filenames, including in their cause.
        msg = "XISO metadata is unreadable"
        raise MediaError(msg) from None
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        msg = "XISO image changed during metadata inspection"
        raise MediaError(msg)
    magic = b"MICROSOFT*XBOX*MEDIA"
    if (
        len(volume) != XISO_SECTOR_SIZE
        or volume[:0x14] != magic
        or volume[0x7EC:] != magic
    ):
        msg = "XISO volume descriptor is invalid"
        raise MediaError(msg)
    root_sector = int.from_bytes(volume[0x14:0x18], "little")
    root_size = int.from_bytes(volume[0x18:0x1C], "little")
    if root_sector * XISO_SECTOR_SIZE + root_size > before.st_size:
        msg = "XISO root directory extent exceeds the image"
        raise MediaError(msg)
    return {
        "format": "xdvdfs",
        "sector_size": XISO_SECTOR_SIZE,
        "volume_offset": XISO_VOLUME_OFFSET,
        "image_size": before.st_size,
        "root_directory_sector": root_sector,
        "root_directory_size": root_size,
    }
