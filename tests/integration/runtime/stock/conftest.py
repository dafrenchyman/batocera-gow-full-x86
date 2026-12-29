"""Require a disposable stock container before either stock-only family runs."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def stock_container() -> None:
    """Reject host execution before any stock paths or linker cache are touched."""
    if (
        not Path("/.dockerenv").exists()
        or not Path("/usr/bin/emulatorlauncher").is_file()
    ):
        pytest.skip("requires a disposable stock experiment container")
