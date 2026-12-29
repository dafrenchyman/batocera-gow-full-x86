"""Test media reproduction."""

from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .disc_selection_fixtures import (
    assert_media_metadata_preserved,
    assert_selected_disc,
)
from .media_resources import FAILURE_EXIT
from .media_selection_fixtures import select


@pytest.mark.parametrize("failure", ["changed-track", "missing-track", "symlink-track"])
def test_duckstation_cue_reproduction_rejects_changed_dependency_without_reroll(
    tmp_path: Path, failure: str, stock_catalog: Path
) -> None:
    """The actual probe preserves a disc's private identity, including its tracks."""
    library = tmp_path / "library"
    folder = library / "psx"
    folder.mkdir(parents=True)
    cue = folder / "private-title.cue"
    cue_bytes = b'FILE "private-track.bin" BINARY\n  TRACK 01 MODE2/2352\n'
    cue.write_bytes(cue_bytes)
    track = folder / "private-track.bin"
    track_bytes = b"Synthetic non-disc track"
    track.write_bytes(track_bytes)
    cue.chmod(0o444)
    track.chmod(0o444)
    before = {path.name: path.stat() for path in (cue, track)}
    code, value = select(
        tmp_path / "first",
        library,
        tmp_path / "no-record",
        catalog=stock_catalog,
        case="psx-duckstation",
    )
    assert code == 0
    assert value["selected"] is True
    report = record(value["report"])
    selection = tmp_path / "first/selection.json"
    assert_selected_disc(selection, library, report)
    code, value = select(
        tmp_path / "reproduced",
        library,
        selection,
        catalog=stock_catalog,
        case="psx-duckstation",
        required=True,
    )
    assert code == 0
    assert value["selected"] is True
    assert (
        tmp_path / "reproduced/selection.json"
    ).read_bytes() == selection.read_bytes()
    assert cue.read_bytes() == cue_bytes
    assert track.read_bytes() == track_bytes
    assert_media_metadata_preserved((cue, track), before)
    track.unlink()
    if failure == "changed-track":
        track.write_bytes(b"Changed synthetic track")
    elif failure == "symlink-track":
        foreign = tmp_path / "foreign-track"
        foreign.write_bytes(track_bytes)
        track.symlink_to(foreign)
    (folder / "alternative.iso").write_bytes(b"Must not be selected after failure")
    code, value = select(
        tmp_path / "rejected",
        library,
        selection,
        catalog=stock_catalog,
        case="psx-duckstation",
        required=True,
    )
    assert code == FAILURE_EXIT
    assert "failure" in value
    assert "report" not in value
    assert not (tmp_path / "rejected/selection.json").exists()
    assert cue.read_bytes() == cue_bytes
    if failure == "symlink-track":
        assert track.is_symlink()
        assert track.read_bytes() == track_bytes


@pytest.mark.parametrize(
    "failure", ["catalog", "symlink", "changed", "missing-record", "unreadable"]
)
def test_media_errors_are_nonpassing_and_never_rerolled_or_skipped(
    tmp_path: Path, failure: str, stock_catalog: Path
) -> None:
    """Reject broken catalog, media or reproduction state without selecting again."""
    library = tmp_path / "library"
    system = library / "nes"
    system.mkdir(parents=True)
    media = system / "selected.nes"
    media.write_bytes(b"Synthetic non-ROM bytes")
    select(tmp_path / "first", library, tmp_path / "no-record", catalog=stock_catalog)
    reproduction = tmp_path / "first/selection.json"
    catalog = stock_catalog
    if failure == "catalog":
        catalog = tmp_path / "wrong-catalog"
        catalog.write_text("<systemList />", encoding="utf-8")
    elif failure == "symlink":
        media.unlink()
        media.symlink_to(tmp_path / "foreign")
    elif failure == "changed":
        media.write_bytes(b"Changed selected identity")
        (system / "other.nes").write_bytes(b"Alternative must not be selected")
    elif failure == "missing-record":
        reproduction = tmp_path / "missing-record"
    elif failure == "unreadable":
        media.chmod(0)
    code, value = select(
        tmp_path / "second", library, reproduction, catalog=catalog, required=True
    )
    assert code == FAILURE_EXIT
    assert "failure" in value
    assert "report" not in value
    assert not (tmp_path / "second/selection.json").exists()
