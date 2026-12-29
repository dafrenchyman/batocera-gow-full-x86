"""Observe original resource references."""

import json
import os
import select
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.native.state import OwnedState
from tests.integration.local.native.retention.allocation_fixtures import (
    DockerObservation,
    scan_owned_process,
)


def test_actual_deleted_original_directory_descriptor_protects(
    original: tuple[dict[str, object], OwnedState],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Protect the removed original through its actual still-open descriptor."""
    request, state = original
    request["pin"] = state.allocate()
    descriptor = os.open(state.path, os.O_RDONLY | os.O_DIRECTORY)
    shutil.rmtree(state.path)

    try:
        scan_owned_process(monkeypatch=monkeypatch, tmp_path=tmp_path, pid=os.getpid())
        result = DockerObservation(request).dispatch()
        assert result["complete"] is True, result
        assert any(
            "process" in str(reason)
            for reason in native_records.sequence(result["protected"])
        )
        assert not state.path.exists()
    finally:
        os.close(descriptor)


def test_process_mount_alias_and_mapping_protect_absent_state(
    original: tuple[dict[str, object], OwnedState], tmp_path: Path
) -> None:
    """Retain protection from an observed mount alias after pathname removal."""
    request, state = original
    process = tmp_path / "proc/123"
    (process / "mountinfo").write_text(
        f"2 1 8:1 {state.path} /mnt/alias rw - ext4 /dev/root rw\n", encoding="utf-8"
    )
    result = DockerObservation(request).dispatch()
    assert result["complete"] is True
    assert any(
        "mount namespace" in str(reason)
        for reason in native_records.sequence(result["protected"])
    )


def test_unreadable_process_observation_cannot_prove_non_use(
    original: tuple[dict[str, object], OwnedState], tmp_path: Path
) -> None:
    """Refuse non-use when a process mapping observation is unavailable."""
    request, _state = original
    (tmp_path / "proc/123/maps").unlink()
    result = DockerObservation(request).dispatch()
    assert result["complete"] is False
    assert result["protected"]


@pytest.mark.parametrize("kind", ["cwd", "fd", "mmap"])
def test_live_child_keeps_deleted_original_state_protected(
    original: tuple[dict[str, object], OwnedState],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    kind: str,
) -> None:
    """Actual child cwd, descriptors and mappings survive removal of their names."""
    request, state = original
    request["pin"] = state.allocate()
    data = state.path / "held-data"
    data.write_bytes(b"original private bytes")
    fixture = Path(__file__).parents[2] / "output/output_reference_fixture.py"
    # Qualified interpreter and maintained fixture argv; no shell is involved.
    with subprocess.Popen(  # noqa: S603
        [sys.executable, "-S", str(fixture), "hold"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdin is not None
        assert child.stdout is not None
        child.stdin.write(
            json.dumps(
                {"path": str(state.path if kind == "cwd" else data), "kind": kind}
            )
            + "\n"
        )
        child.stdin.flush()
        try:
            assert select.select([child.stdout], [], [], 5)[0]
            assert child.stdout.readline() == "ready\n"
            shutil.rmtree(state.path)

            scan_owned_process(
                monkeypatch=monkeypatch, tmp_path=tmp_path, pid=child.pid
            )
            observed = DockerObservation(request).dispatch()
            assert observed["complete"] is True, observed
            assert any(
                "process" in str(reason)
                for reason in native_records.sequence(observed["protected"])
            )
            assert not state.path.exists()
        finally:
            child.stdin.write("\n")
            child.stdin.flush()
            child.wait(timeout=5)


@pytest.mark.parametrize("kind", ["fd", "mmap"])
def test_renamed_original_tree_keeps_live_file_consumers_protected(
    original: tuple[dict[str, object], OwnedState],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    kind: str,
) -> None:
    """A renamed directory's original inode still binds its referenced children."""
    request, state = original
    request["pin"] = state.allocate()
    data = state.path / "private-data"
    data.write_bytes(b"retained original")
    moved = tmp_path / "renamed-original"
    fixture = Path(__file__).parents[2] / "output/output_reference_fixture.py"
    # Qualified interpreter and maintained fixture argv; no shell is involved.
    with subprocess.Popen(  # noqa: S603
        [sys.executable, "-S", str(fixture), "hold"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdin is not None
        assert child.stdout is not None
        child.stdin.write(json.dumps({"path": str(data), "kind": kind}) + "\n")
        child.stdin.flush()
        try:
            assert select.select([child.stdout], [], [], 5)[0]
            assert child.stdout.readline() == "ready\n"
            state.path.rename(moved)

            scan_owned_process(
                monkeypatch=monkeypatch, tmp_path=tmp_path, pid=child.pid
            )
            observed = DockerObservation(request).dispatch()
            assert observed["complete"] is True
            assert observed["protected"]
            assert not state.path.exists()
            assert (moved / "private-data").read_bytes() == b"retained original"
        finally:
            child.stdin.write("\n")
            child.stdin.flush()
            child.wait(timeout=5)
