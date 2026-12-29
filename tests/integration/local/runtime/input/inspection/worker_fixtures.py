"""Worker fixtures."""

import json
import os
import stat
import sys
from pathlib import Path, PosixPath

import pytest

import batocera_gow.runtime.input.process_pins as input_process_pins
import batocera_gow.runtime.input.sources as input_sources
import batocera_gow.runtime.input.worker.authority as input_worker_authority
from batocera_gow.common.records import record
from batocera_gow.runtime.diagnostics.input.inspection import legacy, native, shortcut
from batocera_gow.runtime.diagnostics.input.inspection import reader as native_checks
from batocera_gow.runtime.input import processes
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from tests.integration.local.runtime.input.inspection.proc_fixtures import RuntimeFiles


def prepare_legacy_worker_files(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch, fault: str
) -> os.stat_result:
    """Publish the selected image and Worker's proc/device observations."""
    root = runtime_files.root
    package = runtime_files.path("/opt/gow-full-x86")
    for module in (legacy, native, shortcut):
        monkeypatch.setattr(module, "RUNTIME_ROOT", package)
    monkeypatch.setattr(processes, "RUNTIME_ROOT", package)
    selection = (
        ImageSelection("44", "v3", "stock-labwc")
        if fault == "wrong-release"
        else LEGACY_SELECTION
    )
    (package / "image-selection.json").write_text(json.dumps(selection.record()))
    monkeypatch.setattr(input_sources, "Path", runtime_files.path)
    monkeypatch.setattr(input_process_pins, "Path", runtime_files.path)
    worker_proc = root / "proc/7"
    (worker_proc / "ns").mkdir()
    (worker_proc / "ns/pid").symlink_to("/proc/self/ns/pid")
    (worker_proc / "exe").symlink_to(sys.executable)
    event = root / "dev/input/event10"
    event.parent.mkdir(parents=True)
    event.touch()
    metadata = os.stat_result(
        (stat.S_IFCHR | 0o600, 8, 1, 1, 0, 0, 0, 0, 0, 0),
        {"st_rdev": os.makedev(13, 74)},
    )
    runtime_files.devices[event] = metadata
    if fault == "wrong-final-node":
        runtime_files.devices[event] = os.stat_result(
            (stat.S_IFREG | 0o600, 8, 1, 1, 0, 0, 0, 0, 0, 0)
        )
    readers = root / "proc/7/fd"
    readers.mkdir()
    if fault != "missing-reader":
        reader = readers / "64"
        reader.touch()
        runtime_files.devices[reader] = metadata
    if fault == "foreign-reader":
        foreign = readers / "65"
        foreign.touch()
        runtime_files.devices[foreign] = os.stat_result(
            (stat.S_IFCHR | 0o600, 9, 1, 1, 0, 0, 0, 0, 0, 0),
            {"st_rdev": os.makedev(13, 75)},
        )
    (root / "proc/7/environ").write_bytes(
        b"GAMESCOPE_WIDTH=1280\0GAMESCOPE_HEIGHT=720\0GAMESCOPE_REFRESH=60\0"
    )
    if fault == "oversized-environment":
        (worker_proc / "environ").write_bytes(b"x" * 65537)
    return metadata


def prepare_legacy_worker_session(
    runtime_files: RuntimeFiles, fault: str
) -> tuple[Path, set[tuple[int, int]]]:
    """Write root session metadata and retained authority-reader observations."""
    root = runtime_files.root
    readers = root / "proc/7/fd"
    # Worker authenticates from root session metadata, not its startup environment.
    runtime = root / "tmp/gow-full-x86-cookie"
    runtime.mkdir(parents=True, mode=0o700)
    cookie = runtime / "Xauthority"
    cookie.write_bytes(b"owned-cookie")
    cookie.chmod(0o600)
    if fault != "missing-authority-reader":
        authority_target = cookie
        if fault == "foreign-authority-reader":
            authority_target = runtime / "foreign-cookie"
            authority_target.write_bytes(b"different-cookie")
        (readers / "66").symlink_to(authority_target)
    if fault == "duplicate-authority-reader":
        (readers / "67").symlink_to(cookie)
    if fault == "unsafe-cookie":
        cookie.chmod(0o644)
    session = root / "run/gow-full-x86-session.json"
    session.write_text(
        json.dumps(
            {
                "display": ":0",
                "puid": 1000,
                "pgid": 1000,
                "runtime": str(runtime),
                "xauthority": str(cookie),
            }
        )
    )
    application_inodes = {
        (path.stat().st_dev, path.stat().st_ino) for path in (runtime, cookie)
    }
    if fault == "missing-cookie":
        cookie.unlink()
    if fault == "wrong-session-display":
        metadata_value = json.loads(session.read_text())
        metadata_value["display"] = ":1"
        session.write_text(json.dumps(metadata_value))
    if fault == "unsafe-session-metadata":
        session.chmod(0o666)
    return session, application_inodes


def observe_legacy_worker_session(
    *,
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    session: Path,
    application_inodes: set[tuple[int, int]],
) -> None:
    """Model session ownership while keeping real opens and descriptor lifetimes."""
    session_identity = session.stat().st_dev, session.stat().st_ino
    event = runtime_files.root / "dev/input/event10"
    original_open, original_fstat = os.open, os.fstat

    def session_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        if path in ("/run/gow-full-x86-session.json", str(PosixPath("/") / "tmp")):
            path = runtime_files.path(str(path))
        return original_open(path=path, flags=flags, mode=mode, dir_fd=dir_fd)

    def session_fstat(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        if (info.st_dev, info.st_ino) in application_inodes:
            values = list(info)
            values[4] = 1000
            if fault == "changed-final-node":
                runtime_files.devices[event] = os.stat_result(
                    (stat.S_IFCHR | 0o600, 9, 1, 1, 0, 0, 0, 0, 0, 0),
                    {"st_rdev": os.makedev(13, 74)},
                )
            return os.stat_result(values)
        if (info.st_dev, info.st_ino) == session_identity:
            values = list(info)
            values[4] = 0
            return os.stat_result(values)
        return info

    monkeypatch.setattr(input_worker_authority, "Path", runtime_files.path)
    monkeypatch.setattr(os, "open", session_open)
    monkeypatch.setattr(os, "fstat", session_fstat)


def assert_legacy_worker_inspection_failure(
    runtime_files: RuntimeFiles, fault: str, metadata: os.stat_result
) -> None:
    """Check both the raising inspector and its public failure-code boundary."""
    with pytest.raises((DiagnosticError, RuntimeError)):
        runtime_files.inspect({"transport_diagnostic": True})
    if fault == "wrong-release":
        return
    authority_faults = {
        "missing-authority-reader",
        "foreign-authority-reader",
        "duplicate-authority-reader",
        "unsafe-cookie",
        "missing-cookie",
        "worker-not-connected",
        "wrong-session-display",
        "unsafe-session-metadata",
    }
    failure = (
        "legacy-worker-authority"
        if fault in authority_faults
        else {
            "worker-start": "legacy-worker-lifetime",
            "missing-final": "legacy-worker-final-missing",
            "missing-creator": "legacy-final-creator-missing",
            "wrong-final-node": "legacy-final-node",
            "oversized-environment": "legacy-worker-environment",
            "changed-final-node": "legacy-process-changed",
        }.get(fault, "legacy-worker-final-reader")
    )
    if fault == "changed-final-node":
        runtime_files.devices[runtime_files.root / "dev/input/event10"] = metadata
    assert native_checks.inspection(
        {
            "uid": 1000,
            "gid": 1000,
            "inventory": runtime_files.inventory,
            "transport_diagnostic": True,
        }
    ) == {"ok": False, "inspection_failure": {"code": failure}}


def assert_legacy_worker_inspection_success(runtime_files: RuntimeFiles) -> None:
    """Match every retained Worker identity, source and producer observation."""
    result = runtime_files.inspect({"transport_diagnostic": True})
    observed = record(result["legacy_input"])
    assert observed["input_fds"] == [64]
    assert observed["worker_start"] == 700
    worker_proc = runtime_files.root / "proc/7"
    namespace = (worker_proc / "ns/pid").stat()
    executable = (worker_proc / "exe").stat()
    assert observed["worker"] == {
        "pid": 7,
        "parent": 1,
        "start": 700,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }
    assert observed["final_source_start"] == 2300
    assert observed["receiver_ancestor"] == 1
    assert observed["display"] == ":0"
    assert observed["producer"] == {"width": 1280, "height": 720, "refresh": 60}
