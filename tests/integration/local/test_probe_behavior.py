"""Exercise probe admission and owned cleanup without stock or native libraries."""

import base64
import errno
import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest

from batocera_gow.host.native_integration import selected_probe_evidence
from batocera_gow.host.native_remote import record, sequence
from batocera_gow.runtime import native_stock_lifecycle
from batocera_gow.runtime.diagnostics import emulator_probe as emulator
from batocera_gow.runtime.diagnostics import xenia
from batocera_gow.runtime.diagnostics.transport_probe import ProbeError, object_record
from batocera_gow.runtime.emulator_lifecycle import (
    Observation,
    PrivateOutput,
    ProcessIdentity,
    TransitionError,
)
from batocera_gow.runtime.input_transport import process_stat
from batocera_gow.runtime.mounted_media import MediaSelection
from batocera_gow.runtime.native_diagnostics import Desktop
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.resources import publish_json
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from batocera_gow.runtime.system_pipe_scan import sample_pipe_writers
from tests.integration.local.test_emulator_lifecycle import Clock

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
    ("stage", "unreadable"),
    [
        ("discovery", b""),
        ("revalidation", b""),
        ("discovery", b"unterminated"),
        ("revalidation", b"unterminated"),
    ],
    ids=[
        "empty-discovery",
        "empty-revalidation",
        "malformed-discovery",
        "malformed-revalidation",
    ],
)
def test_duckstation_live_argv_admission(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    local_children: list[subprocess.Popen[bytes]],
    stage: str,
    unreadable: bytes,
) -> None:
    """Defer an empty argv pass; retry the same actor with exact stock argv."""
    probe = emulator.EmulatorProbe(tmp_path, case="psx-duckstation")
    probe.selection = MediaSelection("psx", "psx/selected.chd", (), "owned")
    executable = Path(sys.executable).resolve()
    monkeypatch.setattr(type(probe.case), "executable", str(executable))
    proc = tmp_path / "proc"
    stock = (
        b"duckstation-qt\0-visual\0"
        b"0x21\0-batch\0-nogui\0--\0/userdata/roms/psx/selected.chd\0"
    )
    candidates = []
    for _ in range(2):
        child = start_child(local_children)
        candidate = proc / str(child.pid)
        candidate.mkdir(parents=True)
        (candidate / "comm").write_text(executable.name, encoding="utf-8")
        (candidate / "exe").symlink_to(executable)
        (candidate / "discovery").write_bytes(stock)
        (candidate / "cmdline").write_bytes(stock)
        candidates.append(candidate)
    first = candidates[0]
    original_iterdir = Path.iterdir

    def iterdir(path: Path) -> Iterator[Path]:
        return iter(candidates) if path == Path("/proc") else original_iterdir(path)

    def discovery_path(path: str) -> Path:
        return proc / Path(path).parent.name / "discovery"

    monkeypatch.setattr(Path, "iterdir", iterdir)
    monkeypatch.setattr(native_stock_lifecycle, "Path", discovery_path)
    monkeypatch.setattr(
        probe, "active_launcher", lambda: SimpleNamespace(pid=os.getpid())
    )
    monkeypatch.setattr(probe, "_retain_duckstation_actor", lambda **_kwargs: None)
    monkeypatch.setattr(emulator, "duckstation_identity", lambda *_args, **_kwargs: {})
    fault = first / ("discovery" if stage == "discovery" else "cmdline")
    fault.write_bytes(unreadable)
    try:
        if unreadable:
            with pytest.raises(
                (ValueError, ProbeError), match=r"arguments|Actual DuckStation"
            ):
                probe.pin_emulator()
        else:
            probe.pin_emulator()
        assert probe.emulator_fd is None
        assert probe.emulator_identity is None

        fault.write_bytes(stock)
        second_read = first / "cmdline"
        second_read.write_bytes(stock.replace(b"selected.chd", b"different.chd"))
        with pytest.raises(
            ProbeError, match="Actual DuckStation stock command differs"
        ):
            probe.pin_emulator()
        assert probe.emulator_identity is None

        second_read.write_bytes(stock)
        probe.pin_emulator()
        pid = int(first.name)
        assert probe.pinned_emulator() == ProcessIdentity(pid, process_stat(pid)[1])
        assert probe.result["qt_visual"] == "0x21"
    finally:
        if probe.emulator_fd is not None:
            os.close(probe.emulator_fd)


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
                "/userdata/roms/psx/private-disc.chd",
            ],
            "0x21",
        ),
        (
            "psx-duckstation-vulkan",
            [
                "duckstation-qt",
                "-batch",
                "-nogui",
                "--",
                "/userdata/roms/psx/private-disc.chd",
            ],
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
    probe.selection = MediaSelection("psx", "psx/private-disc.chd", (), "owned")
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
            [
                "duckstation-qt",
                "-batch",
                "-nogui",
                "--",
                "/userdata/roms/psx/private-disc.chd",
            ],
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
                "/userdata/roms/psx/private-disc.chd",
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
                "/userdata/roms/psx/private-disc.chd",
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
                "/userdata/roms/psx/private-disc.chd",
            ],
        ),
        (
            "psx-duckstation-vulkan",
            [
                "duckstation-qt",
                "-batch",
                "-nogui",
                "/userdata/roms/psx/private-disc.chd",
            ],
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
    probe.selection = MediaSelection("psx", "psx/private-disc.chd", (), "owned")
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
    """Select installed support separately from the external SDL observer path."""
    support = tmp_path / "windows-support"
    support.mkdir()
    helper = support / "xenia-first-use.exe"
    helper.write_bytes(
        (
            Path(__file__).with_name("emulator_probe_helpers") / "first_use_process.py"
        ).read_bytes()
    )
    if timed_out:
        helper.with_suffix(".timeout").touch()
    monkeypatch.setattr(xenia, "OBSERVER", tmp_path / "observer.exe")
    monkeypatch.setattr(xenia, "FIRST_USE", helper)
    monkeypatch.setattr(StockContract, "wine", property(lambda _self: sys.executable))
    probe = emulator.EmulatorProbe(
        tmp_path, case="xbox360-xenia-canary", image_selection=LEGACY_SELECTION
    )
    probe.emulator_identity = ProcessIdentity(os.getpid(), process_stat(os.getpid())[1])
    return probe, helper


def assert_first_use_operation(
    operation: dict[str, object],
    *,
    helper: Path,
    before: float,
    after: float,
    timed_out: bool,
) -> None:
    """Check helper identity, its original clock and settled output independently."""
    assert operation["requested_argv"] == [sys.executable, str(helper)]
    assert operation["timeout_seconds"] == 10
    started = operation["started_monotonic"]
    completed = operation["completed_monotonic"]
    assert isinstance(started, float)
    assert isinstance(completed, float)
    assert before <= started <= completed <= after
    assert operation["status"] == ("timed-out" if timed_out else "returned")
    assert operation["returncode"] == (-signal.SIGKILL if timed_out else 0)
    assert operation["output_observation"] == "ready-before-creation"
    assert operation["stdout_eof"] is True
    assert operation["stderr_eof"] is True
    assert operation["exit_observed"] is True
    assert operation["process_coverage"] in ("observed", "missed")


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
        publish = publish_json

        def unavailable_retention(path: Path, value: dict[str, object]) -> None:
            if path.name == "xenia-first-use-private.json":
                message = "Private diagnostic destination unavailable"
                raise OSError(message)
            publish(path, value)

        monkeypatch.setattr(emulator, "publish_json", unavailable_retention)
    before = time.monotonic()
    failure: subprocess.TimeoutExpired | None = None
    if timed_out:
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            probe.xenia_first_use()
        failure = raised.value
        assert failure.timeout is not None
        assert 0 < failure.timeout <= 10
        assert failure.cmd == [sys.executable, str(helper)]
        assert failure.stdout == b"private helper partial output\n"
        assert failure.stderr == b"private helper diagnostic\n"
        assert "first_use" not in probe.result
    else:
        probe.xenia_first_use()
        assert object_record(probe.result["first_use"])["status"] == "passed"
    after = time.monotonic()
    operation = object_record(probe.result["first_use_operation"])
    assert_first_use_operation(
        operation=operation,
        helper=helper,
        before=before,
        after=after,
        timed_out=timed_out,
    )
    private_path = tmp_path / "xenia-first-use-private.json"
    if retention_fails:
        assert not private_path.exists()
        assert operation["retention_failure"] == {"category": "OSError", "errno": None}
    else:
        private = object_record(json.loads(private_path.read_bytes()))
        assert private["returncode"] == (-signal.SIGKILL if timed_out else 0)
        assert private["timed_out"] is timed_out
        assert private["stdout_truncated"] is False
        assert private["stderr_truncated"] is False
        assert private_path.stat().st_mode & 0o077 == 0
        if timed_out:
            assert failure is not None
            assert base64.b64decode(str(private["stdout_base64"])) == failure.stdout
            assert base64.b64decode(str(private["stderr_base64"])) == failure.stderr
    assert "private helper" not in json.dumps(probe.result)


def test_pipe_census_identifies_live_writer_by_inode(tmp_path: Path) -> None:
    """The sampler attributes only the still-open write end to a pinned actor."""
    output, writer = PrivateOutput.open_pipe()
    try:
        try:
            child = subprocess.Popen(
                [sys.executable, "-c", "import sys; sys.stdin.buffer.read(1)"],
                stdin=subprocess.PIPE,
                stderr=writer,
            )
        finally:
            os.close(writer)
        with child:
            process = Path("/proc") / str(child.pid)
            (tmp_path / str(child.pid)).symlink_to(process, target_is_directory=True)
            # These procfs entries disappeared before the scanner could pin them.
            # More than a full receipt's worth must not crowd out a live writer.
            for pid in range(1 << 30, (1 << 30) + 40):
                (tmp_path / str(pid)).symlink_to(
                    Path("/proc") / str(pid), target_is_directory=True
                )
            _, inode = output.pipe_reader_identity()
            proof = sample_pipe_writers(
                proc=tmp_path,
                deadline=time.monotonic() + 1,
                pipes={"stderr": inode},
                include_comm=True,
            )
            assert proof["truncated"] is False
            assert proof["rows"] == [
                {
                    "status": "writer",
                    "channel": "stderr",
                    "fd": 2,
                    "access": "write-only",
                    "pid": child.pid,
                    "start": process_stat(child.pid)[1],
                    "comm": (process / "comm").read_text(encoding="ascii").strip(),
                }
            ]
            assert child.stdin is not None
            child.stdin.close()
            assert child.wait(timeout=2) == 0
            assert output.read_complete(timeout=2) == b""
    finally:
        output.close()


def assert_complete_private_output(state: dict[str, object], actual: bytes) -> None:
    """Require intact bytes and distinguish EOF from cancellation or read failure."""
    assert state["eof"] is True
    assert state["snapshot_bytes"] == len(actual)
    assert state["omitted_bytes"] == 0
    assert state["original_total_unknown"] is False
    assert state["original_failure"] is None
    assert state["truncated"] is False
    assert state["overflow"] is False
    assert state["read_failed"] is False
    assert state["cancelled"] is False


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
        settled_path = tmp_path / "launcher-output-settled-private.json"
        if retention_fails:
            assert failures == [
                "Private stock launcher retention failed",
                "Private stock launcher settlement retention failed",
            ]
            assert not private_path.exists()
            assert not settled_path.exists()
        else:
            assert failures == []
            private = object_record(json.loads(private_path.read_bytes()))
            assert base64.b64decode(str(private["stdout_base64"])) == actual
            state = object_record(private["output_state"])
            assert_complete_private_output(state, actual)
            assert private_path.stat().st_mode & 0o077 == 0
            assert private["settlement_observation"] is False
            settled = object_record(json.loads(settled_path.read_bytes()))
            assert settled["settlement_observation"] is True
            assert settled["exit_observed"] is True
            assert settled["stdout_eof"] is settled["stderr_eof"] is True
            assert base64.b64decode(str(settled["stdout_base64"])) == actual
        assert output.observation()["retained_bytes"] == 0
        assert probe.result["status"] == "failed"
        assert "decline-quickstart-browser" not in json.dumps(probe.result)


@pytest.mark.parametrize("unavailable", ["producer", "deadline"])
def test_required_resolution_hook_keeps_actual_acquisition_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unavailable: str
) -> None:
    """The real probe/collector call cannot lose an unavailable producer or clock."""
    mode_file = tmp_path / "absent-producer.json"
    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(mode_file))
    probe = emulator.EmulatorProbe(
        tmp_path, image_selection=ImageSelection("44", "v3", "stock-labwc")
    )
    deadline = time.monotonic() + (2 if unavailable == "producer" else -1)
    expected = FileNotFoundError if unavailable == "producer" else TimeoutError
    with pytest.raises(expected) as caught:
        probe.retain_resolution_contract(deadline)
    assert "resolution_contract" not in probe.result
    private = object_record(
        json.loads((tmp_path / "resolution-contract.json").read_bytes())
    )
    assert private["status"] == "failed"
    original = object_record(private["original_failure"])
    assert original["class"] == expected.__name__
    if unavailable == "producer":
        assert caught.value.errno == errno.ENOENT
        assert caught.value.filename == str(mode_file)
        assert original["errno"] == errno.ENOENT
        assert original["filename"] == str(mode_file)


def admit_mrboom_startup(
    probe: emulator.EmulatorProbe, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Supply only the stock-package, media and input admission boundaries."""
    package = "configgen" if probe.stock.legacy else "batocera_launch"
    package_root = Path(probe.stock.package_root) / package
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda _name: SimpleNamespace(
            origin=str(package_root / "__init__.py"),
            submodule_search_locations=[str(package_root)],
        ),
    )
    monkeypatch.setattr(probe.integrity, "record_evidence", lambda _paths: None)
    monkeypatch.setattr(probe, "wait_permission", lambda: None)
    monkeypatch.setattr(probe, "permission", lambda: None)
    monkeypatch.setattr(probe, "select", lambda: True)
    monkeypatch.setattr(probe, "create_pad", lambda: ["fixture-pad"])


@pytest.mark.parametrize(
    ("route", "outcome", "expected"),
    [
        ("44", "pending-output", ["collect", "launch", "observe"]),
        ("44", "failed", ["collect"]),
        ("44", "expired", ["collect"]),
        ("43.1", "pending-output", ["launch", "collect", "observe"]),
        ("44-checkpoint", "pending-output", ["launch", "collect", "observe"]),
        ("44-refusal", "stock-lookup-refusal", ["launch"]),
    ],
)
def test_mrboom_resolution_and_stock_launch_share_startup_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    outcome: str,
    expected: list[str],
) -> None:
    """Exercise probe orchestration at the resolution, launch and output boundaries."""
    release = "43.1" if route == "43.1" else "44"
    monkeypatch.setenv(
        "GOW_PARENT_INPUT_CHECKPOINT", "1" if route == "44-checkpoint" else "0"
    )
    selection = (
        LEGACY_SELECTION
        if release == "43.1"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    probe = emulator.EmulatorProbe(
        tmp_path,
        case="mrboom-mrboom",
        image_selection=selection,
        control="launcher-error" if route == "44-refusal" else "none",
    )
    clock = Clock()
    actions: list[str] = []
    deadlines: list[float] = []
    acquisition_failure = FileNotFoundError(errno.ENOENT, "producer missing")
    lookup_failure = TransitionError("stock lookup refusal")

    def collect(
        *, selection: ImageSelection, directory: Path, deadline: float
    ) -> dict[str, object]:
        assert selection == probe.stock.selection
        assert directory == tmp_path
        actions.append("collect")
        deadlines.append(deadline)
        if outcome == "failed":
            raise acquisition_failure
        clock.sleep(40 if outcome == "expired" else 3)
        return {"status": "passed"}

    def launch(arguments: list[str]) -> None:
        assert arguments == ["fixture-pad"]
        actions.append("launch")
        if outcome == "stock-lookup-refusal":
            raise lookup_failure
        clock.sleep(1)

    def observe() -> Observation:
        if "observe" not in actions:
            actions.append("observe")
            assert clock.now() == 4
        return Observation(
            emulator=None,
            alive=False,
            launcher_code=None,
            active_pid=None,
            core_loaded=False,
            rendered_content=False,
            transport_ready=False,
        )

    monkeypatch.setattr(emulator, "Clock", lambda: clock)
    monkeypatch.setattr(emulator, "collect_resolution_contract", collect)
    admit_mrboom_startup(probe, monkeypatch)
    monkeypatch.setattr(probe, "launch", launch)
    monkeypatch.setattr(probe, "observe", observe)

    original_failure = {
        "failed": acquisition_failure,
        "stock-lookup-refusal": lookup_failure,
    }.get(outcome)
    if original_failure is not None:
        with pytest.raises(type(original_failure)) as caught:
            probe.run()
        assert caught.value is original_failure
        assert "resolution_contract" not in probe.result
    else:
        with pytest.raises(TransitionError, match="transition deadline expired"):
            probe.run()
        assert clock.now() == deadlines[0]
        assert probe.result["resolution_contract"] == {"status": "passed"}
    assert actions == expected
    expected_deadlines = {
        "44-refusal": [],
        "43.1": [41.0],
        "44-checkpoint": [41.0],
    }
    assert deadlines == expected_deadlines.get(route, [40.0])


class PartialPipeProbe(emulator.EmulatorProbe):
    """Reach command output allocation without native launch or input."""

    observed_failure: OSError | None = None

    def capture_image(self, path: Path) -> dict[str, object]:  # noqa: ARG002 - preserve the inherited keyword while deliberately refusing unavailable display capture.
        """Represent an unavailable external display before native allocation."""
        message = "No authenticated display exists before command allocation"
        raise OSError(message)

    def run(self) -> None:
        """Expose the propagated error and retain it through normal publication."""
        try:
            if self.case.backend == "xenia-canary":
                self.boundary = "first-use"
                self.xenia_first_use()
            else:
                self.record_backend_identity()
        except OSError as error:
            self.observed_failure = error
            raise


@pytest.fixture
def partial_pipe_failure(
    monkeypatch: pytest.MonkeyPatch, cleanup: str
) -> Iterator[OSError]:
    """Fail only pipe allocation and closes after retiring their real resources."""
    original = OSError(errno.EMFILE, "private second-pipe creation failure")
    native_open = PrivateOutput.open_pipe
    native_close = PrivateOutput.close
    native_fd_close = os.close
    output: PrivateOutput | None = None
    writer: int | None = None
    writer_closed = False

    def open_pipe() -> tuple[PrivateOutput, int]:
        nonlocal output, writer
        if output is not None:
            raise original
        output, writer = native_open()
        return output, writer

    def close_writer(descriptor: int) -> None:
        nonlocal writer_closed
        native_fd_close(descriptor)
        if descriptor == writer and not writer_closed:
            writer_closed = True
            if cleanup in ("writer", "both"):
                message = "private writer-close failure"
                raise OSError(errno.EIO, message)

    def close_reader(retained: PrivateOutput) -> None:
        native_close(retained)
        if retained is output and cleanup in ("reader", "both"):
            message = "private reader-close failure " + "x" * 9000
            raise RuntimeError(message)

    monkeypatch.setattr(PrivateOutput, "open_pipe", open_pipe)
    monkeypatch.setattr(PrivateOutput, "close", close_reader)
    monkeypatch.setattr(os, "close", close_writer)
    try:
        yield original
        assert writer_closed
        assert output is not None
        assert output.observation()["cancelled"] is True
    finally:
        if writer is not None and not writer_closed:
            native_fd_close(writer)
        if output is not None:
            native_close(output)


@pytest.mark.parametrize("operation", ["metadata", "first-use"])
@pytest.mark.parametrize("cleanup", ["writer", "reader", "both"])
def test_second_pipe_error_survives_cleanup_and_private_report(
    tmp_path: Path,
    partial_pipe_failure: OSError,
    operation: str,
    cleanup: str,
) -> None:
    """Real first-pipe cleanup cannot replace the second pipe's original EMFILE."""
    probe = PartialPipeProbe(
        directory=tmp_path,
        case="xbox360-xenia-canary" if operation == "first-use" else "psx-duckstation",
    )
    if operation == "first-use":
        probe.emulator_identity = ProcessIdentity(
            os.getpid(), process_stat(os.getpid())[1]
        )
    assert emulator.execute_probe(probe) == 1
    assert probe.observed_failure is partial_pipe_failure
    raw_path = tmp_path / "emulator-probe.json"
    raw = record(json.loads(raw_path.read_bytes()))
    failure = record(raw["original_failure"])
    assert failure["class"] == "OSError"
    assert failure["errno"] == errno.EMFILE
    assert failure["message"] == str(partial_pipe_failure)
    expected: list[dict[str, object]] = []
    if cleanup in ("writer", "both"):
        expected.append(
            {
                "operation": "close-private-output-writer",
                "class": "OSError",
                "errno": errno.EIO,
                "message": "[Errno 5] private writer-close failure",
            }
        )
    if cleanup in ("reader", "both"):
        expected.append(
            {
                "operation": "close-private-output-reader",
                "class": "RuntimeError",
                "errno": None,
                "message": "private reader-close failure " + "x" * 8163,
            }
        )
    notes = [json.loads(str(note)) for note in sequence(failure["notes"])]
    assert notes == expected
    assert selected_probe_evidence(raw)["original_failure"] == failure
    assert raw_path.stat().st_mode & 0o777 == 0o600
    assert "first_use" not in raw
    assert "backend_identity" not in raw
    if operation == "first-use":
        entered = record(raw["first_use_operation"])
        assert entered["process_coverage"] == "not-observed"
        assert "pid" not in entered
        assert "stdout_base64" not in entered
        assert "stderr_base64" not in entered
    assert not (tmp_path / "xenia-first-use-private.json").exists()
    assert not (tmp_path / "duckstation-metadata-private.json").exists()
