"""Adapt pytest's case lifetime to the isolated userdata mount owner."""

import os
import tempfile
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest

from batocera_gow.runtime.session import state

from .fixture_state import MountedState


@pytest.fixture
def mounted_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[MountedState]:
    """Own mounted resources across setup failures and test execution."""
    if not Path("/.dockerenv").exists() or os.environ.get("GOW_RUNTIME_FIXTURE") != "1":
        pytest.skip("requires the isolated mount fixture container")
    with ExitStack() as stack:
        fixture = MountedState(
            stack=stack,
            base=Path(stack.enter_context(tempfile.TemporaryDirectory())),
        )
        fixture.prepare_library_mounts()
        fixture.prepare_stock_seed()
        fixture.prepare_resource_mount()
        monkeypatch.setattr(state, "HERE", fixture.base)
        yield fixture
