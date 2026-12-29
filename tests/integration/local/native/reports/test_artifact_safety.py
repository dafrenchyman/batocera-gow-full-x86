"""Test artifact safety."""

from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.reports.projection import sanitize


def test_artifact_collision_symlink_and_sensitive_lines_are_refused_or_redacted(
    tmp_path: Path,
) -> None:
    """Owner-only artifacts never overwrite or persist synthetic secret markers."""
    artifacts = Artifacts(tmp_path, "2" * 32)
    try:
        artifacts.put(
            "selected.log",
            str(
                sanitize("safe\nauthorization: synthetic-sensitive-marker\nend")
            ).encode(),
        )
        with pytest.raises(FileExistsError):
            artifacts.put("selected.log", b"overwrite")
        with pytest.raises(NativeError):
            artifacts.put("../foreign.log", b"escape")
    finally:
        artifacts.close()
    assert "synthetic-sensitive-marker" not in (
        tmp_path / ("2" * 32) / "selected.log"
    ).read_text(encoding="utf-8")
    (tmp_path / "linked").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises((NotADirectoryError, PermissionError)):
        Artifacts(tmp_path / "linked", "3" * 32)
