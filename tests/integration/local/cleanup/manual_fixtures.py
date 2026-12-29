"""Observe disposable cleanup fixture trees and public category records."""

from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.output.image_target import object_record


def tree(root: Path) -> dict[str, tuple[int, int, bytes | None]]:
    """Observe file identities and bytes without changing the fixture."""
    return {
        str(path.relative_to(root)): (
            path.lstat().st_ino,
            path.lstat().st_mode,
            path.read_bytes() if path.is_file() and not path.is_symlink() else None,
        )
        for path in root.rglob("*")
    }


def category(result: Mapping[str, object], name: str) -> dict[str, object]:
    """Read one public category result through its actual JSON object boundary."""
    return object_record(object_record(result["categories"])[name])
