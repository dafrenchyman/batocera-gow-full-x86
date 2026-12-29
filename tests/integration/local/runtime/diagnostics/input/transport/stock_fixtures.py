"""Fixed stock commands and private metadata for native receiver scenarios."""

import os
import socket
import struct
import subprocess
import sys
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from types import ModuleType

import pytest

import batocera_gow.runtime.input.shortcut.client as input_shortcut_client
from batocera_gow.runtime.diagnostics.input.receiver import (
    context,
    control,
    legacy_source,
    native,
    preparation,
    probe,
)
from tests.integration.local.runtime.diagnostics.input.transport.platform import (
    Platform,
)


class NativeCodes:
    """Independent Linux evdev values used by the native receiver loss scenario."""

    EV_KEY = 1
    BTN_MODE = 316
    BTN_START = 315
    BTN_SOUTH = 304
    BTN_EAST = 305
    BTN_NORTH = 307
    KEY_LEFTCTRL = 29
    KEY_F9 = 67
    KEY_F10 = 68
    KEY_F12 = 88
    KEY_SPACE = 57


class NativeEvdev(ModuleType):
    """Provide stock code lookup but forbid an application creator descriptor."""

    def __init__(self) -> None:
        """Expose real code lookup with no application creation implementation."""
        super().__init__("native_fixture_evdev")
        self.ecodes = NativeCodes()

    def UInput(self, **_arguments: object) -> None:  # noqa: N802 - external evdev ABI.
        """Fail if native producer cutover reaches the legacy creation boundary."""
        pytest.fail("native receiver attempted application UInput")


def install_stock_processes(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Run actual fixed fixture CLIs while forbidding app producer children."""
    original_run = subprocess.run
    fixture = Path(__file__).with_name("platform.py")
    commands: list[list[str]] = []

    def stock_run(
        command: Sequence[str],
        *,
        check: bool = False,
        capture_output: bool = False,
        text: bool = False,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        selected = {
            "/usr/bin/hotkeygen": "hotkeygen",
            "/usr/bin/wlr-randr": "wlr-randr",
            "/usr/bin/grim": "grim",
        }
        assert command[0] in selected, (
            "application attempted a non-stock diagnostic command"
        )
        commands.append(list(command))
        tail = list(command[1:]) if command[0] == "/usr/bin/hotkeygen" else []
        return original_run(
            [sys.executable, str(fixture), selected[command[0]], *tail],
            check=check,
            capture_output=capture_output,
            text=text,
            timeout=timeout,
        )

    class ApplicationProcesses(ModuleType):
        """Keep stock CLI calls real and reject any app-owned producer child."""

        SubprocessError = subprocess.SubprocessError
        TimeoutExpired = subprocess.TimeoutExpired

        def __init__(self) -> None:
            """Keep an explicit application-only subprocess boundary."""
            super().__init__("application_processes")

        def Popen(self, *_arguments: object, **_options: object) -> None:  # noqa: N802 - subprocess boundary.
            """Reject producer launches while stock executable helpers stay real."""
            pytest.fail("native receiver attempted application producer Popen")

        def run(
            self,
            command: Sequence[str],
            *,
            check: bool = False,
            capture_output: bool = False,
            text: bool = False,
            timeout: float | None = None,
        ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
            """Execute the fixed stock CLI at the real subprocess boundary."""
            return stock_run(
                command=command,
                check=check,
                capture_output=capture_output,
                text=text,
                timeout=timeout,
            )

    monkeypatch.setattr(context, "subprocess", ApplicationProcesses())
    monkeypatch.setattr(legacy_source, "subprocess", ApplicationProcesses())
    monkeypatch.setattr(probe, "subprocess", ApplicationProcesses())
    monkeypatch.setattr(subprocess, "run", stock_run)
    return commands


def install_private_stock_files(
    platform: Platform, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Model root metadata without granting the app direct context-byte access."""
    original_read_text = Path.read_text
    original_read_bytes = Path.read_bytes
    original_fstat = os.fstat
    original_peer = socket.socket.getsockopt
    status_info = platform.status_path.stat()

    def read_stock(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == Path("/usr/share/evmapy/hotkeys.keys"):
            return (
                '{"actions_player1":['
                '{"trigger":["hotkey","start"],"type":"key","target":"KEY_EXIT"},'
                '{"trigger":["hotkey","b"],"type":"key","target":"KEY_MENU"},'
                '{"trigger":["hotkey","y"],"type":"key","target":"KEY_SAVE"}]}'
            )
        if path == Path("/etc/hotkeygen/default_mapping.conf"):
            return '{"KEY_EXIT":"exit","KEY_MENU":"menu","KEY_SAVE":"save_state"}'
        if path == Path("/etc/hotkeygen/default_context.conf"):
            return os.environ["TRANSPORT_DEFAULT_CONTEXT"]
        return original_read_text(path, encoding=encoding, errors=errors)

    def private_context_unreadable(path: Path) -> bytes:
        assert path not in (
            platform.context_path,
            Path("/var/run/hotkeygen.state"),
        ), "application directly read private stock context"
        return original_read_bytes(path)

    def root_status(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        if (info.st_dev, info.st_ino) == (status_info.st_dev, status_info.st_ino):
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    def root_peer(
        connection: socket.socket, level: int, option: int, length: int = 0
    ) -> bytes | int:
        if (level, option) == (socket.SOL_SOCKET, socket.SO_PEERCRED):
            return struct.pack("3i", 1, 0, 0)
        return original_peer(connection, level, option, length)

    monkeypatch.setattr(Path, "read_text", read_stock)
    monkeypatch.setattr(Path, "read_bytes", private_context_unreadable)
    monkeypatch.setattr(os, "fstat", root_status)
    monkeypatch.setattr(socket.socket, "getsockopt", root_peer)


def install_loss_environment(
    platform: Platform,
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
) -> list[list[str]]:
    """Bind fixed clients and stock files without changing native selection."""
    original_request = input_shortcut_client.request
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    monkeypatch.delenv("XAUTHORITY", raising=False)
    monkeypatch.delenv("GOW_NATIVE_LEASE", raising=False)
    monkeypatch.setenv("GOW_NATIVE_RESULTS", str(root))
    monkeypatch.setenv("TRANSPORT_CONTEXT_PATH", str(platform.context_path))
    install_private_stock_files(platform, monkeypatch)
    client = partial(original_request, path=platform.endpoint)
    monkeypatch.setattr(input_shortcut_client, "request", client)
    monkeypatch.setattr(control, "native_request", client)
    monkeypatch.setattr(
        "batocera_gow.runtime.diagnostics.input.receiver.native_pointer.native_request",
        client,
    )
    monkeypatch.setattr(
        control,
        "native_client",
        partial(input_shortcut_client.client, path=platform.endpoint),
    )
    monkeypatch.setattr(native, "EVMAPY", platform.configuration)
    monkeypatch.setattr(legacy_source, "EVMAPY", platform.configuration)
    monkeypatch.setattr(preparation, "EVMAPY", platform.configuration)
    monkeypatch.setattr(native, "STATUS", platform.status_path)
    return install_stock_processes(monkeypatch)
