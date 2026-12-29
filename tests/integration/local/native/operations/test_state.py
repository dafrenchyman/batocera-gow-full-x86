"""Test state."""

import os
from pathlib import Path

import pytest

from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.records import NativeError
from batocera_gow.host.remote_payload.native.state import OwnedState


def test_exclusive_allocation_and_removal_preserve_foreign_state(
    tmp_path: Path,
) -> None:
    """Only a matching run allocation can authorize recursive removal."""
    foreign = tmp_path / "profile-data" / "user" / "WolfExperimental"
    foreign.mkdir(parents=True)
    (foreign / "save").write_text("keep", encoding="utf-8")
    state = OwnedState(tmp_path, "a" * 32, "secret-owner", os.getuid(), os.getgid())
    pin = state.allocate()
    (state.path / "userdata").mkdir()
    (state.path / "userdata" / "save").write_text("test", encoding="utf-8")
    with pytest.raises((FileExistsError, NativeError)):
        state.allocate()
    state.remove(pin)
    assert not state.path.exists()
    assert (foreign / "save").read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("run_id", ["../foreign", "/absolute", "", "a/b", "."])
def test_traversal_never_allocates(tmp_path: Path, run_id: str) -> None:
    """Names cannot escape the dedicated test-runs parent."""
    with pytest.raises(NativeError):
        OwnedState(tmp_path, run_id, "token", os.getuid(), os.getgid())
    assert list(tmp_path.iterdir()) == []


def test_replaced_home_is_retained(tmp_path: Path) -> None:
    """A valid ownership token does not override an inode replacement."""
    state = OwnedState(tmp_path, "b" * 32, "token", os.getuid(), os.getgid())
    pin = state.allocate()
    original = state.path.with_name("original")
    state.path.rename(original)
    state.path.mkdir()
    (state.path / "foreign").write_text("keep", encoding="utf-8")
    with pytest.raises(NativeError):
        state.remove(pin)
    assert (state.path / "foreign").exists()
    assert original.exists()


def test_symlinked_parent_and_replaced_marker_are_refused(tmp_path: Path) -> None:
    """Rejected links never authorize removing their foreign targets."""
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    root = tmp_path / "root"
    root.mkdir()
    (root / "test-runs").symlink_to(foreign, target_is_directory=True)
    state = OwnedState(root, "c" * 32, "token", os.getuid(), os.getgid())
    with pytest.raises((OSError, NativeError)):
        state.allocate()
    assert list(foreign.iterdir()) == []
    (root / "test-runs").unlink()
    pin = state.allocate()
    marker = state.path / ".native-owner"
    marker.unlink()
    marker.symlink_to(foreign / "precious")
    with pytest.raises((OSError, NativeError)):
        state.remove(pin)
    assert state.path.exists()


def test_directory_open_refuses_intermediate_symlink(tmp_path: Path) -> None:
    """Anchoring every component is stronger than checking the leaf only."""
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real", target_is_directory=True)
    with pytest.raises(NotADirectoryError):
        open_directory(tmp_path / "link" / "child")
    descriptor = open_directory(tmp_path / "real")
    try:
        assert identity(os.fstat(descriptor)) == identity((tmp_path / "real").stat())
    finally:
        os.close(descriptor)


def test_partial_allocation_failure_removes_only_new_owned_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failed ownership setup removes its partial allocation, never foreign data."""
    foreign = tmp_path / "test-runs" / "foreign"
    foreign.mkdir(parents=True)
    (foreign / "save").write_bytes(b"keep foreign state")
    state = OwnedState(tmp_path, "f" * 32, "owner", os.getuid(), os.getgid())

    def refuse_ownership(
        _path: str,
        _uid: int,
        _gid: int,
        *,
        dir_fd: int,
        follow_symlinks: bool,
    ) -> None:
        """Fail a real ownership boundary after partial state has been created.

        Args:
            _path: Child selected by the allocator for ownership setup.
            _uid: Intended application user.
            _gid: Intended application group.
            dir_fd: Open descriptor anchoring the newly allocated home.
            follow_symlinks: Whether the allocator would follow a child link.

        Raises:
            OSError: Always, to simulate failed filesystem ownership setup.
        """
        assert not follow_symlinks
        assert os.stat(".native-control", dir_fd=dir_fd).st_ino
        message = "Synthetic ownership setup failure"
        raise OSError(message)

    monkeypatch.setattr(os, "chown", refuse_ownership)
    with pytest.raises(OSError, match="Synthetic ownership setup failure"):
        state.allocate()
    assert not state.path.exists()
    assert (foreign / "save").read_bytes() == b"keep foreign state"
