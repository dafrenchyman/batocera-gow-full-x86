"""Atomic bounded observations shared by standalone and packaged input fixtures."""

import json
from pathlib import Path


def record(path: Path, data: dict[str, object]) -> None:
    """Publish a complete snapshot without exposing partial JSON."""
    temporary = path.with_suffix(".next")
    temporary.write_text(json.dumps(data), encoding="utf-8")
    temporary.replace(path)
