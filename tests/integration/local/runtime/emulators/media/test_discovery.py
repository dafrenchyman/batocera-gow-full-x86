"""Stock format eligibility, absence and filesystem admission."""

from pathlib import Path

import pytest

from batocera_gow.runtime.emulators.media.discovery import inspect_media
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.emulators.media.selection import select_media
from tests.integration.local.runtime.emulators.media.library_fixtures import (
    MEDIA_CATALOG,
    library,
)


@pytest.mark.parametrize("state", ["missing", "empty", "unsupported"])
def test_absence_is_visible_untested_skip(tmp_path: Path, state: str) -> None:
    """Missing, empty and unsupported folders remain visible untested skips."""
    root = library(tmp_path)
    if state == "missing":
        (root / "nes").rmdir()
    if state == "unsupported":
        (root / "nes/readme.txt").write_bytes(b"synthetic notes")
    result = inspect_media(MEDIA_CATALOG.system("nes"), root)
    assert result.disposition == "Skipped: no compatible mounted media"
    assert not result.candidates


def test_remaining_libretro_routes_keep_formats_and_absence_case_local(
    tmp_path: Path,
) -> None:
    """Inspection cannot borrow a neighboring system's supported cartridge."""
    root = tmp_path / "library"
    entries = {
        "snes": "snes/selected.sfc",
        "megadrive": "megadrive/selected.md",
        "atari2600": "atari2600/selected.a26",
    }
    for relative in entries.values():
        path = root / relative
        path.parent.mkdir(parents=True)
        path.write_bytes(b"Synthetic non-ROM bytes")
    # Each foreign extension is valid for a different required case.
    for relative in (
        "snes/foreign.a26",
        "megadrive/foreign.sfc",
        "atari2600/foreign.md",
    ):
        (root / relative).write_bytes(b"Wrong system's synthetic cartridge")
    catalog = MEDIA_CATALOG
    for system, entry in entries.items():
        inspected = inspect_media(catalog.system(system), root)
        assert [candidate.relative_path for candidate in inspected.candidates] == [
            entry
        ]
        selected = select_media(inspected, lambda _count: 0)
        assert selected.system == system
        assert selected.entry == entry
    (root / "snes/selected.sfc").unlink()
    missing = inspect_media(catalog.system("snes"), root)
    assert missing.disposition == "Skipped: no compatible mounted media"
    assert not missing.candidates
    for system in ("megadrive", "atari2600"):
        selected = select_media(
            inspect_media(catalog.system(system), root), lambda _count: 0
        )
        assert selected.entry == entries[system]


def test_xbox_stock_formats_do_not_accept_raw_xbe_or_another_system_disc(
    tmp_path: Path,
) -> None:
    """Suffix eligibility uses real files, not a synthetic XISO boot assertion."""
    root = library(tmp_path, "xbox")
    (root / "xbox/default.xbe").write_bytes(b"Synthetic unsupported executable")
    (root / "xbox/disc.xiso").write_bytes(b"Synthetic unsupported suffix")
    (root / "xbox360").mkdir()
    (root / "xbox360/foreign.iso").write_bytes(b"Synthetic foreign-system disc")
    system = MEDIA_CATALOG.system("xbox")
    absent = inspect_media(system, root)
    assert absent.disposition == "Skipped: no compatible mounted media"
    assert not absent.candidates
    for name in ("disc.iso", "packed.squashfs"):
        (root / "xbox" / name).write_bytes(b"Synthetic selection bytes, not bootable")
    eligible = inspect_media(system, root)
    assert {candidate.relative_path for candidate in eligible.candidates} == {
        "xbox/disc.iso",
        "xbox/packed.squashfs",
    }
    selected = select_media(eligible, lambda _count: 0)
    assert selected.system == "xbox"
    assert selected.entry == "xbox/disc.iso"
    assert [member.relative_path for member in selected.members] == ["xbox/disc.iso"]


def test_directory_access_and_symlink_errors_are_not_media_absence(
    tmp_path: Path,
) -> None:
    """Access and symlink failures are errors rather than missing-media skips."""
    root = library(tmp_path)
    (root / "nes").chmod(0o000)
    try:
        with pytest.raises(MediaError, match="discovery"):
            inspect_media(MEDIA_CATALOG.system("nes"), root)
    finally:
        (root / "nes").chmod(0o700)
    outside = tmp_path / "outside.nes"
    outside.write_bytes(b"synthetic secret")
    (root / "nes/link.nes").symlink_to(outside)
    with pytest.raises(MediaError, match="symlink"):
        inspect_media(MEDIA_CATALOG.system("nes"), root)
    with pytest.raises(MediaError):
        inspect_media(MEDIA_CATALOG.system("nes"), tmp_path / "missing-root")


def test_unreadable_entry_and_non_rom_category_are_errors(tmp_path: Path) -> None:
    """Unreadable entries and non-ROM categories cannot claim media absence."""
    root = library(tmp_path)
    entry = root / "nes/a.nes"
    entry.write_bytes(b"synthetic")
    entry.chmod(0o000)
    with pytest.raises(MediaError):
        inspect_media(MEDIA_CATALOG.system("nes"), root)
    with pytest.raises(MediaError, match="ROM"):
        inspect_media(MEDIA_CATALOG.system("imageviewer"), root)


def test_all_six_absent_rows_remain_untested(tmp_path: Path) -> None:
    """Every required backend reports absent media without claiming coverage."""
    root = tmp_path / "empty-library"
    root.mkdir()
    results = [
        inspect_media(MEDIA_CATALOG.system(system), root)
        for system in ("nes", "snes", "megadrive", "atari2600", "psx", "xbox")
    ]
    assert all(
        result.disposition == "Skipped: no compatible mounted media"
        for result in results
    )
    assert not any(result.candidates for result in results)
