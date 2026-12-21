"""Installed admission of packaged execution and coherent development mounts."""

import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.runtime.selection import ImageSelection

RUNTIME_ROOT = Path("/opt/gow-full-x86")
MOUNTINFO = Path("/proc/self/mountinfo")
MAX_MOUNTINFO_BYTES = 4 * 1024 * 1024
MAX_MARKER_BYTES = 65536
MOUNTINFO_MIN_FIELDS = 10


def _unescape(value: str) -> str:
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)


def _project_mounts(mountinfo: Path, runtime_root: Path) -> dict[str, tuple[str, ...]]:
    with mountinfo.open("rb") as stream:
        data = stream.read(MAX_MOUNTINFO_BYTES + 1)
    if len(data) > MAX_MOUNTINFO_BYTES:
        message = "Integration mount visibility exceeds its finite allowance"
        raise ValueError(message)
    mounts: dict[str, tuple[str, ...]] = {}
    for line in data.decode("utf-8").splitlines():
        fields = line.split()
        if len(fields) < MOUNTINFO_MIN_FIELDS or "-" not in fields:
            message = "Integration mount visibility is incomplete"
            raise ValueError(message)
        destination = Path(_unescape(fields[4]))
        if destination == Path("/"):
            continue
        if (
            destination == runtime_root
            or destination.is_relative_to(runtime_root)
            or runtime_root.is_relative_to(destination)
        ):
            if str(destination) in mounts:
                message = "Overlapping project mounts are unsafe"
                raise ValueError(message)
            mounts[str(destination)] = tuple(fields[5].split(","))
    return mounts


def validate_execution_mode(
    *,
    environment: Mapping[str, str] | None = None,
    mountinfo: Path = MOUNTINFO,
    runtime_root: Path = RUNTIME_ROOT,
) -> dict[str, object]:
    """Reject actual code shadows in packaged mode; admit one readonly snapshot.

    Mode labels never establish packaged provenance. The kernel mount table and
    the generated stage marker must agree before any scenario action.
    """
    values = os.environ if environment is None else environment
    mode = values.get("GOW_INTEGRATION_MODE", "packaged")
    mounts = _project_mounts(mountinfo, runtime_root)
    if mode == "packaged":
        if mounts or values.get("GOW_DEVELOPMENT_SNAPSHOT"):
            message = "Packaged mode refuses actual development-code mounts"
            raise ValueError(message)
        return {"mode": "packaged", "development_mounts": False}
    identifier = values.get("GOW_DEVELOPMENT_SNAPSHOT", "")
    if mode != "development" or re.fullmatch(r"[a-f0-9]{32}", identifier) is None:
        message = "Explicit development snapshot identity required"
        raise ValueError(message)
    marker_path = runtime_root / ".development-snapshot.json"
    if marker_path.is_symlink() or marker_path.stat().st_size > MAX_MARKER_BYTES:
        message = "Unsafe development snapshot marker"
        raise ValueError(message)
    marker: object = json.loads(marker_path.read_text(encoding="utf-8"))
    if (
        not isinstance(marker, dict)
        or marker.get("snapshot") != identifier
        or marker.get("mode") != mode
    ):
        message = "Actual project mounts differ from readonly coherent snapshot"
        raise ValueError(message)
    expected = marker.get("mounts")
    if (
        not isinstance(expected, list)
        or set(mounts) != set(expected)
        or len(expected) != len(mounts)
        or any("ro" not in options or "rw" in options for options in mounts.values())
    ):
        message = "Actual project mounts differ from readonly coherent snapshot"
        raise ValueError(message)
    selection = ImageSelection.load(runtime_root / "image-selection.json")
    compatibility = marker.get("compatibility")
    if (
        not isinstance(compatibility, dict)
        or compatibility.get("selection") != selection.record()
        or compatibility.get("python_minor") != list(sys.version_info[:2])
    ):
        message = "Development snapshot interpreter/selection differs from image"
        raise ValueError(message)
    return {"mode": "development", "snapshot": identifier, "packaged_acceptance": False}
