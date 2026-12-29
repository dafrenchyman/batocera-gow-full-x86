"""Preserve stock hotkey generation, hotplug and original error boundaries."""

import json
import os
import runpy
import select
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.input import legacy_hotkeys as runtime

STOCK_ACTION_NAME = "_Daemon__handle_actions"


@pytest.mark.parametrize("failure", ["", "remove", "unrelated"])
def test_hotkeys_ignore_only_disappeared_add_nodes_and_continue_processing(
    failure: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Skip a vanished forwarded node, not another action or missing dependency."""
    vanished = tmp_path / "vanished-event"
    present = tmp_path / "present-event"
    present.write_text("consumer-visible mapping", encoding="utf-8")
    unrelated = tmp_path / "missing-context"
    processed: list[str] = []

    class Device:
        def __init__(self, path: Path) -> None:
            self.device_node: str = str(path)

    class ExternalDaemon:
        def __init__(self, *, permanent: bool) -> None:
            assert permanent
            self.input_devices: dict[str, runtime.StockEventDevice] = {}
            self.input_devices_by_fd: dict[int, runtime.StockEventDevice] = {}
            self.mappings_by_fd: dict[int, dict[int, str]] = {}
            self.poll = select.poll()

        def handle_actions(
            self, action: str, device: runtime.StockInputDevice
        ) -> object:
            del self, action
            path = unrelated if failure == "unrelated" else Path(device.device_node)
            contents = path.read_text(encoding="utf-8")
            processed.append(contents)
            return contents

        def run(self) -> None:
            handler = getattr(self, STOCK_ACTION_NAME)
            handler("remove" if failure == "remove" else "add", Device(vanished))
            handler("add", Device(present))

    setattr(ExternalDaemon, STOCK_ACTION_NAME, ExternalDaemon.handle_actions)

    def external_program(path: str) -> dict[str, object]:
        assert path == "/fixture/hotkeygen"
        return {"Daemon": ExternalDaemon}

    monkeypatch.setattr(shutil, "which", lambda _name: "/fixture/hotkeygen")
    monkeypatch.setattr(runpy, "run_path", external_program)
    if failure:
        with pytest.raises(FileNotFoundError) as error:
            runtime.run_hotkeys()
        assert error.value.filename == str(
            unrelated if failure == "unrelated" else vanished
        )
        assert processed == []
        assert capsys.readouterr().out == ""
    else:
        runtime.run_hotkeys()
        assert processed == ["consumer-visible mapping"]
        assert (
            capsys.readouterr().out
            == f"gow-full-x86: ignoring unmounted input node {vanished}\n"
        )


@pytest.mark.parametrize(
    ("fault", "exception", "chords"),
    [
        ("none", "", 2),
        ("replacement", "", 3),
        ("ioctl-error", "PermissionError", 0),
        ("mapping-error", "KeyError", 0),
        ("context-error", "KeyError", 0),
        ("remove-error", "KeyError", 1),
        ("unregister-error", "KeyError", 1),
    ],
)
def test_legacy_hotkeys_preserve_forwarding_across_duplicate_add_and_hotplug(
    tmp_path: Path, fault: str, exception: str, chords: int
) -> None:
    """Observe output and required child lifetime, including unrelated failures."""
    reader, writer = os.pipe2(os.O_CLOEXEC)
    try:
        result = subprocess.run(  # noqa: S603 - fixed owned Python fixture and pipe.
            [
                sys.executable,
                "-m",
                "tests.integration.local.runtime.input.executable_fixtures.legacy_hotkeys",
                str(tmp_path),
                fault,
                str(writer),
            ],
            pass_fds=(writer,),
            capture_output=True,
            timeout=5,
            check=False,
        )
        os.close(writer)
        writer = -1
        forwarded = os.read(reader, 4096)
        assert forwarded == b"SPACE:press\nSPACE:release\n" * chords
        assert result.stderr == b""
        if exception:
            assert result.returncode == 23
            failure = json.loads(result.stdout)
            assert failure["exception_class"] == exception
            assert failure["error"]
        else:
            assert result.returncode == 0
            assert result.stdout == b""
    finally:
        os.close(reader)
        if writer >= 0:
            os.close(writer)
