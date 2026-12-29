"""Preserve native frontend observation contracts."""

import io
import json
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from PIL import Image

from batocera_gow.runtime.diagnostics.frontend import identity as frontend_identity
from batocera_gow.runtime.diagnostics.frontend import menu as frontend_menu
from batocera_gow.runtime.diagnostics.frontend import native_observation
from batocera_gow.runtime.input.processes import process_identity
from tests.unit.runtime.diagnostics.frontend.process_fixtures import (
    OwnedFrontend,
    owned_root_command,
)


def test_normal_observer_records_failure_without_accepting_process_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stock-style ready flag/title is insufficient without an owned real frontend."""
    producer = tmp_path / "producer.json"
    producer.write_text('{"width":64,"height":32,"refresh":120}\n')
    status = tmp_path / "input.json"
    status.write_text(
        json.dumps(
            {
                "ready": True,
                "display_backend": "stock-labwc",
                "route": "stock-final-keyboard-to-LabWC-libinput",
                "parent_keyboard_route": "native-parent-seat-to-LabWC-wayland",
                "parent_pointer_route": "native-parent-seat-to-LabWC-wayland",
                "sources": [
                    {
                        "role": "final",
                        "name": "batocera hotkeys",
                        "source_pid": os.getpid(),
                    }
                ],
                "compositor_pid": os.getpid(),
                "input_fds": [42],
            }
        )
    )
    subprocess.run(  # noqa: S603 - root ownership only for these two fixture files.
        owned_root_command("chown", "0:0", str(producer), str(status)),
        check=True,
        timeout=5,
    )
    ready = tmp_path / "ready"
    ready.touch()
    results = tmp_path / "results"
    results.mkdir()
    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(producer))
    monkeypatch.setattr(frontend_identity, "FRONTEND_READY", ready)
    monkeypatch.setattr(frontend_identity, "INPUT_STATUS", status)

    def tool(
        args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str]:
        assert args[0] == "/usr/bin/wlrctl"
        return subprocess.CompletedProcess(args, 0, "emulationstation: Batocera\n", "")

    monkeypatch.setattr(subprocess, "run", tool)
    assert native_observation.observe_frontend(results, timeout=5) == 1
    report = json.loads((results / "frontend-probe.json").read_text())
    assert report["status"] == "failed"
    assert report["errors"] == [
        "Expected exactly one live owned native frontend executable"
    ]
    assert report["captures"] == []
    assert not list(results.glob("*.png"))


@pytest.mark.parametrize(
    "case",
    [
        ("late-client", "FileNotFoundError", True, True),
        (
            "stale-compositor",
            "Native input/compositor start or app identity differs",
            False,
            False,
        ),
        (
            "stale-final",
            "Native input/compositor start or app identity differs",
            False,
            False,
        ),
        (
            "wrong-account",
            "Native input/compositor start or app identity differs",
            False,
            False,
        ),
        (
            "ready-withdrawn",
            "Native frontend/input identity changed during capture",
            True,
            False,
        ),
    ],
)
def test_owned_frontend_amid_inaccessible_processes_keeps_late_failure_nonpassing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owned_frontend: OwnedFrontend,
    case: tuple[str, str, bool, bool],
) -> None:
    """Identify an owned candidate, retaining a later consumer-startup failure."""
    fault, error, captured, admitted = case
    app_pid = owned_frontend.pid
    producer = tmp_path / "producer.json"
    producer.write_text('{"width":64,"height":32,"refresh":120}\n')
    status = tmp_path / "input.json"
    start = process_identity(os.getpid())[1]
    status.write_text(
        json.dumps(
            {
                "ready": True,
                "display_backend": "stock-labwc",
                "route": "stock-final-keyboard-to-LabWC-libinput",
                "parent_keyboard_route": "native-parent-seat-to-LabWC-wayland",
                "parent_pointer_route": "native-parent-seat-to-LabWC-wayland",
                "sources": [
                    {
                        "role": "final",
                        "name": "batocera hotkeys",
                        "source_pid": os.getpid(),
                    }
                ],
                "compositor_pid": os.getpid(),
                "compositor_start": start + int(fault == "stale-compositor"),
                "final_source_start": start + int(fault == "stale-final"),
                "app_uid": os.getuid() + int(fault == "wrong-account"),
                "app_gid": os.getgid(),
                "input_fds": [42],
            }
        )
    )
    subprocess.run(  # noqa: S603 - only these owned immutable fixture observations.
        owned_root_command("chown", "0:0", str(producer), str(status)),
        check=True,
        timeout=5,
    )
    ready = tmp_path / "ready"
    ready.touch()
    results = tmp_path / "results"
    results.mkdir()
    pixels = io.BytesIO()
    Image.new("RGB", (64, 32), "blue").save(pixels, format="PNG")
    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(producer))
    monkeypatch.setattr(frontend_identity, "FRONTEND_READY", ready)
    monkeypatch.setattr(frontend_identity, "INPUT_STATUS", status)

    def tool(
        args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        if args[0] == "/usr/bin/wlrctl":
            return subprocess.CompletedProcess(
                args, 0, "emulationstation: Batocera\n", ""
            )
        if args[0] == "/usr/bin/wlr-randr":
            return subprocess.CompletedProcess(
                args,
                0,
                json.dumps(
                    [
                        {
                            "name": "WL-1",
                            "enabled": True,
                            "modes": [
                                {
                                    "current": True,
                                    "width": 64,
                                    "height": 32,
                                    "refresh": 0,
                                }
                            ],
                        }
                    ]
                ),
                "",
            )
        assert args[0] == "/usr/bin/grim"
        if fault == "ready-withdrawn":
            ready.unlink()
        return subprocess.CompletedProcess(args, 0, pixels.getvalue(), b"")

    def unavailable(
        command: Sequence[str], **_options: object
    ) -> subprocess.Popen[bytes]:
        assert command[0] == "/usr/bin/retroarch"
        message = "owned fixture client unavailable"
        raise FileNotFoundError(message)

    monkeypatch.setattr(frontend_menu, "launch_process", unavailable)
    monkeypatch.setattr(subprocess, "run", tool)
    assert native_observation.observe_frontend(results, timeout=5) == 1
    report = json.loads((results / "frontend-probe.json").read_text())
    assert report["status"] == "failed"
    assert report["errors"] == [error]
    assert len(report["captures"]) == int(admitted)
    if admitted:
        assert report["frontend"]["pid"] == app_pid
        assert report["frontend"]["capability_free"] is True
    else:
        assert "frontend" not in report
    capture = results / "frontend-ready.png"
    assert capture.exists() is captured
    if captured:
        assert capture.read_bytes() == pixels.getvalue()
