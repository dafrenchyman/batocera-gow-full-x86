"""Exercise probe admission and owned cleanup without stock or native libraries."""

import base64
import errno
import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics import emulator_probe as emulator
from batocera_gow.runtime.diagnostics import xenia
from batocera_gow.runtime.diagnostics.transport_probe import ProbeError, object_record
from batocera_gow.runtime.emulator_lifecycle import PrivateOutput, ProcessIdentity
from batocera_gow.runtime.input_transport import process_stat
from batocera_gow.runtime.native_diagnostics import Desktop
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

EXECUTABLE_FIXTURES = Path(__file__).with_name("input_executable_fixtures")


class DisplayHandle(Desktop):
    """Represent an owned external display handle, not X11 implementation behavior."""

    # This handle fixture must not open the base's real X11 connection.
    def __init__(self, *, fail_close: bool) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Track close attempts and optionally raise an external display error."""
        self.closed: bool = False
        self.fail_close: bool = fail_close

    def close(self) -> None:
        """Release the owned handle before exposing the configured I/O error."""
        self.closed = True
        if self.fail_close:
            message = "private display failure detail"
            raise OSError(message)


class PadHandle:
    """Record destruction of a device transferred to the probe."""

    def __init__(self, *, fail_close: bool) -> None:
        """Track only this handle's external write and close operations."""
        self.fd: int = -1
        self.closed: bool = False
        self.fail_close: bool = fail_close
        self.events: list[tuple[int, int, int]] = []

    def write(self, event_type: int, code: int, value: int) -> None:
        """Retain submitted kernel event fields without interpreting mappings."""
        self.events.append((event_type, code, value))

    def syn(self) -> None:
        """Retain the synchronization boundary as a device event."""
        self.events.append((0, 0, 0))

    def close(self) -> None:
        """Retire the owned handle or report a configured device-close error."""
        self.closed = True
        if self.fail_close:
            message = "private uinput failure detail"
            raise OSError(message)


@pytest.fixture
def local_children() -> Iterator[list[subprocess.Popen[bytes]]]:
    """Reap every disposable child even when a probe operation fails."""
    children: list[subprocess.Popen[bytes]] = []
    try:
        yield children
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=3)
            if child.stdout is not None:
                child.stdout.close()


def start_child(children: list[subprocess.Popen[bytes]]) -> subprocess.Popen[bytes]:
    """Start a local private-output producer and transfer it to fixture ownership.

    Args:
        children: Fixture-owned processes guaranteed to be reaped after the test.

    Returns:
        A live process with an owned binary stdout pipe.
    """
    child = subprocess.Popen(  # noqa: S603 - Fixed local program and current interpreter.
        [
            sys.executable,
            "-I",
            str(EXECUTABLE_FIXTURES / "private_output_sleeper.py"),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    children.append(child)
    return child


def test_forced_teardown_cannot_promote_an_apparently_passed_emulator(
    tmp_path: Path, local_children: list[subprocess.Popen[bytes]]
) -> None:
    """Stop only owned processes, clear private bytes and fail shortcut acceptance."""
    child = start_child(local_children)
    launcher = start_child(local_children)
    unrelated = start_child(local_children)
    probe = emulator.EmulatorProbe(tmp_path)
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
        probe.close_process_observers([])


@pytest.mark.parametrize("profile_state", ["unchanged", "changed", "missing"])
def test_cleanup_closes_all_observers_and_checks_profile_integrity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    profile_state: str,
) -> None:
    """A completed process needs no forced signal, but changed owned input fails."""
    profile = tmp_path / "suite-es-input.cfg"
    profile.write_bytes(b"owned fixture profile")
    monkeypatch.setattr(emulator, "PROFILE", profile)
    probe = emulator.EmulatorProbe(tmp_path)
    probe.result["status"] = "passed"
    probe.profile_seeded = True
    probe.profile_mapping = "owned fixture profile"
    descriptors = [os.open(profile, os.O_RDONLY) for _ in range(3)]
    probe.emulator_fd, probe.final_fd, probe.duckstation_log_fd = descriptors
    # Use a terminated child's pidfd rather than pretending a file is a process.
    os.close(descriptors[0])
    with subprocess.Popen(  # noqa: S603 - Fixed no-op local child.
        [sys.executable, "-I", str(EXECUTABLE_FIXTURES / "exit_immediately.py")],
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
    probe = emulator.EmulatorProbe(tmp_path)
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

    monkeypatch.setattr(emulator, "capture_checkpoint", unavailable_capture)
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

    monkeypatch.setattr(emulator, "load_producer_mode", load_mode)
    monkeypatch.setattr(emulator, "capture_checkpoint", legacy_capture)
    monkeypatch.setattr(emulator, "capture_native", native_capture)
    probe = emulator.EmulatorProbe(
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
    probe = emulator.EmulatorProbe(tmp_path)
    pad = PadHandle(fail_close=fail_close)
    probe.pad = pad
    failures: list[str] = []
    probe.close_native_input(failures)
    assert pad.closed
    assert failures == (["Owned native gamepad close failed"] if fail_close else [])
    assert "private uinput" not in str(failures)


@pytest.mark.parametrize(
    ("case", "arguments", "visual"),
    [
        (
            "nes-fceumm",
            ["retroarch", "-L", "/usr/lib/libretro/fceumm_libretro.so"],
            None,
        ),
        (
            "xbox-xemu",
            ["xemu", "-config_path", "/userdata/system/configs/xemu/xemu.toml"],
            None,
        ),
        (
            "psx-duckstation",
            [
                "duckstation-qt",
                "-visual",
                "0x21",
                "-batch",
                "-nogui",
                "--",
                "private-disc.chd",
            ],
            "0x21",
        ),
        (
            "psx-duckstation-vulkan",
            ["duckstation-qt", "-batch", "-nogui", "--", "private-disc.chd"],
            None,
        ),
    ],
)
def test_backend_command_admission_preserves_variant_and_hides_private_content(
    tmp_path: Path, case: str, arguments: list[str], visual: str | None
) -> None:
    """Inspect actual NUL-separated argv without claiming a native launch occurred."""
    process_view = tmp_path / "proc"
    process_view.mkdir()
    (process_view / "cmdline").write_bytes(
        b"\0".join(os.fsencode(arg) for arg in arguments) + b"\0"
    )
    probe = emulator.EmulatorProbe(tmp_path, case=case)
    probe.validate_emulator_command(process_view)
    if probe.case.backend == "duckstation":
        assert probe.result["qt_visual"] == visual
    assert probe.result["status"] == "failed"
    assert "private-disc" not in json.dumps(probe.result)


@pytest.mark.parametrize(
    ("case", "arguments"),
    [
        ("nes-fceumm", ["retroarch", "-L", "/foreign/core.so"]),
        (
            "nes-fceumm",
            [
                "retroarch",
                "-L",
                "/usr/lib/libretro/fceumm_libretro.so",
                "-L",
                "/foreign/core.so",
            ],
        ),
        ("xbox-xemu", ["xemu", "-config_path", "/foreign/state.toml"]),
        (
            "xbox-xemu",
            [
                "xemu",
                "-config_path",
                "/userdata/system/configs/xemu/xemu.toml",
                "-dvd_path",
                "private-disc.iso",
            ],
        ),
        (
            "psx-duckstation",
            ["duckstation-qt", "-batch", "-nogui", "--", "private-disc.chd"],
        ),
        (
            "psx-duckstation",
            [
                "duckstation-qt",
                "-visual",
                "0x0",
                "-batch",
                "-nogui",
                "--",
                "private-disc.chd",
            ],
        ),
        (
            "psx-duckstation",
            [
                "duckstation-qt",
                "-visual",
                "0x100000000",
                "-batch",
                "-nogui",
                "--",
                "private-disc.chd",
            ],
        ),
        (
            "psx-duckstation-vulkan",
            [
                "duckstation-qt",
                "-visual",
                "0x21",
                "-batch",
                "-nogui",
                "--",
                "private-disc.chd",
            ],
        ),
        (
            "psx-duckstation-vulkan",
            ["duckstation-qt", "-batch", "-nogui", "private-disc.chd"],
        ),
    ],
)
def test_backend_command_admission_refuses_changed_core_state_and_visual_routes(
    tmp_path: Path, case: str, arguments: list[str]
) -> None:
    """Do not pin a plausible backend with unapproved arguments or renderer route."""
    process_view = tmp_path / "proc"
    process_view.mkdir()
    (process_view / "cmdline").write_bytes(
        b"\0".join(os.fsencode(arg) for arg in arguments) + b"\0"
    )
    probe = emulator.EmulatorProbe(tmp_path, case=case)
    with pytest.raises(ProbeError, match="Actual") as refused:
        probe.validate_emulator_command(process_view)
    assert "private-disc" not in str(refused.value)
    assert probe.emulator_identity is None
    assert probe.emulator_fd is None


def test_settings_preserve_case_and_percent_values_but_refuse_symlinked_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Read only disposable generated settings without interpolation or adoption."""
    settings = tmp_path / "settings.ini"
    original = b"[GPU]\nRenderer=Vulkan\n[Logging]\nLogFilter=50% private fixture\n"
    settings.write_bytes(original)
    monkeypatch.setattr(emulator, "DUCKSTATION_SETTINGS", settings)
    probe = emulator.EmulatorProbe(tmp_path, case="psx-duckstation-vulkan")
    parsed = probe.duckstation_settings()
    assert dict(parsed["GPU"]) == {"Renderer": "Vulkan"}
    assert parsed["Logging"]["LogFilter"] == "50% private fixture"
    assert settings.read_bytes() == original
    target = tmp_path / "foreign.ini"
    settings.rename(target)
    settings.symlink_to(target)
    with pytest.raises(ProbeError, match="symlink"):
        probe.duckstation_settings()
    assert target.read_bytes() == original


def prepare_first_use_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, timed_out: bool
) -> tuple[emulator.EmulatorProbe, Path]:
    """Select a maintained real child at the external stock-Wine boundary."""
    helper = tmp_path / "xenia-first-use.exe"
    helper.write_bytes(
        (
            Path(__file__).with_name("emulator_probe_helpers") / "first_use_process.py"
        ).read_bytes()
    )
    if timed_out:
        helper.with_suffix(".timeout").touch()
    monkeypatch.setattr(xenia, "OBSERVER", tmp_path / "observer.exe")
    monkeypatch.setattr(StockContract, "wine", property(lambda _self: sys.executable))
    probe = emulator.EmulatorProbe(
        tmp_path, case="xbox360-xenia-canary", image_selection=LEGACY_SELECTION
    )
    probe.emulator_identity = ProcessIdentity(os.getpid(), process_stat(os.getpid())[1])
    return probe, helper


@pytest.mark.parametrize(
    ("timed_out", "retention_fails"), [(False, False), (True, False), (True, True)]
)
def test_first_use_retains_actual_command_clock_and_partial_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    timed_out: bool,
    retention_fails: bool,
) -> None:
    """Use an owned real child without changing the production ten-second bound."""
    probe, helper = prepare_first_use_probe(tmp_path, monkeypatch, timed_out=timed_out)
    if retention_fails:

        def unavailable_retention(_path: Path, _value: dict[str, object]) -> None:
            message = "Private diagnostic destination unavailable"
            raise OSError(message)

        monkeypatch.setattr(emulator, "publish_json", unavailable_retention)
    before = time.monotonic()
    failure: subprocess.TimeoutExpired | None = None
    if timed_out:
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            probe.xenia_first_use()
        failure = raised.value
        assert failure.timeout == 10
        assert failure.cmd == [sys.executable, str(helper)]
        assert failure.stdout == b"private helper partial output\n"
        assert failure.stderr == b"private helper diagnostic\n"
        assert "first_use" not in probe.result
    else:
        probe.xenia_first_use()
        assert object_record(probe.result["first_use"])["status"] == "passed"
    after = time.monotonic()
    operation = object_record(probe.result["first_use_operation"])
    assert operation["requested_argv"] == [sys.executable, str(helper)]
    assert operation["timeout_seconds"] == 10
    started = operation["started_monotonic"]
    completed = operation["completed_monotonic"]
    assert isinstance(started, float)
    assert isinstance(completed, float)
    assert before <= started <= completed <= after
    assert operation["status"] == ("timed-out" if timed_out else "returned")
    assert operation["returncode"] == (None if timed_out else 0)
    private_path = tmp_path / "xenia-first-use-private.json"
    if retention_fails:
        assert not private_path.exists()
        assert operation["retention_failure"] == {"category": "OSError", "errno": None}
    else:
        private = object_record(json.loads(private_path.read_bytes()))
        assert private["returncode"] == (None if timed_out else 0)
        assert private["timed_out"] is timed_out
        assert private["stdout_truncated"] is False
        assert private["stderr_truncated"] is False
        assert private_path.stat().st_mode & 0o077 == 0
        if timed_out:
            assert failure is not None
            assert base64.b64decode(str(private["stdout_base64"])) == failure.stdout
            assert base64.b64decode(str(private["stderr_base64"])) == failure.stderr
    assert "private helper" not in json.dumps(probe.result)


@pytest.mark.parametrize("retention_fails", [False, True])
def test_failed_mrboom_retains_private_output_before_owned_observer_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, retention_fails: bool
) -> None:
    """Keep actual complete bytes separate from public failure classifications."""
    helper = Path(__file__).with_name("emulator_probe_helpers") / "first_use_process.py"
    with subprocess.Popen(  # noqa: S603 - Maintained inert output fixture and current interpreter.
        [sys.executable, "-I", str(helper)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as child:
        assert child.stdout is not None
        output = PrivateOutput(child.stdout)
        assert child.wait(timeout=3) == 0
        actual = output.read_complete(timeout=2)
        assert actual is not None
        probe = emulator.EmulatorProbe(
            tmp_path, case="mrboom-mrboom", image_selection=LEGACY_SELECTION
        )
        probe.launcher = child
        probe.launcher_output = output

        def unavailable_capture(_path: Path) -> dict[str, object]:
            message = "No native display exists in this fixture"
            raise OSError(message)

        def unavailable_retention(_path: Path, _value: dict[str, object]) -> None:
            message = "Private diagnostic destination unavailable"
            raise OSError(message)

        monkeypatch.setattr(emulator, "capture_checkpoint", unavailable_capture)
        if retention_fails:
            monkeypatch.setattr(emulator, "publish_json", unavailable_retention)
        failures = probe.close()
        private_path = tmp_path / "mrboom-launcher-private.json"
        if retention_fails:
            assert failures == ["Private stock launcher retention failed"]
            assert not private_path.exists()
        else:
            assert failures == []
            private = object_record(json.loads(private_path.read_bytes()))
            assert base64.b64decode(str(private["stdout_base64"])) == actual
            state = object_record(private["output_state"])
            assert state["eof"] is True
            assert state["available"] is True
            assert state["truncated"] is False
            assert state["overflow"] is False
            assert state["read_failed"] is False
            assert state["cancelled"] is False
            assert private_path.stat().st_mode & 0o077 == 0
        assert output.observation()["retained_bytes"] == 0
        assert probe.result["status"] == "failed"
        assert "decline-quickstart-browser" not in json.dumps(probe.result)
