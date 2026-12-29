"""Original failures and bytes survive publication and cleanup refusal."""

import errno
import os
import stat
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.quota import ArtifactLimits
from batocera_gow.host.native.artifacts.readers import read_private_artifact

from .unlink_fixture import deny_temporary_unlink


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


def test_final_collision_and_failed_cleanup_preserve_both_originals_and_quota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EEXIST remains primary while its undeleted attempted bytes stay charged."""
    limits = ArtifactLimits(artifact=12, case=12, run=12, history=12)
    with Artifacts(
        root=tmp_path / "history", run_id=uuid.uuid4().hex, limits=limits
    ) as artifacts:
        artifacts.put("original.log", b"kept")
        deny_temporary_unlink(monkeypatch, tmp_path)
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
        deny_temporary_unlink(monkeypatch, tmp_path)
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
