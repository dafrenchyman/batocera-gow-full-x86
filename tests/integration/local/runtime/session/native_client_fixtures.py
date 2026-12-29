"""Model only native producer ownership and private output tooling."""

import json
import os
import shlex
import sys
from functools import partial
from pathlib import Path

import pytest

from batocera_gow.runtime.display.producer import ProducerMode, load_producer_mode
from batocera_gow.runtime.display.resolution_adapter import ResolutionAdapter
from batocera_gow.runtime.session import native_client as runtime


@pytest.fixture
def native_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pytestconfig: pytest.Config
) -> dict[str, str]:
    """Model only input confinement and root ownership, not backend or child I/O."""
    (tmp_path / "home/userdata/system").mkdir(parents=True)
    (tmp_path / "home/userdata/system/batocera.conf").write_text(
        "# initialized private profile\n", encoding="utf-8"
    )
    modes: list[dict[str, object]] = [
        {"width": 1280, "height": 720, "refresh": 0, "current": True}
    ]
    output: dict[str, object] = {
        "name": "inner-discovered",
        "enabled": True,
        "modes": modes,
        "adaptive_sync": True,
        "transform": "normal",
        "scale": 1,
        "position": {"x": 0, "y": 0},
    }
    (tmp_path / "state.json").write_text(json.dumps([output]), encoding="utf-8")
    modes[0].update(width=1920, height=1080)
    (tmp_path / "next-state.json").write_text(json.dumps([output]), encoding="utf-8")
    producer = tmp_path / "producer.json"
    producer.write_text('{"width":1920,"height":1080,"refresh":120}', encoding="utf-8")
    producer.chmod(0o600)
    backend = tmp_path / "wlr-randr"
    fixture = (
        pytestconfig.rootpath
        / "tests/unit/runtime/display/resolution_backend_fixture.py"
    )
    backend.write_text(
        f"#!/bin/sh\nexec {shlex.quote(sys.executable)} "
        f'{shlex.quote(str(fixture))} "$@"\n',
        encoding="utf-8",
    )
    backend.chmod(0o700)
    real_load = load_producer_mode
    real_stat = os.fstat

    def load_owned_mode(path: Path) -> ProducerMode:
        def root_stat(descriptor: int) -> os.stat_result:
            info = list(real_stat(descriptor))
            info[4] = 0
            return os.stat_result(info)

        with monkeypatch.context() as ownership:
            ownership.setattr(os, "fstat", root_stat)
            return real_load(path)

    original_open = os.open

    def no_startup_capability_exercise(
        path: str | bytes | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        if os.fspath(path) in ("/dev/uinput", b"/dev/uinput"):
            message = "Ordinary native startup attempted a raw-input capability test"
            raise AssertionError(message)
        return original_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", no_startup_capability_exercise)
    monkeypatch.setattr(runtime, "load_producer_mode", load_owned_mode)
    monkeypatch.setattr(runtime, "HOME", tmp_path / "home")
    monkeypatch.setattr(
        runtime, "ResolutionAdapter", partial(ResolutionAdapter, backend=backend)
    )
    environment = dict(
        os.environ,
        WAYLAND_DISPLAY="owned-inner",
        TEST_RESOLUTION_BACKEND=str(tmp_path),
        GOW_SESSION_MODE_FILE=str(producer),
        GOW_RESOLUTION_RECEIPT_DIR=str(tmp_path / "receipts"),
        GAMESCOPE_WIDTH="640",
        GAMESCOPE_HEIGHT="480",
        GAMESCOPE_REFRESH="30",
    )
    environment.pop("WAYLAND_SOCKET", None)
    return environment
