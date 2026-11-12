"""Change an audited contribution inside Coverage's combine enumeration."""

from collections.abc import Iterable
from pathlib import Path

import coverage.data
import pytest

original = coverage.data.combinable_files


def changing(data_file: str, data_paths: Iterable[str] | None = None) -> list[str]:
    """Replace the original shard just before the real file enumeration."""
    Path(".coverage.changing").write_bytes(b"")
    return original(data_file, data_paths)


def pytest_runtestloop(session: pytest.Session) -> None:  # noqa: ARG001
    """Install the same combine interception in the real consumer process."""
    coverage.data.combinable_files = changing
