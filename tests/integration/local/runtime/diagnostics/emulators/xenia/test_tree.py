"""Original-launcher admission, bounded operands and partial tree observations."""

import base64
import json
import os
import select
import signal
import subprocess
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.reports.projection import sanitize
from batocera_gow.runtime.diagnostics.emulators.xenia import (
    bootstrap as xenia_bootstrap,
)
from batocera_gow.runtime.input.process_pins import process_stat

from .fixtures import CACHE, LOG


@pytest.mark.parametrize("missing_cache", [False, True])
def test_bootstrap_reads_original_tree_and_fixed_cache_without_pipe_consumption(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    *,
    missing_cache: bool,
) -> None:
    """Installer tokens, kernel waits and pipe joins survive without argv/paths."""
    launcher, child = bootstrap_tree
    cache = tmp_path / CACHE
    cache.mkdir(parents=True)
    (cache / "vc_redist.x86.exe").write_bytes(b"not an installer")
    if not missing_cache:
        (cache / "vc_redist.x64.exe").write_bytes(b"another fixture")
    result = xenia_bootstrap.snapshot(
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
        userdata=tmp_path,
    )
    assert result["status"] == ("partial" if missing_cache else "complete")
    assert result["tree_status"] == "complete"
    actors = [record(row) for row in sequence(result["actors"])]
    assert {row["pid"] for row in actors} == {launcher.pid, child}
    installer = next(row for row in actors if row["pid"] == child)
    assert installer["tokens"] == ["vc_redist.x86.exe"]
    assert installer["parent"] == launcher.pid
    assert record(sequence(installer["stdio"])[0])["kind"] == "pipe"
    assert result["pipe_bytes_read"] is False
    files = record(record(result["cache"])["files"])
    assert record(files["vc_redist.x86.exe"])["size"] == 16
    assert record(files["vc_redist.x64.exe"])["status"] == (
        "missing" if missing_cache else "observed"
    )
    encoded = json.dumps(result)
    for private in (
        "private-launcher-title",
        "private-child-title",
        "private-environment-value",
        str(tmp_path),
    ):
        assert private not in encoded
    assert (
        sanitize({**result, "environment": {"private": "private-environment-value"}})
        == result
    )
    assert launcher.poll() is None


@pytest.mark.parametrize("component", ["parent", "cache"])
def test_bootstrap_does_not_follow_cache_parent_directory_symlinks(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    component: str,
) -> None:
    """Real symlinked parents cannot export metadata from another directory."""
    launcher, _child = bootstrap_tree
    outside = tmp_path / "private-outside-cache"
    target = outside / "vcrun2022"
    target.mkdir(parents=True)
    for name in ("vc_redist.x86.exe", "vc_redist.x64.exe"):
        (target / name).write_bytes(b"private-outside-installer")
    cache = tmp_path / CACHE
    parent = cache.parent
    parent.parent.mkdir(parents=True)
    if component == "parent":
        parent.symlink_to(outside, target_is_directory=True)
    else:
        parent.mkdir()
        cache.symlink_to(target, target_is_directory=True)
    result = xenia_bootstrap.snapshot(
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
        userdata=tmp_path,
    )
    assert result["status"] == "partial"
    assert result["tree_status"] == "complete"
    files = record(record(result["cache"])["files"])
    for value in files.values():
        metadata = record(value)
        assert metadata["status"] == "unknown"
        assert not {"device", "inode", "size"}.intersection(metadata)
    assert str(outside) not in json.dumps(result)


@pytest.mark.parametrize("bootstrap_tree", ["overflow", "permission"], indirect=True)
def test_bootstrap_preserves_real_overflow_and_permission_as_partial_unknown(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
) -> None:
    """A bounded command or unreadable executable cannot acquire invented facts."""
    launcher, _child = bootstrap_tree
    result = xenia_bootstrap.snapshot(
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
        userdata=tmp_path,
    )
    assert result["status"] == "partial"
    assert result["errors"]
    assert result["actors"] == []
    assert "private-" not in json.dumps(result)


@pytest.mark.parametrize("fault", ["start", "owner", "missing"])
def test_bootstrap_refuses_changed_or_missing_original_pin(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    fault: str,
    tmp_path: Path,
) -> None:
    """Neither a stale identity nor a non-owned root authorizes a tree read."""
    launcher, _child = bootstrap_tree
    start = process_stat(launcher.pid)[1]
    pid = launcher.pid
    if fault == "missing":
        assert launcher.stdin is not None
        launcher.stdin.close()
        launcher.stdin = None
        assert launcher.wait(timeout=5) == 0
    result = xenia_bootstrap.snapshot(
        launcher=(pid, start + (1 if fault == "start" else 0)),
        owner_pid=os.getpid() + (1 if fault == "owner" else 0),
        directory=tmp_path,
        userdata=tmp_path,
    )
    assert result["status"] == "partial"
    assert result["actors"] == []
    assert result["errors"]
    assert "xenia_log" not in result
    assert not (tmp_path / "xenia-failure-log-private.json").exists()


def test_bootstrap_keeps_disappearing_descendant_partial_instead_of_a_wait_guess(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """An actual exit during the read invalidates its bracket and preserves errors."""
    launcher, child = bootstrap_tree
    payload = b"private actual Canary failure during child churn\n"
    (tmp_path / LOG).write_bytes(payload)
    original = Path.readlink
    child_stdin = Path(f"/proc/{child}/fd/0")
    descriptor = os.pidfd_open(child)

    def disappear(path: Path) -> Path:
        if path == child_stdin:
            os.kill(child, signal.SIGTERM)
            assert select.select([descriptor], [], [], 2)[0]
        return original(path)

    monkeypatch.setattr(Path, "readlink", disappear)
    try:
        result = xenia_bootstrap.snapshot(
            launcher=(launcher.pid, process_stat(launcher.pid)[1]),
            owner_pid=os.getpid(),
            directory=tmp_path,
            userdata=tmp_path,
        )
        assert result["status"] == "partial"
        assert result["errors"]
        assert result["tree_status"] == "partial"
        assert launcher.poll() is None
        log = record(result["xenia_log"])
        assert log["status"] == "observed"
        retained = record(
            json.loads((tmp_path / "xenia-failure-log-private.json").read_bytes())
        )
        segment = record(sequence(retained["segments"])[0])
        assert base64.b64decode(str(segment["content_base64"])) == payload
        assert "private actual" not in json.dumps(result)
        assert "content_base64" not in json.dumps(result)
        assert (
            tmp_path / "xenia-failure-log-private.json"
        ).stat().st_mode & 0o777 == 0o600
        assert all(record(row)["pid"] != child for row in sequence(result["actors"]))
    finally:
        os.close(descriptor)
