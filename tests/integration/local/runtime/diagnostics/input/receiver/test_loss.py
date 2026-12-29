"""Exercise actual fixed-root producer loss and complete context restoration."""

import json
import os
from pathlib import Path

import pytest

import batocera_gow.runtime.input.gamepad as input_gamepad
from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
    native,
)
from batocera_gow.runtime.input.process_pins import process_stat
from tests.integration.local.runtime.diagnostics.input.receiver.loss_fixtures import (
    assert_loss_captures,
    assert_loss_cleanup,
    assert_loss_sequence,
    configure_loss_probe,
)
from tests.integration.local.runtime.diagnostics.input.transport.platform import (
    Platform,
)
from tests.integration.local.runtime.diagnostics.input.transport.stock_fixtures import (
    NativeEvdev,
    install_loss_environment,
)


def test_native_fixed_root_producer_loss_recreation_restores_private_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run the real shared loss body, root client, stock commands and capture path."""
    platform = Platform(tmp_path)
    probe = native.NativeProbe()

    try:
        commands = install_loss_environment(platform, monkeypatch, tmp_path)
        work = configure_loss_probe(probe, platform, tmp_path)
        initial_final = evidence.sources(probe.status())[0]
        probe.new_pad()
        assert isinstance(probe.pad, input_gamepad.SessionPad)
        assert probe.source_records[-1]["source_pid"] != os.getpid()
        first_pad = probe.pad_node
        probe.start_evmapy()
        first_source = probe.shortcut_sysname
        probe.context("trial-disconnect", {"exit": ["KEY_LEFTCTRL", "KEY_F12"]})
        row = probe.case(
            name="held_graceful_source_removal_and_recreation",
            expected={"source_removal_mode": "graceful_SIGTERM"},
            function=probe.loss_and_recreation,
        )
        assert row is not None
        assert_loss_sequence(row)
        assert probe.pad_node != first_pad
        assert probe.shortcut_sysname != first_source
        assert probe.evmapy is None
        assert [item["marker"] for item in probe.context_barriers] == ["F9", "F10"]
        assert evidence.sources(probe.status())[0] == initial_final
        assert platform.final.poll() is None
        assert platform.final_start == process_stat(platform.final.pid)[1]
        assert_loss_captures(probe, row, tmp_path)
        probe.close()
        assert_loss_cleanup(platform, probe, work)
        assert [command[0] for command in commands].count("/usr/bin/hotkeygen") == 3
        assert os.environ["DISPLAY"] == ":1"
        assert os.environ["WAYLAND_DISPLAY"] == "wayland-1"
        assert "XAUTHORITY" not in os.environ
    finally:
        try:
            probe.close()
        finally:
            platform.close()
    assert not platform.thread.is_alive()
    assert not platform.errors


@pytest.mark.parametrize("saved", [None, False, True])
@pytest.mark.parametrize("empty", [False, True])
def test_native_context_cleanup_preserves_the_complete_live_baseline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    saved: bool | None,
    empty: bool,
) -> None:
    """Restore common keys through real CLI children and root-observed state."""
    platform = Platform(tmp_path)
    probe = native.NativeProbe()
    keys = {} if empty else {"menu": "KEY_SPACE"}
    monkeypatch.setenv(
        "TRANSPORT_DEFAULT_CONTEXT",
        json.dumps({"name": "es", "keys": keys}),
    )
    monkeypatch.setenv("TRANSPORT_COMMON_CONTEXT", '{"screenshot":"stock-screenshot"}')
    if saved is None:
        platform.context_path.unlink()
    else:
        platform.context_path.write_text(
            json.dumps(
                {
                    "context": {"name": "saved", "keys": keys},
                    "include_common": saved,
                }
            ),
            encoding="utf-8",
        )
    try:
        install_loss_environment(platform, monkeypatch, tmp_path)
        probe.evdev = NativeEvdev()
        probe.receiver = platform.display
        probe.output = tmp_path / "restoration.json"
        initial = platform.state()
        probe.save_initial_context(initial)
        probe.command(
            [
                "/usr/bin/hotkeygen",
                "--disable-common",
                "--new-context",
                "trial",
                '{"exit":["KEY_LEFTCTRL","KEY_F12"]}',
            ]
        )
        probe.remember_context("trial", {"exit": ["KEY_LEFTCTRL", "KEY_F12"]})
        probe.context_changed = True
        probe.close()
        assert probe.publish()
        result = json.loads(probe.output.read_text(encoding="utf-8"))
        assert result["cleanup"] == {"status": "passed", "errors": []}
        assert result["context_restored"]["context"] == initial["context"]
        assert platform.state()["context"] == initial["context"]
        if saved is None:
            assert not platform.context_path.exists()
        else:
            assert (
                json.loads(platform.original_read(platform.context_path))[
                    "include_common"
                ]
                is saved
            )
    finally:
        probe.close()
        platform.close()
