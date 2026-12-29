"""Canonical deployment paths and atomic owner-only state records."""

import json
import os
from pathlib import Path

from batocera_gow.host.remote_payload.contracts import NATIVE_HOME, PROTECTED_HOME
from batocera_gow.host.remote_payload.deployment.process import fail
from batocera_gow.host.remote_payload.json_data import Json

HOME = Path(NATIVE_HOME)
CONFIG = Path("/etc/wolf/cfg/config.toml")
PROTECTED = Path(PROTECTED_HOME)


def canonical(path: Path) -> None:
    """Reject symlink traversal on the host where the path will be written."""
    if path.resolve() != path:
        fail("symlinked remote destination refused")


def atomic_record(path: Path, value: dict[str, Json]) -> None:
    """Replace one canonical owned record with mode0600, without private backups."""
    canonical(path)
    temporary = path.with_name(path.name + ".partial")
    canonical(temporary)
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        canonical(path.parent)
        canonical(path)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
