"""Discovery fixtures."""

import json
import os
import subprocess
import sys
from pathlib import (
    Path,
)

from batocera_gow.common.records import (
    record,
)

from .media_resources import HELPERS


def discover(
    tmp_path: Path,
    polls: list[list[str | None]],
    *,
    metadata: bytes | None = None,
    node: str = "/dev/null",
) -> dict[str, object]:
    """Observe real device and metadata identities through the installed probe.

    Args:
        tmp_path: Owned directory in which this helper creates private metadata.
        polls: Ordered synthetic SDL path observations, one list per poll.
        metadata: Optional udev bytes for the real /dev/null device identity.
        node: Existing character node whose identity the probe should inspect.

    Returns:
        Discovery matches and privacy-reduced SDL and device evidence.
    """
    data = tmp_path / "udev-data"
    data.mkdir()
    device = Path("/dev/null").stat().st_rdev
    if metadata is not None:
        (data / f"c{os.major(device)}:{os.minor(device)}").write_bytes(metadata)
    return observe_discovery(data, polls, node=node)


def observe_discovery(
    data: Path, polls: list[list[str | None]], *, node: str = "/dev/null"
) -> dict[str, object]:
    """Invoke discovery without creating or altering its device and metadata inputs.

    Args:
        data: Directory containing synthetic app-local udev records.
        polls: Ordered SDL path observations to feed to the actual observer.
        node: Existing character node to compare with the expected device.

    Returns:
        Public matches and bounded first and latest discovery evidence.
    """
    completed = subprocess.run(  # noqa: S603  # Fixed observer; owned metadata.
        [
            sys.executable,
            "-I",
            str(HELPERS / "discover_input.py"),
            json.dumps(
                {"paths": [], "polls": polls, "node": node, "udev_data": str(data)}
            ),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    return record(json.loads(completed.stdout))
