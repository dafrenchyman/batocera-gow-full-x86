"""Qualification fixture adapters borrow the defining build and review owners."""

from pathlib import Path

import pytest

from batocera_gow.host.qualification.admission import BuildSnapshot
from tests.integration.local.qualification.build_fixtures import checkout_tree
from tests.integration.local.qualification.review_fixtures import review_resume_tree


@pytest.fixture
def checkout(tmp_path: Path) -> tuple[BuildSnapshot, Path, Path]:
    """Provide the same owned checkout construction to qualification tests."""
    return checkout_tree(tmp_path)


@pytest.fixture
def review_resume_inputs(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[BuildSnapshot, Path, Path, Path, dict[str, object]]:
    """Provide retained review files through their actual construction owner."""
    return review_resume_tree(checkout, tmp_path, monkeypatch)
