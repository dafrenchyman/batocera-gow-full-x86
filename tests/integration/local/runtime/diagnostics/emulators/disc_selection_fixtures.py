"""Disc selection fixtures."""

import json
import os
from pathlib import (
    Path,
)

from batocera_gow.common.records import (
    record,
    sequence,
)

from .media_resources import PRIVATE_FILE_MODE


def assert_media_metadata_preserved(
    paths: tuple[Path, ...], before: dict[str, os.stat_result]
) -> None:
    """Check that selection and reproduction leave mounted-media metadata intact.

    Args:
        paths: Media entry and companion files observed before selection.
        before: Original inode, mode, size and modification-time observations.
    """
    for path in paths:
        original, observed = before[path.name], path.stat()
        assert observed.st_ino == original.st_ino
        assert observed.st_mode == original.st_mode
        assert observed.st_size == original.st_size
        assert observed.st_mtime_ns == original.st_mtime_ns


def assert_selected_disc(
    selection: Path, library: Path, report: dict[str, object]
) -> None:
    """Require private complete disc identity without public path disclosure."""
    assert report["case"] == "psx-duckstation"
    assert report["backend"] == "duckstation"
    assert report["status"] == "failed"
    assert record(report["native_device_consumption"])["status"] == "untested"
    assert "private-title" not in json.dumps(report)
    assert "private-track" not in json.dumps(report)
    assert str(library) not in json.dumps(report)
    assert selection.stat().st_mode & 0o777 == PRIVATE_FILE_MODE
    selected = record(json.loads(selection.read_bytes()))
    assert selected["entry"] == "psx/private-title.cue"
    assert {sequence(member)[0] for member in sequence(selected["members"])} == {
        "psx/private-title.cue",
        "psx/private-track.bin",
    }
