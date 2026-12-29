"""Exercise owned input acquisition with real descriptors and confined metadata.

Kernel ioctl, pidfd_getfd, device creation and classifier execution are explicit
external boundaries. These tests do not qualify uinput or stock/native consumers.
"""

import fcntl
import os
import select
import signal
import sys
from pathlib import Path

import pytest

import batocera_gow.runtime.input.process_pins as input_process_pins
from tests.integration.local.runtime.input.acquisition.fixtures import (
    AcquisitionEnvironment,
    assert_closed,
)
from tests.integration.local.runtime.input.acquisition.process_fixtures import (
    bounded_child,
    pidfd_close_failure,
)


def test_owned_process_duplicate_is_a_cloexec_descriptor_with_independent_lifetime(
    acquisition: AcquisitionEnvironment,
) -> None:
    """Releasing a transferred duplicate must leave its borrowed process/FD alive."""
    duplicate = acquisition.process.duplicate(19)
    try:
        assert fcntl.fcntl(duplicate, fcntl.F_GETFD) & fcntl.FD_CLOEXEC
        assert os.read(duplicate, 1) == b""
    finally:
        os.close(duplicate)
    assert_closed([duplicate])
    os.fstat(acquisition.creator)
    assert acquisition.process.valid()


def test_owned_process_duplicate_refuses_stale_identity_without_syscall(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An already revoked process may not duplicate even a harmless descriptor."""
    process = input_process_pins.OwnedProcess(os.getpid())

    def forbidden(number: int, pidfd: int, descriptor: int, flags: int) -> int:
        del number, pidfd, descriptor, flags
        pytest.fail("revoked process reached pidfd_getfd")

    monkeypatch.setattr(input_process_pins.LIBC, "syscall", forbidden)
    try:
        process.start += 1
        with pytest.raises(ProcessLookupError):
            process.duplicate(19)
    finally:
        process.close()
    assert_closed([process.fd])


def test_owned_process_signals_only_its_live_pinned_child() -> None:
    """Pidfd signaling ends the owned child and becomes harmless after its exit."""
    command = [
        sys.executable,
        str(Path(__file__).parent / "executable_fixtures/wait_for_byte.py"),
    ]
    with bounded_child(command) as child:
        process = input_process_pins.OwnedProcess(child.pid)
        try:
            process.send(signal.SIGTERM)
            assert child.wait(timeout=5) == -signal.SIGTERM
            assert not process.valid()
            process.send(signal.SIGTERM)
        finally:
            process.close()
        assert_closed([process.fd])


@pytest.mark.parametrize("missing", ["cmdline", "exe"])
def test_process_command_disappearance_revokes_publication_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    """A live pidfd does not excuse missing proc command or executable metadata."""
    command = [
        sys.executable,
        str(Path(__file__).parent / "executable_fixtures/wait_for_byte.py"),
    ]
    with bounded_child(command) as child:
        process = input_process_pins.OwnedProcess(child.pid)

        def path(value: str | os.PathLike[str]) -> Path:
            if str(value) == f"/proc/{child.pid}/{missing}":
                return tmp_path / "disappeared"
            return Path(value)

        monkeypatch.setattr(input_process_pins, "Path", path)
        try:
            assert not input_process_pins.process_command_matches(process, command)
            assert process.valid()
            assert child.poll() is None
        finally:
            process.close()


@pytest.mark.parametrize("scenario", ["normal", "stale-snapshot", "close-error"])
def test_process_tree_admits_real_multigeneration_ancestry_not_foreign_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    """A confined proc listing still uses actual pidfds, parentage and start ticks."""
    command = [
        sys.executable,
        str(Path(__file__).parent / "executable_fixtures/acquisition_tree.py"),
    ]
    with bounded_child(command) as child:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 5)[0], "child did not become ready"
        descendant, leaf = map(int, child.stdout.readline().split())
        tree = input_process_pins.ProcessTree(child)
        opened: list[int] = []
        original_pidfd_open = os.pidfd_open

        def pidfd_open(pid: int, flags: int = 0) -> int:
            descriptor = original_pidfd_open(pid, flags)
            opened.append(descriptor)
            return descriptor

        monkeypatch.setattr(os, "pidfd_open", pidfd_open)
        try:
            for pid in (leaf, descendant, os.getpid()):
                (tmp_path / str(pid)).mkdir()
            original_stat = input_process_pins.process_stat
            sampled: set[int] = set()

            def snapshot(pid: int) -> tuple[int, int]:
                parent, start = original_stat(pid)
                if scenario == "stale-snapshot" and pid == leaf and pid not in sampled:
                    sampled.add(pid)
                    return parent, start + 1
                return parent, start

            def path(value: str | os.PathLike[str]) -> Path:
                return tmp_path if str(value) == "/proc" else Path(value)

            monkeypatch.setattr(input_process_pins, "Path", path)
            monkeypatch.setattr(input_process_pins, "process_stat", snapshot)
            tree.scan()
            assert descendant in tree.records
            assert (leaf in tree.records) is (scenario != "stale-snapshot")
            assert os.getpid() not in tree.records
            assert all(record.valid() for record in tree.records.values())
            descriptors = [record.fd for record in tree.records.values()]
        finally:
            try:
                if scenario == "close-error":
                    with (
                        pidfd_close_failure(tree.records[leaf].fd, monkeypatch),
                        pytest.raises(OSError, match="pidfd close failed"),
                    ):
                        tree.close()
                else:
                    tree.close()
            finally:
                child.communicate(input=b"x", timeout=5)
        assert child.returncode == 0
        assert tree.records == {}
        assert_closed([*descriptors, *opened])
