"""Real observer bytes, deadlines, exit and EOF remain separate target facts."""

import socket
import sys
import tempfile
import time
from pathlib import Path

import pytest

from batocera_gow.host.renderer_provider_observation import (
    ProviderObservation,
    ProviderObservationError,
)

from .process_fixtures import HELPERS


@pytest.mark.parametrize("mode", ["missed", "malformed", "failed-exit"])
def test_actual_observer_exit_payload_eof_do_not_replace_target_coverage(
    mode: str,
) -> None:
    """Real child bytes and wait/EOF facts survive without invented target proof."""
    observer = ProviderObservation(
        command=[sys.executable, "-S", str(HELPERS / "provider_exchange.py"), mode],
        request={"action": "provider-observe"},
        deadline=time.monotonic() + 3,
    )
    result = observer.finish()
    assert result["diagnostics"] == "failed"
    assert result["stderr"] == b"unclassified provider fixture bytes\x00\xff\n"
    assert result["exchange"]["exit_observed"] is True
    assert result["exchange"]["stdout_eof"] is True
    assert result["exchange"]["stderr_eof"] is True
    assert result["exchange"]["settled"] is True
    assert result["exchange"]["returncode"] == (17 if mode == "failed-exit" else 0)
    if mode != "malformed":
        assert result["exchange"]["payload_received"] is True
        assert "proof" in result
        assert result["proof"]["coverage"] == "missed"


def test_observer_deadline_only_tightens_original_host_budget() -> None:
    """A readiness transition cannot restart or enlarge observation time."""
    original_deadline = time.monotonic() + 3
    observer = ProviderObservation(
        command=[
            sys.executable,
            "-S",
            str(HELPERS / "provider_exchange.py"),
            "missed",
        ],
        request={"action": "provider-observe"},
        deadline=original_deadline,
    )
    observer.limit_deadline(original_deadline + 60)
    assert observer.deadline == original_deadline
    observer.limit_deadline(original_deadline - 0.5)
    result = observer.finish()
    assert result["exchange"]["deadline"] == original_deadline - 0.5
    assert result["exchange"]["deadline_owner"] == "original-host-scenario"
    assert result["exchange"]["settled"] is True
    assert result["diagnostics"] == "failed"


def test_expired_observer_keeps_real_partial_bytes_through_owned_cleanup() -> None:
    """Deadline failure preserves buffered original bytes and distinct settlement."""
    with tempfile.TemporaryDirectory(prefix="g13p.", dir="/tmp") as temporary:
        address = str(Path(temporary) / "ready.sock")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(address)
            listener.listen(1)
            listener.settimeout(2)
            observer = ProviderObservation(
                command=[
                    sys.executable,
                    "-S",
                    str(HELPERS / "provider_exchange.py"),
                    "partial",
                ],
                request={"action": "provider-observe", "ready_socket": address},
                deadline=time.monotonic() + 3,
            )
            try:
                connection, _address = listener.accept()
                with connection:
                    connection.settimeout(2)
                    assert connection.recv(6) == b"ready\n"
                    observer.limit_deadline(time.monotonic() - 1)
                    partial_stdout: bytes | None = None
                    try:
                        result = observer.finish()
                    except ProviderObservationError as error:
                        partial_stdout = error.result["stdout"]
                        result = observer.finish(abort=True, cleanup_timeout=2)
                if partial_stdout is not None:
                    assert result["stdout"].startswith(partial_stdout)
                assert result["stdout"] == b"{private incomplete provider payload"
                assert (
                    result["stderr"] == b"unclassified provider fixture bytes\x00\xff\n"
                )
                assert result["diagnostics"] == "failed"
                assert result["exchange"]["settled"] is True
                assert result["exchange"]["payload_received"] is False
            finally:
                observer.finish(abort=True, cleanup_timeout=2)
