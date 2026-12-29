"""Single private selections and exclusive reproducible record publication."""

import json
from pathlib import Path
from typing import TextIO
from uuid import UUID

import pytest

from batocera_gow.runtime.emulators.media.discovery import inspect_media
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.emulators.media.records import read_selection, write_selection
from batocera_gow.runtime.emulators.media.selection import (
    select_media,
    select_stock_mrboom,
)
from tests.integration.local.runtime.emulators.media.library_fixtures import (
    MEDIA_CATALOG,
    library,
)

RANDOM_UUID_VERSION = 4


@pytest.mark.parametrize("damage", ["none", "changed", "missing", "symlink"])
def test_shipped_mrboom_selection_never_discovers_private_alternates(
    tmp_path: Path, damage: str
) -> None:
    """Only the exact datainit marker can satisfy the maintained stock case."""
    root = library(tmp_path, "mrboom")
    shipped = tmp_path / "stock/usr/share/batocera/datainit/roms/mrboom/MrBoom.libretro"
    shipped.parent.mkdir(parents=True)
    shipped.write_bytes(b"synthetic stock marker")
    target = root / "mrboom/MrBoom.libretro"
    target.write_bytes(b"synthetic stock marker")
    (root / "mrboom/alternative.libretro").write_bytes(b"private alternate")
    if damage == "changed":
        target.write_bytes(b"private replacement")
    elif damage == "missing":
        target.unlink()
    elif damage == "symlink":
        target.unlink()
        target.symlink_to(shipped)
    if damage != "none":
        with pytest.raises(MediaError):
            select_stock_mrboom(root, stock_root=tmp_path / "stock")
    else:
        selected = select_stock_mrboom(root, stock_root=tmp_path / "stock")
        assert selected.entry == "mrboom/MrBoom.libretro"
        assert len(selected.members) == 1
        assert selected.members[0].size == 22
        independent = select_stock_mrboom(root, stock_root=tmp_path / "stock")
        assert independent.identity != selected.identity
        assert independent.members == selected.members
        private = tmp_path / "private"
        private.mkdir(mode=0o700)
        record = private / "selection.json"
        write_selection(record, selected)
        assert read_selection(record, root) == selected


def test_selected_identity_is_private_reproducible_and_never_rerolled(
    tmp_path: Path,
) -> None:
    """Selection is private, reproducible and never rerolled after a change."""
    root = library(tmp_path)
    (root / "nes/a.nes").write_bytes(b"synthetic A")
    (root / "nes/b.NES").write_bytes(b"synthetic B")
    choices: list[int] = []

    def choose(count: int) -> int:
        """Choose the second entry and record the available population.

        Args:
            count: Number of eligible entries offered by the selector.

        Returns:
            The independently selected second-entry index.
        """
        choices.append(count)
        return 1

    eligible = inspect_media(MEDIA_CATALOG.system("nes"), root)
    selected = select_media(eligible, choose)
    assert UUID(selected.identity).version == RANDOM_UUID_VERSION
    assert UUID(selected.identity).hex == selected.identity
    independent = select_media(eligible, lambda _count: 1)
    assert independent.identity != selected.identity
    assert independent.members == selected.members
    assert choices == [2]
    assert selected.entry == "nes/b.NES"
    assert [(member.relative_path, member.size) for member in selected.members] == [
        ("nes/b.NES", len(b"synthetic B"))
    ]
    destination = tmp_path / "private"
    destination.mkdir(mode=0o700)
    record = destination / "selection.json"
    write_selection(record, selected)
    assert record.stat().st_mode & 0o777 == 0o600
    restored = read_selection(record, root)
    assert restored == selected
    assert json.loads(record.read_text(encoding="utf-8"))["entry"] == "nes/b.NES"
    with pytest.raises(MediaError, match="record"):
        write_selection(record, selected)
    (root / "nes/b.NES").write_bytes(b"different B")
    with pytest.raises(MediaError, match="changed"):
        read_selection(record, root)
    assert choices == [2]


@pytest.mark.parametrize(
    "identity",
    ["", "not-a-uuid", "a" * 64, '{"entry":"nes/private-title.nes"}'],
)
def test_reproduction_rejects_nonopaque_selection_identity(
    tmp_path: Path, identity: str
) -> None:
    """Do not promote old private metadata or malformed references into reports."""
    root = library(tmp_path)
    (root / "nes/private-title.nes").write_bytes(b"synthetic media")
    selected = select_media(
        inspect_media(MEDIA_CATALOG.system("nes"), root), lambda _count: 0
    )
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    destination = private / "selection.json"
    write_selection(destination, selected)
    value = json.loads(destination.read_text(encoding="utf-8"))
    value["identity"] = identity
    destination.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(MediaError):
        read_selection(destination, root)


def test_replaced_selected_file_fails_without_choosing_again(tmp_path: Path) -> None:
    """Replacing an eligible file by a link cannot trigger a fresh selection."""
    root = library(tmp_path)
    entry = root / "nes/a.nes"
    entry.write_bytes(b"synthetic")
    eligible = inspect_media(MEDIA_CATALOG.system("nes"), root)
    entry.unlink()
    entry.symlink_to(tmp_path / "foreign")
    with pytest.raises(MediaError):
        select_media(eligible, lambda _count: 0)


def test_private_record_rejects_shared_parent_and_symlink(tmp_path: Path) -> None:
    """Private identity publication refuses shared parents and linked targets."""
    root = library(tmp_path)
    (root / "nes/test.nes").write_bytes(b"synthetic")
    selected = select_media(
        inspect_media(MEDIA_CATALOG.system("nes"), root), lambda _count: 0
    )
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o755)
    shared.chmod(0o755)
    with pytest.raises(MediaError, match="owner-only"):
        write_selection(shared / "record.json", selected)
    shared.chmod(0o700)
    foreign = tmp_path / "foreign"
    foreign.write_bytes(b"synthetic unrelated file")
    (shared / "record.json").symlink_to(foreign)
    with pytest.raises(MediaError):
        write_selection(shared / "record.json", selected)
    assert foreign.read_bytes() == b"synthetic unrelated file"


def test_reproduction_does_not_search_or_choose_unrelated_media(tmp_path: Path) -> None:
    """Reproduction reads only its identity, ignoring unrelated unsafe entries."""
    root = library(tmp_path)
    (root / "nes/chosen.nes").write_bytes(b"synthetic")
    selected = select_media(
        inspect_media(MEDIA_CATALOG.system("nes"), root), lambda _count: 0
    )
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    record = private / "record.json"
    write_selection(record, selected)
    (root / "nes/unrelated.nes").symlink_to(tmp_path / "foreign")
    assert read_selection(record, root) == selected


@pytest.mark.parametrize("interrupt", [False, True])
def test_private_record_publication_never_exposes_partial_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, interrupt: bool
) -> None:
    """A failed writer leaves no final record; readers see only complete identity."""
    root = library(tmp_path)
    (root / "nes/test.nes").write_bytes(b"synthetic non-ROM bytes")
    selected = select_media(
        inspect_media(MEDIA_CATALOG.system("nes"), root), lambda _size: 0
    )
    parent = tmp_path / "private"
    parent.mkdir(mode=0o700)
    destination = parent / "selection.json"
    original_dump = json.dump

    def partial_writer(value: object, stream: TextIO, *, sort_keys: bool) -> None:
        """Expose an interrupted write only through the unpublished temporary file.

        Args:
            value: Complete identity intended for publication.
            stream: Temporary output stream owned by the real writer.
            sort_keys: Preserve the production serializer's ordering request.

        Raises:
            OSError: If the scenario simulates an interrupted write.
        """
        stream.write('{"partial":')
        stream.flush()
        assert not destination.exists()
        if interrupt:
            message = "Synthetic interrupted record write"
            raise OSError(message)
        stream.seek(0)
        stream.truncate()
        original_dump(value, stream, sort_keys=sort_keys)

    monkeypatch.setattr(json, "dump", partial_writer)
    if interrupt:
        with pytest.raises(MediaError, match="creation failed"):
            write_selection(destination, selected)
        assert not list(parent.iterdir())
    else:
        write_selection(destination, selected)
        assert read_selection(destination, root) == selected
        assert list(parent.iterdir()) == [destination]
