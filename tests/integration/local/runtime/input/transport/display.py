"""Display descriptor ownership and real receiver-child request routing."""

import json
import os
import select
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.input.confinement import confine_service


@dataclass
class DisplayController:
    """Retain the display's actual descriptors while routing fixed peer requests."""

    channel: socket.socket
    children: list[subprocess.Popen[bytes]]
    final_fd: int
    log_fd: int
    extra: Path

    def request(self) -> tuple[bool, int, int]:
        """Handle one owner message, preserving explicit numeric exit facts."""
        value = input_shortcut_protocol.packet(self.channel)
        if value.get("stop"):
            status, signum = value.get("exit", 0), value.get("signal", 0)
            if type(status) is not int or type(signum) is not int:
                raise ValueError((status, signum))
            return False, status, signum
        if value.get("remove"):
            os.close(self.final_fd)
            self.final_fd = -1
            if value.get("extra"):
                self.final_fd = os.open(self.extra, os.O_RDONLY | os.O_CLOEXEC)
            os.write(self.log_fd, b"event92 batocera hotkeys removed\n")
            input_shortcut_protocol.send_packet(self.channel, {"removed": True})
        else:
            self.forward(value)
        return True, 0, 0

    def forward(self, value: dict[str, object]) -> None:
        """Write the exact request to the selected actual receiver pipe."""
        index = value.get("peer", 0)
        if type(index) is not int or self.children[index].stdin is None:
            raise ValueError(index)
        incoming = self.children[index].stdin
        if incoming is None:
            message = "Owned receiver stdin disappeared"
            raise RuntimeError(message)
        incoming.write(json.dumps(value["request"]).encode() + b"\n")
        incoming.flush()


def _display_messages(controller: DisplayController) -> tuple[int, int]:
    channel, children = controller.channel, controller.children
    exit_status, exit_signal = 0, 0
    running = True
    while running:
        streams = {
            child.stdout.fileno(): child.stdout
            for child in children
            if child.stdout is not None
        }
        ready, _, _ = select.select([channel.fileno(), *streams], [], [], 15)
        if not ready:
            message = "Display fixture lost its owned controller"
            raise TimeoutError(message)
        for descriptor in ready:
            if descriptor == channel.fileno():
                running, exit_status, exit_signal = controller.request()
            else:
                line = streams[descriptor].readline()
                if not line:
                    message = "Owned receiver exited before display teardown"
                    raise RuntimeError(message)
                input_shortcut_protocol.send_packet(
                    channel, {"response": json.loads(line)}
                )
    return exit_status, exit_signal


def _reap_receivers(children: list[subprocess.Popen[bytes]]) -> list[int | None]:
    peer_failures: list[int | None] = []
    for child in children:
        if child.stdin is not None:
            child.stdin.close()
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=3)
        if type(child.returncode) is not int or child.returncode != 0:
            peer_failures.append(child.returncode)
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()
    return peer_failures


def display(
    channel_fd: int,
    *,
    final_fd: int,
    log_fd: int,
    receiver: tuple[Path, Path],
    extra: Path,
) -> None:
    """Own actual receiver children and compositor input FD removal independently."""
    installed, endpoint = receiver
    executable = str(Path(sys.executable).resolve())
    confine_service(uid=1000, gid=1000, groups=[1000])
    children: list[subprocess.Popen[bytes]] = []
    command = ["/usr/bin/python3", str(installed)]
    if "LEGACY_FIXTURE_ROOT" not in os.environ:
        command.extend(("peer", str(endpoint)))
    exit_status, exit_signal = 0, 0
    peer_failures: list[int | None] = []
    with socket.socket(fileno=channel_fd) as channel:
        controller = DisplayController(channel, children, final_fd, log_fd, extra)
        try:
            children.extend(
                subprocess.Popen(  # noqa: S603 - installed owned receiver bytes under the resolved fixture interpreter.
                    command,
                    executable=executable,
                    env=dict(
                        os.environ,
                        LEGACY_FIXTURE_OWNER="1"
                        if _number == 0 and "LEGACY_FIXTURE_ROOT" in os.environ
                        else "0",
                    ),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                )
                for _number in range(2)
            )
            ready: dict[str, object] = {"ready": True}
            if "LEGACY_FIXTURE_ROOT" in os.environ:
                stream = children[0].stdout
                if stream is None or not select.select([stream], [], [], 5)[0]:
                    message = "Legacy app did not allocate its creators"
                    raise TimeoutError(message)
                ready["owners"] = json.loads(stream.readline())["owner"]
            input_shortcut_protocol.send_packet(channel, ready)
            exit_status, exit_signal = _display_messages(controller)
        finally:
            if controller.final_fd >= 0:
                os.close(controller.final_fd)
            peer_failures.extend(_reap_receivers(children))
            os.close(log_fd)
    if peer_failures:
        message = "Owned receiver did not exit with numeric zero: " + repr(
            peer_failures
        )
        raise RuntimeError(message)
    if exit_signal:
        os.kill(os.getpid(), exit_signal)
    if exit_status:
        raise SystemExit(exit_status)
