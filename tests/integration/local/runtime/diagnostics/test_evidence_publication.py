"""Exclusive private evidence publication and partial serialization refusal."""

from pathlib import Path

import pytest

from batocera_gow.runtime.resources import publish_json


def test_atomic_report_publication_preserves_existing_evidence(tmp_path: Path) -> None:
    """A completed JSON file appears only once and cannot replace any file."""
    path = tmp_path / "report.json"
    publish_json(path, {"status": "passed"})
    original = path.read_bytes()
    assert path.stat().st_mode & 0o077 == 0
    assert not path.with_name("report.json.partial").exists()
    with pytest.raises(FileExistsError):
        publish_json(path, {"status": "different"})
    assert path.read_bytes() == original
    assert not path.with_name("report.json.partial").exists()


def test_serialization_failure_cannot_publish_partial_report(tmp_path: Path) -> None:
    """Invalid observations never become a visible completion marker."""
    with pytest.raises(TypeError):
        publish_json(tmp_path / "report.json", {"invalid": object()})
    assert list(tmp_path.iterdir()) == []
