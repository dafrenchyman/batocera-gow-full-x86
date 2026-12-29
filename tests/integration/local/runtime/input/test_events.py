"""Exercise local transport decisions without native devices or a real display.

C ABI fixtures model external responses only. They do not qualify stock X11,
Pillow, evdev, hotkeygen or physical controller forwarding.
"""

import errno
import os
import struct
from contextlib import ExitStack

import pytest

import batocera_gow.runtime.input.events as input_events


@pytest.mark.parametrize(
    ("ending", "coverage"),
    [
        ("quiet", "drained"),
        ("drop", "dropped"),
        ("limit", "limit"),
        ("eof", "eof"),
        ("withdrawal", "withdrawn"),
    ],
)
def test_pointer_reader_retains_only_complete_allowlisted_frames(
    monkeypatch: pytest.MonkeyPatch, ending: str, coverage: str
) -> None:
    """Use a real nonblocking byte stream; do not infer input from a writer ACK."""
    event = struct.Struct("llHHi")
    reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    expected: dict[str, object] = {
        "coverage": coverage,
        "frames": [{"keys": [[316, 1], [304, 1]], "syn_us": 1000400}],
    }
    if ending == "withdrawal":
        read_input = os.read

        def disconnect_after_drain(descriptor: int, size: int) -> bytes:
            try:
                return read_input(descriptor, size)
            except BlockingIOError as error:
                if descriptor != reader:
                    raise
                raise OSError(errno.ENODEV, os.strerror(errno.ENODEV)) from error

        monkeypatch.setattr(os, "read", disconnect_after_drain)
        expected["errno"] = errno.ENODEV
    with ExitStack() as cleanup:
        cleanup.callback(os.close, reader)
        with os.fdopen(writer, "wb", buffering=0) as stream:
            stream.write(
                event.pack(1, 100, 1, 29, 1)
                + event.pack(1, 200, 1, 316, 1)
                + event.pack(1, 300, 1, 304, 1)
                + event.pack(1, 400, 0, 0, 0)
            )
            if ending == "drop":
                stream.write(
                    event.pack(1, 500, 1, 304, 0)
                    + event.pack(1, 600, 0, 3, 0)
                    + event.pack(1, 700, 0, 0, 0)
                )
            elif ending == "limit":
                stream.write(event.pack(1, 800, 0, 0, 0) * 64)
            if ending == "eof":
                stream.close()
            assert (
                input_events.pointer_button_frames(reader, frozenset({316, 304}))
                == expected
            )
