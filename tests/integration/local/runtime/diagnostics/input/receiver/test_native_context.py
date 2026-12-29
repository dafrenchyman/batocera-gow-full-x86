"""Preserve private context ownership, cancellation and command diagnostics."""

import base64
import os
import signal
import socket
import subprocess
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from types import FrameType, SimpleNamespace

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    context as context_commands,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
    native,
)
from batocera_gow.runtime.input import context as stock_context
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from tests.integration.local.runtime.diagnostics.input.transport import (
    platform as transport_platform,
)
from tests.integration.local.runtime.diagnostics.input.transport.platform import Display
from tests.integration.local.runtime.diagnostics.input.transport.stock_fixtures import (
    install_stock_processes,
)

from .context_fixtures import (
    assert_published_context_failure,
    assert_published_stock_command_output,
    context_observation,
    private_context_reader,
    serve_context_observations,
)


def test_native_context_accepts_stock_state_written_by_the_application(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stock44 writer, root observer and app consumer share actual bytes."""
    state = tmp_path / "hotkeygen.state"
    raw = (
        b'{"context":{"name":"trial","keys":{"menu":"KEY_SPACE"}},'
        b'"include_common":false}\n'
    )
    state.write_bytes(raw)
    state.chmod(0o600)
    monkeypatch.setattr(
        stock_context,
        "CONTEXT_PATH",
        tmp_path / stock_context.CONTEXT_PATH.name,
    )
    observed = stock_context.context_file(os.getuid())
    assert observed is not None
    accepted = native.NativeProbe().context_file({"context_file": observed})
    assert accepted is not None
    assert accepted["identity"] == [state.stat().st_dev, state.stat().st_ino]
    assert accepted["uid"] == os.getuid()
    assert accepted["value"] == {
        "context": {"name": "trial", "keys": {"menu": "KEY_SPACE"}},
        "include_common": False,
    }
    assert state.read_bytes() == raw


@pytest.mark.parametrize(
    "fault", ["edited", "replaced", "forged-bytes", "foreign-owner", "unchanged"]
)
def test_private_context_ownership_uses_root_socket_bytes_and_inode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Changed private context bytes, identity or ownership cannot admit a command."""
    private = tmp_path / "hotkeygen.state"
    private.write_bytes(b'{"context":{"name":"es","keys":{"menu":"KEY_SPACE"}}}')
    pinned = context_observation(private)
    if fault == "edited":
        private.write_bytes(b'{"context":{"name":"foreign","keys":{}}}')
    elif fault == "replaced":
        replacement = tmp_path / "replacement"
        replacement.write_bytes(private.read_bytes())
        replacement.replace(private)
    current = context_observation(private)
    if fault == "forged-bytes":
        current["bytes_base64"] = base64.b64encode(b"forged").decode("ascii")
    elif fault == "foreign-owner":
        current["uid"] = os.getuid() + 1
    endpoint = tmp_path / "shortcut-control"
    private_context_reader(monkeypatch, private, endpoint)
    probe = native.NativeProbe()
    probe.context_observation = pinned
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(endpoint))
        listener.listen(1)
        listener.settimeout(3)
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                server = executor.submit(
                    serve_context_observations, listener, [current]
                )
                try:
                    if fault == "unchanged":
                        probe.require_context_ownership()
                    else:
                        with pytest.raises(evidence.ProbeError, match="context"):
                            probe.context("trial", {"exit": "KEY_F12"})
                finally:
                    server.result(timeout=3)
        finally:
            probe.close()
    assert probe.context_changed is False
    assert probe.pad is None


@pytest.mark.parametrize(
    "cancellation", [None, InterruptedError, KeyboardInterrupt, SystemExit]
)
def test_context_command_failure_retains_both_errors_and_fresh_cancellation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cancellation: type[BaseException] | None,
) -> None:
    """A real command refusal cannot erase secondary failure or fresh cancellation."""
    private = tmp_path / "hotkeygen.state"
    private.write_bytes(b'{"context":{"name":"es","keys":{"menu":"KEY_SPACE"}}}')
    pinned = context_observation(private)
    blocked = tmp_path / "not-a-directory"
    blocked.write_bytes(b"owned command refusal boundary")
    monkeypatch.setenv("TRANSPORT_CONTEXT_PATH", str(blocked / "state"))
    install_stock_processes(monkeypatch)
    endpoint = tmp_path / "shortcut-control"
    private_context_reader(monkeypatch, private, endpoint)
    probe = native.NativeProbe()
    probe.context_observation = pinned
    probe.receiver = Display()
    probe.output = tmp_path / "report.json"
    previous_handler = signal.getsignal(signal.SIGTERM)

    def interrupt(_signum: int, _frame: FrameType | None) -> None:
        assert cancellation is not None
        message = "owned context observation interrupted"
        raise cancellation(message)

    if cancellation is not None:
        signal.signal(signal.SIGTERM, interrupt)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(endpoint))
        listener.listen(1)
        listener.settimeout(3)
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                server = executor.submit(
                    serve_context_observations,
                    listener,
                    [pinned, pinned],
                    cancel_second=cancellation is not None,
                )
                try:
                    operation = partial(probe.context, "trial", {"exit": "KEY_F12"})
                    if cancellation is None:
                        probe.case(
                            name=RECEIVER_CASES[0],
                            expected={},
                            function=lambda _row: operation(),
                        )
                    else:
                        with pytest.raises(cancellation):
                            probe.case(
                                name=RECEIVER_CASES[0],
                                expected={},
                                function=lambda _row: operation(),
                            )
                finally:
                    server.result(timeout=3)
        finally:
            signal.signal(signal.SIGTERM, previous_handler)
            probe.close()
            assert probe.publish()
    assert_published_context_failure(probe, pinned, cancelled=cancellation is not None)


def test_failed_stock_command_publishes_bounded_separate_streams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retain real CLI output without replacing its failure with an observation."""
    private = tmp_path / "hotkeygen.state"
    private.write_bytes(b'{"context":{"name":"es","keys":{"menu":"KEY_SPACE"}}}')
    pinned = context_observation(private)
    endpoint = tmp_path / "shortcut-control"
    private_context_reader(monkeypatch, private, endpoint)
    monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    fixture = Path(transport_platform.__file__)
    invocations = 0

    def failing_stock_run(
        _command: Sequence[str],
        *,
        check: bool = False,
        capture_output: bool = False,
        text: bool = False,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[str]:
        nonlocal invocations
        invocations += 1
        completed = subprocess.run(  # noqa: S603 - Fixed owned fixture.
            [sys.executable, str(fixture), "hotkeygen-failure"],
            check=check,
            capture_output=capture_output,
            text=text,
            timeout=timeout,
        )
        assert completed.returncode == 17
        assert completed.stdout == "\u03a9" * 1536 + "OUT\n"
        assert completed.stderr == "E" * 1100 + "ERR\n"
        return completed

    monkeypatch.setattr(
        context_commands,
        "subprocess",
        SimpleNamespace(
            run=failing_stock_run,
            SubprocessError=subprocess.SubprocessError,
            TimeoutExpired=subprocess.TimeoutExpired,
        ),
    )
    probe = native.NativeProbe()
    probe.context_observation = pinned
    probe.receiver = Display()
    probe.output = tmp_path / "report.json"
    probe.selected_case = RECEIVER_CASES[0]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
            listener.bind(str(endpoint))
            listener.listen(1)
            listener.settimeout(3)
            with ThreadPoolExecutor(max_workers=1) as executor:
                server = executor.submit(
                    serve_context_observations,
                    listener=listener,
                    replies=[pinned, pinned],
                )
                try:
                    probe.case(
                        name=RECEIVER_CASES[0],
                        expected={},
                        function=lambda _row: probe.context(
                            "trial", {"exit": "KEY_F12"}
                        ),
                    )
                finally:
                    server.result(timeout=3)
    finally:
        probe.close()
        assert probe.publish()
    assert invocations == 1
    assert_published_stock_command_output(probe)


@pytest.mark.parametrize(
    "context",
    [None, {}, {"name": "es"}, {"name": False, "keys": {"menu": 57}}],
)
def test_native_context_baseline_refuses_missing_or_invalid_live_observation(
    context: object,
) -> None:
    """A partial default cannot become the cleanup acceptance baseline."""
    probe = native.NativeProbe()
    with pytest.raises(evidence.ProbeError):
        probe.save_initial_context({"context": context})
    assert probe.context_saved is False
    assert probe.initial_context is None


def test_native_context_baseline_accepts_stock_empty_custom_context() -> None:
    """Stock permits an empty name and mapping without inventing a default."""
    probe = native.NativeProbe()
    context: dict[str, object] = {"name": "", "keys": {}}
    probe.save_initial_context({"context": context})
    assert probe.context_saved is True
    assert probe.initial_context == context


def test_native_context_baseline_refuses_invalid_saved_common_selection(
    tmp_path: Path,
) -> None:
    """Do not coerce an invalid persisted selection into changed stock semantics."""
    private = tmp_path / "hotkeygen.state"
    raw = b'{"context":{"name":"es","keys":{}},"include_common":"false"}'
    private.write_bytes(raw)
    probe = native.NativeProbe()
    with pytest.raises(
        evidence.ProbeError, match="Saved stock common-context selection is invalid"
    ):
        probe.save_initial_context(
            {
                "context": {"name": "es", "keys": {}},
                "context_file": context_observation(private),
            }
        )
    assert probe.context_saved is False
    assert probe.initial_context is None
    assert private.read_bytes() == raw
