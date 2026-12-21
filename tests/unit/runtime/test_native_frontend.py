"""Observe real kernel credentials and reject process-name-only authority."""

import errno
import io
import json
import os
import select
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from itertools import chain, repeat
from pathlib import Path
from types import SimpleNamespace
from typing import TextIO

import pytest
from PIL import Image, ImageDraw

from batocera_gow.host import native_remote
from batocera_gow.host.native_remote import NativeError
from batocera_gow.host.native_review_judgments import validate_case_judgments
from batocera_gow.runtime import native_frontend, resolution_contract, resources
from batocera_gow.runtime.input_transport import OwnedProcess
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.native_diagnostics import DiagnosticError, process_identity
from batocera_gow.runtime.native_frontend import (
    NativeFrontend,
    active_frontend,
    capture_native,
    confined_process,
    inspect_keyboard_configuration,
    native_status,
)
from batocera_gow.runtime.resolution_adapter import ProducerMode, load_producer_mode
from batocera_gow.runtime.selection import ImageSelection, profile_selection
from batocera_gow.runtime.session_process import launch_process
from batocera_gow.runtime.session_timing import (
    TimingInspection,
    inspect_retroarch_timing,
)


def owned_root_command(*command: str) -> list[str]:
    """Resolve sudo for the fixed, bounded ownership/credential fixtures below."""
    executable = shutil.which("sudo")
    assert executable is not None
    return [executable, "-n", *command]


@pytest.mark.parametrize("drop_bounding", [False, True])
@pytest.mark.parametrize("profile", ["batocera-v43.1-generic", "batocera-v44-v3"])
def test_live_confined_process_requires_exact_identity_and_owned_ancestry(
    *, drop_bounding: bool, profile: str
) -> None:
    """A retained ceiling is legacy-only; identity, ancestry and NNP stay required."""
    executable = shutil.which("setpriv")
    if executable is None:
        pytest.skip("actual setpriv is required for this Linux identity boundary")
    uid, gid = os.getuid(), os.getgid()
    if drop_bounding and uid != 0:
        pytest.skip("clearing actual capability bounds requires root CAP_SETPCAP")
    if not drop_bounding:
        fields = dict(
            line.split(":", 1)
            for line in Path("/proc/self/status").read_text().splitlines()
            if ":" in line
        )
        if int(fields["CapBnd"], 16) == 0:
            pytest.skip("this caller already has no retained capability bound")
    identity: list[str] = []
    if uid == 0:
        uid, gid = 1000, 1000
        identity = ["--reuid", str(uid), "--regid", str(gid), "--groups", str(gid)]
    command = [
        executable,
        *identity,
        "--inh-caps=-all",
        "--ambient-caps=-all",
        *(["--bounding-set=-all"] if drop_bounding else []),
        "--no-new-privs",
        "--",
        sys.executable,
        "-S",
        str(Path(__file__).with_name("native_process_fixture.py")),
    ]
    child = subprocess.Popen(command, stdout=subprocess.PIPE)  # noqa: S603 - exact setpriv/Python and stdlib-only owned fixture argv.
    try:
        assert child.stdout is not None
        assert child.stdout.readline() == b"ready\n"
        selection = profile_selection(profile)
        if not drop_bounding and profile == "batocera-v44-v3":
            with pytest.raises(DiagnosticError, match="ancestry not observed"):
                confined_process(
                    pid=child.pid,
                    uid=uid,
                    gid=gid,
                    ancestor=os.getpid(),
                    selection=selection,
                )
            return
        snapshot = confined_process(
            pid=child.pid, uid=uid, gid=gid, ancestor=os.getpid(), selection=selection
        )
        assert snapshot["pid"] == child.pid
        assert snapshot["uid"] == uid
        assert snapshot["gid"] == gid
        assert snapshot["capability_free"] is True
        assert snapshot["no_new_privileges"] is True
        assert snapshot["start"] != 0
        capabilities = snapshot["capabilities"]
        assert isinstance(capabilities, dict)
        if drop_bounding:
            assert capabilities["CapBnd"] == "0000000000000000"
        else:
            assert int(str(capabilities["CapBnd"]), 16) != 0
        for key in ("CapInh", "CapPrm", "CapEff", "CapAmb"):
            assert capabilities[key] == "0000000000000000"
        with pytest.raises(DiagnosticError, match="identity differs"):
            confined_process(
                pid=child.pid,
                uid=uid + 1,
                gid=gid,
                ancestor=os.getpid(),
                selection=selection,
            )
        with pytest.raises(DiagnosticError, match=r"outside.*ancestry"):
            confined_process(
                pid=child.pid,
                uid=uid,
                gid=gid,
                ancestor=child.pid,
                selection=selection,
            )
    finally:
        child.kill()
        child.wait(timeout=5)
        if child.stdout is not None:
            child.stdout.close()


@pytest.mark.parametrize(
    ("output", "error", "code", "accepted"),
    [
        ("emulationstation: Batocera\n", "", 0, True),
        ("", "", 0, False),
        ("retroarch: RetroArch\n", "", 0, False),
        ("emulationstation: Batocera\nemulationstation: duplicate\n", "", 0, False),
        ("emulationstation: Batocera\n", "backend unavailable", 0, False),
        ("emulationstation: Batocera\n", "", 1, False),
    ],
)
def test_active_frontend_requires_one_real_matching_result(
    monkeypatch: pytest.MonkeyPatch,
    output: str,
    error: str,
    code: int,
    *,
    accepted: bool,
) -> None:
    """A masked command success, wrong app or duplicate cannot establish focus."""

    def tool(
        args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str]:
        assert args[0] == "/usr/bin/wlrctl"
        return subprocess.CompletedProcess(args, code, output, error)

    monkeypatch.setattr(subprocess, "run", tool)
    assert active_frontend() is accepted


@pytest.mark.parametrize(
    "fault", ["none", "geometry", "png-size", "png-header", "outputs"]
)
def test_capture_checks_actual_output_and_png_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Only matching actual output and decoded fixture pixels can be published."""
    mode = ProducerMode(width=64, height=32, refresh=120)
    image = io.BytesIO()
    Image.new("RGB", (32 if fault == "png-size" else 64, 32), "green").save(
        image, format="PNG"
    )
    pixels = image.getvalue() if fault != "png-header" else b"not a png"
    state = [
        {
            "name": "WL-1",
            "enabled": True,
            "modes": [
                {
                    "width": 32 if fault == "geometry" else 64,
                    "height": 32,
                    "refresh": 0,
                    "current": True,
                }
            ],
        }
    ]

    def tool(
        args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        if args[0] == "/usr/bin/wlr-randr":
            return subprocess.CompletedProcess(
                args, 0, json.dumps([] if fault == "outputs" else state), ""
            )
        assert list(args) == ["/usr/bin/grim", "-o", "WL-1", "-"]
        return subprocess.CompletedProcess(args, 0, pixels, b"")

    monkeypatch.setattr(subprocess, "run", tool)
    destination = tmp_path / "capture.png"
    if fault != "none":
        with pytest.raises(DiagnosticError):
            capture_native(destination, mode)
        assert not destination.exists()
        return
    receipt = capture_native(destination, mode)
    assert destination.read_bytes() == pixels
    assert destination.stat().st_mode & 0o777 == 0o600
    assert receipt["width"] == 64
    assert receipt["height"] == 32
    assert receipt["producer_refresh"] == 120
    assert receipt["native_refresh"] == 0
    assert receipt["visual_review"] == "pending"


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "route",
        "evdev-route",
        "parent-keyboard",
        "parent-pointer",
        "final",
        "descriptors",
        "pid",
        "error",
    ],
)
def test_native_status_requires_root_owned_final_evdev_and_parent_seat_routes(
    tmp_path: Path, fault: str
) -> None:
    """Configured parent routes do not replace the retained final evdev proof."""
    path = tmp_path / "status.json"
    assert native_status(path) is None
    status: dict[str, object] = {
        "ready": True,
        "display_backend": "stock-labwc",
        "route": "stock-final-keyboard-to-LabWC-libinput",
        "parent_keyboard_route": "native-parent-seat-to-LabWC-wayland",
        "parent_pointer_route": "native-parent-seat-to-LabWC-wayland",
        "sources": [
            {"role": "final", "name": "batocera hotkeys", "source_pid": os.getpid()}
        ],
        "compositor_pid": os.getpid(),
        "input_fds": [5],
    }
    if fault == "route":
        status["display_backend"] = "xwayland-openbox"
    elif fault == "evdev-route":
        status["route"] = "foreign"
    elif fault == "parent-keyboard":
        status.pop("parent_keyboard_route")
    elif fault == "parent-pointer":
        status.pop("parent_pointer_route")
    elif fault == "final":
        status["sources"] = []
    elif fault == "descriptors":
        status["input_fds"] = []
    elif fault == "pid":
        status["compositor_pid"] = 0
    elif fault == "error":
        status["error"] = "owned device lost"
    path.write_text(json.dumps(status))
    path.chmod(0o600)
    subprocess.run(  # noqa: S603 - bounded ownership of this disposable status only.
        owned_root_command("chown", "0:0", str(path)), check=True, timeout=5
    )
    # The root-owned file must remain readable to the actual test application.
    subprocess.run(  # noqa: S603 - fixed readable mode of the same owned file.
        owned_root_command("chmod", "0644", str(path)), check=True, timeout=5
    )
    if fault != "none":
        with pytest.raises(DiagnosticError):
            native_status(path)
    else:
        assert native_status(path) == status


def test_frontend_exit_reaps_its_live_observer(tmp_path: Path) -> None:
    """A failed real frontend child cannot leave the owned observer running."""
    sleeper = shutil.which("sleep")
    failed = shutil.which("false")
    assert sleeper is not None
    assert failed is not None
    children: list[subprocess.Popen[bytes]] = []

    def processes(
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        argv = [sleeper, "60"] if "native_frontend.py" in command[-1] else [failed]
        child = launch_process(
            command=argv, env=env, stdout=stdout, stderr=stderr, pass_fds=pass_fds
        )
        children.append(child)
        return child

    owner = NativeFrontend(processes, time.monotonic, time.sleep)
    assert owner.run({"GOW_NATIVE_RESULTS": str(tmp_path)}) == 1
    assert len(children) == 2
    assert children[0].returncode is not None
    assert children[1].returncode == 1
    assert not owner.children


class MenuProbe:
    """Adapt only executable/display boundaries around the actual menu producer."""

    def __init__(self, directory: Path) -> None:
        """Borrow one owned directory and track only children started here."""
        self.directory = directory
        self.context = "wayland"
        self.log = directory / "retroarch-wayland.log"
        self.children: list[subprocess.Popen[bytes]] = []
        self.streams: list[tuple[TextIO, int]] = []

    def launch(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Run the existing real child fixture with the producer's actual stream."""
        assert command[0] == "/usr/bin/retroarch"
        assert stdout is not None
        assert not isinstance(stdout, int)
        self.streams.append((stdout, stdout.fileno()))
        child = launch_process(
            command=[
                sys.executable,
                str(Path(__file__).with_name("native_menu_fixture.py")),
                self.context,
            ],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )
        self.children.append(child)
        return child

    def active(
        self, args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str]:
        """Observe live final-name absence before supplying synthetic activation."""
        assert args[0] == "/usr/bin/wlrctl"
        assert self.children[0].poll() is None
        assert not self.streams[0][0].closed
        assert not os.path.lexists(self.log)
        working = self.log.with_name(self.log.name + ".working")
        assert stat.S_IMODE(working.stat().st_mode) == 0o600
        with pytest.raises(FileNotFoundError):
            self.collect()
        return subprocess.CompletedProcess(args, 0, "retroarch: RetroArch\n", "")

    def run(
        self, protocol: str = "wayland"
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Invoke the public producer with actual process/credential validation."""
        self.context = "gl_sdl" if protocol == "x11" else "wayland"
        self.log = self.directory / f"retroarch-{protocol}.log"
        return native_frontend.probe_menu(
            directory=self.directory,
            mode=ProducerMode(width=64, height=32, refresh=120),
            status={"compositor_pid": os.getpid()},
            protocol=protocol,
            deadline=time.monotonic() + 5,
        )

    def collect(self) -> bytes:
        """Use the maintained collector without copying its private-file policy."""
        directory = native_remote.open_directory(self.directory)
        try:
            return native_remote.read_at(
                directory, self.log.name, owner=(os.getuid(), os.getgid())
            )
        finally:
            os.close(directory)

    def assert_closed(self) -> None:
        """Require real child reaping and closed producer stream descriptors."""
        assert len(self.children) == 1
        child = self.children[0]
        assert child.returncode is not None
        with pytest.raises(ChildProcessError):
            os.waitpid(child.pid, os.WNOHANG)
        assert self.streams[0][0].closed
        with pytest.raises(OSError, match="Bad file descriptor") as closed:
            os.fstat(self.streams[0][1])
        assert closed.value.errno == errno.EBADF

    def close(self) -> None:
        """Clean up only this fixture's children and borrowed streams on failure."""
        for child in self.children:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
        for stream, _ in self.streams:
            stream.close()


@pytest.fixture
def menu_probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[MenuProbe]:
    """Preserve actual producer/collector behavior around two external boundaries."""
    probe = MenuProbe(tmp_path)
    monkeypatch.setattr(native_frontend, "launch_process", probe.launch)
    monkeypatch.setattr(subprocess, "run", probe.active)
    publish = resources.publish_bytes

    def closed_publication(path: Path, data: bytes) -> None:
        if path == probe.log:
            probe.assert_closed()
        publish(path, data)

    monkeypatch.setattr(native_frontend, "publish_bytes", closed_publication)
    try:
        yield probe
    finally:
        probe.close()


@pytest.mark.parametrize(("protocol", "mask"), [("wayland", 0o022), ("x11", 0o077)])
def test_menu_renderer_text_cannot_admit_an_unconfined_live_process(
    menu_probe: MenuProbe, protocol: str, mask: int
) -> None:
    """Real refusal retains complete private output only after writer cleanup."""
    fields = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text().splitlines()
        if ":" in line
    )
    if int(fields["CapBnd"], 16) == 0:
        pytest.skip("this caller already has no retained capability bound")
    previous_mask = os.umask(mask)
    try:
        with pytest.raises(DiagnosticError, match="ancestry not observed"):
            menu_probe.run(protocol)
    finally:
        os.umask(previous_mask)
    menu_probe.assert_closed()
    assert not list(menu_probe.directory.glob("*.png"))
    assert not list(menu_probe.directory.glob("*.working"))
    assert not list(menu_probe.directory.glob("*.partial"))
    assert (
        menu_probe.collect()
        == (
            f'[GL] Found GL context: "{menu_probe.context}"\n'
            "[GL] Vendor: NVIDIA Corporation, Renderer: synthetic fixture\n"
        ).encode()
    )


@pytest.mark.parametrize("fault", ["growth", "final-collision", "partial-collision"])
def test_menu_log_publication_failures_close_writers_and_preserve_collisions(
    menu_probe: MenuProbe, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Actual producer failures retain bounds, cleanup and nonreplacement."""
    partial = menu_probe.log.with_name(menu_probe.log.name + ".partial")
    publish = resources.publish_bytes

    def collide(path: Path, data: bytes) -> None:
        if path == menu_probe.log:
            menu_probe.assert_closed()
            target = menu_probe.log if fault == "final-collision" else partial
            target.write_bytes(b"existing evidence")
        publish(path, data)

    expected = DiagnosticError if fault == "growth" else FileExistsError
    if fault == "growth":
        monkeypatch.setattr(native_frontend, "MAX_MENU_LOG_BYTES", 4)
    else:
        monkeypatch.setattr(native_frontend, "publish_bytes", collide)
    with pytest.raises(expected):
        menu_probe.run()
    menu_probe.assert_closed()
    assert not list(menu_probe.directory.glob("*.working"))
    if fault == "final-collision":
        assert menu_probe.log.read_bytes() == b"existing evidence"
    else:
        assert not menu_probe.log.exists()
    if fault == "partial-collision":
        assert partial.read_bytes() == b"existing evidence"
    else:
        assert not partial.exists()


@pytest.mark.parametrize(
    "name", ["retroarch-wayland.log", "retroarch-wayland.log.working"]
)
def test_menu_log_existing_names_refuse_without_consuming_foreign_files(
    menu_probe: MenuProbe, name: str
) -> None:
    """Public producer admission refuses before starting any owned child."""
    existing = menu_probe.directory / name
    existing.write_bytes(b"unrelated existing evidence")
    with pytest.raises(FileExistsError):
        menu_probe.run()
    assert existing.read_bytes() == b"unrelated existing evidence"
    assert menu_probe.children == []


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
    monkeypatch.setattr(native_frontend, "FRONTEND_READY", ready)
    monkeypatch.setattr(native_frontend, "INPUT_STATUS", status)

    def tool(
        args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str]:
        assert args[0] == "/usr/bin/wlrctl"
        return subprocess.CompletedProcess(args, 0, "emulationstation: Batocera\n", "")

    monkeypatch.setattr(subprocess, "run", tool)
    assert native_frontend.observe_frontend(results, timeout=5) == 1
    report = json.loads((results / "frontend-probe.json").read_text())
    assert report["status"] == "failed"
    assert report["errors"] == [
        "Expected exactly one live owned native frontend executable"
    ]
    assert report["captures"] == []
    assert not list(results.glob("*.png"))


@dataclass
class OwnedFrontend:
    """Retain the real frontend and its independently controlled live parent."""

    pid: int
    parent: subprocess.Popen[bytes]

    def finish_preparing(self) -> None:
        """Have the original frontend publish the prepared fixture frame."""
        assert self.parent.stdin is not None
        assert self.parent.stdout is not None
        self.parent.stdin.write(b"m")
        self.parent.stdin.flush()
        assert select.select([self.parent.stdout], [], [], 5)[0]
        assert self.parent.stdout.readline() == b"menu\n"

    def reparent(self) -> None:
        """Exit the actual parent, then observe the frontend's changed ancestry."""
        original = process_identity(self.pid)
        assert self.parent.stdin is not None
        self.parent.stdin.write(b"r")
        self.parent.stdin.flush()
        assert self.parent.wait(timeout=5) == 0
        assert process_identity(self.pid) != original


def _close_owned_frontend(
    parent: subprocess.Popen[bytes], pid: int | None, descriptor: int | None
) -> None:
    """Stop only the pinned fixture and reap its parent, including after adoption."""
    try:
        if pid is not None:
            with suppress(ProcessLookupError):
                os.kill(pid, 15)
        if parent.poll() is None:
            assert parent.stdin is not None
            parent.stdin.write(b"s")
            parent.stdin.flush()
        parent.wait(timeout=5)
        if descriptor is not None:
            assert select.select([descriptor], [], [], 5)[0]
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if parent.stdin is not None:
            parent.stdin.close()
        if parent.stdout is not None:
            parent.stdout.close()


@pytest.fixture
def owned_frontend(tmp_path: Path) -> Iterator[OwnedFrontend]:
    """Own a capability-free frontend beneath an inaccessible sudo monitor."""
    if os.getuid() == 0:
        pytest.skip("the normal observer is an unprivileged application")
    executable = tmp_path / "emulationstation"
    shutil.copyfile(Path(sys.executable).resolve(), executable)
    executable.chmod(0o755)
    setpriv = shutil.which("setpriv")
    assert setpriv is not None
    child = subprocess.Popen(  # noqa: S603 - root only drops to this caller for an owned stdlib fixture.
        owned_root_command(
            setpriv,
            "--reuid",
            str(os.getuid()),
            "--regid",
            str(os.getgid()),
            "--groups",
            ",".join(map(str, os.getgroups())),
            "--inh-caps=-all",
            "--ambient-caps=-all",
            "--bounding-set=-all",
            "--no-new-privs",
            "--",
            "env",
            "PYTHONHOME=" + sys.base_prefix,
            "PYTHONPATH=" + os.pathsep.join(sys.path),
            str(Path(sys.executable).resolve()),
            "-S",
            str(Path(__file__).resolve()),
            str(executable),
        ),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    app_pid: int | None = None
    app_handle: int | None = None
    try:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 5)[0]
        assert child.stdout.readline() == b"ready\n"
        for proc in Path("/proc").iterdir():
            try:
                if proc.name.isdecimal() and (proc / "exe").resolve() == executable:
                    app_pid = int(proc.name)
                    break
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
        assert app_pid is not None
        app_handle = os.pidfd_open(app_pid)
        with pytest.raises(PermissionError):
            Path(f"/proc/{child.pid}/exe").resolve(strict=True)
        with pytest.raises(DiagnosticError, match="identity differs"):
            confined_process(
                app_pid, uid=os.getuid() + 1, gid=os.getgid(), ancestor=os.getpid()
            )
        with pytest.raises(DiagnosticError, match=r"outside.*ancestry"):
            confined_process(
                app_pid, uid=os.getuid(), gid=os.getgid(), ancestor=app_pid
            )
        assert (
            confined_process(
                app_pid, uid=os.getuid(), gid=os.getgid(), ancestor=os.getpid()
            )["capability_free"]
            is True
        )
        yield OwnedFrontend(pid=app_pid, parent=child)
    finally:
        _close_owned_frontend(parent=child, pid=app_pid, descriptor=app_handle)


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
    monkeypatch.setattr(native_frontend, "FRONTEND_READY", ready)
    monkeypatch.setattr(native_frontend, "INPUT_STATUS", status)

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

    monkeypatch.setattr(native_frontend, "launch_process", unavailable)
    monkeypatch.setattr(subprocess, "run", tool)
    assert native_frontend.observe_frontend(results, timeout=5) == 1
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


def _menu_frame(*, populated: bool, background: str = "#121417") -> bytes:
    """Draw a visible menu shell, adding low-contrast labels only when ready."""
    with Image.new("RGB", (64, 32), background) as frame, io.BytesIO() as encoded:
        draw = ImageDraw.Draw(frame)
        draw.line((5, 2, 17, 2), fill="white")
        draw.rectangle((22, 4, 61, 7), outline="blue")
        draw.line((2, 29, 12, 29), fill="white")
        if populated:
            draw.text((25, 8), "Load Core", fill="#1f2124")
            draw.text((25, 18), "Playlists", fill="#1f2124")
        frame.save(encoded, format="PNG")
        return encoded.getvalue()


class FrontendLifecycle(MenuProbe):
    """Keep frontend proc checks and menu cleanup real around synthetic displays."""

    def __init__(self, directory: Path) -> None:
        """Record captures and expose deterministic display-boundary failures."""
        super().__init__(directory)
        self.captures: list[str] = []
        self.return_focus_checks = 0
        self.fault = "none"
        self.ready = directory / "ready"
        self.status = directory / "input.json"
        self.lease = directory / "lease.json"
        self.app_pid = 0
        self.frontend: OwnedFrontend | None = None
        self.pixels = io.BytesIO(_menu_frame(populated=True))
        self.wayland_frames: Iterator[bytes] = iter(())
        self.wayland_attempts = 0
        self.x11_frame: bytes | None = None

    def launch(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Start both actual owned menu groups, refusing the selected late start."""
        self.context = (
            "wayland" if not self.children or self.fault == "x11-fallback" else "gl_sdl"
        )
        if self.fault == "second-client" and self.context == "gl_sdl":
            raise FileNotFoundError
        return super().launch(
            command=command,
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )

    def assert_started_menus_closed(self) -> None:
        """Require every started menu group reaped and its writer stream closed."""
        for child, (stream, _) in zip(self.children, self.streams, strict=True):
            assert child.returncode is not None
            with pytest.raises(ChildProcessError):
                os.waitpid(child.pid, os.WNOHANG)
            assert stream.closed

    def assert_menus_closed(self) -> None:
        """Require both groups reaped and both borrowed writer streams closed."""
        assert len(self.children) == 2
        self.assert_started_menus_closed()
        for protocol in ("wayland", "x11"):
            assert (self.directory / f"retroarch-{protocol}.log").read_text()

    def publish(self, path: Path, data: bytes) -> None:
        """Observe closed started writers even when the second launch was refused."""
        resources.publish_bytes(path, data)
        if path.suffix == ".png":
            self.captures.append(path.name)
        if path.name == "retroarch-x11.log":
            self.assert_started_menus_closed()
            self.withdraw("before")

    def withdraw(self, boundary: str) -> None:
        """Mutate actual lease, flag, status or frontend lifetime at one boundary."""
        if self.fault == boundary + "-exit":
            with os.fdopen(os.pidfd_open(self.app_pid), "rb") as handle:
                os.kill(self.app_pid, 15)
                assert select.select([handle], [], [], 5)[0]
        elif self.fault == boundary + "-flag":
            self.ready.rename(self.directory / "old-ready")
            self.ready.touch()
        elif self.fault == boundary + "-status":
            replacement = self.directory / "replacement.json"
            value = json.loads(self.status.read_text())
            value["input_fds"] = [43]
            replacement.write_text(json.dumps(value))
            subprocess.run(  # noqa: S603 - only the owned replacement status fixture.
                owned_root_command("chown", "0:0", str(replacement)),
                check=True,
                timeout=5,
            )
            replacement.replace(self.status)
        elif self.fault == boundary + "-revoke":
            self.lease.unlink()
        elif self.fault == boundary + "-reparent":
            assert self.frontend is not None
            self.frontend.reparent()

    def return_active(self) -> bool:
        """Delay activation independently of actual menu-group exit and reaping."""
        self.assert_menus_closed()
        assert not list(self.directory.glob("*.working"))
        self.return_focus_checks += 1
        if (
            self.fault in ("return-focus-delayed", "return-focus-revoke")
            and self.return_focus_checks == 1
        ):
            if self.fault == "return-focus-revoke":
                self.lease.unlink()
            return False
        return self.fault != "before-focus" and not (
            self.fault == "during-focus" and "frontend-returned.png" in self.captures
        )

    def run_tool(
        self, args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        """Supply display responses only, after checking actual process lifetimes."""
        if args[0] == "/usr/bin/wlrctl":
            live = [child for child in self.children if child.poll() is None]
            if live:
                if self.fault == "menu-focus" and self.wayland_attempts >= 2:
                    return subprocess.CompletedProcess(args, 0, "other: Other\n", "")
                return subprocess.CompletedProcess(
                    args, 0, "retroarch: RetroArch\n", ""
                )
            if len(self.children) == 2 and not self.return_active():
                return subprocess.CompletedProcess(args, 0, "other: Other\n", "")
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
        return self.screencopy(args)

    def screencopy(self, args: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
        """Model stock grim responses around the real owned menu lifetimes."""
        if len(self.children) == 1 and self.children[0].poll() is None:
            self.wayland_attempts += 1
            if self.wayland_attempts > 1:
                self.withdraw("menu")
            return subprocess.CompletedProcess(
                args, 0, next(self.wayland_frames, self.pixels.getvalue()), b""
            )
        if (
            self.x11_frame is not None
            and len(self.children) == 2
            and self.children[1].poll() is None
        ):
            return subprocess.CompletedProcess(args, 0, self.x11_frame, b"")
        if len(self.children) == 2 and all(
            child.poll() is not None for child in self.children
        ):
            self.assert_menus_closed()
            assert not list(self.directory.glob("*.working"))
            self.withdraw("during")
            if self.fault == "late-capture":
                raise subprocess.CalledProcessError(1, args)
            if self.fault == "late-png":
                return subprocess.CompletedProcess(args, 0, b"not a PNG", b"")
        staged = self.directory / "fixture-frontend.png"
        pixels = (
            staged.read_bytes()
            if not self.children and staged.exists()
            else self.pixels.getvalue()
        )
        return subprocess.CompletedProcess(args, 0, pixels, b"")


def _adapt_menu_display(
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

    monkeypatch.setattr(native_frontend, "Desktop", Display)


def _adapt_frontend_lifecycle(
    lifecycle: FrontendLifecycle, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Adapt external executable/config boundaries without replacing observations."""
    real_run = subprocess.run
    real_resolve = Path.resolve
    real_confined = native_frontend.confined_process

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

    _adapt_menu_display(lifecycle, monkeypatch)
    monkeypatch.setattr(Path, "resolve", executable)
    monkeypatch.setattr(native_frontend, "confined_process", consumer_identity)
    monkeypatch.setattr(native_frontend, "publish_bytes", lifecycle.publish)
    monkeypatch.setattr(native_frontend, "inspect_retroarch_timing", inspect)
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
    monkeypatch.setattr(native_frontend, "FRONTEND_READY", lifecycle.ready)
    monkeypatch.setattr(native_frontend, "INPUT_STATUS", lifecycle.status)
    monkeypatch.setattr(native_frontend, "launch_process", lifecycle.launch)
    _adapt_frontend_lifecycle(lifecycle, monkeypatch)
    try:
        yield lifecycle
    finally:
        lifecycle.close()


def _stage_frontend_resolution(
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


@pytest.mark.parametrize("frame", ["menu", "returned-only"])
def test_display_observer_reviews_the_post_resolution_pre_consumer_frame(
    frontend_lifecycle: FrontendLifecycle, monkeypatch: pytest.MonkeyPatch, frame: str
) -> None:
    """Review the first retained frame, never a later successful return."""
    lifecycle = frontend_lifecycle
    lifecycle.fault = frame
    loading = _stage_frontend_resolution(lifecycle, monkeypatch)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/display")
    monkeypatch.delenv("GOW_NATIVE_KEYBOARD", raising=False)
    directory = lifecycle.directory
    original = process_identity(lifecycle.app_pid)
    assert native_frontend.observe_frontend(directory, timeout=5) == 0
    report = json.loads((directory / "frontend-probe.json").read_bytes())
    assert report["frontend"]["pid"] == lifecycle.app_pid
    assert report["frontend"]["start"] == original[1]
    assert report["frontend"] == report["returned_frontend"]
    assert [receipt["path"] for receipt in report["captures"]] == [
        "frontend-ready.png",
        "retroarch-wayland.png",
        "retroarch-x11.png",
        "frontend-returned.png",
    ]
    assert report["captures"][0]["visual_review"] == "pending"
    menu = lifecycle.pixels.getvalue()
    assert (directory / "frontend-returned.png").read_bytes() == menu
    ready = (directory / "frontend-ready.png").read_bytes()
    assert ready == (menu if frame == "menu" else loading)

    definition = get_case("frontend/display")
    selection = profile_selection("batocera-v44-v3")
    captures = {
        item.name
        for item in definition.evidence(selection)
        if item.name.endswith(".png")
    }
    menu_decision = {
        "accepted": True,
        "content": "frontend menu",
        "description": "Populated menu fixture frame.",
    }
    judgments = dict.fromkeys(
        ("frontend-returned.png", "retroarch-wayland.png", "retroarch-x11.png"),
        menu_decision,
    )
    if frame == "menu":
        validate_case_judgments(
            definition=definition,
            selection=selection,
            judgments={**judgments, "frontend-ready.png": menu_decision},
            captures=captures,
        )
    else:
        with pytest.raises(NativeError, match="expected-content"):
            validate_case_judgments(
                definition=definition,
                selection=selection,
                judgments={
                    **judgments,
                    "frontend-ready.png": {
                        "accepted": True,
                        "content": "Loading theme",
                        "description": "Red loading fixture frame.",
                    },
                },
                captures=captures,
            )
        with pytest.raises(NativeError, match="Every required capture"):
            validate_case_judgments(
                definition=definition,
                selection=selection,
                judgments={"frontend-returned.png": menu_decision},
                captures=captures,
            )


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        ("none", None),
        ("persistent-flat", "Stock Wayland menu entry pane stayed flat until deadline"),
        ("menu-revoke", "InterruptedError"),
        ("menu-status", "Native consumer identity/display changed during capture"),
        ("menu-focus", "Native consumer identity/display changed during capture"),
    ],
)
def test_wayland_menu_capture_refuses_flat_pane_without_waiving_visual_review(
    frontend_lifecycle: FrontendLifecycle,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    error: str | None,
) -> None:
    """Observe original PNG bytes, lease and focus through the public producer."""
    lifecycle = frontend_lifecycle
    lifecycle.fault = fault
    directory = lifecycle.directory
    incomplete = _menu_frame(populated=False)
    populated = lifecycle.pixels.getvalue()
    lifecycle.x11_frame = incomplete
    lifecycle.wayland_frames = iter((incomplete, populated))
    if fault == "persistent-flat":
        # Distinct blank frames must not be mistaken for populated entries.
        later = _menu_frame(populated=False, background="#252728")
        lifecycle.wayland_frames = chain((incomplete,), repeat(later))
        offset = 0.0

        def sleep(delay: float) -> None:
            nonlocal offset
            if lifecycle.wayland_attempts:
                offset += 2
            else:
                time.sleep(delay)

        monkeypatch.setattr(
            native_frontend,
            "time",
            SimpleNamespace(monotonic=lambda: time.monotonic() + offset, sleep=sleep),
        )

    _stage_frontend_resolution(lifecycle, monkeypatch)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/display")
    assert native_frontend.observe_frontend(directory, timeout=5) == (
        0 if error is None else 1
    )
    report = json.loads((directory / "frontend-probe.json").read_text())
    assert report["errors"] == ([] if error is None else [error])
    if error is None:
        assert (directory / "retroarch-wayland.png").read_bytes() == populated
        assert (directory / "retroarch-x11.png").read_bytes() == incomplete
        assert not (directory / "frontend-failure.png").exists()
        assert [receipt["path"] for receipt in report["captures"]] == [
            "frontend-ready.png",
            "retroarch-wayland.png",
            "retroarch-x11.png",
            "frontend-returned.png",
        ]
        assert report["captures"][1]["visual_review"] == "pending"
        lifecycle.assert_menus_closed()
    else:
        assert report["status"] == "failed"
        assert [receipt["path"] for receipt in report["captures"]] == [
            "frontend-ready.png",
        ]
        assert report["consumers"] == []
        assert not (directory / "retroarch-wayland.png").exists()
        assert not (directory / "retroarch-x11.png").exists()
        failure_capture = directory / "frontend-failure.png"
        assert failure_capture.read_bytes() == incomplete
        assert stat.S_IMODE(failure_capture.stat().st_mode) == 0o600
        assert len(lifecycle.children) == 1
        lifecycle.assert_started_menus_closed()
        menu_log = (directory / "retroarch-wayland.log").read_text()
        assert "[GL] Vendor: NVIDIA Corporation" in menu_log


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        ("prepare-exit", "Expected exactly one live owned native frontend executable"),
        ("prepare-flag", "Native frontend/input identity changed during capture"),
        ("prepare-status", "Native frontend/input identity changed during capture"),
        ("prepare-revoke", "InterruptedError"),
        ("prepare-deadline", "Native frontend capture deadline expired"),
    ],
)
def test_observer_cannot_capture_ready_after_losing_the_initial_candidate(
    frontend_lifecycle: FrontendLifecycle,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    error: str,
) -> None:
    """Refuse identity, lease or deadline loss before capture or input."""
    lifecycle = frontend_lifecycle
    lifecycle.fault = fault
    _stage_frontend_resolution(lifecycle, monkeypatch)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/full")
    monkeypatch.setenv("GOW_NATIVE_KEYBOARD", "key-menu-once")
    directory = lifecycle.directory
    assert native_frontend.observe_frontend(directory, timeout=5) == 1
    report = json.loads((directory / "frontend-probe.json").read_bytes())
    assert report["frontend"]["pid"] == lifecycle.app_pid
    assert report["errors"] == [error]
    assert report["captures"] == []
    assert "keyboard_source" not in report
    assert not (directory / "frontend-ready.png").exists()
    assert not lifecycle.children


@pytest.mark.parametrize(
    ("fault", "error", "captures", "consumers"),
    [
        ("none", None, 4, 2),
        ("return-focus-delayed", None, 4, 2),
        ("return-focus-revoke", "InterruptedError", 3, 2),
        ("second-client", "FileNotFoundError", 2, 1),
        (
            "before-exit",
            "Expected exactly one live owned native frontend executable",
            3,
            2,
        ),
        (
            "before-reparent",
            (
                "Native frontend is outside the owned compositor ancestry",
                "Native frontend identity differs from original candidate",
            ),
            3,
            2,
        ),
        ("before-flag", "Native frontend/input identity changed during capture", 3, 2),
        (
            "before-status",
            "Native frontend/input identity changed during capture",
            3,
            2,
        ),
        ("before-revoke", "InterruptedError", 3, 2),
        ("before-focus", "Native frontend return activation deadline expired", 3, 2),
        ("during-exit", "Native frontend/input identity changed during capture", 3, 2),
        (
            "during-reparent",
            (
                "Native frontend is outside the owned compositor ancestry",
                "Native frontend/input identity changed during capture",
            ),
            3,
            2,
        ),
        ("during-flag", "Native frontend/input identity changed during capture", 3, 2),
        (
            "during-status",
            "Native frontend/input identity changed during capture",
            3,
            2,
        ),
        ("during-revoke", "InterruptedError", 3, 2),
        ("during-focus", "Native frontend/input identity changed during capture", 3, 2),
        ("late-capture", "CalledProcessError", 3, 2),
        ("late-png", "Native screenshot has incorrect PNG geometry", 3, 2),
    ],
)
def test_observer_returns_to_original_candidate_only_after_both_menu_groups_close(
    frontend_lifecycle: FrontendLifecycle,
    fault: str,
    error: str | tuple[str, ...] | None,
    captures: int,
    consumers: int,
) -> None:
    """Retain earlier receipts when actual frontend or capture boundaries fail."""
    lifecycle = frontend_lifecycle
    lifecycle.fault = fault
    assert native_frontend.observe_frontend(lifecycle.directory, timeout=10) == (
        0 if error is None else 1
    )
    report = json.loads((lifecycle.directory / "frontend-probe.json").read_text())
    assert report["status"] == ("passed" if error is None else "failed")
    expected_errors = (error,) if isinstance(error, str) else error
    if expected_errors is None:
        assert report["errors"] == []
    else:
        assert len(report["errors"]) == 1
        assert report["errors"][0] in expected_errors
    assert report["frontend"]["pid"] == lifecycle.app_pid
    assert report["frontend"]["capability_free"] is True
    assert report["frontend"]["initialization_candidate"] is True
    assert report["frontend"]["visual_review"] == "pending"
    assert "completed_initialization" not in report["frontend"]
    assert [receipt["path"] for receipt in report["captures"]] == [
        "frontend-ready.png",
        "retroarch-wayland.png",
        "retroarch-x11.png",
        "frontend-returned.png",
    ][:captures]
    assert [consumer["name"] for consumer in report["consumers"]] == [
        "retroarch-wayland",
        "retroarch-x11",
    ][:consumers]
    for child, consumer in zip(lifecycle.children, report["consumers"], strict=True):
        assert consumer["process"]["pid"] == child.pid
        assert consumer["cleanup"]["owned_group_terminated"] is True
        assert consumer["cleanup"]["returncode"] == child.returncode
    for receipt in report["captures"]:
        assert (lifecycle.directory / receipt["path"]).read_bytes() == (
            lifecycle.pixels.getvalue()
        )
    if error is None:
        assert report["returned_frontend"] == report["frontend"]
        assert lifecycle.captures == [
            "frontend-ready.png",
            "retroarch-wayland.png",
            "retroarch-x11.png",
            "frontend-returned.png",
        ]
        if fault == "return-focus-delayed":
            assert lifecycle.return_focus_checks >= 3
    else:
        assert "returned_frontend" not in report
        if fault.startswith("before-"):
            assert lifecycle.captures == [
                "frontend-ready.png",
                "retroarch-wayland.png",
                "retroarch-x11.png",
            ]
    if consumers == 2:
        lifecycle.assert_menus_closed()


def test_opted_in_keyboard_refuses_wrong_policy_before_source_connection(
    frontend_lifecycle: FrontendLifecycle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real frontend lifetime/captures survive refusal before any raw-source API."""
    lifecycle = frontend_lifecycle
    stock = lifecycle.directory / "stock-input.xml"
    stock.write_text(
        '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
        'deviceGUID="-1"><input name="start" type="key" id="32" value="1"/>'
        "</inputConfig></inputList>"
    )
    user = lifecycle.directory / "user-input.xml"
    user.write_text(stock.read_text().replace('id="32"', 'id="13"'))
    monkeypatch.setenv("GOW_NATIVE_KEYBOARD", "key-menu-once")
    monkeypatch.setattr(native_frontend, "USER_KEYBOARD", user)
    monkeypatch.setattr(native_frontend, "STOCK_KEYBOARD", stock)
    before = user.read_bytes()

    assert native_frontend.observe_frontend(lifecycle.directory, timeout=10) == 1

    report = json.loads((lifecycle.directory / "frontend-probe.json").read_text())
    assert report["status"] == "failed"
    assert report["errors"] == [
        "Effective native keyboard start is not uniquely SPACE32"
    ]
    assert [item["path"] for item in report["captures"]] == [
        "frontend-ready.png",
    ]
    assert "keyboard_source" not in report
    assert user.read_bytes() == before
    assert lifecycle.children == []


@contextmanager
def keyboard_peer() -> Iterator[tuple[Path, list[str]]]:
    """Own a short-path Unix peer modeling root replies, never kernel input."""
    phases: list[str] = []
    errors: list[Exception] = []

    def serve(listener: socket.socket) -> None:
        try:
            connection, _ = listener.accept()
            with connection, connection.makefile("rb") as source:
                for line in source:
                    phase = native_frontend.parse_phase(line)
                    phases.append(phase)
                    reply = {
                        "schema": 1,
                        "phase": {"idle": "live", "withdraw": "withdrawn"}.get(
                            phase, phase
                        ),
                        "monotonic_ns": time.monotonic_ns(),
                    }
                    connection.sendall((json.dumps(reply) + "\n").encode())
        except (OSError, ValueError, RuntimeError) as error:
            errors.append(error)

    with (
        tempfile.TemporaryDirectory(prefix="nf-") as directory,
        socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener,
    ):
        control = Path(directory) / "keyboard.sock"
        listener.bind(str(control))
        listener.listen(1)
        listener.settimeout(5)
        worker = threading.Thread(target=serve, args=(listener,))
        worker.start()
        try:
            yield control, phases
        finally:
            worker.join(timeout=6)
            control.unlink()
        assert not worker.is_alive()
        assert errors == []


@pytest.mark.parametrize(
    "failure", ["second-client", "x11-fallback", "x11-window-absent"]
)
def test_one_keyboard_cycle_survives_later_consumer_failure(
    frontend_lifecycle: FrontendLifecycle,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Retain real client phases and PNGs when a later NoCore consumer refuses.

    The Unix peer models root input observations, not kernel input or shortcut
    UI acceptance. The observer's process, capture, configuration and client
    protocol paths remain real.
    """
    lifecycle = frontend_lifecycle
    lifecycle.fault = failure
    _stage_frontend_resolution(lifecycle, monkeypatch)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/full")
    stock = lifecycle.directory / "stock-input.xml"
    stock.write_text(
        '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
        'deviceGUID="-1"><input name="start" type="key" id="32" value="1"/>'
        "</inputConfig></inputList>"
    )
    original_client = native_frontend.KeyboardClient

    monkeypatch.setenv("GOW_NATIVE_KEYBOARD", "key-menu-once")
    monkeypatch.setattr(
        native_frontend, "USER_KEYBOARD", lifecycle.directory / "absent.xml"
    )
    monkeypatch.setattr(native_frontend, "STOCK_KEYBOARD", stock)
    with keyboard_peer() as (control, phases):

        def client(*, deadline: float) -> native_frontend.KeyboardClient:
            return original_client(control, deadline=deadline)

        monkeypatch.setattr(native_frontend, "KeyboardClient", client)
        assert native_frontend.observe_frontend(lifecycle.directory, timeout=3) == 1
    assert phases == ["idle", "down", "up", "withdraw"]
    report = json.loads((lifecycle.directory / "frontend-probe.json").read_text())
    assert report["status"] == "failed"
    expected_error = {
        "second-client": "FileNotFoundError",
        "x11-fallback": "Stock menu context/rendering readiness deadline expired",
        "x11-window-absent": "Native X11 consumer active window deadline expired",
    }[failure]
    assert report["errors"] == [expected_error]
    assert report["keyboard_source"]["status"] == "observed"
    assert report["keyboard_source"]["shortcut_transition"] == "pending-visual-review"
    assert report["keyboard_source"]["visual_review"] == "pending"
    challenge = report["keyboard_source"]
    snapshots = challenge["phases"]
    assert [phase["phase"] for phase in snapshots] == [
        "live",
        "down",
        "up",
        "withdrawn",
    ]
    assert (
        challenge["before"]["captured_monotonic_ns"]
        < snapshots[1]["monotonic_ns"]
        <= snapshots[2]["monotonic_ns"]
        < challenge["after"][0]["captured_monotonic_ns"]
        < challenge["after"][1]["captured_monotonic_ns"]
        < snapshots[3]["monotonic_ns"]
    )
    assert [capture["path"] for capture in report["captures"]] == [
        "frontend-ready.png",
        "frontend-keyboard-before.png",
        "frontend-keyboard-after-1.png",
        "frontend-keyboard-after-2.png",
        "retroarch-wayland.png",
    ]
    for capture in report["captures"]:
        assert (lifecycle.directory / capture["path"]).read_bytes() == (
            lifecycle.pixels.getvalue()
        )
    assert [consumer["display_protocol"] for consumer in report["consumers"]] == [
        "wayland"
    ]
    assert "returned_frontend" not in report
    lifecycle.assert_started_menus_closed()


@pytest.mark.parametrize(
    ("user_xml", "expected", "error"),
    [
        (None, "stock", None),
        ("<inputList/>", "stock", None),
        (
            (
                '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
                'deviceGUID="-1"><input name="start" type="key" id="32" value="1"/>'
                "</inputConfig></inputList>"
            ),
            "userdata",
            None,
        ),
        (
            (
                '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
                'deviceGUID="-1"><input name="start" type="key" id="13" value="1"/>'
                "</inputConfig></inputList>"
            ),
            None,
            "SPACE",
        ),
        (
            (
                '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
                'deviceGUID="-1"/></inputList>'
            ),
            None,
            "SPACE",
        ),
        ("<inputList>", None, "XML"),
    ],
)
def test_effective_keyboard_selection_preserves_and_refuses_user_bindings(
    tmp_path: Path, user_xml: str | None, expected: str | None, error: str | None
) -> None:
    """User keyboard policy wins without a rewrite or an alternative diagnostic key."""
    stock = tmp_path / "stock.xml"
    stock.write_text(
        '<inputList><inputConfig type="keyboard" deviceName="Keyboard" '
        'deviceGUID="-1"><input name="start" type="key" id="32" value="1"/>'
        "</inputConfig></inputList>"
    )
    user = tmp_path / "user.xml"
    if user_xml is not None:
        user.write_text(user_xml)
    before = {path: path.read_bytes() for path in tmp_path.iterdir()}
    if error is not None:
        with pytest.raises(DiagnosticError, match=error):
            inspect_keyboard_configuration(user=user, stock=stock)
    else:
        result = inspect_keyboard_configuration(user=user, stock=stock)
        assert result["selected"] == expected
        assert result["start"] == {"type": "key", "id": 32, "value": 1}
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_keyboard_config_symlink_refuses_without_reading_or_rewriting_target(
    tmp_path: Path,
) -> None:
    """A redirected userdata configuration is not evidence of a selected binding."""
    stock = tmp_path / "stock.xml"
    stock.write_text("<inputList/>")
    target = tmp_path / "foreign.xml"
    target.write_bytes(b"preserve")
    user = tmp_path / "user.xml"
    user.symlink_to(target)
    with pytest.raises(OSError, match="Too many levels"):
        inspect_keyboard_configuration(user=user, stock=stock)
    assert target.read_bytes() == b"preserve"


def _run_owned_frontend_parent() -> int:
    """Run this maintained helper with the fixture's dropped capabilities."""
    executable = sys.argv[1]
    gate_read, gate_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(gate_write)
        os.dup2(gate_read, 0)
        os.close(gate_read)
        os.execv(  # noqa: S606 - the fixture supplies its unique copied interpreter.
            executable,
            [
                executable,
                "-S",
                str(Path(__file__).with_name("native_process_fixture.py")),
                str(Path(executable).parent),
            ],
        )
    os.close(gate_read)
    with os.fdopen(gate_write, "wb", buffering=0) as gate:
        while (request := os.read(0, 1)) == b"m":
            gate.write(request)
        if request != b"r":
            os.waitpid(pid, 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(_run_owned_frontend_parent())


def test_integration_frontend_refuses_lost_producer_before_mode_operations(
    frontend_lifecycle: FrontendLifecycle, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ready pinned frontend cannot pass after required producer evidence is lost."""

    def load_then_remove(path: Path) -> ProducerMode:
        producer = load_producer_mode(path)
        path.unlink()
        return producer

    monkeypatch.setattr(native_frontend, "load_producer_mode", load_then_remove)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/full@720p120")
    directory = frontend_lifecycle.directory
    assert native_frontend.observe_frontend(directory, timeout=10) == 1
    report = json.loads((directory / "frontend-probe.json").read_bytes())
    resolution = json.loads((directory / "resolution-contract.json").read_bytes())
    assert report["status"] == "failed"
    assert report["frontend"]["pid"] == frontend_lifecycle.app_pid
    assert resolution["status"] == "failed"
    assert resolution["original_failure"]["class"] == "FileNotFoundError"
    assert resolution["command_observations"] == []
    assert report["captures"] == []
    assert not (directory / "frontend-ready.png").exists()
    assert not frontend_lifecycle.children
