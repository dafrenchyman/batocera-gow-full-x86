"""Root-socket context observations and durable command-failure assertions."""

import base64
import json
import os
import signal
import socket
import stat
import struct
from collections.abc import Sequence
from functools import partial
from pathlib import Path

import pytest

import batocera_gow.runtime.input.shortcut.client as input_shortcut_client
import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.diagnostics.input.receiver import (
    control,
    evidence,
    native,
)


def context_observation(private: Path) -> dict[str, object]:
    """Retain independently read private bytes and their actual file identity."""
    content = private.read_bytes()
    info = private.stat()
    return {
        "path": "/var/run/hotkeygen.state",
        "identity": [info.st_dev, info.st_ino],
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "nlink": 1,
        "size": len(content),
        "bytes_base64": base64.b64encode(content).decode("ascii"),
        "value": json.loads(content),
    }


def private_context_reader(
    monkeypatch: pytest.MonkeyPatch, private: Path, endpoint: Path
) -> None:
    """Require root-peer IPC instead of allowing an application private-file read."""
    original_read = Path.read_bytes

    def no_private_read(path: Path) -> bytes:
        assert path not in (private, Path("/var/run/hotkeygen.state"))
        return original_read(path)

    original_credentials = socket.socket.getsockopt

    def root_peer(
        connection: socket.socket, level: int, option: int, length: int = 0
    ) -> bytes | int:
        if (level, option) == (socket.SOL_SOCKET, socket.SO_PEERCRED):
            return struct.pack("3i", 1, 0, 0)
        return original_credentials(connection, level, option, length)

    monkeypatch.setattr(Path, "read_bytes", no_private_read)
    monkeypatch.setattr(socket.socket, "getsockopt", root_peer)
    monkeypatch.setattr(
        control, "native_request", partial(input_shortcut_client.request, path=endpoint)
    )
    monkeypatch.setattr(
        "batocera_gow.runtime.diagnostics.input.receiver.native_pointer.native_request",
        partial(input_shortcut_client.request, path=endpoint),
    )


def serve_context_observations(
    listener: socket.socket,
    replies: Sequence[dict[str, object]],
    *,
    cancel_second: bool = False,
) -> None:
    """Serve actual context requests, or interrupt the second owned observation."""
    for index, reply in enumerate(replies):
        channel, _address = listener.accept()
        with channel:
            channel.settimeout(3)
            assert input_shortcut_protocol.packet(channel) == {"command": "stock-state"}
            if cancel_second and index == 1:
                os.kill(os.getpid(), signal.SIGTERM)
                assert channel.recv(1) == b""
            else:
                input_shortcut_protocol.send_packet(
                    channel,
                    {"command": "stock-state", "ok": True, "context_file": reply},
                )


def assert_published_context_failure(
    probe: native.NativeProbe,
    pinned: dict[str, object],
    *,
    cancelled: bool,
) -> None:
    """Check the public durable primary/observation failures after owned cleanup."""
    assert probe.context_changed is True
    assert probe.pad is None
    assert probe.context_observation == pinned
    assert probe.output is not None
    result = evidence.object_record(json.loads(probe.output.read_bytes()))
    assert result["cleanup"] == {"status": "passed", "errors": []}
    assert result["errors"] == []
    failures = result["context_failures"]
    assert isinstance(failures, list)
    assert len(failures) == 1
    failure = evidence.object_record(failures[0])
    assert failure["name"] == "trial"
    primary = failure["command_error"]
    assert isinstance(primary, str)
    assert primary.startswith("stock command failed: /usr/bin/hotkeygen returned 1")
    assert failure["observation_error"]
    assert failure["observation_error"] != primary
    assert failure["observation_status"] == ("cancelled" if cancelled else "failed")
    rows = result["cases"]
    assert isinstance(rows, list)
    assert len(rows) == 1
    row = evidence.object_record(rows[0])
    assert row["status"] == "failed"
    if cancelled:
        assert "error" not in row
    else:
        assert row["error"] == primary


def assert_published_stock_command_output(probe: native.NativeProbe) -> None:
    """Check bounded distinct failure streams in the owned published report."""
    assert probe.output is not None
    result = evidence.object_record(json.loads(probe.output.read_bytes()))
    assert result["cleanup"] == {"status": "passed", "errors": []}
    failures = result["context_failures"]
    assert isinstance(failures, list)
    assert len(failures) == 1
    failure = evidence.object_record(failures[0])
    primary = failure["command_error"]
    assert isinstance(primary, str)
    assert "/usr/bin/hotkeygen" in primary
    assert "17" in primary
    assert failure["observation_status"] == "failed"
    assert failure["observation_error"] != primary
    assert "stdout:" in primary
    assert "stderr:" in primary
    stdout, stderr = primary.split("stdout:", 1)[1].split("stderr:", 1)
    for stream, observed, tail in (
        (stdout, "1540", "\u03a9" * 1020 + "OUT\n"),
        (stderr, "1104", "E" * 1020 + "ERR\n"),
    ):
        assert "Unicode code points" in stream
        assert observed in stream
        assert "truncated=True" in stream
        assert repr(tail) in stream
    assert "\u03a9" * 1021 not in primary
    assert "E" * 1022 not in primary
    assert len(primary.encode("utf-8")) < 8000
    assert probe.output.stat().st_mode & 0o777 == 0o600
