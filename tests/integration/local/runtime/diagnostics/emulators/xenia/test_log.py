"""Private fixed Canary log sampling, unsafe paths and concurrent mutation."""

import base64
import json
import os
import subprocess
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.diagnostics.emulators.xenia import (
    bootstrap as xenia_bootstrap,
)
from batocera_gow.runtime.input.process_pins import process_stat

from .fixtures import LOG


@pytest.mark.parametrize("shape", ["whole", "large", "exact-boundary", "empty"])
def test_same_capture_keeps_private_bounded_head_tail_not_public_log_content(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    shape: str,
) -> None:
    """Actual private bytes survive, with no token-parser or public content."""
    launcher, _child = bootstrap_tree
    path = tmp_path / LOG
    payload = {
        "whole": b"private-title.iso\n!> unknown actual private failure",
        "large": b"PRIVATE-HEAD\n" + b"private-gap" * 10000 + b"\nPRIVATE-TAIL",
        "exact-boundary": b"x" * 65536,
        "empty": b"",
    }[shape]
    path.write_bytes(payload)
    result = xenia_bootstrap.snapshot(
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
        userdata=tmp_path,
    )
    log = record(result["xenia_log"])
    clipped = len(payload) > 65536
    assert log["status"] == ("partial-head-tail" if clipped else "observed")
    assert log["clipped"] is clipped
    assert log["read_bytes"] == min(len(payload), 65536)
    assert log["gap_bytes"] == max(0, len(payload) - 65536)
    assert log["private_bytes_in_summary"] is False
    artifact = tmp_path / "xenia-failure-log-private.json"
    retained = record(json.loads(artifact.read_bytes()))
    segments = [record(row) for row in sequence(retained["segments"])]
    expected = [payload[:32768], payload[-32768:]] if clipped else [payload]
    assert [
        base64.b64decode(str(row["content_base64"])) for row in segments
    ] == expected
    assert [row["offset"] for row in segments] == (
        [0, len(payload) - 32768] if clipped else [0]
    )
    assert artifact.stat().st_mode & 0o777 == 0o600
    assert artifact.parent.stat().st_mode & 0o777 == 0o700
    encoded = json.dumps(result)
    for private in (
        "private-title",
        "PRIVATE-HEAD",
        "PRIVATE-TAIL",
        "content_base64",
        str(path),
    ):
        assert private not in encoded


@pytest.mark.parametrize(
    "shape",
    [
        "missing",
        "leaf-symlink",
        "parent-symlink",
        "fifo",
        "permission",
        "hardlink",
        "world-write",
    ],
)
def test_fixed_log_refuses_unowned_path_shapes_without_outside_metadata(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    shape: str,
    tmp_path: Path,
) -> None:
    """Missing and unreadable fixed operands remain partial, never a clean log."""
    launcher, _child = bootstrap_tree
    path = tmp_path / LOG
    path.unlink()
    outside = tmp_path / "private-outside"
    outside.mkdir()
    (outside / "xenia.log").write_bytes(b"!> secret private-title\n")
    if shape == "leaf-symlink":
        path.symlink_to(outside / "xenia.log")
    elif shape == "parent-symlink":
        path.parent.rmdir()
        path.parent.symlink_to(outside, target_is_directory=True)
    elif shape == "fifo":
        os.mkfifo(path)
    elif shape == "permission":
        path.write_bytes(b"!> private-title\n")
        path.chmod(0)
    elif shape == "hardlink":
        os.link(outside / "xenia.log", path)
    else:
        path.write_bytes(b"!> private-title\n")
        path.chmod(0o666)
    try:
        result = xenia_bootstrap.snapshot(
            launcher=(launcher.pid, process_stat(launcher.pid)[1]),
            owner_pid=os.getpid(),
            directory=tmp_path,
            userdata=tmp_path,
        )
    finally:
        if shape == "permission":
            path.chmod(0o600)
    log = record(result["xenia_log"])
    assert log["status"] not in ("observed", "partial-head-tail")
    assert not (tmp_path / "xenia-failure-log-private.json").exists()
    assert not {"before", "after", "device", "inode", "size"}.intersection(log)
    assert result["tree_status"] == "complete"
    assert "private-title" not in json.dumps(result)
    assert str(outside) not in json.dumps(result)


@pytest.mark.parametrize("mutation", ["append", "replace", "unlink"])
def test_fixed_log_keeps_actual_bytes_but_marks_concurrent_mutation_partial(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    mutation: str,
) -> None:
    """Real changes after pread cannot masquerade as stable log provenance."""
    launcher, _child = bootstrap_tree
    path = tmp_path / LOG
    payload = b"!> private original failure\n"
    path.write_bytes(payload)
    original = os.pread

    def changing(descriptor: int, count: int, offset: int) -> bytes:
        value = original(descriptor, count, offset)
        if mutation == "append":
            with path.open("ab") as stream:
                stream.write(b"!> private-new-error\n")
        elif mutation == "unlink":
            path.unlink()
        else:
            replacement = path.with_name("replacement")
            replacement.write_bytes(b"private-new-file\n")
            replacement.replace(path)
        return value

    monkeypatch.setattr(os, "pread", changing)
    result = xenia_bootstrap.snapshot(
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
        userdata=tmp_path,
    )
    log = record(result["xenia_log"])
    assert log["status"] == "changed"
    if mutation == "unlink":
        assert log["named_status"] == "missing"
        assert not path.exists()
    retained = record(
        json.loads((tmp_path / "xenia-failure-log-private.json").read_bytes())
    )
    segment = record(sequence(retained["segments"])[0])
    assert base64.b64decode(str(segment["content_base64"])) == payload
    assert "private original" not in json.dumps(result)
    assert "private-new-error" not in json.dumps(result)
