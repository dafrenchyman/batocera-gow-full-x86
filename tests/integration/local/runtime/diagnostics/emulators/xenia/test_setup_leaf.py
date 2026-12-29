"""Unique setup-leaf operand retention, replacement and exclusive publication."""

import base64
import json
import os
import select
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.diagnostics.emulators.xenia import (
    bootstrap as xenia_bootstrap,
)
from batocera_gow.runtime.input.process_pins import process_stat

from .executable_fixtures.setup_leaf_smoke import watch_command_reads
from .fixtures import HELPER


def test_bootstrap_retains_only_unique_setup_leaf_operands_privately(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int], tmp_path: Path
) -> None:
    """Ordered kernel argv and executable bytes belong only to the admitted leaf."""
    launcher, child = bootstrap_tree
    result = xenia_bootstrap.snapshot(
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
        userdata=tmp_path,
    )
    leaf = record(result["setup_leaf"])
    assert leaf["status"] == "observed"
    assert leaf["pid"] == child
    assert result["raw_argv_retained"] is True
    assert leaf["private_bytes_in_summary"] is False
    assert leaf["before"] == leaf["after"]
    chain = [record(row) for row in sequence(leaf["before"])]
    assert [row["pid"] for row in chain] == [launcher.pid, child]
    assert all(row["uids"] == [os.getuid()] * 4 for row in chain)
    assert all(row["pidfd_live"] is True for row in chain)
    artifact = tmp_path / "xenia-failure-setup-leaf-private.json"
    retained = record(json.loads(artifact.read_bytes()))
    argv = base64.b64decode(str(retained["argv_nul_base64"]))
    executable = base64.b64decode(str(retained["executable_base64"]))
    assert argv.split(b"\0") == [
        os.fsencode(sys.executable),
        b"-S",
        os.fsencode(HELPER),
        b"child",
        b"vc_redist.x86.exe",
        b"private-child-title",
        b"",
    ]
    assert executable == os.fsencode(Path(f"/proc/{child}/exe").readlink())
    assert len(argv) + len(executable) <= 4096
    assert artifact.stat().st_mode & 0o777 == 0o600
    assert "private-child-title" not in json.dumps(result)
    assert "base64" not in json.dumps(result)
    assert launcher.poll() is None


@pytest.mark.parametrize(
    ("bootstrap_tree", "expected_tree"),
    [
        ("no-setup", "complete"),
        ("multiple", "complete"),
        ("leaf-overflow", "partial"),
        ("leaf-permission", "partial"),
    ],
    indirect=["bootstrap_tree"],
)
def test_bootstrap_refuses_nonunique_or_unreadable_setup_leaf(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    expected_tree: str,
) -> None:
    """No fallback finder or truncated raw operands may escape a partial tree."""
    launcher, _child = bootstrap_tree
    result = xenia_bootstrap.snapshot(
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
        userdata=tmp_path,
    )
    assert result["status"] == "partial"
    assert result["tree_status"] == expected_tree
    assert record(result["setup_leaf"])["status"] == "unknown"
    assert result["raw_argv_retained"] is False
    assert not (tmp_path / "xenia-failure-setup-leaf-private.json").exists()
    assert record(result["xenia_log"])["status"] == "observed"
    assert "private-" not in json.dumps(result)
    assert launcher.poll() is None


@pytest.mark.parametrize("bootstrap_tree", ["cache-stdin"], indirect=True)
def test_bootstrap_joins_regular_leaf_stdin_to_fixed_cache_without_reading_it(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
) -> None:
    """An exact inode join names only the already-admitted fixed cache operand."""
    launcher, _child = bootstrap_tree
    result = xenia_bootstrap.snapshot(
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
        userdata=tmp_path,
    )
    leaf = record(result["setup_leaf"])
    assert leaf["status"] == "observed"
    assert leaf["stdin_cache_matches"] == ["vc_redist.x86.exe"]
    assert record(sequence(leaf["stdio"])[0])["kind"] == "regular"
    assert "private fixed installer input" not in json.dumps(result)
    retained = (tmp_path / "xenia-failure-setup-leaf-private.json").read_bytes()
    assert base64.b64encode(b"private fixed installer input") not in retained


def test_bootstrap_refuses_leaf_exit_during_private_operand_read(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
) -> None:
    """Real descendant death invalidates the private bracket, not the saved log."""
    launcher, child = bootstrap_tree
    command_path = Path(f"/proc/{child}/cmdline")
    count = 0
    descriptor = os.pidfd_open(child)

    def disappear() -> None:
        nonlocal count
        count += 1
        if count == 2:
            os.kill(child, signal.SIGTERM)
            assert select.select([descriptor], [], [], 2)[0]

    try:
        with watch_command_reads(command_path, before=disappear):
            result = xenia_bootstrap.snapshot(
                launcher=(launcher.pid, process_stat(launcher.pid)[1]),
                owner_pid=os.getpid(),
                directory=tmp_path,
                userdata=tmp_path,
            )
        assert count == 2
        assert record(result["setup_leaf"])["status"] == "unknown"
        assert result["raw_argv_retained"] is False
        assert not (tmp_path / "xenia-failure-setup-leaf-private.json").exists()
        assert record(result["xenia_log"])["status"] == "observed"
        assert launcher.poll() is None
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("bootstrap_tree", ["leaf-exec"], indirect=True)
def test_bootstrap_refuses_same_pin_exec_changing_private_leaf_argv(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
) -> None:
    """A real same-executable exec cannot lend its old argv to a valid new pin."""
    launcher, child = bootstrap_tree
    command_path = Path(f"/proc/{child}/cmdline")
    count = 0

    def replace() -> None:
        nonlocal count
        count += 1
        if count == 2:
            assert launcher.stdin is not None
            assert launcher.stdout is not None
            launcher.stdin.write(b"x")
            launcher.stdin.flush()
            assert launcher.stdout.readline() == b"changed\n"

    with watch_command_reads(command_path, after=replace):
        result = xenia_bootstrap.snapshot(
            launcher=(launcher.pid, process_stat(launcher.pid)[1]),
            owner_pid=os.getpid(),
            directory=tmp_path,
            userdata=tmp_path,
        )
    assert count == 3
    assert b"private-replaced-argv\0" in command_path.read_bytes()
    assert record(result["setup_leaf"])["status"] == "unknown"
    assert result["tree_status"] == "partial"
    assert result["raw_argv_retained"] is False
    assert not (tmp_path / "xenia-failure-setup-leaf-private.json").exists()
    assert record(result["xenia_log"])["status"] == "observed"


@pytest.mark.parametrize("symlink", [False, True])
def test_bootstrap_does_not_replace_existing_private_leaf_evidence(
    bootstrap_tree: tuple[subprocess.Popen[bytes], int],
    tmp_path: Path,
    *,
    symlink: bool,
) -> None:
    """Exclusive publication refuses a real collision without following its link."""
    launcher, _child = bootstrap_tree
    artifact = tmp_path / "xenia-failure-setup-leaf-private.json"
    protected = tmp_path / "unrelated-private"
    protected.write_bytes(b"preserve prior evidence")
    if symlink:
        artifact.symlink_to(protected)
    else:
        artifact.write_bytes(b"preserve prior evidence")
    result = xenia_bootstrap.snapshot(
        launcher=(launcher.pid, process_stat(launcher.pid)[1]),
        owner_pid=os.getpid(),
        directory=tmp_path,
        userdata=tmp_path,
    )
    assert record(result["setup_leaf"])["status"] == "unknown"
    assert result["raw_argv_retained"] is False
    assert artifact.read_bytes() == b"preserve prior evidence"
    assert protected.read_bytes() == b"preserve prior evidence"
    assert not artifact.with_name(artifact.name + ".partial").exists()
