"""Admit stock archive namespaces before metadata-preserving extraction."""

import subprocess
import tarfile
from pathlib import Path, PurePosixPath


def validate_tar(path: Path) -> None:
    """Reject traversal, duplicate entries and writes through archive symlinks."""
    entries: dict[str, tarfile.TarInfo] = {}
    with tarfile.open(path, "r:*") as archive:
        for member in archive:
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts:
                message = f"unsafe archive member: {member.name}"
                raise ValueError(message)
            normalized = str(name)
            if normalized in entries:
                message = f"duplicate archive member: {normalized}"
                raise ValueError(message)
            entries[normalized] = member
            if member.islnk():
                target = PurePosixPath(member.linkname)
                if target.is_absolute() or ".." in target.parts:
                    message = f"unsafe hardlink: {member.linkname}"
                    raise ValueError(message)
    validate_tar_links(entries)


def validate_tar_links(entries: dict[str, tarfile.TarInfo]) -> None:
    """Refuse archive writes through non-directories and dangling hardlinks."""
    for name, member in entries.items():
        for parent in PurePosixPath(name).parents:
            ancestor = entries.get(str(parent))
            if ancestor is not None and not ancestor.isdir():
                message = f"archive traverses non-directory: {name}"
                raise ValueError(message)
        if member.islnk():
            target_member = entries.get(str(PurePosixPath(member.linkname)))
            if target_member is None or not (
                target_member.isfile() or target_member.islnk()
            ):
                message = f"hardlink does not name a file: {name}"
                raise ValueError(message)


def _stock_member_name(member: tarfile.TarInfo) -> str:
    name = PurePosixPath(member.name)
    if (
        name.is_absolute()
        or ".." in name.parts
        or any(part.startswith(".wh.") for part in name.parts)
    ):
        message = "unsafe stock base layer member"
        raise ValueError(message)
    if member.islnk():
        target = PurePosixPath(member.linkname)
        if target.is_absolute() or ".." in target.parts:
            message = "unsafe stock base hardlink"
            raise ValueError(message)
    return str(name)


def admit_stock_layer(*, layer: Path, entries: dict[str, tarfile.TarInfo]) -> None:
    """Extend the protected namespace without replacing stock objects or metadata."""
    current: set[str] = set()
    with tarfile.open(layer, "r:") as tar:
        for member in tar:
            name = _stock_member_name(member)
            previous = entries.get(name)
            if name in current or (
                previous is not None and not (previous.isdir() and member.isdir())
            ):
                message = "stock base layer overwrites a protected path"
                raise ValueError(message)
            if previous is not None and any(
                getattr(previous, field) != getattr(member, field)
                for field in ("mode", "uid", "gid", "mtime", "pax_headers")
            ):
                message = "stock base parent metadata changed"
                raise ValueError(message)
            current.add(name)
            entries[name] = member
    validate_tar_links(entries)


def extract_layer(*, archive: Path, root: Path) -> None:
    """Extract an admitted layer with original ownership, ACLs and xattrs."""
    subprocess.run(  # noqa: S603
        [
            "/usr/bin/env",
            "tar",
            "--extract",
            "--file",
            str(archive),
            "--directory",
            str(root),
            "--numeric-owner",
            "--same-owner",
            "--same-permissions",
            "--acls",
            "--xattrs",
            "--xattrs-include=*",
            "--delay-directory-restore",
        ],
        check=True,
    )
