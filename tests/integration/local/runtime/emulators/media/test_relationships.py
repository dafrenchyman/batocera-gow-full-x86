"""Complete disc, playlist and directory media relationships."""

from pathlib import Path

import pytest

from batocera_gow.runtime.emulators.media.discovery import inspect_media
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.emulators.media.records import read_selection, write_selection
from batocera_gow.runtime.emulators.media.selection import select_media
from tests.integration.local.runtime.emulators.media.library_fixtures import (
    MEDIA_CATALOG,
    library,
)


def test_cue_companions_are_complete_and_tracks_are_not_independent(
    tmp_path: Path,
) -> None:
    """A CUE selection owns all tracks and detects changed companion bytes."""
    root = library(tmp_path, "psx")
    cue = root / "psx/disc.cue"
    cue.write_text('FILE "track.bin" BINARY\n  TRACK 01 MODE2/2352\n', encoding="utf-8")
    system = MEDIA_CATALOG.system("psx")
    incomplete = inspect_media(system, root)
    assert not incomplete.candidates
    assert incomplete.rejected == 1
    (root / "psx/track.bin").write_bytes(b"synthetic track")
    result = inspect_media(system, root)
    assert len(result.candidates) == 1
    selection = select_media(result, lambda _count: 0)
    assert selection.entry == "psx/disc.cue"
    assert {member.relative_path for member in selection.members} == {
        "psx/disc.cue",
        "psx/track.bin",
    }
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    record = private / "selection.json"
    write_selection(record, selection)
    (root / "psx/track.bin").write_bytes(b"changed synthetic track")
    assert (
        select_media(inspect_media(system, root), lambda _count: 0).members
        != selection.members
    )
    with pytest.raises(MediaError, match="changed"):
        read_selection(record, root)


@pytest.mark.parametrize(
    "reference", ["../outside.bin", "/outside.bin", "nested/../../outside.bin"]
)
def test_descriptor_cannot_escape_selected_system(
    tmp_path: Path, reference: str
) -> None:
    """Descriptor traversal cannot reach outside its selected stock system."""
    root = library(tmp_path, "psx")
    (root / "psx/disc.cue").write_text(f'FILE "{reference}" BINARY\n', encoding="utf-8")
    with pytest.raises(MediaError, match="containment"):
        inspect_media(MEDIA_CATALOG.system("psx"), root)


def test_playlist_nested_companions_and_cycles(tmp_path: Path) -> None:
    """Nested playlists include all companions and reject recursive cycles."""
    root = library(tmp_path, "psx")
    (root / "psx/list.m3u").write_text("disc.cue\n", encoding="utf-8")
    (root / "psx/disc.cue").write_text('FILE "track.bin" BINARY\n', encoding="utf-8")
    (root / "psx/track.bin").write_bytes(b"synthetic")
    result = inspect_media(MEDIA_CATALOG.system("psx"), root)
    assert [candidate.relative_path for candidate in result.candidates] == [
        "psx/list.m3u"
    ]
    selected = select_media(result, lambda _count: 0)
    assert selected.entry == "psx/list.m3u"
    assert {member.relative_path for member in selected.members} == {
        "psx/list.m3u",
        "psx/disc.cue",
        "psx/track.bin",
    }
    (root / "psx/list.m3u").write_text("list.m3u\n", encoding="utf-8")
    assert inspect_media(MEDIA_CATALOG.system("psx"), root).rejected == 1


def test_paired_mdf_and_directory_media_require_their_contents(tmp_path: Path) -> None:
    """Paired discs and directory media are eligible only with their contents."""
    root = library(tmp_path, "psx")
    (root / "psx/disc.mdf").write_bytes(b"synthetic disc")
    assert not inspect_media(MEDIA_CATALOG.system("psx"), root).candidates
    (root / "psx/disc.mds").write_bytes(b"synthetic descriptor")
    selected = select_media(
        inspect_media(MEDIA_CATALOG.system("psx"), root), lambda _count: 0
    )
    assert selected.entry == "psx/disc.mdf"
    assert {member.relative_path for member in selected.members} == {
        "psx/disc.mdf",
        "psx/disc.mds",
    }
    (root / "ps3").mkdir()
    (root / "ps3/title.ps3").mkdir()
    assert not inspect_media(MEDIA_CATALOG.system("ps3"), root).candidates
    (root / "ps3/title.ps3/data").write_bytes(b"synthetic package data")
    selected = select_media(
        inspect_media(MEDIA_CATALOG.system("ps3"), root), lambda _count: 0
    )
    assert selected.entry == "ps3/title.ps3"
    assert [member.relative_path for member in selected.members] == [
        "ps3/title.ps3/data"
    ]


def test_clonecd_includes_optional_subchannels_without_requiring_them(
    tmp_path: Path,
) -> None:
    """CloneCD requires its image while including optional subchannel data."""
    root = library(tmp_path, "psx")
    (root / "psx/disc.ccd").write_bytes(b"synthetic descriptor")
    assert not inspect_media(MEDIA_CATALOG.system("psx"), root).candidates
    (root / "psx/disc.img").write_bytes(b"synthetic image")
    eligible = inspect_media(MEDIA_CATALOG.system("psx"), root)
    assert len(eligible.candidates) == 1
    selected = select_media(eligible, lambda _count: 0)
    assert selected.entry == "psx/disc.ccd"
    assert {member.relative_path for member in selected.members} == {
        "psx/disc.ccd",
        "psx/disc.img",
    }
    (root / "psx/disc.sub").write_bytes(b"synthetic subchannels")
    selected = select_media(
        inspect_media(MEDIA_CATALOG.system("psx"), root), lambda _count: 0
    )
    assert selected.entry == "psx/disc.ccd"
    assert {member.relative_path for member in selected.members} == {
        "psx/disc.ccd",
        "psx/disc.img",
        "psx/disc.sub",
    }


@pytest.mark.parametrize(
    ("system", "descriptor", "content", "companion"),
    [
        ("dreamcast", "disc.gdi", '1\n1 0 4 2352 "track.bin" 0\n', "track.bin"),
        ("psx", "disc.toc", 'CD_ROM\nDATAFILE "track.bin"\n', "track.bin"),
    ],
)
def test_other_disc_descriptors_require_referenced_tracks(
    tmp_path: Path, system: str, descriptor: str, content: str, companion: str
) -> None:
    """GDI and TOC selections retain the exact referenced track companions."""
    root = library(tmp_path, system)
    (root / system / descriptor).write_text(content, encoding="utf-8")
    assert not inspect_media(MEDIA_CATALOG.system(system), root).candidates
    (root / system / companion).write_bytes(b"synthetic track")
    selected = select_media(
        inspect_media(MEDIA_CATALOG.system(system), root), lambda _count: 0
    )
    assert selected.entry == f"{system}/{descriptor}"
    assert {member.relative_path for member in selected.members} == {
        f"{system}/{descriptor}",
        f"{system}/{companion}",
    }


def test_relative_track_reference_may_stay_inside_the_same_system(
    tmp_path: Path,
) -> None:
    """Relative companions may traverse directories within the selected system."""
    root = library(tmp_path, "psx")
    (root / "psx/discs").mkdir()
    (root / "psx/tracks").mkdir()
    (root / "psx/discs/disc.cue").write_text(
        'FILE "../tracks/track.bin" BINARY\n', encoding="utf-8"
    )
    (root / "psx/tracks/track.bin").write_bytes(b"synthetic track")
    selected = select_media(
        inspect_media(MEDIA_CATALOG.system("psx"), root), lambda _count: 0
    )
    assert {member.relative_path for member in selected.members} == {
        "psx/discs/disc.cue",
        "psx/tracks/track.bin",
    }
