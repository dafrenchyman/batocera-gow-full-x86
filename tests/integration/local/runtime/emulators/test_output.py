"""Real bounded child-output acquisition, refusal and deterministic cleanup."""

import errno
import os
import select
import subprocess
import sys

import pytest

from batocera_gow.runtime.diagnostics.emulators.lifecycle.termination import (
    stock_termination,
)
from batocera_gow.runtime.emulators.output import PrivateOutput
from tests.integration.local.runtime.emulators.output_fixtures import (
    EXECUTABLE_FIXTURES,
    stock_log,
)


@pytest.mark.parametrize("negative", [False, True])
def test_real_merged_stream_preserves_split_stock_records(*, negative: bool) -> None:
    """Separate writes and stderr preserve bounded diagnostic classification."""
    output = stock_log(b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1")
    if negative:
        output += b"emulator diagnostic without newline" + stock_log(
            b"DEBUG (emulatorlauncher.py:808):launch "
            b"Emulator terminated by signal (SIGTERM)"
        )
    output += stock_log(
        b"DEBUG (emulatorlauncher.py:810):launch Exiting configgen with status 0"
    )
    child = subprocess.Popen(  # noqa: S603 - Run only controlled split byte writes.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "split_output.py"),
            output.hex(),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    stream = child.stdout
    assert stream is not None
    retained = PrivateOutput(stream)
    try:
        assert child.wait(timeout=5) == 0
        complete = retained.read_complete(timeout=2)
        assert complete is not None
        assert complete == output
        decision = stock_termination(complete)
        assert decision.kind == (None if negative else "exited")
        assert decision.reason == ("malformed-launcher-record" if negative else None)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)
        retained.close()


def test_complete_private_stream_at_retention_limit_can_classify_stock_logs() -> None:
    """Exactly 8 MiB remains complete and available for diagnostic parsing."""
    version = stock_log(b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1")
    final = stock_log(
        b"DEBUG (emulatorlauncher.py:810):launch Exiting configgen with status 0"
    )
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled retention-limit fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "retention_limit.py"),
            version.hex(),
            final.hex(),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    stream = child.stdout
    assert stream is not None
    retained = PrivateOutput(stream)
    try:
        assert child.wait(timeout=5) == 0
        complete = retained.read_complete(timeout=2)
        assert complete is not None
        assert len(complete) == 8 * 1024 * 1024
        decision = stock_termination(complete)
        assert decision.kind == "exited"
        assert decision.reason is None
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)
        retained.close()


def test_oversized_private_stream_drains_while_child_remains_live() -> None:
    """Exceed pipe capacity and the retention cap before waiting for owned input."""
    child = subprocess.Popen(  # noqa: S603 - Controlled output producer in the selected interpreter.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "oversized_output.py"),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stream, ready, commands = child.stdout, child.stderr, child.stdin
    assert stream is not None
    assert ready is not None
    assert commands is not None
    retained = PrivateOutput(stream)
    try:
        assert select.select([ready], [], [], 5)[0], "Oversize writer blocked"
        assert ready.readline() == b"drained\n"
        assert child.poll() is None
        assert retained.retained_bytes == 8 * 1024 * 1024
        assert retained.read_complete(timeout=0.01) is None
        observation = retained.observation()
        assert observation["overflow"] is True
        assert observation["eof"] is False
        assert observation["read_failed"] is False
        commands.write(b"exit\n")
        commands.flush()
        assert child.wait(timeout=5) == 0
        assert retained.read_complete(timeout=2) is None
        assert retained.observation()["eof"] is True
        assert retained.retained_bytes == 8 * 1024 * 1024
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)
        retained.close()
        commands.close()
        ready.close()


def test_private_stream_close_failure_still_discards_retained_bytes() -> None:
    """A failed pipe close cannot leave private output retained after cleanup."""
    reader, writer = os.pipe()
    with os.fdopen(writer, "wb", buffering=0) as sink:
        sink.write(b"private emulator output\n")
    with os.fdopen(reader, "rb", buffering=0) as stream:
        retained = PrivateOutput(stream)
        try:
            assert retained.read_complete(timeout=2) == b"private emulator output\n"
            os.close(stream.fileno())
            with pytest.raises(OSError, check=lambda error: error.errno == errno.EBADF):
                retained.close()
            assert retained.retained_bytes == 0
            assert retained.read_complete(timeout=0.01) is None
        finally:
            retained.close()


def test_launcher_completion_without_stream_eof_keeps_classification_unavailable() -> (
    None
):
    """An inherited writer cannot supply complete diagnostic stream bytes."""
    reader, writer = os.pipe()
    retained = PrivateOutput(os.fdopen(reader, "rb", buffering=0))
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled inherited-writer fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "write_output.py"),
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ).hex(),
        ],
        stdout=writer,
        stderr=subprocess.STDOUT,
    )
    try:
        assert child.wait(timeout=5) == 0
        # Keep the extra writer open, as a surviving stock descendant could.
        assert retained.read_complete(timeout=0.05) is None
        observation = retained.observation()
        assert observation["eof"] is False
        assert observation["overflow"] is False
        assert observation["read_failed"] is False
        retained.close()
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)
        os.close(writer)
        retained.close()
