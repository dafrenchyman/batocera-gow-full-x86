"""Exclusive private selection publication and exact selected-record replay."""

import json
import os
import re
import secrets
import stat
from collections.abc import Mapping
from pathlib import Path, PurePosixPath

from batocera_gow.runtime.emulators.media.access import open_directory
from batocera_gow.runtime.emulators.media.catalog import (
    CatalogError,
    load_catalog,
    object_record,
    text,
)
from batocera_gow.runtime.emulators.media.discovery import media_members
from batocera_gow.runtime.emulators.media.models import (
    Candidate,
    Eligibility,
    IncompleteMediaError,
    MediaError,
    MediaSelection,
)
from batocera_gow.runtime.emulators.media.selection import select_media
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection


def write_selection(path: Path, selection: MediaSelection) -> None:
    """Atomically publish an exclusive private record, never copying media bytes.

    The parent must already be an owner-only directory owned by this user.
    Existing records are never overwritten, including after a failed attempt.
    """
    try:
        value = {
            "schema": 1,
            "system": selection.system,
            "entry": selection.entry,
            "identity": selection.identity,
            "members": [
                [member.relative_path, list(member.identity), member.size]
                for member in selection.members
            ],
        }
        directory = open_directory(path.parent)
        try:
            parent = os.fstat(directory)
            if parent.st_uid != os.getuid() or parent.st_mode & 0o077:
                msg = "Private record parent must be owner-only"
                raise MediaError(msg)
            temporary = ".selection-" + secrets.token_hex(16)
            descriptor = os.open(
                temporary,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=directory,
            )
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                    json.dump(value, stream, sort_keys=True)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                # Link publication is atomic and refuses an existing destination.
                os.link(
                    temporary,
                    path.name,
                    src_dir_fd=directory,
                    dst_dir_fd=directory,
                    follow_symlinks=False,
                )
            finally:
                os.unlink(temporary, dir_fd=directory)
        finally:
            os.close(directory)
    except OSError as error:
        msg = "Private selection record creation failed"
        raise MediaError(msg) from error


def _read_selection_record(path: Path) -> dict[str, object]:
    """Read the private record only after checking its parent and file."""
    directory_fd = open_directory(path.parent)
    try:
        parent = os.fstat(directory_fd)
        if parent.st_uid != os.getuid() or parent.st_mode & 0o077:
            msg = "Selection record parent is not owner-only"
            raise MediaError(
                msg,
                code="replay-record-unsafe",
                mismatch_fields=tuple(
                    field
                    for field, invalid in (
                        ("record.parent.owner", parent.st_uid != os.getuid()),
                        ("record.parent.mode", bool(parent.st_mode & 0o077)),
                    )
                    if invalid
                ),
            )
        descriptor = os.open(
            path.name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory_fd,
        )
    finally:
        os.close(directory_fd)
    with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
        metadata = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != os.getuid()
            or metadata.st_mode & 0o077
            or metadata.st_nlink != 1
        ):
            msg = "Selection record is not owner-only"
            raise MediaError(
                msg,
                code="replay-record-unsafe",
                mismatch_fields=tuple(
                    field
                    for field, invalid in (
                        ("record.type", not stat.S_ISREG(metadata.st_mode)),
                        ("record.owner", metadata.st_uid != os.getuid()),
                        ("record.mode", bool(metadata.st_mode & 0o077)),
                        ("record.links", metadata.st_nlink != 1),
                    )
                    if invalid
                ),
            )
        if metadata.st_size > 1024 * 1024:
            msg = "Selection record is too large"
            raise MediaError(msg)
        return object_record(json.load(stream))


def _member_mismatch_fields(
    index: int, previous: object, current: list[object]
) -> list[str]:
    """Describe changes in one serialized member without exposing its values."""
    member_fields = ("relative_path", "identity", "size")
    identity_fields = ("device", "inode", "mtime_ns", "ctime_ns")
    if not isinstance(previous, list) or len(previous) != len(member_fields):
        return [f"members[{index}].record"]
    fields: list[str] = []
    if previous[0] != current[0]:
        fields.append(f"members[{index}].relative_path")
    previous_identity = previous[1]
    current_identity = current[1]
    if (
        isinstance(previous_identity, list)
        and isinstance(current_identity, list)
        and len(previous_identity) == len(current_identity) == len(identity_fields)
    ):
        fields.extend(
            f"members[{index}].{name}"
            for name, old, actual in zip(
                identity_fields, previous_identity, current_identity, strict=True
            )
            if old != actual
        )
    elif previous_identity != current_identity:
        fields.append(f"members[{index}].identity")
    if previous[2] != current[2]:
        fields.append(f"members[{index}].size")
    return fields


def _selection_mismatch_fields(
    record: Mapping[str, object], members: list[list[object]], identity: str
) -> tuple[str, ...]:
    """Compare the saved schema and exact member identities in record order."""
    expected = record.get("members")
    fields: list[str] = []
    if isinstance(expected, list) and len(expected) == len(members):
        for index, (old, current) in enumerate(zip(expected, members, strict=True)):
            fields.extend(
                _member_mismatch_fields(index=index, previous=old, current=current)
            )
    elif expected != members:
        fields.append("members")
    if record.get("schema") != 1:
        fields.append("schema")
    if re.fullmatch(r"[0-9a-f]{32}", identity) is None:
        fields.append("identity")
    return tuple(fields)


def read_selection(
    path: Path,
    roms_view: Path,
    *,
    catalog_path: Path | None = None,
    image_selection: ImageSelection = LEGACY_SELECTION,
) -> MediaSelection:
    """Reproduce the recorded entry only, failing on changed identity or members."""
    try:
        record = _read_selection_record(path)
        catalog = (
            load_catalog(selection=image_selection)
            if catalog_path is None
            else load_catalog(catalog_path, selection=image_selection)
        )
        system = catalog.system(text(record.get("system")))
        entry = text(record.get("entry"))
        directory = system.rom_relative_directory
        entry_path = PurePosixPath(entry)
        supported = frozenset(extension.lower() for extension in system.extensions)
        if (
            directory is None
            or entry_path.is_absolute()
            or ".." in entry_path.parts
            or not entry_path.is_relative_to(directory)
            or entry_path.suffix.lower() not in supported
        ):
            msg = "Recorded media containment or format changed"
            raise MediaError(msg)
        candidate = Candidate(
            entry, media_members(roms_view, entry, directory, set(), supported)
        )
        selection = select_media(
            Eligibility(system, roms_view, (candidate,), 0), lambda _count: 0
        )
        members: list[list[object]] = [
            [member.relative_path, list(member.identity), member.size]
            for member in selection.members
        ]
        identity = text(record.get("identity"))
        if (
            record.get("schema") != 1
            or re.fullmatch(r"[0-9a-f]{32}", identity) is None
            or members != record.get("members")
        ):
            msg = "Recorded media identity changed"
            raise MediaError(
                msg,
                code="replay-selection-changed",
                mismatch_fields=_selection_mismatch_fields(
                    record=record, members=members, identity=identity
                ),
            )
    except (
        OSError,
        CatalogError,
        UnicodeError,
        json.JSONDecodeError,
        IncompleteMediaError,
    ) as error:
        msg = "Private selection record cannot be reproduced"
        raise MediaError(msg) from error
    else:
        return MediaSelection(
            selection.system, selection.entry, selection.members, identity
        )
