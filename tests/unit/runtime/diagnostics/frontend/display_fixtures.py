"""Assemble frontend lifecycle fixtures and display-only substitutions."""

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from PIL import Image

from batocera_gow.runtime.diagnostics.frontend import identity as frontend_identity
from batocera_gow.runtime.diagnostics.frontend import menu as frontend_menu
from batocera_gow.runtime.diagnostics.frontend import native_capture
from batocera_gow.runtime.diagnostics.system.resolution import (
    collection as resolution_contract,
)
from batocera_gow.runtime.display.session_timing import (
    TimingInspection,
    inspect_retroarch_timing,
)
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_identity
from batocera_gow.runtime.selection import ImageSelection
from tests.unit.runtime.diagnostics.frontend.lifecycle_fixtures import FrontendLifecycle
from tests.unit.runtime.diagnostics.frontend.process_fixtures import (
    OwnedFrontend,
    owned_root_command,
)


def adapt_menu_display(
    lifecycle: FrontendLifecycle, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Model external X11 focus while retaining real borrowed process lifetimes."""

    class Display:
        """Model only the external display for lifecycle tests; Xvfb checks Xlib."""

        def __init__(self, *, native_compositor: OwnedProcess) -> None:
            self.compositor = native_compositor

        def menu_window(self, process: OwnedProcess) -> dict[str, object] | None:
            """Keep real borrowed process lifetime checks around modeled focus."""
            if (
                not self.compositor.valid()
                or not process.valid()
                or lifecycle.fault == "x11-window-absent"
            ):
                return None
            return {
                "window": 701,
                "pid": process.pid,
                "start": process.start,
                "active": True,
                "listener": None,
            }

        def close(self) -> None:
            """Assert the borrowed compositor remains owned by the producer."""
            assert self.compositor.valid()

    monkeypatch.setattr(frontend_menu, "Desktop", Display)


def adapt_frontend_lifecycle(
    lifecycle: FrontendLifecycle, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Adapt external executable/config boundaries without replacing observations."""
    real_run = subprocess.run
    real_resolve = Path.resolve
    real_confined = frontend_identity.confined_process

    def executable(path: Path, *, strict: bool = False) -> Path:
        if path == Path("/usr/bin/retroarch"):
            return real_resolve(Path(sys.executable), strict=strict)
        return real_resolve(path, strict=strict)

    def consumer_identity(
        pid: int, *, uid: int, gid: int, ancestor: int
    ) -> dict[str, object]:
        if any(child.pid == pid for child in lifecycle.children):
            # These ordinary host children exercise cleanup, not native confinement.
            parent, born = process_identity(pid)
            return {"pid": pid, "parent": parent, "start": born}
        return real_confined(pid, uid=uid, gid=gid, ancestor=ancestor)

    def tool(
        args: Sequence[str], **options: object
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        if args[0] == shutil.which("sudo"):
            return real_run(args, check=True, timeout=5)
        return lifecycle.run_tool(args, **options)

    config = lifecycle.directory / "timing.cfg"
    config.write_text('video_refresh_rate = "120"\n')

    def inspect(
        *,
        argv: Sequence[str],
        producer_refresh: int,
        generated_config: Path,
        resolved_configfile: str,
        cwd: Path,
    ) -> TimingInspection:
        return inspect_retroarch_timing(
            argv=[
                str(config) if value == resolved_configfile else value for value in argv
            ],
            producer_refresh=producer_refresh,
            generated_config=generated_config,
            resolved_configfile=str(config),
            cwd=cwd,
        )

    adapt_menu_display(lifecycle, monkeypatch)
    monkeypatch.setattr(Path, "resolve", executable)
    monkeypatch.setattr(frontend_identity, "confined_process", consumer_identity)
    monkeypatch.setattr(frontend_menu, "publish_bytes", lifecycle.publish)
    monkeypatch.setattr(native_capture, "publish_bytes", lifecycle.publish)
    monkeypatch.setattr(frontend_menu, "inspect_retroarch_timing", inspect)
    monkeypatch.setattr(subprocess, "run", tool)


@pytest.fixture
def frontend_lifecycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owned_frontend: OwnedFrontend
) -> Iterator[FrontendLifecycle]:
    """Use real proc/flag/status/pidfd checks at the public observer boundary."""
    lifecycle = FrontendLifecycle(tmp_path)
    lifecycle.app_pid = owned_frontend.pid
    lifecycle.frontend = owned_frontend
    producer = tmp_path / "producer.json"
    producer.write_text('{"width":64,"height":32,"refresh":120}\n')
    start = process_identity(os.getpid())[1]
    lifecycle.status.write_text(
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
                "compositor_start": start,
                "final_source_start": start,
                "app_uid": os.getuid(),
                "app_gid": os.getgid(),
                "input_fds": [42],
            }
        )
    )
    lifecycle.lease.write_text(json.dumps({"expires": time.monotonic() + 30}))
    subprocess.run(  # noqa: S603 - ownership only for the three fixed fixture files.
        owned_root_command(
            "chown", "0:0", str(producer), str(lifecycle.status), str(lifecycle.lease)
        ),
        check=True,
        timeout=5,
    )
    lifecycle.ready.touch()
    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(producer))
    monkeypatch.delenv("GOW_INTEGRATION_CASE", raising=False)
    monkeypatch.delenv("GOW_NATIVE_KEYBOARD", raising=False)
    monkeypatch.setenv("GOW_NATIVE_LEASE", str(lifecycle.lease))
    monkeypatch.setattr(frontend_identity, "FRONTEND_READY", lifecycle.ready)
    monkeypatch.setattr(frontend_identity, "INPUT_STATUS", lifecycle.status)
    monkeypatch.setattr(frontend_menu, "launch_process", lifecycle.launch)
    adapt_frontend_lifecycle(lifecycle, monkeypatch)
    try:
        yield lifecycle
    finally:
        lifecycle.close()


def stage_frontend_resolution(
    lifecycle: FrontendLifecycle, monkeypatch: pytest.MonkeyPatch
) -> bytes:
    """Gate fixture pixels on preparation without simulating stock mode operations."""
    directory = lifecycle.directory
    loading = directory / "fixture-frontend.png"
    Image.new("RGB", (64, 32), "red").save(loading, format="PNG")
    (directory / "fixture-prepared.png").write_bytes(lifecycle.pixels.getvalue())

    def prepare(
        *, selection: ImageSelection, directory: Path, deadline: float
    ) -> dict[str, object]:
        assert selection.release == "44"
        assert directory == lifecycle.directory
        assert time.monotonic() < deadline
        assert lifecycle.frontend is not None
        if lifecycle.fault != "returned-only":
            lifecycle.frontend.finish_preparing()
        lifecycle.withdraw("prepare")
        if lifecycle.fault == "prepare-deadline":
            monotonic = time.monotonic
            elapsed = deadline - monotonic()
            monkeypatch.setattr(time, "monotonic", lambda: monotonic() + elapsed)
        return {"status": "passed"}

    monkeypatch.setattr(resolution_contract, "collect_resolution_contract", prepare)
    return loading.read_bytes()
