"""Publish a contribution after pytest-cov has finished combining shards."""

import pytest
from coverage import CoverageData


def pytest_sessionfinish(session: pytest.Session) -> None:  # noqa: ARG001
    """Leave a real late shard for the adapter to reject."""
    data = CoverageData(".coverage.late")
    try:
        data.add_arcs({"src/batocera_gow/application.py": [(1, 2)]})
        data.write()
    finally:
        data.close(force=True)
