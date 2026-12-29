"""Owned keyboard receipts shared by input locks and diagnostic observers."""

import json
import os
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.frontend import capture as frontend_capture
from batocera_gow.runtime.diagnostics.frontend import cli as frontend_cli
from batocera_gow.runtime.diagnostics.frontend import legacy as frontend_legacy
from batocera_gow.runtime.diagnostics.input.inspection import (
    credentials as inspection_credentials,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    devices as inspection_devices,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    keyboard as inspection_keyboard,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    legacy as inspection_legacy,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    native as inspection_native,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    package as inspection_package,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    processes as inspection_processes,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    publication as inspection_publication,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    shortcut as inspection_shortcut,
)
from batocera_gow.runtime.input import inspection, processes


@pytest.fixture
def keyboard_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict[str, object], dict[str, object]]:
    """Use real files and FDs, replacing only unavailable root ownership metadata."""
    receipt = tmp_path / "keyboard.json"
    lock = tmp_path / "keyboard-inspection.lock"
    selection = tmp_path / "image-selection.json"
    lock.touch(mode=0o600)
    control = tmp_path.stat()
    init: dict[str, object] = {
        "start_time_ticks": 1,
        "pid_namespace_device": 1,
        "pid_namespace_inode": 1,
        "executable_device": 1,
        "executable_inode": 1,
    }
    binding: dict[str, object] = {
        "schema": 1,
        "run_id": "owned-menu-case",
        "image": "sha256:" + "a" * 64,
        "build_id": "b" * 32,
        "container_id": "d" * 64,
        "token": "owned-token",
        "home": [1, 2, 16384, 1000, 1000],
        "control": [control.st_dev, control.st_ino, 16384, 0, 0],
        "init": init,
    }
    request = tmp_path / "keyboard-request.json"
    request.write_text(json.dumps(binding), encoding="utf-8")
    request.chmod(0o600)
    receipt.write_text(
        json.dumps({"schema": 1, "binding": binding, "phase": "absent"}),
        encoding="utf-8",
    )
    receipt.chmod(0o644)
    original_lstat, original_fstat = Path.lstat, os.fstat

    def root_lstat(path: Path) -> os.stat_result:
        info = original_lstat(path)
        if path in receipt.parents:
            fields = list(info)
            fields[0] = info.st_mode & ~0o022
            fields[4] = 0
            return os.stat_result(fields)
        if path in (request, selection):
            fields = list(info)
            fields[4] = fields[5] = 0
            return os.stat_result(fields)
        return info

    def root_fstat(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        identities = {
            (original_lstat(path).st_dev, original_lstat(path).st_ino)
            for path in (receipt, lock, request, tmp_path)
        }
        if (info.st_dev, info.st_ino) in identities:
            fields = list(info)
            fields[4] = 0
            fields[5] = 0
            return os.stat_result(
                fields,
                {"st_mtime_ns": info.st_mtime_ns, "st_ctime_ns": info.st_ctime_ns},
            )
        return info

    def paths(value: str | Path) -> Path:
        return {
            "/run/gow-full-x86-native/keyboard.json": receipt,
            "/run/gow-full-x86-native/keyboard-inspection.lock": lock,
            "/home/retro/.native-control/keyboard-request.json": request,
        }.get(str(value), Path(value))

    for owner in (
        frontend_capture,
        frontend_cli,
        frontend_legacy,
        inspection_credentials,
        inspection_devices,
        inspection_keyboard,
        inspection_legacy,
        inspection_native,
        inspection_package,
        inspection_processes,
        inspection_publication,
        inspection_shortcut,
    ):
        monkeypatch.setattr(owner, "Path", paths)
    monkeypatch.setattr(inspection, "Path", paths)
    monkeypatch.setattr(processes, "Path", paths)
    for owner in (
        frontend_capture,
        frontend_legacy,
        inspection_legacy,
        inspection_native,
        inspection_shortcut,
    ):
        monkeypatch.setattr(owner, "RUNTIME_ROOT", tmp_path)
    monkeypatch.setattr(processes, "RUNTIME_ROOT", tmp_path)
    monkeypatch.setattr(Path, "lstat", root_lstat)
    monkeypatch.setattr(os, "fstat", root_fstat)
    return receipt, binding, init
