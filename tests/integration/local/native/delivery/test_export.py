"""Keep saved archives private, bounded, exclusive and owned by their caller."""

import gzip
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.qualification.admission import DockerImages


def test_save_stream_is_readable_private_owned_and_exclusive(
    tmp_path: Path, docker_save_child: list[str]
) -> None:
    """Selected argv produces exact bytes without delegating path ownership."""
    command = [*docker_save_child, "success"]
    images = DockerImages(command)
    command[:] = ["must-not-use-mutated-command"]
    with tempfile.TemporaryDirectory(dir=tmp_path) as temporary:
        directory = Path(temporary)
        archive = directory / "image.tar"
        images.save("sha256:fixture", archive, 5)
        encoded = archive.read_bytes()
        assert gzip.decompress(encoded) == b"archive\x00\xff\n"
        assert encoded[:8] == b"\x1f\x8b\x08\x00\x00\x00\x00\x00"
        assert archive.stat().st_uid == os.geteuid()
        assert archive.stat().st_mode & 0o777 == 0o600
        assert directory.stat().st_mode & 0o777 == 0o700
        with pytest.raises(NativeError) as failure:
            images.save("sha256:fixture", archive, 5)
        assert isinstance(failure.value.__cause__, FileExistsError)
        assert archive.read_bytes() == encoded
    assert not directory.exists()


@pytest.mark.parametrize(
    "mode",
    [
        "failure",
        "timeout",
        "closed-timeout",
        "empty-timeout",
        "busy-timeout",
        "missing",
    ],
)
def test_save_failure_retains_cause_and_owner_can_clean_partial_archive(
    tmp_path: Path, docker_save_child: list[str], mode: str
) -> None:
    """Failed children expose no private stderr and cannot obstruct owner cleanup."""
    command = (
        [str(tmp_path / "synthetic-private-missing")]
        if mode == "missing"
        else [*docker_save_child, mode]
    )
    with tempfile.TemporaryDirectory(dir=tmp_path) as temporary:
        directory = Path(temporary)
        archive = directory / "image.tar"
        with pytest.raises(NativeError) as failure:
            DockerImages(command).save(
                "sha256:fixture", archive, 0.3 if mode.endswith("timeout") else 5
            )
        assert "synthetic-private" not in str(failure.value)
        cause = failure.value.__cause__
        if mode == "failure":
            assert isinstance(cause, subprocess.CalledProcessError)
            assert cause.returncode == 17
        elif mode.endswith("timeout"):
            assert isinstance(cause, subprocess.TimeoutExpired)
        else:
            assert isinstance(cause, FileNotFoundError)
        assert archive.stat().st_uid == os.geteuid()
        assert archive.stat().st_mode & 0o777 == 0o600
        if mode in ("missing", "empty-timeout"):
            assert archive.read_bytes() == b""
        else:
            assert archive.read_bytes().startswith(b"\x1f\x8b\x08\x00")
        if mode != "missing":
            pid = int(Path(docker_save_child[1]).with_suffix(".pid").read_text())
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)
    assert not directory.exists()


@pytest.mark.parametrize("mode", ["raw-limit", "raw-over", "encoded-over"])
def test_save_bounds_raw_producer_and_compressed_storage_before_writing(
    tmp_path: Path,
    docker_save_child: list[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """Compressible overflow cannot escape the raw cap or leave a live producer."""
    monkeypatch.setattr(
        "batocera_gow.host.qualification.admission.MAX_IMAGE_BYTES", 4096
    )
    archive = tmp_path / "image.tar.gz"
    images = DockerImages([*docker_save_child, mode])
    if mode == "raw-limit":
        images.save("sha256:fixture", archive, 5)
        assert gzip.decompress(archive.read_bytes()) == b"\0" * 4096
    else:
        message = "bounded raw archive size" if mode == "raw-over" else "bounded native"
        with pytest.raises(NativeError, match=message):
            images.save("sha256:fixture", archive, 0.3 if mode == "encoded-over" else 5)
    assert archive.stat().st_size <= 4096
    pid = int(Path(docker_save_child[1]).with_suffix(".pid").read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
