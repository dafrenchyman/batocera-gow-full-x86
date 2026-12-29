"""Exercise credentialed keyboard phases, revocation and complete cleanup."""

import json
import os
import socket
from pathlib import Path

import pytest

from batocera_gow.runtime.input.admission import DiagnosticError
from tests.unit.runtime.diagnostics.input.keyboard.control_fixtures import (
    exchange_phase,
    phase_control,
    phase_peer,
    submit_phase,
)


def test_keyboard_control_observes_exact_real_peer_and_one_complete_cycle(
    tmp_path: Path,
) -> None:
    """The credential-pinned client drives exactly one ordered public lifecycle."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        assert len(resources.admitted) == 1
        admitted = resources.admitted[0]
        assert admitted["pid"] == peer.pid
        assert admitted["parent"] == os.getpid()
        executable = Path(f"/proc/{peer.pid}/exe").stat()
        assert (admitted["executable_device"], admitted["executable_inode"]) == (
            executable.st_dev,
            executable.st_ino,
        )
        assert exchange_phase(control, peer, "idle") == {"schema": 1, "phase": "live"}
        descriptor = resources.descriptor
        assert descriptor is not None
        assert resources.path.exists()
        assert exchange_phase(control, peer, "down")["phase"] == "down"
        assert exchange_phase(control, peer, "up")["phase"] == "up"
        assert exchange_phase(control, peer, "withdraw")["phase"] == "withdrawn"
        assert resources.performed == ["idle", "down", "up", "withdraw"]
        assert resources.aborts == 1
        assert not resources.path.exists()
        assert not control.path.exists()
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)


@pytest.mark.parametrize("phase", ["down", "up", "withdraw"])
def test_keyboard_control_refuses_skipped_phase_before_allocation(
    tmp_path: Path, phase: str
) -> None:
    """No input/allocation callback runs for an out-of-order first request."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        submit_phase(control, peer, phase)
        with pytest.raises(DiagnosticError, match="sequence"):
            control.tick()
        assert resources.performed == []
        assert resources.aborts == 1
        assert not resources.path.exists()


@pytest.mark.parametrize("phase", ["idle", "up", "down"])
def test_keyboard_control_rejects_repeated_or_skipped_cycle_and_closes_real_fd(
    tmp_path: Path, phase: str
) -> None:
    """A second allocation/edge is not a new cycle or an implicit release."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        if phase == "down":
            exchange_phase(control, peer, "down")
        descriptor = resources.descriptor
        assert descriptor is not None
        submit_phase(control, peer, phase)
        with pytest.raises(DiagnosticError, match="sequence"):
            control.tick()
        assert not resources.path.exists()
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)


def test_keyboard_abort_remains_available_after_real_permission_revocation(
    tmp_path: Path,
) -> None:
    """Revoking a real filesystem permission token cannot prevent neutral cleanup."""
    permission = tmp_path / "permission"
    permission.write_bytes(b"allowed")

    def guard() -> None:
        if not permission.exists():
            message = "Observed permission revocation"
            raise InterruptedError(message)

    with (
        phase_control(tmp_path, guard=guard) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        permission.unlink()
        assert exchange_phase(control, peer, "abort") == {
            "schema": 1,
            "phase": "withdrawn",
        }
        assert resources.performed == ["idle"]
        assert resources.aborts == 1
        assert resources.descriptor is None
        assert not resources.path.exists()


def test_keyboard_idle_connection_revocation_closes_resource_without_another_request(
    tmp_path: Path,
) -> None:
    """A silent live peer cannot retain an allocation after lease revocation."""
    permission = tmp_path / "permission"
    permission.touch()

    def guard() -> None:
        if not permission.exists():
            message = "Observed permission revocation"
            raise InterruptedError(message)

    with (
        phase_control(tmp_path, guard=guard) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        permission.unlink()
        with pytest.raises(InterruptedError, match="revocation"):
            control.tick()
        assert resources.descriptor is None
        assert not resources.path.exists()
        assert not control.path.exists()


def test_keyboard_real_client_death_releases_fd_and_endpoint(tmp_path: Path) -> None:
    """An actual peer exit, not a synthetic PID result, revokes the resource."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        peer.kill()
        peer.wait(timeout=3)
        with pytest.raises(ProcessLookupError):
            control.tick()
        assert resources.descriptor is None
        assert not resources.path.exists()
        assert not control.path.exists()


def test_keyboard_actual_eof_releases_resource_while_peer_stays_live(
    tmp_path: Path,
) -> None:
    """Socket ownership, rather than PID lifetime alone, grants the lease."""
    with phase_control(tmp_path) as (control, resources):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(str(control.path))
            control.tick()
            connection.sendall(b'{"phase":"idle"}\n')
            control.tick()
            assert connection.recv(4096) == b'{"schema": 1, "phase": "live"}\n'
            assert resources.path.exists()
        control.tick()
        assert resources.descriptor is None
        assert not resources.path.exists()


def test_keyboard_operation_failure_cleans_real_resource_before_returning(
    tmp_path: Path,
) -> None:
    """A callback error cannot defer cleanup until a later daemon shutdown."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        resources.fail_phase = "down"
        submit_phase(control, peer, "down")
        with pytest.raises(RuntimeError, match="operation failure"):
            control.tick()
        assert resources.performed == ["idle", "down"]
        assert resources.descriptor is None
        assert not resources.path.exists()
        assert not control.path.exists()


def test_keyboard_cleanup_preserves_replaced_files_and_endpoint(tmp_path: Path) -> None:
    """Cleanup closes its FD but never unlinks a later foreign inode."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        resources.path.unlink()
        resources.path.write_bytes(b"foreign resource")
        control.path.unlink()
        control.path.write_bytes(b"foreign endpoint")
        control.close()
        assert resources.descriptor is None
        assert resources.path.read_bytes() == b"foreign resource"
        assert control.path.read_bytes() == b"foreign endpoint"


def test_keyboard_wrong_real_peer_credentials_refuse_before_admission(
    tmp_path: Path,
) -> None:
    """SO_PEERCRED is checked before any caller-provided process fact or allocation."""
    with (
        phase_control(tmp_path, wrong_uid=True) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        assert peer.poll() is None
        with pytest.raises(DiagnosticError, match="credentials"):
            control.tick()
        assert resources.admitted == []
        assert resources.performed == []
        assert not resources.path.exists()


@pytest.mark.parametrize(
    "wire",
    [
        '{"phase":"idle","key":139}\n',
        '{"phase":"idle","path":"/dev/uinput"}\n',
        '{"phase":"idle"}\n{"phase":"down"}\n',
        '{"phase":"down","phase":"idle"}\n',
        '{"phase":"send-hotkey"}\n',
        '{"phase":true}\n',
        '["idle"]\n',
        "x" * 4097 + "\n",
    ],
)
def test_keyboard_closed_wire_grammar_refuses_arbitrary_operations(
    tmp_path: Path, wire: str
) -> None:
    """Real socket bytes cannot add a key, path, second request or open operation."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path, raw=True) as peer,
    ):
        control.tick()
        submit_phase(control, peer, {"wire": wire})
        with pytest.raises((DiagnosticError, json.JSONDecodeError)):
            control.tick()
        assert resources.performed == []
        assert not resources.path.exists()


def test_keyboard_partial_request_cannot_allocate_and_eof_cleans_control(
    tmp_path: Path,
) -> None:
    """A truncated stream does not become a default idle request."""
    with phase_control(tmp_path) as (control, resources):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(str(control.path))
            control.tick()
            connection.sendall(b'{"phase":"idle"}')
            control.tick()
            assert resources.performed == []
        control.tick()
        assert resources.aborts == 1
        assert not control.path.exists()


def test_keyboard_cleanup_failure_still_closes_peer_pin_and_endpoint(
    tmp_path: Path,
) -> None:
    """A negative cleanup proof cannot strand the Unix lease or process pin."""
    with (
        phase_control(tmp_path) as (control, resources),
        phase_peer(control.path) as peer,
    ):
        control.tick()
        exchange_phase(control, peer, "idle")
        assert control.peer is not None
        descriptor = control.peer.fd
        resources.fail_cleanup = True
        with pytest.raises(RuntimeError, match="cleanup proof"):
            control.close()
        assert resources.descriptor is None
        assert not control.path.exists()
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)
