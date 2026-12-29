"""Test legacy menu."""

import os
import struct
import sys
from pathlib import (
    Path,
)
from types import (
    ModuleType,
    SimpleNamespace,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
    object_record,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)
from batocera_gow.runtime.stock_contract import (
    StockContract,
)

from .global_patches import patch_original_global


@pytest.mark.parametrize(
    ("fault", "frames", "gap"),
    [
        ("none", None, 0.1),
        ("none", 0, 1 / 60),
        ("none", 11, 0.2),
        ("duplicate", None, 0.1),
        ("missing-release", None, 0.1),
        ("held", None, 0.1),
        ("revoked", None, 0.1),
        ("too-long", 120, 0.0),
        ("exit", 120, 0.0),
    ],
)
def test_legacy_mrboom_menu_observes_ordinary_pad_final_events(  # noqa: C901, PLR0915 - keep source, permission and final-key assertions at the same input seam.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    frames: int | None,
    gap: float,
) -> None:
    """Prove source frames, the selected delay and independent final-key checks."""
    reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    packet = struct.Struct("llHHi")
    emitted: list[tuple[int, int, int]] = []
    syncs: list[tuple[float, int]] = []
    now = 0.0

    def sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    patch_original_global(
        monkeypatch=monkeypatch,
        name="time",
        value=SimpleNamespace(monotonic=lambda: now, sleep=sleep),
    )
    guide = 316
    menu = 315 if fault == "exit" else 304

    class Pad:
        """Translate only the independently specified ordinary Guide/menu pair."""

        fd = writer

        def write(self, event_type: int, code: int, value: int) -> None:
            emitted.append((event_type, code, value))
            if code != menu or (not value and fault == "revoked"):
                return
            if not value and fault == "missing-release":
                return
            for key in (42, 59):
                os.write(writer, packet.pack(0, 0, 1, key, value))
            if value and fault == "duplicate":
                os.write(writer, packet.pack(0, 0, 1, 59, value))

        def syn(self) -> None:
            """The independent stream is complete at each synthetic frame."""
            syncs.append((now, len(emitted)))

        def close(self) -> None:
            """The test owns both descriptors outside this borrowed pad."""

    probe = diagnostic_probe.EmulatorProbe(
        tmp_path, case="mrboom-mrboom", mrboom_display="x11"
    )
    monkeypatch.setattr(type(probe.case), "executable", sys.executable)
    pid = os.getpid()
    probe.emulator_identity = ProcessIdentity(pid, process_stat(pid)[1])
    probe.emulator_fd = os.pidfd_open(pid)
    main = tmp_path / "retroarch.cfg"
    main.write_text('video_refresh_rate = "120"\n')
    command = [sys.executable, "--config", str(main)]
    if frames is not None:
        append = tmp_path / "append.cfg"
        append.write_text(f'input_hotkey_block_delay = "{frames}"\n')
        command.extend(["--appendconfig", str(append)])
    patch_original_global(
        monkeypatch=monkeypatch, name="command_line", value=lambda _pid: command
    )
    probe.final_event_fd = reader
    probe.final_identity = (os.getpid(), 7, "input7", "/owned/event7", 123)
    module = ModuleType("evdev")
    codes = ModuleType("ecodes")
    codes.__dict__.update(EV_KEY=1, KEY_LEFTSHIFT=42, KEY_F1=59)
    module.__dict__["ecodes"] = codes
    probe.integrity.evdev = module
    monkeypatch.setattr(probe, "evdev", module, raising=False)
    action = "exit" if fault == "exit" else "menu"
    context = {"name": "retroarch", "keys": {action: ["KEY_LEFTSHIFT", "KEY_F1"]}}

    def permission() -> None:
        if fault == "revoked" and syncs:
            msg = "permission revoked after Guide-only SYN"
            raise InterruptedError(msg)

    monkeypatch.setattr(probe, "permission", permission)
    monkeypatch.setattr(probe.input_route, "stock_context", lambda: context)
    monkeypatch.setattr(StockContract, "hotkey_context", lambda *_args: context)
    monkeypatch.setattr(probe.input_route, "pin_final", lambda _ready: 123)
    monkeypatch.setattr(probe.input_route, "legacy_final_reader", lambda: reader)
    monkeypatch.setattr(
        probe.input_route, "input_status", lambda: {"final": {"source_pid": 7}}
    )
    probe.pad = Pad()
    probe.definition = {
        "name": "owned test pad",
        "guide_code": guide,
        "start_code": 315,
        "buttons": [304, guide, 315],
        "axes": [],
        "hat": [],
        "expected_sdl_counts": [0, 0, 3],
        "bus": 3,
        "vendor": 1,
        "product": 2,
        "version": 1,
    }
    patch_original_global(
        monkeypatch=monkeypatch,
        name="read_ioctl_bits",
        value=lambda **_kwargs: [59] if fault == "held" and emitted else [],
    )
    try:
        if fault in ("none", "exit"):
            if action == "menu":
                assert probe.chords.menu() is True
                receipts = probe.result["menu_chords"]
                assert isinstance(receipts, list)
                receipt = object_record(receipts[0])
            else:
                receipt = probe.chords.stock_chord(action)
            assert receipt["events"] == [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
            assert receipt["shortcut_api_used"] is False
            assert emitted[:2] == [(1, guide, 1), (1, menu, 1)]
            assert receipt["neutral"] is True
            if action == "menu":
                assert syncs[0] == (0.0, 1)
                assert syncs[1][0] == pytest.approx(gap)
                assert syncs[1][1] == 2
            else:
                assert syncs[0] == (0.0, 2)
        elif fault == "too-long":
            with pytest.raises(ProbeError, match="hotkey delay exceeds"):
                probe.chords.menu()
            assert emitted == []
            return
        elif fault == "revoked":
            with pytest.raises(InterruptedError, match="revoked after Guide"):
                probe.chords.menu()
            assert syncs[0] == (0.0, 1)
            assert (1, menu, 1) not in emitted
        else:
            with pytest.raises(ProbeError):
                probe.chords.menu()
        assert (1, guide, 0) in emitted
        assert (1, menu, 0) in emitted
    finally:
        os.close(probe.emulator_fd)
        os.close(reader)
        os.close(writer)
