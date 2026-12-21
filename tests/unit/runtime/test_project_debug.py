"""Verify strict startup policy and bounded safe observation at its public API."""

import errno
import fcntl
import io
import json
import os
import socket
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO, TextIO

import pytest

from batocera_gow.runtime.project_debug import (
    DebugPolicyError,
    ProjectEvents,
    debug_value,
)


@pytest.fixture
def pipe_stream() -> Iterator[tuple[TextIO, BinaryIO]]:
    """Own a real pipe and close both ends even after an assertion fails."""
    read_fd, write_fd = os.pipe()
    with (
        os.fdopen(read_fd, "rb") as reader,
        os.fdopen(write_fd, "w", encoding="utf-8") as writer,
    ):
        yield writer, reader


@pytest.mark.parametrize(
    ("environment", "expected"),
    [({}, "0"), ({"GOW_DEBUG": "0"}, "0"), ({"GOW_DEBUG": "1"}, "1")],
)
def test_policy_defaults_off_and_accepts_only_explicit_selections(
    environment: dict[str, str], expected: str
) -> None:
    """Absence differs from malformed values, not from explicit off."""
    assert debug_value(environment) == expected


@pytest.mark.parametrize(
    "value", ["", "true", "on", "01", " 1", "1\n", "PRIVATE-POLICY"]
)
def test_malformed_policy_has_actionable_nonsecret_error(value: str) -> None:
    """Never echo invalid environment contents into an ordinary error."""
    with pytest.raises(
        DebugPolicyError, match="GOW_DEBUG must be exactly 0 or 1"
    ) as failure:
        debug_value({"GOW_DEBUG": value})
    assert "PRIVATE-POLICY" not in str(failure.value)


def test_writer_bounds_volume_and_rejects_private_fields(
    pipe_stream: tuple[TextIO, BinaryIO],
) -> None:
    """A repeated observer cannot grow indefinitely or follow a live env edit."""
    stream, reader = pipe_stream
    environment = {"GOW_DEBUG": "1"}
    events = ProjectEvents(
        component="duckstation", environment=environment, stream=stream
    )
    environment["GOW_DEBUG"] = "0"
    for _ in range(1000):
        events.emit(
            operation="correction",
            outcome="skipped",
            facts={"reason": "native-wayland"},
        )
    stream.close()
    output = reader.read().decode()
    lines = output.splitlines(keepends=True)
    assert 1 <= len(lines) <= 32
    assert len(output.encode()) <= 8192
    assert all(len(line.encode()) <= 512 and line.endswith("\n") for line in lines)
    assert json.loads(lines[0])["facts"] == {"reason": "native-wayland"}
    with pytest.raises(ValueError, match="not allowlisted"):
        events.emit(
            operation="correction", outcome="skipped", facts={"argv": "PRIVATE-MEDIA"}
        )
    with pytest.raises(ValueError, match="not allowlisted"):
        events.emit(
            operation="correction",
            outcome="skipped",
            facts={"renderer": "PRIVATE-MEDIA"},
        )
    assert "PRIVATE" not in output


def test_off_remains_off_and_refusal_never_serializes_exception_payload(
    pipe_stream: tuple[TextIO, BinaryIO],
) -> None:
    """The optional policy cannot be live-enabled, and errors remain private."""
    stream, reader = pipe_stream
    environment = {"GOW_DEBUG": "0"}
    events = ProjectEvents(component="startup", environment=environment, stream=stream)
    environment["GOW_DEBUG"] = "1"
    events.refused("identity", OSError("PRIVATE-MEDIA"))
    os.set_blocking(reader.fileno(), False)
    with pytest.raises(BlockingIOError):
        os.read(reader.fileno(), 1)
    os.set_blocking(reader.fileno(), True)
    enabled = ProjectEvents(component="startup", environment=environment, stream=stream)
    enabled.refused("identity", OSError("PRIVATE-MEDIA"))
    stream.close()
    output = reader.read().decode()
    assert json.loads(output)["facts"] == {
        "error": "OSError",
        "reason": "operation",
    }
    assert "PRIVATE" not in output


def test_failed_optional_sink_does_not_refuse_launch(
    pipe_stream: tuple[TextIO, BinaryIO],
) -> None:
    """A broken diagnostic pipe cannot turn the debug flag into launch policy."""
    stream, reader = pipe_stream
    reader.close()
    events = ProjectEvents(
        component="startup", environment={"GOW_DEBUG": "1"}, stream=stream
    )
    events.emit("launch", "entered")
    events.emit("launch", "entered")
    assert not stream.closed


def test_unsupported_sinks_are_not_written_or_flushed(tmp_path: Path) -> None:
    """Memory streams and files cannot promise nonblocking OS writes."""
    path = tmp_path / "stderr"
    with io.StringIO() as memory, path.open("w", encoding="utf-8") as file:
        for stream in (memory, file):
            events = ProjectEvents(
                component="startup", environment={"GOW_DEBUG": "1"}, stream=stream
            )
            events.emit("launch", "entered")
            assert not stream.closed
        assert memory.getvalue() == ""
    assert path.read_bytes() == b""


@pytest.mark.parametrize("kind", [socket.SOCK_STREAM, socket.SOCK_DGRAM])
def test_local_stderr_socket_preserves_flags_with_a_default_timeout(
    kind: socket.SocketKind,
) -> None:
    """Only local streams carry events, without inheriting Python's socket timeout."""
    sender, receiver = socket.socketpair(type=kind)
    with (
        sender,
        receiver,
        os.fdopen(os.dup(sender.fileno()), "w", encoding="utf-8") as stream,
    ):
        before = fcntl.fcntl(sender, fcntl.F_GETFL)
        events = ProjectEvents(
            component="startup", environment={"GOW_DEBUG": "1"}, stream=stream
        )
        timeout = socket.getdefaulttimeout()
        try:
            socket.setdefaulttimeout(1)
            events.emit("launch", "entered")
        finally:
            socket.setdefaulttimeout(timeout)
        assert fcntl.fcntl(sender, fcntl.F_GETFL) == before
        assert os.fstat(stream.fileno()).st_ino == os.fstat(sender.fileno()).st_ino
        if kind == socket.SOCK_STREAM:
            payload = receiver.recv(513, socket.MSG_DONTWAIT)
            assert payload.endswith(b"\n")
            assert json.loads(payload)["operation"] == "launch"
        else:
            with pytest.raises(BlockingIOError):
                receiver.recv(513, socket.MSG_DONTWAIT)


@pytest.mark.parametrize("free_slot", [False, True], ids=["partial-page", "one-slot"])
def test_nearly_full_pipe_receives_only_complete_events(
    pipe_stream: tuple[TextIO, BinaryIO], *, free_slot: bool
) -> None:
    """A partial free page cannot publish half a line or wait for a reader."""
    stream, reader = pipe_stream
    descriptor = stream.fileno()
    flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
    capacity = fcntl.fcntl(descriptor, fcntl.F_GETPIPE_SZ)
    page = os.sysconf("SC_PAGE_SIZE")
    assert os.write(descriptor, b"F" * capacity) == capacity
    drained = page if free_slot else page - 1
    assert os.read(reader.fileno(), drained) == b"F" * drained
    events = ProjectEvents(
        component="startup", environment={"GOW_DEBUG": "1"}, stream=stream
    )
    events.emit("policy", "selected")
    events.emit("identity", "entered")
    assert fcntl.fcntl(descriptor, fcntl.F_GETFL) == flags
    stream.close()
    output = reader.read()
    prefix = b"F" * (capacity - drained)
    assert output.startswith(prefix)
    suffix = output[len(prefix) :]
    if free_slot:
        assert suffix.endswith(b"\n")
        assert len(suffix.splitlines()) == 1
        assert json.loads(suffix)["operation"] == "policy"
    else:
        assert suffix == b""


def test_unavailable_splice_disables_events_without_fallback_or_fd_leak(
    pipe_stream: tuple[TextIO, BinaryIO], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unsupported kernel operations cannot trigger a borrowed blocking write."""
    stream, reader = pipe_stream
    attempts = 0

    def unavailable(src: int, dst: int, count: int, *, flags: int) -> int:
        """Refuse the kernel operation, not event construction or policy."""
        nonlocal attempts
        del src, dst, count, flags
        attempts += 1
        raise OSError(errno.ENOSYS, "splice unavailable")

    monkeypatch.setattr(os, "splice", unavailable)
    before = sorted(path.name for path in Path("/proc/self/fd").iterdir())
    events = ProjectEvents(
        component="startup", environment={"GOW_DEBUG": "1"}, stream=stream
    )
    events.emit("policy", "selected")
    events.emit("identity", "entered")
    assert sorted(path.name for path in Path("/proc/self/fd").iterdir()) == before
    assert attempts == 1
    assert not stream.closed
    stream.close()
    assert reader.read() == b""
