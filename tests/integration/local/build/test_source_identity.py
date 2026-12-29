"""Build-attempt identity and declared-input mount isolation."""

from pathlib import Path

import pytest

from batocera_gow.host.build.operation import Build
from batocera_gow.host.common import ProjectPaths
from batocera_gow.provenance import INPUT_FILES, INPUT_ROOTS, project_mounts


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Create a complete minimal independent build-input root."""
    for name in INPUT_ROOTS:
        (tmp_path / name).mkdir(parents=True)
    for name in INPUT_FILES:
        (tmp_path / name).write_text("fixture\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    return tmp_path


def test_unchanged_and_changed_source_get_fresh_build_ids(project: Path) -> None:
    """Neither identical source nor a later edit reuses an immutable build name."""
    build = Build(
        paths=ProjectPaths(project),
        docker=["docker"],
        environment={},
        working_tree=True,
    )
    first = build.source_identity()
    second = build.source_identity()
    (project / "src/new-helper.py").write_text("changed\n", encoding="utf-8")
    third = build.source_identity()
    assert len({first.build_id, second.build_id, third.build_id}) == 3
    assert first.revision == second.revision == third.revision == "worktree"
    assert first.tag == "batocera-v43.1-generic-build-" + first.build_id
    assert first.kind == "worktree"


def test_mounts_exclude_private_and_generated_paths(project: Path) -> None:
    """The builder receives declared roots, never checkout secrets or output."""
    (project / ".env").write_text("private", encoding="utf-8")
    (project / "output").mkdir()
    arguments = project_mounts(project)
    mounts = arguments[1::2]
    assert len(mounts) == len(INPUT_ROOTS) + len(INPUT_FILES)
    assert all(mount.endswith(",readonly") for mount in mounts)
    assert all(".env" not in mount and "/output" not in mount for mount in mounts)


def test_symlink_cannot_import_external_inputs(project: Path) -> None:
    """Read-only mounting must not expose external bytes through source links."""
    (project / "src/outside").symlink_to("/etc/hosts")
    with pytest.raises(ValueError, match="regular files or directories"):
        project_mounts(project)


def test_symlinked_declared_parent_is_refused(project: Path, tmp_path: Path) -> None:
    """A declared root cannot escape through a symlinked ancestor."""
    (project / "tests/assets").rmdir()
    (project / "tests").rmdir()
    (project / "tests").symlink_to(tmp_path.parent)
    with pytest.raises(ValueError, match="symlinks"):
        project_mounts(project)


def test_missing_declared_file_is_refused(project: Path) -> None:
    """Incomplete input layouts fail before starting a builder process."""
    (project / "uv.lock").unlink()
    with pytest.raises(FileNotFoundError):
        project_mounts(project)
