"""Stock shortcut context aliases and owned restoration without input devices."""

import importlib
import json
import os
import signal
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence as receiver_evidence,
)
from batocera_gow.runtime.diagnostics.input.receiver import probe as receiver_probe

pytestmark = pytest.mark.runtime


def test_stock_context_aliases_keep_shortcuts_and_owned_restoration() -> None:
    """Pin the real stock command's aliases, then restore its absent context.

    This uses no input device or hotkey daemon. The stock CLI signals this
    fixture's process only after synchronously writing its real context file.
    """
    context = Path("/var/run/hotkeygen.context")
    pid = Path("/var/run/hotkeygen.pid")
    assert not context.exists()
    assert not context.is_symlink()
    assert not pid.exists()
    assert not pid.is_symlink()
    mappings: dict[str, str | list[str]] = {
        "exit": ["KEY_LEFTCTRL", "KEY_F12"],
        "menu": ["BTN_LEFT"],
        "save_state": "KEY_F9",
        "command": "printf 'fixture\\n'",
    }
    probe = receiver_probe.Probe()
    probe.evdev = importlib.import_module("evdev")
    probe.context_saved = True
    previous_handler = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    written: bytes | None = None
    identity: receiver_evidence.FileIdentity | None = None
    pid_identity: receiver_evidence.FileIdentity | None = None
    try:
        with pid.open("x", encoding="utf-8") as stream:
            stream.write(str(os.getpid()))
        pid_identity = receiver_evidence.file_identity(pid)
        probe.command(
            [
                "/usr/bin/hotkeygen",
                "--disable-common",
                "--new-context",
                "fixture-owned-context",
                json.dumps(mappings),
            ]
        )
        identity = receiver_evidence.file_identity(context)
        written = context.read_bytes()
        saved = json.loads(written)
        assert saved == {
            "name": "fixture-owned-context",
            "keys": {
                "exit": ["KEY_LEFTCTRL", "KEY_F12"],
                "menu": ["BTN_MOUSE"],
                "save_state": "KEY_F9",
                "command": "printf 'fixture\\n'",
            },
        }
        probe.context_changed = True
        probe.remember_context("fixture-owned-context", mappings)
        probe.require_context_ownership()
        assert context.read_bytes() == written
        probe.restore_context()
        assert not context.exists()
        assert not probe.context_changed
    finally:
        if (
            identity is not None
            and context.exists()
            and receiver_evidence.file_identity(context) == identity
            and context.read_bytes() == written
        ):
            context.unlink()
        if (
            pid_identity is not None
            and pid.exists()
            and receiver_evidence.file_identity(pid) == pid_identity
            and pid.read_text(encoding="utf-8") == str(os.getpid())
        ):
            pid.unlink()
        signal.signal(signal.SIGHUP, previous_handler)
