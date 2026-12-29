"""Exercise probe decisions with owned files, sockets and display transcripts.

Injected event transcripts do not qualify stock evmapy, X11 or native devices.
"""

import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import ClassVar

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    context as context_commands,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
    legacy_source,
    native_pointer,
    pointer,
    polling,
    preparation,
    x11_receiver,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    probe as probe_owner,
)


class Clock:
    """Advance polling deadlines without waiting on a native display."""

    def __init__(self) -> None:
        """Start the fixture clock at zero seconds."""
        self.seconds: float = 0.0

    def now(self) -> float:
        """Return monotonic fixture seconds."""
        return self.seconds

    def sleep(self, seconds: float) -> None:
        """Advance the deadline by the requested interval."""
        self.seconds += seconds


class TranscriptReceiver(x11_receiver.Receiver):
    """Supply external display observations to the real polling and case rules."""

    # Base initialization opens libX11 and a real display; transcripts own neither.
    def __init__(self) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Keep event batches separate from held-state observations."""
        self.pending: list[evidence.Event] = []
        self.held_names: list[str] = []
        self.unknown: int = 0
        self.origin: float = 0.0
        self.has_focus: bool = True
        self.closed: bool = False
        self.query_failure: bool = False

    def read(self) -> list[evidence.Event]:
        """Drain the current external display batch exactly once."""
        result, self.pending = self.pending, []
        return result

    def held(self) -> list[str]:
        """Return an independent display keymap sample or its I/O failure."""
        if self.query_failure:
            message = "display keymap unavailable"
            raise OSError(message)
        return self.held_names

    def focused(self) -> bool:
        """Report the external display's current focus decision."""
        return self.has_focus

    def reset_pointer(self) -> None:
        """Discard pending observations as an owned pointer reset would."""
        self.pending.clear()

    def close(self) -> None:
        """Record release of this external display handle."""
        self.closed = True


class TranscriptPad:
    """Record uinput frames and deliver independently specified display batches."""

    def __init__(self, receiver: TranscriptReceiver) -> None:
        """Borrow the transcript receiver without taking ownership."""
        self.fd: int = -1
        self.receiver: TranscriptReceiver = receiver
        self.frames: list[list[tuple[int, int, int]]] = []
        self.frame: list[tuple[int, int, int]] = []
        self.presses: list[evidence.Event] = []
        self.releases: list[evidence.Event] = []
        self.held: list[str] = []
        self.after_release: list[str] = []
        self.closed: bool = False
        self.fail_close: bool = False

    def write(self, event_type: int, code: int, value: int) -> None:
        """Retain the exact ordered events submitted to the device boundary."""
        self.frame.append((event_type, code, value))

    def syn(self) -> None:
        """Commit one frame and expose its configured external observations."""
        self.frames.append(self.frame)
        pressed = self.frame[-1][2] == 1
        self.frame = []
        self.receiver.pending.extend(self.presses if pressed else self.releases)
        self.receiver.held_names = self.held if pressed else self.after_release

    def close(self) -> None:
        """Record device destruction, optionally reporting a boundary failure."""
        self.closed = True
        if self.fail_close:
            message = "owned pad close failed"
            raise OSError(message)


class FixtureCodes:
    """Independent Linux event values exposed by the synthetic evdev boundary."""

    EV_KEY: ClassVar[int] = 1
    BTN_MODE: ClassVar[int] = 316
    BTN_START: ClassVar[int] = 315
    BTN_SOUTH: ClassVar[int] = 304
    BTN_EAST: ClassVar[int] = 305
    BTN_NORTH: ClassVar[int] = 307
    BTN_LEFT: ClassVar[int] = 272
    BTN_MOUSE: ClassVar[int] = 272
    KEY_LEFTCTRL: ClassVar[int] = 29
    KEY_F9: ClassVar[int] = 67
    KEY_F12: ClassVar[int] = 88


class FixtureEvdev(ModuleType):
    """Expose only the event codes these nonnative probe cases consume."""

    def __init__(self) -> None:
        """Provide the stock-style module attribute without an untyped import."""
        super().__init__("fixture_evdev")
        self.ecodes: FixtureCodes = FixtureCodes()


@pytest.fixture
def receiver_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[probe_owner.Probe, TranscriptReceiver, TranscriptPad]:
    """Assemble real probe rules with controlled display, input and clock I/O.

    Returns:
        The probe and independently configured device/display transcript handles.
    """
    clock = Clock()
    monkeypatch.setattr(time, "monotonic", clock.now)
    monkeypatch.setattr(time, "sleep", clock.sleep)
    monkeypatch.setattr(probe_owner, "input_permitted", lambda: None)
    monkeypatch.setattr(x11_receiver, "input_permitted", lambda: None)
    monkeypatch.setattr(polling, "input_permitted", lambda: None)
    monkeypatch.setattr(preparation, "input_permitted", lambda: None)
    monkeypatch.setattr(native_pointer, "input_permitted", lambda: None)
    monkeypatch.setattr(pointer, "input_permitted", lambda: None)
    monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    module = FixtureEvdev()
    probe = probe_owner.Probe()
    receiver = TranscriptReceiver()
    pad = TranscriptPad(receiver)
    probe.receiver, probe.pad, probe.evdev = receiver, pad, module
    return probe, receiver, pad


def configure_chord(pad: TranscriptPad) -> None:
    """Supply one known Ctrl/F12 display trace across the X11 timestamp wrap."""
    pad.presses = [
        {"at_us": 0, "server_time_ms": 4294967199, "kind": "motion", "x": 0, "y": 0},
        {
            "at_us": 0,
            "kind": "key",
            "key": "Control_L",
            "action": "press",
            "server_time_ms": 4294967200,
        },
        {
            "at_us": 0,
            "kind": "key",
            "key": "F12",
            "action": "press",
            "server_time_ms": 4294967201,
        },
    ]
    pad.releases = [
        {
            "at_us": 250000,
            "kind": "key",
            "key": "Control_L",
            "action": "release",
            "server_time_ms": 154,
        },
        {
            "at_us": 250000,
            "kind": "key",
            "key": "F12",
            "action": "release",
            "server_time_ms": 155,
        },
    ]
    pad.held = ["Control_L", "F12"]


@pytest.fixture
def scratch_probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> probe_owner.Probe:
    """Prepare only owned filesystem locations, without stock setup or imports."""
    runtime = tmp_path / "evmapy"
    runtime.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(legacy_source, "EVMAPY", runtime)
    monkeypatch.setattr(context_commands, "CONTEXT", tmp_path / "context.json")
    probe = probe_owner.Probe()
    probe.work = work
    probe.evdev = FixtureEvdev()
    probe.work_identity = evidence.file_identity(work)
    return probe


@pytest.fixture
def owned_child() -> Iterator[subprocess.Popen[bytes]]:
    """Own a local sleeping child and reap it even if the test fails."""
    child = subprocess.Popen(  # noqa: S603 - Current interpreter and fixed local program.
        [sys.executable, "-I", str(Path(__file__).parents[3] / "processes/sleeper.py")],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        yield child
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=3)


@pytest.fixture
def stock_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Redirect only stock configuration reads to independent disposable files.

    Returns:
        Action and shortcut-mapping files consumed by real configuration rules.
    """
    actions = tmp_path / "hotkeys.keys"
    actions.write_text(
        json.dumps(
            {
                "actions_player1": [
                    {
                        "trigger": ["hotkey", "start"],
                        "type": "key",
                        "target": "KEY_EXIT",
                        "description": "private fixture description",
                    },
                    {"trigger": ["hotkey", "b"], "type": "key", "target": "KEY_MENU"},
                    {"trigger": ["hotkey", "y"], "type": "key", "target": "KEY_SAVE"},
                    {"trigger": ["hotkey", "a"], "type": "key", "target": "KEY_OTHER"},
                ],
            },
        ),
        encoding="utf-8",
    )
    mappings = tmp_path / "default_mapping.conf"
    mappings.write_text(
        '{"KEY_EXIT":"exit","KEY_MENU":"menu","KEY_SAVE":"save_state"}',
        encoding="utf-8",
    )
    redirects = {
        Path("/usr/share/evmapy/hotkeys.keys"): actions,
        Path("/etc/hotkeygen/default_mapping.conf"): mappings,
    }
    original_read = Path.read_text

    def read_stock(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        return original_read(
            redirects.get(path, path), encoding=encoding, errors=errors
        )

    monkeypatch.setattr(Path, "read_text", read_stock)
    return actions, mappings


class SourceOwnedPad:
    """Expose the real creator FD lifetime independently of its source child's wait."""

    def __init__(self, path: Path, child: subprocess.Popen[bytes]) -> None:
        """Allocate a creator descriptor tied to the borrowed source process."""
        self.fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        self.child, self.closed = child, False

    def write(self, event_type: int, code: int, value: int) -> None:
        """Write one event to the owned creator descriptor."""
        os.write(self.fd, json.dumps([event_type, code, value]).encode())

    def syn(self) -> None:
        """Flush the owned creator's pending event bytes."""
        os.fsync(self.fd)

    def close(self) -> None:
        """Close the creator only after its source child has been reaped."""
        if self.closed:
            return
        try:
            if self.child.poll() is None:
                message = "pad creator closed before source wait"
                raise evidence.ProbeError(message)
        finally:
            os.close(self.fd)
            self.closed = True
