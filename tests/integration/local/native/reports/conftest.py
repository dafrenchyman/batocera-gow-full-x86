"""Adapt retained foreground producers to private per-test evidence copies."""

import shutil
from pathlib import Path

import pytest

from tests.integration.local.native.reports.producer_fixtures import Producer, produced
from tests.integration.local.native.validation.session_world import World


@pytest.fixture(scope="module")
def producer_inputs(
    tmp_path_factory: pytest.TempPathFactory,
) -> dict[tuple[str, ...], tuple[Path, World]]:
    """Execute each real producer once; every refusal mutates a private copy."""
    result: dict[tuple[str, ...], tuple[Path, World]] = {}
    for selectors in (
        ("transport/lifecycle",),
        ("frontend/full",),
        ("receivers/stock_context_pointer_button",),
    ):
        result[selectors] = produced(
            tmp_path_factory.mktemp("saved-producer"), selectors
        )
    return result


@pytest.fixture
def retained_producer(
    producer_inputs: dict[tuple[str, ...], tuple[Path, World]],
) -> Producer:
    """Copy complete immutable retained trees, not reconstructed passing rows."""

    def copied(root: Path, selectors: tuple[str, ...]) -> tuple[Path, World]:
        source, world = producer_inputs[selectors]
        destination = root / "retained"
        shutil.copytree(source.parent, destination)
        return destination / source.name, world

    return copied
