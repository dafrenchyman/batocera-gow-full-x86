"""Exercise keyboard client deadlines, process pins and refusal-only entry points."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.frontend.keyboard_client import (
    KeyboardClient,
    parse_phase,
)
from batocera_gow.runtime.diagnostics.input.keyboard.protocol import (
    load_keyboard_request,
)
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.inspection import prepare_keyboard_inspection
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt


def test_keyboard_client_original_deadline_expires_before_connection(
    tmp_path: Path,
) -> None:
    """A fresh phase does not reset the observer's original monotonic deadline."""
    path = tmp_path / "absent.sock"
    with (
        pytest.raises(TimeoutError, match="Original"),
        KeyboardClient(path, deadline=time.monotonic() - 1),
    ):
        pytest.fail("Expired client connected")
    assert not path.exists()


def test_keyboard_client_refuses_unknown_phase_without_sending_bytes(
    tmp_path: Path,
) -> None:
    """The public client does not expose an arbitrary command/key service."""
    with pytest.raises(DiagnosticError, match="phase"):
        KeyboardClient(tmp_path / "absent.sock").request("KEY_MENU")
    assert parse_phase(b'{"phase":"abort"}\n') == "abort"


def test_keyboard_process_receipt_rejects_actual_reaped_identity() -> None:
    """Pinned process receipts cannot outlive the real pidfd they describe."""
    with subprocess.Popen(  # noqa: S603 - maintained inert process fixture, no source/device role.
        [
            sys.executable,
            str(Path(__file__).parents[2] / "executable_fixtures/process.py"),
        ],
        stdout=subprocess.PIPE,
    ) as child:
        try:
            assert child.stdout is not None
            assert child.stdout.readline() == b"ready\n"
            process = OwnedProcess(child.pid)
            try:
                receipt = process_receipt(process)
                assert receipt["pid"] == child.pid
                child.terminate()
                child.wait(timeout=3)
                with pytest.raises((ProcessLookupError, FileNotFoundError)):
                    process_receipt(process)
            finally:
                process.close()
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=3)


def test_keyboard_inspection_lock_creation_is_exclusive_and_preserves_foreign_file(
    tmp_path: Path,
) -> None:
    """Only the opt-in owner creates the lock, never replacing an existing inode."""
    prepare_keyboard_inspection(tmp_path)
    path = tmp_path / "keyboard-inspection.lock"
    original = path.stat()
    assert original.st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        prepare_keyboard_inspection(tmp_path)
    assert path.stat().st_ino == original.st_ino
    path.write_bytes(b"foreign")
    with pytest.raises(FileExistsError):
        prepare_keyboard_inspection(tmp_path)
    assert path.read_bytes() == b"foreign"


def test_keyboard_request_symlink_refuses_without_following_or_mutating_target(
    tmp_path: Path,
) -> None:
    """A redirected root request cannot authorize any source or alter its target."""
    home = tmp_path / "home"
    control = home / ".native-control"
    control.mkdir(parents=True)
    target = tmp_path / "outside"
    target.write_bytes(b'{"schema":1}')
    target.chmod(0o600)
    (control / "keyboard-request.json").symlink_to(target)
    before = target.stat()
    with pytest.raises((OSError, DiagnosticError)):
        load_keyboard_request({}, home)
    after = target.stat()
    assert (after.st_dev, after.st_ino, after.st_mode, after.st_uid) == (
        before.st_dev,
        before.st_ino,
        before.st_mode,
        before.st_uid,
    )
    assert target.read_bytes() == b'{"schema":1}'
    assert sorted(path.name for path in control.iterdir()) == ["keyboard-request.json"]


@pytest.mark.skipif(
    os.geteuid() == 0,
    reason="Refusal-only executable check must never reach UInput as root",
)
@pytest.mark.parametrize(
    ("seed", "reason"),
    [
        (b'{"run_id":"../unvalidated"}\n', b"Invalid fixed holder seed"),
        (b'{"run_id":"owned-test"}\n', b"Keyboard holder requires root identity"),
    ],
)
def test_fixed_holder_refuses_unvalidated_or_unprivileged_seed_before_uinput(
    seed: bytes, reason: bytes
) -> None:
    """Exercise real executable refusals without attempting a kernel allocation."""
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        with subprocess.Popen(  # noqa: S603 - fixed negative holder executable, malformed/unprivileged seed only.
            [
                sys.executable,
                "-m",
                "batocera_gow.runtime.diagnostics.input.keyboard.entrypoint",
                "holder",
                str(child.fileno()),
            ],
            pass_fds=(child.fileno(),),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as holder:
            child.close()
            parent.sendall(seed)
            _, error = holder.communicate(timeout=5)
            assert holder.returncode != 0
            assert reason in error
    finally:
        parent.close()
        child.close()
