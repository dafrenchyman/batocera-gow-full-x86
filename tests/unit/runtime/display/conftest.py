"""Register shared private backend and producer-ownership fixtures."""

import os
from pathlib import Path

import pytest

from .backend import Backend, create_backend


@pytest.fixture
def backend(tmp_path: Path) -> Backend:
    """Use real process and filesystem boundaries, without a compositor."""
    return create_backend(tmp_path)


@pytest.fixture
def root_owned_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    """Model only unavailable root ownership, keeping real file bytes and modes."""
    original = os.fstat

    def root_stat(descriptor: int) -> os.stat_result:
        info = original(descriptor)
        return os.stat_result(
            (
                info.st_mode,
                info.st_ino,
                info.st_dev,
                info.st_nlink,
                0,
                info.st_gid,
                info.st_size,
                info.st_atime,
                info.st_mtime,
                info.st_ctime,
            )
        )

    monkeypatch.setattr(target=os, name="fstat", value=root_stat)
