"""Stable image locations and exclusive private runtime observation publication."""

import json
import os
from pathlib import Path

RUNTIME_ROOT = Path("/opt/gow-full-x86")


def publish_bytes(path: Path, value: bytes) -> None:
    """Publish a complete private regular file atomically without replacement.

    The caller owns the parent directory. A mode0600 exclusive temporary file
    is synced before linking the final name; existing final or partial names
    are never overwritten. Only the temporary file created here is removed.

    Raises:
        OSError: If creation, writing, publication or temporary cleanup fails.
    """
    temporary = path.with_name(path.name + ".partial")
    descriptor = os.open(
        temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path, follow_symlinks=False)
    finally:
        temporary.unlink()


def publish_json(path: Path, value: dict[str, object]) -> None:
    """Serialize a private observation before creating any evidence file.

    Serialization failure leaves the directory untouched. Publication uses
    ``publish_bytes`` and therefore never replaces existing evidence.
    """
    publish_bytes(
        path, (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
    )
