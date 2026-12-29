"""Contain retained case references before any evidence reader opens a path."""

from pathlib import Path

from batocera_gow.common.records import NativeError, text


def retained_artifact_path(directory: Path, reference: object) -> Path:
    """Contain every case evidence reference before any reader opens it."""
    relative = Path(text(reference))
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not relative.parts
        or relative.as_posix() != reference
    ):
        message = "Integration evidence origin escapes its owned case"
        raise NativeError(message)
    return directory / relative
