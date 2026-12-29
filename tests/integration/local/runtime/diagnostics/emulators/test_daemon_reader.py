"""Test daemon reader."""

import json
import os
import socket
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators.legacy import (
    metadata as legacy_hotkey_metadata,
)
from batocera_gow.runtime.diagnostics.emulators.legacy import (
    reader as diagnostic_legacy_reader,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    object_record,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)

from .global_patches import patch_original_global
from .probe_helpers import legacy_hotkey_metadata_smoke as metadata_fixture


@pytest.mark.parametrize("groups", [[], [0], [2], [0, 2]])
def test_legacy_daemon_reader_joins_only_its_unique_uevent_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, groups: list[int]
) -> None:
    """A real owned netlink inode, not other namespace sockets, supplies groups."""
    helper = tmp_path / "private-helper-node"
    helper.write_bytes(b"private bytes must never be read")
    descriptor = os.open(helper, os.O_RDONLY)
    pidfd = os.pidfd_open(os.getpid())
    sockets: list[socket.socket] = []
    try:
        for group in groups:
            owned = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 15)
            sockets.append(owned)
            owned.bind((0, group))
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as unrelated:
            table = metadata_fixture.owned_netlink_table(tmp_path, sockets)

            def bounded_table(value: str) -> Path:
                return (
                    table
                    if value == f"/proc/{os.getpid()}/net/netlink"
                    else Path(value)
                )

            monkeypatch.setattr(legacy_hotkey_metadata, "Path", bounded_table)
            observed = diagnostic_legacy_reader.observe_legacy_daemon_reader(
                os.getpid(), process_stat(os.getpid())[1], pidfd, helper
            )
            assert observed["status"] == "complete"
            assert observed["readable_helper_descriptor"] is True
            netlink = object_record(observed["netlink"])
            if len(groups) == 1:
                assert netlink["status"] == "observed"
                assert netlink["protocol"] == 15
                assert netlink["groups"] == groups[0]
                assert netlink["socket_inode"] == os.fstat(sockets[0].fileno()).st_ino
            else:
                assert netlink["status"] == "unknown"
                assert "groups" not in netlink
            assert str(os.fstat(unrelated.fileno()).st_ino) not in json.dumps(netlink)
            assert "private bytes" not in json.dumps(observed)
            assert os.lseek(descriptor, 0, os.SEEK_CUR) == 0
    finally:
        for owned in sockets:
            owned.close()
        for value in (descriptor, pidfd):
            os.close(value)


@pytest.mark.parametrize(
    "mode", ["reader", "writer", "path-only", "unrelated", "stale", "overflow"]
)
def test_legacy_daemon_reader_observes_only_pinned_descriptor_metadata(
    tmp_path: Path, mode: str
) -> None:
    """Real descriptor identity/access, not sender success, supplies this snapshot."""
    helper = tmp_path / "private-helper-node"
    helper.write_bytes(b"private input bytes must never be read")
    other = tmp_path / "unrelated-node"
    other.write_bytes(b"unrelated private bytes")
    flags = os.O_WRONLY if mode == "writer" else os.O_RDONLY
    if mode == "path-only":
        flags = os.O_PATH
    descriptor = os.open(other if mode == "unrelated" else helper, flags)
    extra = [os.dup(descriptor) for _ in range(257)] if mode == "overflow" else []
    pidfd = os.pidfd_open(os.getpid())
    try:
        start = process_stat(os.getpid())[1] + (mode == "stale")
        observed = diagnostic_legacy_reader.observe_legacy_daemon_reader(
            os.getpid(), start, pidfd, helper
        )
        if mode in ("stale", "overflow"):
            assert observed["status"] == "partial"
            assert observed["readable_helper_descriptor"] is None
        else:
            assert observed["status"] == "complete"
            assert observed["readable_helper_descriptor"] is (mode == "reader")
            assert (
                observed["matching_access_modes"]
                == {
                    "reader": ["read-only"],
                    "writer": ["write-only"],
                    "path-only": ["path-only"],
                    "unrelated": [],
                }[mode]
            )
        serialized = json.dumps(observed)
        assert "private input bytes" not in serialized
        assert "unrelated private bytes" not in serialized
        assert str(helper) not in serialized
        assert str(other) not in serialized
        assert "/proc/" not in serialized
        if mode != "path-only":
            assert os.lseek(descriptor, 0, os.SEEK_CUR) == 0
    finally:
        for value in [descriptor, pidfd, *extra]:
            os.close(value)


def test_legacy_daemon_reader_rejects_descriptor_reuse_during_fdinfo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real reused descriptor cannot turn another file's flags into reader proof."""
    helper = tmp_path / "helper"
    helper.write_bytes(b"private helper")
    unrelated = tmp_path / "unrelated"
    unrelated.write_bytes(b"private unrelated")
    descriptor = os.open(helper, os.O_RDONLY)
    other = os.open(unrelated, os.O_RDONLY)
    pidfd = os.pidfd_open(os.getpid())
    changed = False

    def reuse_on_fdinfo(path: str) -> Path:
        nonlocal changed
        if str(path) == f"/proc/{os.getpid()}/fdinfo/{descriptor}":
            os.dup2(other, descriptor)
            changed = True
        return Path(path)

    patch_original_global(monkeypatch=monkeypatch, name="Path", value=reuse_on_fdinfo)
    try:
        observed = diagnostic_legacy_reader.observe_legacy_daemon_reader(
            os.getpid(), process_stat(os.getpid())[1], pidfd, helper
        )
        assert changed
        assert os.fstat(descriptor).st_ino == unrelated.stat().st_ino
        assert observed["status"] == "partial"
        assert observed["readable_helper_descriptor"] is None
        assert "matching_access_modes" not in observed
    finally:
        for value in [descriptor, other, pidfd]:
            os.close(value)
