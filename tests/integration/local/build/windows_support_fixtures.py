"""Synthetic Windows PE and pinned source/legal fixtures for build admission."""

import io
import tarfile
from pathlib import Path


def pe_fixture() -> bytes:
    """PE format fixture, never presented as a compiled or executable proof."""
    data = bytearray(128)
    data[:2] = b"MZ"
    data[60:64] = (64).to_bytes(4, "little")
    data[64:68] = b"PE\0\0"
    data[68:70] = (0x8664).to_bytes(2, "little")
    data[88:90] = (0x20B).to_bytes(2, "little")
    return bytes(data)


def source_archive_fixture(exported: Path) -> None:
    """Write a tiny source/legal archive for admission, not a build provenance proof."""
    root = "SDL-e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
    members = {
        root + "/LICENSE.txt": (exported / "SDL-LICENSE.txt").read_bytes(),
        root + "/include/SDL_version.h": (
            b"#define SDL_MAJOR_VERSION   2\n#define SDL_MINOR_VERSION   32\n"
            b"#define SDL_PATCHLEVEL      2\n"
        ),
    }
    with tarfile.open(exported / "SDL-source.tar.gz", "w:gz") as archive:
        for name, data in members.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
