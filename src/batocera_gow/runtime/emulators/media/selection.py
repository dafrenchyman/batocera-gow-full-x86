"""Choose once, retain member identity and select only shipped MrBoom content."""

import os
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from batocera_gow.runtime.emulators.media.access import open_member, read_member
from batocera_gow.runtime.emulators.media.catalog import MRBOOM_CONTENT, MRBOOM_ENTRY
from batocera_gow.runtime.emulators.media.discovery import media_members
from batocera_gow.runtime.emulators.media.models import (
    Eligibility,
    IncompleteMediaError,
    MediaError,
    MediaSelection,
)


def select_media(
    eligible: Eligibility, choose_index: Callable[[int], int]
) -> MediaSelection:
    """Choose exactly once and pin all member metadata; failures never trigger rerolls.

    Args:
        eligible: A successful read-only discovery result.
        choose_index: Injected random or deterministic choice in range(count).

    Raises:
        MediaError: If no candidate, invalid choice, changed input or read failure.
    """
    if not eligible.candidates:
        msg = "No compatible mounted media to select"
        raise MediaError(msg)
    index = choose_index(len(eligible.candidates))
    if not 0 <= index < len(eligible.candidates):
        msg = "Invalid selection index"
        raise MediaError(msg)
    candidate = eligible.candidates[index]
    try:
        system = eligible.stock
        directory = system.rom_relative_directory
        supported = frozenset(extension.lower() for extension in system.extensions)
        if (
            directory is None
            or media_members(
                eligible.roms_view, candidate.relative_path, directory, set(), supported
            )
            != candidate.members
        ):
            msg = "Selected media relationships changed"
            raise MediaError(msg)
        members = tuple(
            read_member(eligible.roms_view, member)[0] for member in candidate.members
        )
    except (OSError, IncompleteMediaError) as error:
        msg = "Selected media changed or cannot be read"
        raise MediaError(msg) from error
    return MediaSelection(
        eligible.system, candidate.relative_path, members, uuid4().hex
    )


def select_stock_mrboom(
    roms_view: Path, *, stock_root: Path = Path("/")
) -> MediaSelection:
    """Select only the shipped marker and require initialized bytes to match.

    Neither discovery nor random selection touches a private media library.
    Missing, redirected or changed stock/initialized content is an error, never
    a no-media skip. The normal selection record retains each member metadata identity.
    """
    try:
        stock_member, _ = read_member(stock_root, MRBOOM_CONTENT.lstrip("/"))
        member, _ = read_member(roms_view, MRBOOM_ENTRY)
    except OSError as error:
        msg = "Shipped MrBoom content is unavailable"
        raise MediaError(msg) from error
    with (
        os.fdopen(
            open_member(stock_root, MRBOOM_CONTENT.lstrip("/")), "rb"
        ) as original,
        os.fdopen(open_member(roms_view, MRBOOM_ENTRY), "rb") as initialized,
    ):
        same = member.size == stock_member.size
        while same:
            chunk = original.read(1024 * 1024)
            if initialized.read(len(chunk) if chunk else 1) != chunk:
                same = False
            if not chunk:
                break
        if not same:
            message = "Initialized MrBoom content differs from stock datainit"
            raise MediaError(message)
        for stream, record in ((original, stock_member), (initialized, member)):
            current = os.fstat(stream.fileno())
            if (
                current.st_dev,
                current.st_ino,
                current.st_mtime_ns,
                current.st_ctime_ns,
            ) != record.identity:
                message = "MrBoom content changed during comparison"
                raise MediaError(message)
    return MediaSelection("mrboom", MRBOOM_ENTRY, (member,), uuid4().hex)
