"""Conservative peak-byte charges across publishers and failed writes."""

import errno
import os
import uuid
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.quota import ArtifactLimits
from batocera_gow.host.native.artifacts.readers import read_private_artifact

from .unlink_fixture import deny_temporary_unlink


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
    deny_temporary_unlink(monkeypatch, tmp_path)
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
    deny_temporary_unlink(monkeypatch, tmp_path)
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
        deny_temporary_unlink(monkeypatch, tmp_path)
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
