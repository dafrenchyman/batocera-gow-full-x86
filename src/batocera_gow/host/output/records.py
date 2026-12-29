"""Durable compact build records and contained evidence selection."""

import json
import os
import uuid
from pathlib import Path


def read_record(path: Path) -> dict[str, object]:
    """Read a compact record without accepting a non-object JSON value."""
    value: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        message = "Build evidence must be a JSON object"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def sync_directory(path: Path) -> None:
    """Flush an exact no-follow directory handle before returning."""
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def sync_tree(directory: Path) -> None:
    """Flush regular evidence files and directories without following symlinks."""
    for path in directory.rglob("*"):
        if path.is_symlink():
            continue
        if path.is_dir():
            sync_directory(path)
        elif path.is_file():
            with path.open("rb") as stream:
                os.fsync(stream.fileno())
    sync_directory(directory)


def atomic_record(path: Path, value: object) -> None:
    """Commit owner-only JSON with file and directory durability before returning."""
    if path.is_symlink():
        message = "Build evidence must not replace an existing symlink"
        raise ValueError(message)
    temporary = path.with_name(path.name + ".partial-" + uuid.uuid4().hex)
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            temporary.chmod(0o600)
            json.dump(value, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
        sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def evidence_directory(root: Path, manifest: Path) -> Path:
    """Resolve a build's immutable evidence, retaining legacy explicit selections.

    The record contains a project-relative path, not an alternate source root.
    Symlinks and destinations outside this project's output are refused.
    """
    if not manifest.exists():
        return manifest.parent
    value = read_record(manifest).get("evidence_root")
    if value is None:
        return manifest.parent
    if not isinstance(value, str):
        message = "Invalid build evidence root"
        raise ValueError(message)  # noqa: TRY004 - malformed persisted evidence.
    relative = Path(value)
    directory = root / relative
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not directory.is_relative_to(root / "output/gow-full-x86")
    ):
        message = "Build evidence escapes owned output"
        raise ValueError(message)
    for path in (directory, *directory.parents):
        if path == root:
            break
        if path.is_symlink():
            message = "Build evidence root must not traverse symlinks"
            raise ValueError(message)
    return directory
