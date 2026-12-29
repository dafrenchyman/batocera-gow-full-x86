"""Allocate the recovery tests' private development workspace."""

from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from tests.integration.local.native.recovery.workspace_fixtures import mount_observation


@pytest.fixture
def development_workspace(monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Allocate only this test's actual private protocol workspace."""
    with TemporaryDirectory(prefix="gow-development-", dir="/tmp") as temporary:
        workspace = Path(temporary)
        mount_observation(monkeypatch, workspace, "complete")
        yield workspace
