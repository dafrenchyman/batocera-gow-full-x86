"""Publication fixture lifetimes for independent selected build evidence."""

import json
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication import operation
from tests.integration.local.publication.registry_fixtures import (
    POLICY,
    RegistryFixture,
    write_build,
)


@pytest.fixture
def publication(tmp_path: Path) -> tuple[operation.Publisher, RegistryFixture, Path]:
    """Supply actual owned evidence and only replace Git/Docker process effects."""
    (tmp_path / ".git").mkdir()
    for name in ("src", "build-assets", "nix"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (tmp_path / "src/adapter.py").write_text('"""Adapter input."""\n', encoding="utf-8")
    (tmp_path / "build-assets/publication-policy.json").write_text(
        json.dumps(POLICY), encoding="utf-8"
    )
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    registry = RegistryFixture()
    write_build(root=tmp_path, output=output, registry=registry)
    return (
        operation.Publisher(
            paths=ProjectPaths(tmp_path), output=output, runner=registry
        ),
        registry,
        output,
    )


@pytest.fixture
def worktree_publication(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
) -> tuple[operation.Publisher, RegistryFixture, Path]:
    """Record the real current worktree and staged runtime without Git authorization."""
    publisher, registry, output = publication
    write_build(
        root=publisher.paths.root, output=output, registry=registry, worktree=True
    )
    registry.dirty = True
    return publication
