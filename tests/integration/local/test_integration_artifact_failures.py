"""Exercise private evidence quotas against real files and kernel failures."""

import errno
import os
import stat
import uuid
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest

from batocera_gow.host.native_artifacts import (
    ArtifactLimits,
    Artifacts,
    read_private_artifact,
)
from batocera_gow.host.native_remote import NativeError


def _deny_temporary_unlink(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    """Return a genuine kernel unlink failure only at temporary-file cleanup."""
    blocker = root / "unlink-is-directory"
    blocker.mkdir(mode=0o700)
    unlink = os.unlink

    def denied(path: str | os.PathLike[str], *, dir_fd: int | None = None) -> None:
        if dir_fd is not None and str(path).startswith("."):
            unlink(blocker)
        unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "unlink", denied)


@pytest.mark.parametrize("bound", ["artifact", "case", "run", "history"])
def test_quota_stops_stream_before_excess_bytes_reach_storage(
    tmp_path: Path, bound: str
) -> None:
    """Each ceiling applies to generation, not merely the eventual reader."""
    budgets = {"artifact": 64, "case": 64, "run": 64, "history": 64}
    budgets[bound] = 8
    limits = ArtifactLimits(**budgets)
    with Artifacts(
        root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
    ) as artifacts:
        assert artifacts.path.stat().st_mode & 0o777 == 0o700
        assert artifacts.path.parent.stat().st_mode & 0o777 == 0o700
        artifacts.put("original.log", b"old!")
        generated = []

        def chunks() -> Iterator[bytes]:
            for index in range(4):
                (temporary,) = artifacts.path.glob(".stream.log-*")
                assert temporary.read_bytes() == b"1234" * index
                assert temporary.stat().st_mode & 0o777 == 0o600
                generated.append(index)
                yield b"1234"

        with pytest.raises(NativeError, match=f"{bound}.*quota"):
            artifacts.put_stream("stream.log", chunks())
        assert generated == ([0, 1, 2] if bound == "artifact" else [0, 1])
        assert read_private_artifact(artifacts.path / "original.log") == b"old!"
        assert sorted(path.name for path in artifacts.path.iterdir()) == [
            "original.log"
        ]
        artifacts.put("fits.log", b"fits")
        assert read_private_artifact(artifacts.path / "fits.log") == b"fits"


@pytest.mark.parametrize("bound", ["case", "run", "history"])
def test_failed_unlink_keeps_partial_stream_charged_to_consuming_publishers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bound: str
) -> None:
    """Aborted bytes still on disk consume case, run and retained-history space."""
    budgets = {"artifact": 64, "case": 64, "run": 64, "history": 64}
    budgets[bound] = 8
    limits = ArtifactLimits(**budgets)
    _deny_temporary_unlink(monkeypatch, tmp_path)
    with ExitStack() as stack:
        owner = stack.enter_context(
            Artifacts(root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits)
        )
        first = stack.enter_context(
            Artifacts(
                root=owner.path,
                run_id=uuid.uuid4().hex,
                parent=owner,
                case_id="frontend",
            )
        )

        def chunks() -> Iterator[bytes]:
            yield b"lost"
            (tmp_path / "missing-source").read_bytes()

        with pytest.raises(FileNotFoundError) as failure:
            first.put_stream("failed.log", chunks())
        assert failure.value.errno == errno.ENOENT
        assert any("IsADirectoryError" in note for note in failure.value.__notes__)
        (retained,) = first.path.glob(".failed.log-*")
        assert retained.read_bytes() == b"lost"
        assert retained.stat().st_mode & 0o777 == 0o600
        if bound == "history":
            consumer = stack.enter_context(
                Artifacts(
                    root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
                )
            )
        else:
            consumer = stack.enter_context(
                Artifacts(
                    root=owner.path,
                    run_id=uuid.uuid4().hex,
                    parent=owner,
                    case_id="frontend" if bound == "case" else "receiver",
                )
            )
        with pytest.raises(NativeError, match=f"{bound}.*quota"):
            consumer.put("excess.log", b"12345")
        monkeypatch.undo()
        consumer.put("fits.log", b"fits")
        assert read_private_artifact(consumer.path / "fits.log") == b"fits"
        assert retained.read_bytes() == b"lost"
        assert not (consumer.path / "excess.log").exists()


def test_partial_disk_full_write_and_failed_unlink_charge_actual_retained_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ENOSPC preserves its errno and charges the written prefix, not the request."""
    limits = ArtifactLimits(artifact=6, case=6, run=6, history=6)
    _deny_temporary_unlink(monkeypatch, tmp_path)
    write = os.write
    first = True
    full = os.open("/dev/full", os.O_WRONLY)
    try:

        def partial_then_full(descriptor: int, data: memoryview) -> int:
            nonlocal first
            if first:
                first = False
                return write(descriptor, data[:2])
            return write(full, data)

        monkeypatch.setattr(os, "write", partial_then_full)
        with Artifacts(
            root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
        ) as artifacts:
            with pytest.raises(OSError, match=os.strerror(errno.ENOSPC)) as failure:
                artifacts.put("failed.log", b"123456")
            assert failure.value.errno == errno.ENOSPC
            assert any("IsADirectoryError" in note for note in failure.value.__notes__)
            (retained,) = artifacts.path.glob(".failed.log-*")
            assert retained.read_bytes() == b"12"
            monkeypatch.undo()
            artifacts.put("fits.log", b"3456")
            with pytest.raises(NativeError, match=r"history.*quota"):
                artifacts.put("excess.log", b"7")
            assert read_private_artifact(artifacts.path / "fits.log") == b"3456"
            assert retained.read_bytes() == b"12"
    finally:
        os.close(full)


def test_overlapping_stream_publication_cannot_hide_unflushed_history_bytes(
    tmp_path: Path,
) -> None:
    """A nested public write sees the outer stream's already retained bytes."""
    limits = ArtifactLimits(artifact=32, case=32, run=32, history=8)
    with Artifacts(
        root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
    ) as artifacts:

        def chunks() -> Iterator[bytes]:
            yield b"1234"
            artifacts.put("inner.log", b"5678")
            assert read_private_artifact(artifacts.path / "inner.log") == b"5678"
            yield b"9"

        with pytest.raises(NativeError, match=r"history.*quota"):
            artifacts.put_stream("outer.log", chunks())
        assert sorted(path.name for path in artifacts.path.iterdir()) == ["inner.log"]
        artifacts.put("remaining.log", b"abcd")
        assert read_private_artifact(artifacts.path / "remaining.log") == b"abcd"


@pytest.mark.parametrize("bound", ["case", "run", "history"])
def test_replacement_accounts_for_overlap_then_releases_only_old_record(
    tmp_path: Path, bound: str
) -> None:
    """Atomic replacement needs peak space but does not accumulate old versions."""
    budgets = {"artifact": 64, "case": 64, "run": 64, "history": 64}
    budgets[bound] = 8
    with Artifacts(
        root=tmp_path / "history",
        run_id=uuid.uuid4().hex,
        limits=ArtifactLimits(**budgets),
    ) as artifacts:
        artifacts.replace("progress.json", b"12345")
        with pytest.raises(NativeError, match=f"{bound}.*quota"):
            artifacts.replace("progress.json", b"abcd")
        assert read_private_artifact(artifacts.path / "progress.json") == b"12345"
        artifacts.replace("progress.json", b"abc")
        artifacts.replace("progress.json", b"def")
        artifacts.put("fills.log", b"12345")
        assert read_private_artifact(artifacts.path / "progress.json") == b"def"
        assert read_private_artifact(artifacts.path / "fills.log") == b"12345"
        assert sorted(path.name for path in artifacts.path.iterdir()) == [
            "fills.log",
            "progress.json",
        ]


def test_failed_publication_unlink_counts_one_inode_not_two_history_copies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A retained temporary hard link does not manufacture extra stored bytes."""
    limits = ArtifactLimits(artifact=8, case=8, run=8, history=8)
    with Artifacts(
        root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
    ) as artifacts:
        _deny_temporary_unlink(monkeypatch, tmp_path)
        with pytest.raises(IsADirectoryError):
            artifacts.put("linked.log", b"1234")
        (retained,) = artifacts.path.glob(".linked.log-*")
        published = artifacts.path / "linked.log"
        assert retained.stat().st_ino == published.stat().st_ino
        assert published.read_bytes() == b"1234"
        monkeypatch.undo()
        artifacts.put("fits.log", b"5678")
        assert read_private_artifact(artifacts.path / "fits.log") == b"5678"
        with pytest.raises(NativeError, match=r"history.*quota"):
            artifacts.put("excess.log", b"9")
        assert retained.read_bytes() == published.read_bytes() == b"1234"


def test_replacement_refuses_old_record_with_another_retained_link(
    tmp_path: Path,
) -> None:
    """Replacing a multiply linked old record must not release its live bytes."""
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        artifacts.replace("progress.json", b"original")
        original = artifacts.path / "progress.json"
        os.link(original, artifacts.path / "retained.log")
        with pytest.raises(NativeError, match="Unsafe mutable"):
            artifacts.replace("progress.json", b"new")
        assert original.read_bytes() == b"original"
        assert (artifacts.path / "retained.log").read_bytes() == b"original"
        assert not list(artifacts.path.glob(".progress.json-*"))


@pytest.mark.parametrize("collision", ["temporary", "final"])
def test_publication_collision_preserves_preexisting_bytes_and_releases_own_space(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, collision: str
) -> None:
    """Neither exclusive-create failure nor final-link failure owns the collision."""
    limits = ArtifactLimits(artifact=16, case=16, run=16, history=16)
    with Artifacts(
        root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
    ) as artifacts:
        identity = uuid.UUID(int=1)
        filename = (
            ".evidence.log-" + identity.hex
            if collision == "temporary"
            else "evidence.log"
        )
        existing = artifacts.path / filename
        existing.write_bytes(b"operator")
        existing.chmod(0o600)
        monkeypatch.setattr(uuid, "uuid4", lambda: identity)
        with pytest.raises(FileExistsError):
            artifacts.put("evidence.log", b"attempt")
        assert existing.read_bytes() == b"operator"
        assert sorted(path.name for path in artifacts.path.iterdir()) == [filename]
        artifacts.put("fits.log", b"12345678")
        assert read_private_artifact(artifacts.path / "fits.log") == b"12345678"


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


def test_final_collision_and_failed_cleanup_preserve_both_originals_and_quota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EEXIST remains primary while its undeleted attempted bytes stay charged."""
    limits = ArtifactLimits(artifact=12, case=12, run=12, history=12)
    with Artifacts(
        root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
    ) as artifacts:
        artifacts.put("original.log", b"kept")
        _deny_temporary_unlink(monkeypatch, tmp_path)
        with pytest.raises(FileExistsError) as failure:
            artifacts.put("original.log", b"lost")
        assert failure.value.errno == errno.EEXIST
        assert any("IsADirectoryError" in note for note in failure.value.__notes__)
        assert read_private_artifact(artifacts.path / "original.log") == b"kept"
        (retained,) = artifacts.path.glob(".original.log-*")
        assert retained.read_bytes() == b"lost"
        monkeypatch.undo()
        with pytest.raises(NativeError, match=r"history.*quota"):
            artifacts.put("excess.log", b"12345")
        artifacts.put("fits.log", b"fits")
        assert read_private_artifact(artifacts.path / "fits.log") == b"fits"
        assert retained.read_bytes() == b"lost"


def test_failed_atomic_replacement_keeps_old_and_temporary_bytes_charged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real rename failure and failed unlink cannot discard peak-byte usage."""
    limits = ArtifactLimits(artifact=12, case=12, run=12, history=12)
    with Artifacts(
        root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
    ) as artifacts:
        artifacts.replace("progress.json", b"kept")
        (artifacts.path / "occupied").mkdir(mode=0o700)
        replace = os.replace

        def blocked_replace(
            src: str, dst: str, *, src_dir_fd: int, dst_dir_fd: int
        ) -> None:
            replace(
                src=src,
                dst="occupied" if dst == "progress.json" else dst,
                src_dir_fd=src_dir_fd,
                dst_dir_fd=dst_dir_fd,
            )

        monkeypatch.setattr(os, "replace", blocked_replace)
        _deny_temporary_unlink(monkeypatch, tmp_path)
        with pytest.raises(IsADirectoryError) as failure:
            artifacts.replace("progress.json", b"lost")
        assert failure.value.errno == errno.EISDIR
        assert any("IsADirectoryError" in note for note in failure.value.__notes__)
        assert read_private_artifact(artifacts.path / "progress.json") == b"kept"
        (retained,) = artifacts.path.glob(".progress.json-*")
        assert retained.read_bytes() == b"lost"
        monkeypatch.undo()
        with pytest.raises(NativeError, match=r"history.*quota"):
            artifacts.put("excess.log", b"12345")
        artifacts.put("fits.log", b"fits")
        assert read_private_artifact(artifacts.path / "fits.log") == b"fits"
        assert retained.read_bytes() == b"lost"


def test_failed_fsync_removes_unpublished_bytes_and_releases_their_space(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A kernel fsync error must not publish a file or leak a quota reservation."""
    limits = ArtifactLimits(artifact=8, case=8, run=8, history=8)
    fsync = os.fsync
    device = os.open("/dev/null", os.O_WRONLY)
    try:

        def invalid_fsync(descriptor: int) -> None:
            if stat.S_ISREG(os.fstat(descriptor).st_mode):
                fsync(device)
            fsync(descriptor)

        with Artifacts(
            root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
        ) as artifacts:
            monkeypatch.setattr(os, "fsync", invalid_fsync)
            with pytest.raises(OSError, match=os.strerror(errno.EINVAL)) as failure:
                artifacts.put("failed.log", b"12345678")
            assert failure.value.errno == errno.EINVAL
            assert not list(artifacts.path.iterdir())
            monkeypatch.undo()
            artifacts.put("fits.log", b"12345678")
            assert read_private_artifact(artifacts.path / "fits.log") == b"12345678"
    finally:
        os.close(device)


def test_nested_case_publisher_cannot_reset_its_inherited_case_budget(
    tmp_path: Path,
) -> None:
    """A fixture subtree remains part of its owning case's retained evidence."""
    limits = ArtifactLimits(artifact=16, case=8, run=64, history=64)
    with ExitStack() as stack:
        owner = stack.enter_context(
            Artifacts(root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits)
        )
        case = stack.enter_context(
            Artifacts(
                root=owner.path,
                run_id=uuid.uuid4().hex,
                parent=owner,
                case_id="frontend",
            )
        )
        case.put("original.log", b"kept")
        fixture = stack.enter_context(
            Artifacts(root=case.path, run_id=uuid.uuid4().hex, parent=case)
        )
        with pytest.raises(NativeError, match=r"case.*quota"):
            fixture.put_relative("tree/fixture.log", b"12345")
        assert read_private_artifact(case.path / "original.log") == b"kept"
        assert not (fixture.path / "tree/fixture.log").exists()
        fixture.put_relative("tree/fixture.log", b"fits")
        assert read_private_artifact(fixture.path / "tree/fixture.log") == b"fits"
