"""Exercise private bus readiness and refusal against a real owned D-Bus process."""

import fcntl
import os
import select
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import TextIO

import pytest

from batocera_gow.runtime import labwc_session, stock_game_hook, stock_shortcut_service
from batocera_gow.runtime.input_transport import OwnedProcess
from batocera_gow.runtime.labwc_session import NativeSession
from batocera_gow.runtime.native_diagnostics import bus_connection_identity
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session_process import ProcessSupervisor, launch_process


@pytest.fixture
def private_bus(tmp_path: Path) -> Iterator[tuple[dict[str, str], int]]:
    """Own a networkless Unix bus and reap it even if an observation fails."""
    daemon = shutil.which("dbus-daemon")
    if daemon is None or shutil.which("dbus-send") is None:
        pytest.skip("requires dbus-daemon and dbus-send")
    config = tmp_path / "bus.conf"
    address = "unix:path=" + str(tmp_path / "bus")
    config.write_text(
        "<busconfig><type>session</type><listen>"
        + address
        + '</listen><auth>EXTERNAL</auth><policy context="default">'
        '<allow user="*"/><allow own="*"/><allow send_destination="*"/>'
        '<allow receive_sender="*"/></policy></busconfig>',
        encoding="utf-8",
    )
    owner = ProcessSupervisor(launch_process, time.monotonic, time.sleep)
    try:
        child = owner.spawn(
            [daemon, "--nofork", "--print-address=1", "--config-file=" + str(config)],
            stdout=subprocess.PIPE,
        )
        assert child.stdout is not None
        try:
            readable, _, _ = select.select([child.stdout], [], [], 5)
            assert readable, "private bus did not publish readiness"
            assert child.stdout.readline().decode().startswith(address)
            yield dict(os.environ, DBUS_SYSTEM_BUS_ADDRESS=address), child.pid
        finally:
            child.stdout.close()
    finally:
        owner.close()


def test_private_bus_reports_actual_owner_and_missing_name(
    private_bus: tuple[dict[str, str], int],
) -> None:
    """Read actual daemon credentials; an absent hotkey service is not ready."""
    environment, pid = private_bus
    assert bus_connection_identity(environment, "org.freedesktop.DBus") == (
        pid,
        os.getuid(),
    )
    assert bus_connection_identity(environment, "org.batocera.Hotkeygen") is None


def test_unreachable_private_bus_refuses_instead_of_using_host_bus(
    tmp_path: Path,
) -> None:
    """An unavailable selected bus cannot silently become the machine bus."""
    if shutil.which("dbus-send") is None:
        pytest.skip("requires dbus-send")
    environment = dict(
        os.environ, DBUS_SYSTEM_BUS_ADDRESS="unix:path=" + str(tmp_path / "absent")
    )
    with pytest.raises(RuntimeError, match="Private bus owner query failed"):
        bus_connection_identity(environment, "org.batocera.Hotkeygen")


def test_failed_private_bus_prevents_application_and_reaps_owned_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real exited bus dependency refuses before daemon or compositor startup."""
    executable = shutil.which("false")
    assert executable is not None
    sleeper = shutil.which("sleep")
    assert sleeper is not None
    runtime = tmp_path / "application-runtime"
    runtime.mkdir()
    root_runtime = tmp_path / "root-runtime"
    observed: list[list[str]] = []
    children: list[subprocess.Popen[bytes]] = []

    def paths(value: str | Path) -> Path:
        if str(value) == "/run/gow-full-x86-native":
            return root_runtime
        return Path(value)

    def hardware_environment(
        env: Mapping[str, str], **_resources: object
    ) -> dict[str, str]:
        return dict(env)

    def processes(
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        observed.append(list(command))
        assert command[0] in ("dbus-daemon", sleeper)
        child = launch_process(
            [executable] if command[0] == "dbus-daemon" else command,
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )
        children.append(child)
        return child

    def private_udev(
        supervisor: NativeSession,
        *,
        executable: str,
        env: Mapping[str, str],
        log: TextIO,
        resources: ExitStack,
    ) -> subprocess.Popen[bytes]:
        del executable, resources
        # Host udev/GPU discovery are external boundaries. This owned live
        # stand-in must still be reaped when the real bus dependency fails.
        return supervisor.spawn([sleeper, "60"], env=env, stdout=log)

    monkeypatch.setattr(labwc_session, "Path", paths)
    # GPU/audio hardware discovery is outside this host fixture.
    monkeypatch.setattr(
        labwc_session, "prepare_native_environment", hardware_environment
    )
    monkeypatch.setattr(NativeSession, "start_private_udev", private_udev)
    owner = NativeSession(processes, time.monotonic, time.sleep)
    parent, peer = socket.socketpair()
    with parent, peer:
        with pytest.raises(RuntimeError, match="required process exited"):
            owner.run(
                command=("/usr/bin/emulationstation-standalone",),
                env={"GOW_CHILD_RUNTIME": str(runtime), "GOW_SETPRIV": "/unused"},
                selection=ImageSelection("44", "v3", "stock-labwc"),
                uid=os.getuid(),
                gid=os.getgid(),
                groups=os.getgroups(),
                parent=parent,
            )
        parent.sendall(b"borrowed connection survives")
        assert peer.recv(64) == b"borrowed connection survives"
    assert len(observed) == 2
    assert observed[0] == [sleeper, "60"]
    assert observed[1][0] == "dbus-daemon"
    assert all(child.returncode is not None for child in children)
    assert children[-1].returncode == 1
    assert not owner.children
    assert not root_runtime.exists()


@dataclass
class OwnedFinalNode:
    """Kernel-discovery stand-in, confined to the owned lifetime fixture."""

    path: Path


@dataclass
class OwnedFinal:
    """Borrow the actual daemon pin, replacing unavailable device discovery only."""

    process: OwnedProcess
    node: OwnedFinalNode
    closed: bool = False

    def valid(self) -> bool:
        """Keep process identity genuine throughout the display lifetime."""
        return self.process.valid()

    def summary(self) -> dict[str, object]:
        """Supply only this fixture's final-device metadata to the status writer."""
        return {"role": "final", "source_pid": self.process.pid}

    def close(self) -> None:
        """Record release without closing the borrowed daemon pin."""
        self.closed = True


@dataclass
class StockDisplayProcesses:
    """Replace unavailable stock clients with real, independently reaped children."""

    runtime: Path
    sleeper: str
    children: dict[str, subprocess.Popen[bytes]]
    finals: list[OwnedFinal]
    resources: ExitStack
    compositor_command: Sequence[str] | None = None

    def __call__(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Start a real lifetime dependency in place of its unavailable stock client."""
        role = (
            "bus"
            if command[0] == "dbus-daemon"
            else "daemon"
            if command[-4].endswith("stock_hotkeys.py")
            else "compositor"
        )
        if role == "bus":
            (self.runtime / "bus").touch()
        child = launch_process(
            command=self.compositor_command
            if role == "compositor" and self.compositor_command is not None
            else [self.sleeper, "60"],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )
        self.resources.callback(reap_display_child, child)
        self.children[role] = child
        return child

    def bind_boundaries(
        self, supervisor: NativeSession, patch: pytest.MonkeyPatch
    ) -> None:
        """Model unavailable stock runtime preparation and kernel-device discovery."""
        patch.setattr(
            supervisor,
            "start_private_udev",
            partial(self.start_private_udev, supervisor),
        )
        patch.setattr(supervisor, "_final_keyboard", self.final_keyboard)
        # The stand-in compositor is an owned sleep/Python child, not LabWC;
        # no stock public API or compatibility library is loaded by this fixture.
        patch.setattr(labwc_session, "prepare_parent_pointer", unchanged_hardware)
        # Root ownership is an external host boundary here; the separate
        # numeric-root control fixture checks actual ownership and credentials.
        patch.setattr(
            stock_shortcut_service,
            "os",
            SimpleNamespace(**{**vars(os), "chown": self.root_control_owner}),
        )
        patch.setattr(
            labwc_session, "prepare_shortcut_directory", self.shortcut_directory
        )
        patch.setattr(
            stock_shortcut_service,
            "stock_shortcut_inspection",
            self.shortcut_inspection,
        )
        # Keep installation, inode and mount authority real. Only the
        # image's unavailable setpriv/interpreter execution is mapped to the host.
        patch.setattr(
            labwc_session, "RUNTIME_ROOT", Path("build-assets/runtime").resolve()
        )
        patch.setattr(
            stock_game_hook,
            "subprocess",
            SimpleNamespace(run=self.execute_hook),
        )

    def execute_hook(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str],
        capture_output: bool,
        timeout: float,
        check: bool,
    ) -> subprocess.CompletedProcess[bytes]:
        """Execute the actual installed bytes through the host's interpreter."""
        assert command[0] == "/fixture/setpriv"
        assert command[-3] == "--"
        assert command[-1] == "--admission"
        return subprocess.run(  # noqa: S603 - production-admitted installed script, fixed host interpreter.
            [sys.executable, *command[-2:]],
            env={
                **os.environ,
                **env,
                "PYTHONPATH": str(Path("src").resolve()),
            },
            capture_output=capture_output,
            timeout=timeout,
            check=check,
        )

    def root_control_owner(
        self, path: Path, uid: int, gid: int, *, follow_symlinks: bool
    ) -> None:
        """Model only unavailable root ownership, never input or service behavior."""
        assert path == self.runtime / "shortcut-control"
        assert uid == 0
        assert gid == os.getgid()
        assert not follow_symlinks

    def shortcut_directory(self, *, uid: int, gid: int) -> None:
        """Prepare actual ordinary stock state for the host fixture account."""
        path = self.runtime / "evmapy"
        path.mkdir(mode=0o700)
        assert (path.stat().st_uid, path.stat().st_gid) == (uid, gid)

    @contextmanager
    def shortcut_inspection(self, root: Path | None = None) -> Iterator[None]:
        """Use a real owned flock while root ancestry is modeled on the host."""
        assert root == self.runtime
        with (self.runtime / "shortcut-inspection.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def start_private_udev(
        self,
        supervisor: NativeSession,
        *,
        executable: str,
        env: Mapping[str, str],
        log: TextIO,
        resources: ExitStack,
    ) -> subprocess.Popen[bytes]:
        """Replace only the unavailable stock service with an owned real child."""
        del executable, resources
        child = launch_process(
            command=[self.sleeper, "60"],
            env=env,
            stdout=log,
            stderr=None,
            pass_fds=(),
        )
        self.resources.callback(reap_display_child, child)
        supervisor.children.append(child)
        self.children["udev"] = child
        return child

    def assert_closed(self, supervisor: NativeSession) -> None:
        """Check every external lifetime dependency and its private control root."""
        assert self.finals[0].closed
        assert all(child.returncode is not None for child in self.children.values())
        assert not self.runtime.exists()
        assert not supervisor.children

    def final_keyboard(
        self,
        *,
        daemon_pin: OwnedProcess,
        daemon: subprocess.Popen[bytes],
        bus: subprocess.Popen[bytes],
        gid: int,
    ) -> OwnedFinal:
        """Borrow the actual daemon identity, substituting external kernel discovery."""
        del daemon, bus, gid
        final = OwnedFinal(daemon_pin, OwnedFinalNode(Path("/dev/null")))
        self.finals.append(final)
        return final


def reap_display_child(child: subprocess.Popen[bytes]) -> None:
    """Reap each allocated dependency even when owner setup or assertions fail."""
    if child.poll() is None:
        child.terminate()
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=5)
    for stream in (child.stdin, child.stdout, child.stderr):
        if stream is not None:
            stream.close()


def display_tree(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    """Provide owned runtime, home, and immutable stock configuration observations."""
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    root_runtime = tmp_path / "root-runtime"
    home = tmp_path / "home"
    (home / "userdata/system").mkdir(parents=True)
    rules = tmp_path / "stock-rules"
    rules.write_text("<labwc_config/>\n")
    return runtime, root_runtime, home, rules


def unchanged_hardware(env: Mapping[str, str], **_resources: object) -> dict[str, str]:
    """Replace unavailable hardware preparation, retaining its input environment."""
    return dict(env)


def assert_terminal_failure(
    *,
    run: Callable[[], int],
    capture: pytest.CaptureFixture[str],
    terminal_record: str,
) -> None:
    """Check real terminal output, boundedness and descriptor rather than pathname."""
    assert run() == 7
    error = capture.readouterr().err
    assert terminal_record in error
    assert "discarded-prefix" not in error
    assert "untrusted-replacement" not in error
    assert len(error.encode()) <= 16512


@pytest.mark.parametrize(
    "outcome",
    [
        "compositor-exit",
        "compositor-failure",
        "compositor-exit-during-scan",
        "compositor-failure-during-scan",
        "compositor-deadline-during-scan",
        "withdrawal",
        "primary-exit0",
        "primary-exit7",
        "primary-short-exit7",
        "primary-withdrawal",
        "primary-compositor-live",
    ],
)
def test_native_display_lifetime_reaps_dependencies_and_preserves_parent(  # noqa: C901, PLR0915 - exercise real dependency lifetimes with independent cleanup on every transition.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    outcome: str,
) -> None:
    """Exercise real child groups around external stock/device discovery boundaries."""
    sleeper = shutil.which("sleep") or pytest.fail("standalone sleep is required")
    runtime, root_runtime, home, rules = display_tree(tmp_path)
    children: dict[str, subprocess.Popen[bytes]] = {}
    finals: list[OwnedFinal] = []
    admitted: list[dict[str, object]] = []
    withdrawn = False
    transitioned = False
    resources = ExitStack()
    gate = tmp_path / "compositor-failure-gate"
    terminal_record = "owned-terminal-record-" + tmp_path.name

    def paths(value: str | Path) -> Path:
        return {
            "/run/gow-full-x86-native": root_runtime,
            "/home/retro": home,
            "/usr/share/labwc/rc.xml": rules,
        }.get(str(value), Path(value))

    def bus_identity(_env: Mapping[str, str], _name: str) -> tuple[int, int]:
        return children["daemon"].pid, os.getuid()

    def descriptors(_pid: int, _info: os.stat_result) -> list[int]:
        if outcome.startswith("primary") and gate.with_suffix(".withdrawn").exists():
            return []
        if admitted and outcome.endswith("-during-scan"):
            if outcome == "compositor-failure-during-scan":
                gate.touch()
            else:
                children["compositor"].terminate()
            children["compositor"].wait(timeout=5)
            if outcome == "compositor-deadline-during-scan":
                completed_wait = children["compositor"].wait

                def wait_at_deadline(timeout: float | None = None) -> int:
                    """Model exit becoming collectable just after timed wait expiry."""
                    if timeout == labwc_session.DISPLAY_SHUTDOWN_GRACE:
                        command = "owned-compositor"
                        raise subprocess.TimeoutExpired(command, timeout)
                    return completed_wait(timeout=timeout)

                monkeypatch.setattr(children["compositor"], "wait", wait_at_deadline)
            return []
        return [] if withdrawn else [42]

    def step(_seconds: float) -> None:
        nonlocal withdrawn, transitioned
        if outcome.startswith("primary"):
            if admitted and gate.with_suffix(".ready").exists():
                if outcome == "primary-withdrawal":
                    gate.with_suffix(".withdrawn").touch()
                else:
                    gate.touch()
            time.sleep(0.005)
            return
        if outcome.endswith("-during-scan"):
            return
        if not admitted or transitioned:
            time.sleep(_seconds)
            return
        transitioned = True
        if outcome == "withdrawal":
            withdrawn = True
        elif outcome == "compositor-failure":
            # The owned descriptor, not a mutable pathname, is the log authority.
            (runtime / "labwc.log").unlink()
            (runtime / "labwc.log").write_text("untrusted-replacement\n")
            gate.touch()
            children["compositor"].wait(timeout=5)
        elif outcome == "compositor-exit":
            child = children["compositor"]
            child.terminate()
            child.wait(timeout=5)

    original_tick = stock_shortcut_service.StockShortcutService.tick

    def shortcut_tick(service: stock_shortcut_service.StockShortcutService) -> None:
        """No further shortcut dispatch is allowed after the real primary ended."""
        if (
            outcome.startswith("primary")
            and outcome != "primary-withdrawal"
            and gate.with_suffix(".withdrawn").exists()
        ):
            pytest.fail("Shortcut dispatch continued after owned primary exit")
        original_tick(service)

    monkeypatch.setattr(
        stock_shortcut_service.StockShortcutService, "tick", shortcut_tick
    )
    monkeypatch.setattr(labwc_session, "Path", paths)
    monkeypatch.setattr(labwc_session, "prepare_native_environment", unchanged_hardware)
    monkeypatch.setattr(labwc_session, "bus_connection_identity", bus_identity)
    monkeypatch.setattr(labwc_session, "final_input_descriptors", descriptors)
    monkeypatch.setattr(labwc_session, "write_status", admitted.append)
    assets = Path("build-assets/runtime").resolve()
    compositor_command: list[str] | None = None
    fixtures = Path(__file__).with_name("native_executable_fixtures")
    if outcome.startswith("primary"):
        assets = tmp_path / "assets"
        assets.mkdir()
        shutil.copyfile(fixtures / "compositor_primary.py", assets / "runtime.py")
        shutil.copyfile(
            Path("build-assets/runtime/stock_game_hook.py"),
            assets / "stock_game_hook.py",
        )
        compositor_command = [
            sys.executable,
            str(fixtures / "compositor_primary.py"),
            "compositor",
            str(assets / "runtime.py"),
        ]
    elif outcome in ("compositor-failure", "compositor-failure-during-scan"):
        compositor_command = [
            sys.executable,
            str(fixtures / "compositor_failure.py"),
            str(gate),
            terminal_record,
        ]
    stock = StockDisplayProcesses(
        runtime=root_runtime,
        sleeper=sleeper,
        children=children,
        finals=finals,
        resources=resources,
        compositor_command=compositor_command,
    )
    owner = NativeSession(stock, time.monotonic, step)
    stock.bind_boundaries(owner, monkeypatch)
    monkeypatch.setattr(labwc_session, "RUNTIME_ROOT", assets)
    parent, peer = socket.socketpair()
    with resources, parent, peer:

        def run() -> int:
            return owner.run(
                command=("/usr/bin/emulationstation-standalone",),
                env={
                    "GOW_CHILD_RUNTIME": str(runtime),
                    "GOW_SETPRIV": "/fixture/setpriv",
                    "GOW_TEST_PRIMARY_GATE": str(gate),
                    "GOW_TEST_PRIMARY_MODE": outcome,
                },
                selection=ImageSelection("44", "v3", "stock-labwc"),
                uid=os.getuid(),
                gid=os.getgid(),
                groups=os.getgroups(),
                parent=parent,
            )

        if outcome.startswith("primary") and outcome not in (
            "primary-withdrawal",
            "primary-compositor-live",
        ):
            assert run() == (7 if outcome.endswith("7") else 0)
        elif outcome in (
            "compositor-exit",
            "compositor-exit-during-scan",
            "compositor-deadline-during-scan",
        ):
            assert run() == -15
        elif outcome in ("compositor-failure", "compositor-failure-during-scan"):
            assert_terminal_failure(
                run=run, capture=capsys, terminal_record=terminal_record
            )
        else:
            with pytest.raises(
                RuntimeError, match=r"required process|admission|primary"
            ):
                run()
        parent.sendall(b"still borrowed")
        assert peer.recv(64) == b"still borrowed"
    assert admitted[0]["route"] == "stock-final-keyboard-to-LabWC-libinput"
    assert admitted[0]["input_fds"] == [42]
    stock.assert_closed(owner)
    if outcome.startswith("primary"):
        primary_pid = int(gate.with_suffix(".ready").read_text(encoding="ascii"))
        with pytest.raises(ProcessLookupError):
            os.kill(primary_pid, 0)
    assert (
        home / "userdata/system/.config/labwc/rc.xml"
    ).read_bytes() == rules.read_bytes()


@pytest.mark.parametrize(
    "state", ["safe", "existing-control", "unsafe-data", "symlink-data"]
)
def test_private_udev_tree_validates_owned_endpoints_without_repair(
    tmp_path: Path, state: str
) -> None:
    """Use actual root-owned directories; reject preexisting/unsafe state unchanged."""
    directory = tmp_path / "udev"
    directory.mkdir(mode=0o755)
    data = directory / "data"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "sentinel").write_bytes(b"never change unrelated data")
    if state == "symlink-data":
        data.symlink_to(outside, target_is_directory=True)
    else:
        data.mkdir(mode=0o777 if state == "unsafe-data" else 0o755)
        if state == "unsafe-data":
            data.chmod(0o777)
    if state == "existing-control":
        (directory / "control").write_bytes(b"existing service endpoint")
    sudo = shutil.which("sudo")
    assert sudo is not None
    subprocess.run(  # noqa: S603 - exact owned directory and entry only, no target following.
        [sudo, "-n", "chown", "-h", "0:0", str(directory), str(data)],
        check=True,
        timeout=5,
    )
    try:
        before = {path.name: path.lstat() for path in directory.iterdir()}
        if state == "safe":
            labwc_session.prepare_private_udev_directory(directory)
        elif state == "symlink-data":
            with pytest.raises(OSError, match=r"Not a directory|Too many levels"):
                labwc_session.prepare_private_udev_directory(directory)
        else:
            error = (
                "existing udev control" if state == "existing-control" else "udev data"
            )
            with pytest.raises(RuntimeError, match=error):
                labwc_session.prepare_private_udev_directory(directory)
        assert {path.name: path.lstat() for path in directory.iterdir()} == before
        assert (outside / "sentinel").read_bytes() == b"never change unrelated data"
        if state == "existing-control":
            assert (directory / "control").read_bytes() == b"existing service endpoint"
    finally:
        subprocess.run(  # noqa: S603 - restore fixture ownership, never follow its symlink.
            [
                sudo,
                "-n",
                "chown",
                "-h",
                f"{os.getuid()}:{os.getgid()}",
                str(directory),
                str(data),
            ],
            check=True,
            timeout=5,
        )
