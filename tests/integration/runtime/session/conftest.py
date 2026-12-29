"""Adapt pytest's case lifetime to the isolated process owner."""

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from .fixture_state import ProcessState


@pytest.fixture
def process_state() -> Iterator[ProcessState]:
    """Reap each tracked child even if preparing its scripts fails."""
    if not Path("/.dockerenv").exists() or os.environ.get("GOW_RUNTIME_FIXTURE") != "1":
        pytest.skip("requires the isolated process fixture container")
    fixture = ProcessState()
    with tempfile.TemporaryDirectory() as temporary:
        try:
            fixture.prepare_process_tree(Path(temporary))
            yield fixture
        finally:
            fixture.close_processes()
