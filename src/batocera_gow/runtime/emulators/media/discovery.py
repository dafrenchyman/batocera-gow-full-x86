"""Discover complete stock-supported media graphs without selecting an entry."""

import os
import stat
from pathlib import Path, PurePosixPath

from batocera_gow.runtime.emulators.media.access import open_member, walk_files
from batocera_gow.runtime.emulators.media.catalog import SystemRecord
from batocera_gow.runtime.emulators.media.descriptors import (
    descriptor_references,
    paired_references,
    resolve_reference,
)
from batocera_gow.runtime.emulators.media.models import (
    Candidate,
    Eligibility,
    IncompleteMediaError,
    MediaError,
)


def media_members(  # noqa: PLR0913 - recursive traversal keeps root, stock constraints, consumed members and cycle ancestry explicit.
    root: Path,
    entry: str,
    system_directory: str,
    consumed: set[str],
    supported: frozenset[str],
    *,
    active: frozenset[str] = frozenset(),
) -> tuple[str, ...]:
    """Preserve CUE, playlist, GDI, TOC and paired image relationships."""
    if entry in active:
        msg = "Cyclic media relationship"
        raise IncompleteMediaError(msg)
    suffix = PurePosixPath(entry).suffix.lower()
    descriptor = open_member(root, entry)
    try:
        metadata = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if stat.S_ISDIR(metadata.st_mode):
        files = walk_files(root, entry)
        if not files:
            msg = "Empty directory media"
            raise IncompleteMediaError(msg)
        return files
    if not stat.S_ISREG(metadata.st_mode) or not metadata.st_mode & 0o444:
        msg = "Companion discovery requires readable regular files"
        raise MediaError(msg)
    references = (
        descriptor_references(root, entry, suffix)
        if suffix in {".cue", ".m3u", ".gdi", ".toc"}
        else paired_references(root, entry, suffix)
    )
    members = {entry}
    for reference in references:
        companion = resolve_reference(entry, reference, system_directory)
        if (
            suffix == ".m3u"
            and PurePosixPath(companion).suffix.lower() not in supported
        ):
            msg = "Playlist references unsupported media"
            raise IncompleteMediaError(msg)
        consumed.add(companion)
        try:
            members.update(
                media_members(
                    root,
                    companion,
                    system_directory,
                    consumed,
                    supported,
                    active=active | {entry},
                )
            )
        except FileNotFoundError as error:
            msg = "Missing companion"
            raise IncompleteMediaError(msg) from error
    return tuple(sorted(members))


def _system_files(roms_view: Path, directory: str) -> tuple[str, ...] | None:
    """Inspect one stock system directory; only its absence is a no-media result."""
    metadata = roms_view.lstat()
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or not metadata.st_mode & 0o444
        or not metadata.st_mode & 0o111
    ):
        msg = "ROM mount discovery failed"
        raise MediaError(msg)
    try:
        descriptor = open_member(roms_view, directory)
    except FileNotFoundError:
        return None
    else:
        try:
            if not stat.S_ISDIR(os.fstat(descriptor).st_mode):
                msg = "Stock system directory is not a directory"
                raise MediaError(msg)
        finally:
            os.close(descriptor)
    return walk_files(roms_view, directory)


def _supported_entries(
    files: tuple[str, ...], supported: frozenset[str], directory: str
) -> set[str]:
    """Include stock-supported files and multi-file media directory entries."""
    entries = {
        entry for entry in files if PurePosixPath(entry).suffix.lower() in supported
    }
    for entry in files:
        for parent in PurePosixPath(entry).parents:
            if str(parent) != directory and parent.suffix.lower() in supported:
                entries.add(str(parent))
    return entries


def inspect_media(system: SystemRecord, roms_view: Path) -> Eligibility:
    """Discover stock-supported entries in an explicit view of the ROM mount.

    Args:
        system: Stock declaration including its exact directory.
        roms_view: Existing mounted ROM root in the executing filesystem namespace.
            The caller must first validate effective mounts for native use.

    Returns:
        Eligible complete entries or an explicit untested no-media disposition.

    Raises:
        MediaError: On access, symlink, containment or root discovery failures.
    """
    directory = system.rom_relative_directory
    if directory is None:
        msg = "Stock category is outside the ROM mount"
        raise MediaError(msg)
    try:
        files = _system_files(roms_view, directory)
        if files is None:
            return Eligibility(system, roms_view, (), 0)
        supported = frozenset(extension.lower() for extension in system.extensions)
        entries = _supported_entries(files, supported, directory)
        candidates: list[Candidate] = []
        rejected = 0
        consumed: set[str] = set()
        # Playlists first, then descriptors before independent image components.
        priority = {".m3u": 0, ".cue": 1, ".ccd": 1, ".gdi": 1, ".toc": 1}
        for entry in sorted(
            entries,
            key=lambda value: (
                priority.get(PurePosixPath(value).suffix.lower(), 2),
                value,
            ),
        ):
            if entry in consumed:
                continue
            try:
                members = media_members(
                    roms_view, entry, directory, consumed, supported
                )
                for member in members:
                    descriptor = open_member(roms_view, member)
                    with os.fdopen(descriptor, "rb") as stream:
                        if not os.fstat(stream.fileno()).st_mode & 0o444:
                            msg = "Media discovery access denied"
                            raise MediaError(msg)
                candidates.append(Candidate(entry, members))
                consumed.update(set(members) - {entry})
            except IncompleteMediaError:
                rejected += 1
        return Eligibility(
            system,
            roms_view,
            tuple(
                candidate
                for candidate in candidates
                if candidate.relative_path not in consumed
            ),
            rejected,
        )
    except OSError as error:
        msg = "Media filesystem discovery failed"
        raise MediaError(msg) from error
