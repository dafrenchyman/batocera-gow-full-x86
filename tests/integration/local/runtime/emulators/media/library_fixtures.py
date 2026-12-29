"""Synthetic immutable catalog rules and owned temporary media roots."""

from pathlib import Path

from batocera_gow.runtime.emulators.media.catalog import Catalog, SystemRecord

# Inspection consumes directory/format records, not release-wide stock admission.
# Replay below still validates each saved record through the real stock loader.
MEDIA_CATALOG = Catalog(
    systems=tuple(
        SystemRecord(
            system=identifier,
            fullname=identifier,
            directory=directory,
            extensions=extensions,
            backends=(),
            command="unused-by-media-inspection",
        )
        for identifier, directory, extensions in (
            ("nes", "/userdata/roms/nes", (".nes",)),
            ("snes", "/userdata/roms/snes", (".sfc",)),
            ("megadrive", "/userdata/roms/megadrive", (".md",)),
            ("atari2600", "/userdata/roms/atari2600", (".a26",)),
            (
                "psx",
                "/userdata/roms/psx",
                (".cue", ".img", ".mdf", ".toc", ".m3u", ".ccd", ".iso"),
            ),
            ("xbox", "/userdata/roms/xbox", (".iso", ".squashfs")),
            ("ps3", "/userdata/roms/ps3", (".ps3",)),
            ("dreamcast", "/userdata/roms/dreamcast", (".gdi",)),
            ("imageviewer", "/userdata/screenshots", (".png",)),
        )
    ),
    catalog_id="representative-media-rules-only",
    revision=None,
)


def library(tmp_path: Path, system: str = "nes") -> Path:
    """Create a synthetic content root with one stock-system directory.

    Args:
        tmp_path: Owned temporary parent.
        system: Stock ROM directory to create.

    Returns:
        The created library root.
    """
    root = tmp_path / "library"
    (root / system).mkdir(parents=True)
    return root
