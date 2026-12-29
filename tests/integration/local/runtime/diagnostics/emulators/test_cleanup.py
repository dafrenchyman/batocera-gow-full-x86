"""Test cleanup."""

import errno
import json
import os
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    object_record,
)
from batocera_gow.runtime.display.producer import (
    ProducerMode,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.emulators.output import (
    PrivateOutput,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)

from .cleanup_fixtures import DisplayHandle, PadHandle, start_child
from .global_patches import patch_original_global


def test_forced_teardown_cannot_promote_an_apparently_passed_emulator(
    tmp_path: Path, local_children: list[subprocess.Popen[bytes]]
) -> None:
    """Stop only owned processes, clear private bytes and fail shortcut acceptance."""
    child = start_child(local_children)
    launcher = start_child(local_children)
    unrelated = start_child(local_children)
    probe = diagnostic_probe.EmulatorProbe(tmp_path)
    probe.result["status"] = "passed"
    probe.emulator_identity = ProcessIdentity(child.pid, process_stat(child.pid)[1])
    probe.emulator_fd = os.pidfd_open(child.pid)
    descriptor = probe.emulator_fd
    probe.launcher = launcher
    assert launcher.stdout is not None
    probe.launcher_output = PrivateOutput(launcher.stdout)
    display = DisplayHandle(fail_close=False)
    probe.desktop = display
    try:
        failures = probe.close()
        assert failures == []
        assert child.wait(timeout=3) == -15
        assert launcher.poll() == -15
        assert unrelated.poll() is None
        assert display.closed
        assert probe.emulator_fd is None
        with pytest.raises(OSError, match=r"\[Errno 9\]") as closed:
            os.fstat(descriptor)
        assert closed.value.errno == errno.EBADF
        assert probe.launcher_output.observation()["retained_bytes"] == 0
        assert probe.result["status"] == "failed"
        assert probe.result["cleanup"] == {
            "status": "passed",
            "errors": [],
            "forced_emulator_teardown": True,
        }
        assert "private game" not in json.dumps(probe.result)
    finally:
        probe.cleanup.close_process_observers([])


@pytest.mark.parametrize("profile_state", ["unchanged", "changed", "missing"])
def test_cleanup_closes_all_observers_and_checks_profile_integrity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    profile_state: str,
) -> None:
    """A completed process needs no forced signal, but changed owned input fails."""
    profile = tmp_path / "suite-es-input.cfg"
    profile.write_bytes(b"owned fixture profile")
    patch_original_global(monkeypatch=monkeypatch, name="PROFILE", value=profile)
    probe = diagnostic_probe.EmulatorProbe(tmp_path)
    probe.result["status"] = "passed"
    probe.profile_seeded = True
    probe.profile_mapping = "owned fixture profile"
    descriptors = [os.open(profile, os.O_RDONLY) for _ in range(3)]
    probe.emulator_fd, probe.final_fd, probe.duckstation_log_fd = descriptors
    # Use a terminated child's pidfd rather than pretending a file is a process.
    os.close(descriptors[0])
    with subprocess.Popen(  # noqa: S603 - Fixed no-op local child.
        [
            sys.executable,
            "-I",
            str(Path(__file__).parent / "executable_fixtures/exit_immediately.py"),
        ],
    ) as child:
        probe.emulator_fd = os.pidfd_open(child.pid)
        descriptors[0] = probe.emulator_fd
        child.wait(timeout=3)
        if profile_state == "changed":
            profile.write_bytes(b"changed fixture profile")
        elif profile_state == "missing":
            profile.unlink()
        failures = probe.close()
    assert probe.emulator_fd is None
    assert probe.final_fd is None
    assert probe.duckstation_log_fd is None
    for descriptor in descriptors:
        with pytest.raises(OSError, match=r"\[Errno 9\]") as closed:
            os.fstat(descriptor)
        assert closed.value.errno == errno.EBADF
    assert probe.forced is False
    if profile_state == "unchanged":
        assert failures == []
        assert probe.result["status"] == "passed"
    else:
        assert len(failures) == 1
        assert "Suite ES profile" in failures[0]
        assert probe.result["status"] == "failed"


def test_failed_capture_and_display_close_do_not_prevent_descriptor_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preserve cleanup failures as fixed categories without private exception text."""
    probe = diagnostic_probe.EmulatorProbe(tmp_path)
    path = tmp_path / "log"
    path.write_bytes(b"private log bytes")
    descriptor = os.open(path, os.O_RDONLY)
    probe.duckstation_log_fd = descriptor
    display = DisplayHandle(fail_close=True)
    probe.desktop = display

    def unavailable_capture(path: Path) -> dict[str, object]:
        del path
        message = "private screenshot failure detail"
        raise OSError(message)

    patch_original_global(
        monkeypatch=monkeypatch, name="capture_checkpoint", value=unavailable_capture
    )
    failures = probe.close()
    assert failures == ["Owned authenticated display close failed"]
    assert display.closed
    assert probe.duckstation_log_fd is None
    with pytest.raises(OSError, match=r"\[Errno 9\]") as closed:
        os.fstat(descriptor)
    assert closed.value.errno == errno.EBADF
    assert probe.result["failure_capture"] == {
        "status": "unavailable",
        "checkpoint": "emulator-failure",
    }
    serialized = json.dumps(probe.result)
    assert "private screenshot" not in serialized
    assert "private display" not in serialized
    assert "private log" not in serialized
    assert object_record(probe.result["cleanup"])["status"] == "failed"


@pytest.mark.parametrize("native", [False, True])
def test_failure_capture_uses_selected_display_before_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, native: bool
) -> None:
    """Native failures retain compositor output rather than a blank X11 root."""
    mode_file = tmp_path / "session-mode.json"
    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(mode_file))
    mode = ProducerMode(width=1280, height=720, refresh=60)

    def load_mode(path: Path) -> ProducerMode:
        assert path == mode_file
        return mode

    def legacy_capture(path: Path) -> dict[str, object]:
        path.write_bytes(b"modeled X11 capture")
        return {"path": path.name, "mechanism": "authenticated-libX11"}

    def native_capture(path: Path, actual_mode: ProducerMode) -> dict[str, object]:
        assert actual_mode == mode
        path.write_bytes(b"modeled compositor capture")
        return {"path": path.name, "mechanism": "stock grim/wlr-screencopy"}

    patch_original_global(
        monkeypatch=monkeypatch, name="load_producer_mode", value=load_mode
    )
    patch_original_global(
        monkeypatch=monkeypatch, name="capture_checkpoint", value=legacy_capture
    )
    patch_original_global(
        monkeypatch=monkeypatch, name="capture_native", value=native_capture
    )
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path,
        image_selection=(
            ImageSelection("44", "v3", "stock-labwc")
            if native
            else ImageSelection("43.1", "generic", "xwayland-openbox")
        ),
    )
    assert probe.close() == []
    capture = object_record(probe.result["failure_capture"])
    assert capture["mechanism"] == (
        "stock grim/wlr-screencopy" if native else "authenticated-libX11"
    )
    assert (tmp_path / "emulator-failure.png").read_bytes() == (
        b"modeled compositor capture" if native else b"modeled X11 capture"
    )
    assert probe.result["status"] == "failed"


@pytest.mark.parametrize("fail_close", [False, True])
def test_device_close_failure_is_reported_without_disclosing_native_error(
    tmp_path: Path, *, fail_close: bool
) -> None:
    """Retire an allocated pad after partial startup without needing stock imports."""
    probe = diagnostic_probe.EmulatorProbe(tmp_path)
    pad = PadHandle(fail_close=fail_close)
    probe.pad = pad
    failures: list[str] = []
    probe.cleanup.close_native_input(failures)
    assert pad.closed
    assert failures == (["Owned native gamepad close failed"] if fail_close else [])
    assert "private uinput" not in str(failures)
