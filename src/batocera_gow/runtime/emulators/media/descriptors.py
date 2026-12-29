"""Supported companion grammars and system-relative reference containment."""

import os
import re
from pathlib import Path, PurePosixPath

from batocera_gow.runtime.emulators.media.access import open_member, read_member
from batocera_gow.runtime.emulators.media.models import IncompleteMediaError, MediaError


def resolve_reference(entry: str, reference: str, system_directory: str) -> str:
    """Resolve companion names strictly inside the selected system directory."""
    normalized = reference.replace("\\", "/")
    path = PurePosixPath(normalized)
    if (
        path.is_absolute()
        or not normalized
        or ":" in normalized
        or any(ord(char) < ord(" ") for char in normalized)
    ):
        msg = "Companion containment violation"
        raise MediaError(msg)
    parts = list(PurePosixPath(entry).parent.parts)
    base = PurePosixPath(system_directory)
    for part in path.parts:
        if part == "..":
            if len(parts) <= len(base.parts):
                msg = "Companion containment violation"
                raise MediaError(msg)
            parts.pop()
        else:
            parts.append(part)
    target = PurePosixPath(*parts)
    if not target.is_relative_to(base):
        msg = "Companion containment violation"
        raise MediaError(msg)
    return str(target)


def _gdi_track_reference(line: str) -> str:
    """Parse one track's filename without exposing descriptor text on failure."""
    match = re.fullmatch(
        r'\s*\d+\s+\d+\s+\d+\s+\d+\s+(?:"([^"]+)"|(\S+))\s+\d+\s*', line
    )
    if match is None:
        msg = "Malformed GDI track"
        raise IncompleteMediaError(msg)
    return match.group(1) or match.group(2)


def _gdi_references(content: str) -> list[str]:
    """Require every declared GDI track, retaining descriptor-relative names."""
    lines = content.splitlines()
    try:
        count = int(lines[0])
        references = [_gdi_track_reference(line) for line in lines[1:]]
    except (ValueError, IndexError) as error:
        msg = "Malformed GDI descriptor"
        raise IncompleteMediaError(msg) from error
    if len(references) != count:
        msg = "Malformed GDI descriptor"
        raise IncompleteMediaError(msg)
    return references


def descriptor_references(root: Path, entry: str, suffix: str) -> list[str]:
    """Read the supported playlist/descriptor grammar and require media members."""
    _, raw = read_member(root, entry, descriptor=True)
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        msg = "Unsupported descriptor encoding"
        raise IncompleteMediaError(msg) from error
    if suffix == ".m3u":
        references = [
            line.strip()
            for line in content.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
    elif suffix in {".cue", ".toc"}:
        references = [
            match.group(1) or match.group(2)
            for match in re.finditer(
                r'^\s*(?:FILE|DATAFILE|AUDIOFILE)\s+(?:"([^"]+)"|(\S+))',
                content,
                re.MULTILINE | re.IGNORECASE,
            )
        ]
    else:
        references = _gdi_references(content)
    if not references:
        msg = "Descriptor has no media references"
        raise IncompleteMediaError(msg)
    return references


def paired_references(root: Path, entry: str, suffix: str) -> list[str]:
    """Retain mandatory paired images and only the optional CCD subchannel."""
    if suffix == ".mdf":
        return [PurePosixPath(entry).with_suffix(".mds").name]
    if suffix != ".ccd":
        return []
    references = [PurePosixPath(entry).with_suffix(".img").name]
    optional = str(PurePosixPath(entry).with_suffix(".sub"))
    try:
        descriptor = open_member(root, optional)
    except FileNotFoundError:
        pass
    else:
        os.close(descriptor)
        references.append(PurePosixPath(optional).name)
    return references
