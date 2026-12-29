"""Read independent root callback evidence without any observer notification."""

import json
import os
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.inspection.reader import (
    stock_game_stop_receipt,
)


@pytest.fixture
def root_publication(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Model only root ownership; retain real file types, paths and inode races."""
    root = tmp_path / "native"
    root.mkdir(mode=0o755)
    payload = {
        "status": "failed",
        "event": "gameStop",
        "metadata_change": False,
        "independent": True,
    }
    path = root / "stock-game-stop.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    path.chmod(0o644)
    original = os.fstat

    def owned(descriptor: int) -> os.stat_result:
        info = original(descriptor)
        fields = list(info)
        fields[4] = 0
        return os.stat_result(fields)

    monkeypatch.setattr(os, "fstat", owned)
    return root


def test_reader_preserves_actual_failure_not_an_application_success(
    root_publication: Path,
) -> None:
    """The root reader returns the callback's actual failed outcome unchanged."""
    result = stock_game_stop_receipt(root_publication)
    assert result == {
        "status": "failed",
        "event": "gameStop",
        "metadata_change": False,
        "independent": True,
    }


def test_missing_callback_receipt_is_not_inferred_from_launcher_zero(
    root_publication: Path,
) -> None:
    """Absence is a reader failure, not a default passing empty receipt."""
    (root_publication / "stock-game-stop.json").unlink()
    with pytest.raises(FileNotFoundError):
        stock_game_stop_receipt(root_publication)


@pytest.mark.parametrize(
    "failure", ["symlink", "mode", "writable-parent", "oversized", "not-object"]
)
def test_unsafe_callback_publication_refuses_without_repair(
    root_publication: Path, failure: str
) -> None:
    """The probe cannot replace root evidence with a file it controls."""
    path = root_publication / "stock-game-stop.json"
    foreign = root_publication / "app-report"
    foreign.write_bytes(b'{"status":"passed"}')
    if failure == "symlink":
        path.unlink()
        path.symlink_to(foreign)
    elif failure == "mode":
        path.chmod(0o600)
    elif failure == "writable-parent":
        root_publication.chmod(0o777)
    elif failure == "oversized":
        path.write_bytes(b" " * 65537)
    else:
        path.write_bytes(b"[]")
    with pytest.raises((OSError, ValueError)):
        stock_game_stop_receipt(root_publication)
    assert foreign.read_bytes() == b'{"status":"passed"}'
