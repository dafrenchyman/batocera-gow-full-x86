"""Pinned publication paths refuse replacement and unsafe permissions."""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts


def test_replaced_temporary_path_is_not_published_or_deleted(tmp_path: Path) -> None:
    """A path reused during generation is not owned by the pinned writer."""
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:

        def chunks() -> Iterator[bytes]:
            yield b"ours"
            (temporary,) = artifacts.path.glob(".evidence.log-*")
            temporary.rename(artifacts.path / "retained.log")
            temporary.write_bytes(b"foreign")
            temporary.chmod(0o600)
            yield b"tail"

        with pytest.raises(
            NativeError, match="Temporary artifact ownership changed"
        ) as failure:
            artifacts.put_stream("evidence.log", chunks())
        assert any(
            "cleanup ownership changed" in note for note in failure.value.__notes__
        )
        (temporary,) = artifacts.path.glob(".evidence.log-*")
        assert temporary.read_bytes() == b"foreign"
        assert (artifacts.path / "retained.log").read_bytes() == b"ourstail"
        assert not (artifacts.path / "evidence.log").exists()


@pytest.mark.parametrize("component", ["run", "history", "quota-lock", "fixture"])
def test_replaced_publication_paths_refuse_without_writing_into_replacement(
    tmp_path: Path, component: str
) -> None:
    """Directory and lock pins cannot be redirected after publisher creation."""
    history = tmp_path / "history"
    with Artifacts(history, uuid.uuid4().hex) as artifacts:
        if component == "quota-lock":
            lock = history / ".quota-lock"
            lock.rename(history / "original-lock")
            lock.write_bytes(b"")
            lock.chmod(0o600)
            replacement = artifacts.path
        elif component == "fixture":
            artifacts.put_relative("tree/original.log", b"owned")
            (artifacts.path / "tree").rename(artifacts.path / "original-tree")
            replacement = tmp_path / "replacement"
            replacement.mkdir(mode=0o700)
            (artifacts.path / "tree").symlink_to(replacement, target_is_directory=True)
        else:
            selected = artifacts.path if component == "run" else history
            selected.rename(tmp_path / "original-directory")
            selected.mkdir(mode=0o700)
            replacement = selected
        if component == "fixture":
            with pytest.raises((NativeError, OSError)):
                artifacts.put_relative("tree/escaped.log", b"must not escape")
        else:
            with pytest.raises((NativeError, OSError)):
                artifacts.put("escaped.log", b"must not escape")
        assert not list(replacement.iterdir())


def test_generation_path_swap_cannot_publish_in_unlinked_original_directory(
    tmp_path: Path,
) -> None:
    """A directory swap after generation begins cannot yield unavailable success."""
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        original = tmp_path / "original-run"

        def chunks() -> Iterator[bytes]:
            yield b"original"
            artifacts.path.rename(original)
            artifacts.path.mkdir(mode=0o700)

        with pytest.raises(NativeError, match="ownership changed"):
            artifacts.put_stream("evidence.log", chunks())
        assert not list(artifacts.path.iterdir())
        assert not list(original.iterdir())


@pytest.mark.parametrize("component", ["history", "run", "fixture", "retained-file"])
def test_nonprivate_paths_refuse_before_publishing_new_evidence(
    tmp_path: Path, component: str
) -> None:
    """Unsafe permissions anywhere in retained evidence fail admission."""
    history = tmp_path / "history"
    with Artifacts(history, uuid.uuid4().hex) as artifacts:
        if component == "fixture":
            artifacts.put_relative("tree/original.log", b"original")
            exposed = artifacts.path / "tree"
        elif component == "retained-file":
            artifacts.put("original.log", b"original")
            exposed = artifacts.path / "original.log"
        else:
            exposed = history if component == "history" else artifacts.path
        exposed.chmod(0o755 if exposed.is_dir() else 0o644)
        with pytest.raises(NativeError):
            artifacts.put("refused.log", b"not private")
        assert not (artifacts.path / "refused.log").exists()
        assert not list(artifacts.path.glob(".refused.log-*"))
