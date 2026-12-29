"""Confined creator, stock API and terminal completion child roles."""

import json
import os
import select
import signal
import socket
import sys
import time
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
import batocera_gow.runtime.input.stock.hotkeys as input_stock_hotkeys
from batocera_gow.runtime.input.confinement import confine_service
from batocera_gow.runtime.input.stock.hotkeys import connect_completion
from tests.integration.local.runtime.input.transport.protocol import EVENT


def holder(channel_fd: int, descriptor: int) -> None:
    """Retain a real creator FD until a real owned signal, not a fake returncode."""
    confine_service(uid=1000, gid=1000, groups=[1000])
    with socket.socket(fileno=channel_fd) as channel:
        input_shortcut_protocol.send_packet(channel, {"creator": descriptor})
        while True:
            signal.pause()


def final_consumer(directory: Path) -> None:
    """Retain the inherited final creator while consuming only terminal markers.

    Unlike the graceful-only shortcut fixture, fatal diagnostic withdrawal can
    close a generation without a marker. Keep the same final process alive in
    that case, but never acknowledge the abandoned generation.
    """
    confine_service(uid=1000, gid=1000, groups=[1000])
    path = directory / "completion-events"
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as events:
        events.bind(str(path))
        try:
            sys.stdout.write("ready\n")
            sys.stdout.flush()
            for line in sys.stdin:
                route = json.loads(line)
                # Match completion_consumer's actual root-owned route handshake.
                # The inherited creator remains open in this authenticated PID.
                input_stock_hotkeys.__dict__["ROOT"] = Path(route["root"])
                consume_completion(events, route["route"])
        finally:
            path.unlink()


def consume_completion(events: socket.socket, route: Mapping[str, object]) -> None:
    """Acknowledge a consumed matching marker, or abandon a fatal generation."""
    completion = connect_completion(route)
    with completion.channel as channel:
        sys.stdout.write("connected\n")
        sys.stdout.flush()
        ready, _, _ = select.select([events, channel], [], [])
        if channel in ready:
            if channel.recv(64) != b"":
                message = "Unexpected root completion packet"
                raise RuntimeError(message)
            return
        completion.acknowledge(int(events.recv(64)))
        if channel.recv(64) != b"":
            message = "Root completion connection did not retire"
            raise RuntimeError(message)


def api(channel_fd: int, writers: list[int]) -> None:
    """Model the fixed stock API by writing literal real pipe events in its child."""
    with socket.socket(fileno=channel_fd) as channel:
        for descriptor in writers:
            with suppress(BrokenPipeError):
                os.write(descriptor, EVENT.pack(0, 0, 1, 57, 1))
        input_shortcut_protocol.send_packet(channel, {"written": True})
        time.sleep(5)
        for descriptor in writers:
            with suppress(BrokenPipeError):
                os.write(descriptor, EVENT.pack(0, 0, 1, 57, 0))
