"""Exercise owned input acquisition with real descriptors and confined metadata.

Kernel ioctl, pidfd_getfd, device creation and classifier execution are explicit
external boundaries. These tests do not qualify uinput or stock/native consumers.
"""

import array
import base64
import ctypes
import errno
import fcntl
import json
import os
import select
import shutil
import signal
import socket
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Literal

import pytest

from batocera_gow.runtime import input_transport as broker
from batocera_gow.runtime import legacy_input as supervision
from batocera_gow.runtime.native_transport_diagnostic import TransportDiagnostic

EXECUTABLE_FIXTURES = Path(__file__).with_name("input_executable_fixtures")


class ProbeExecutable(Path):
    """Resolve the packaged probe's interpreter alias to the local interpreter."""

    def samefile(self, other_path: str | os.PathLike[str]) -> bool:
        """Compare real inodes after mapping the synthetic process's executable."""
        executable = (
            sys.executable if str(other_path) == "/usr/bin/python3" else other_path
        )
        return super().samefile(executable)


class TemporaryEventNode(broker.EventNode):
    """Replace privileged node creation, retaining real inode/open/cleanup checks."""

    # The fixture substitutes a regular file for the base's privileged device.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, path: Path, *, created: bool, after_open: Callable[[], None]
    ) -> None:
        """Allocate an ordinary owned file instead of calling mknod."""
        self.path: Path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"unconsumed-event-data")
        self.created: bool = created
        self.identity: tuple[int, int, int] | None = broker.node_identity(path.lstat())
        self.after_open: Callable[[], None] = after_open
        self.opened: list[int] = []

    def open(self) -> int:
        """Use the production inode check, then expose a kernel-race boundary."""
        descriptor = super().open()
        self.opened.append(descriptor)
        self.after_open()
        return descriptor


class AcquisitionEnvironment:
    """Provide confined kernel metadata and external classifier responses."""

    def __init__(self, root: Path) -> None:
        """Own a real pidfd and creator independently of the source under test."""
        self.root: Path = root
        self.event: Path = root / "sys/devices/virtual/input/input7/event9"
        self.event.mkdir(parents=True)
        (self.event / "dev").write_text("13:73\n", encoding="utf-8")
        self.runtime: Path = root / "runtime"
        self.runtime.mkdir()
        (self.runtime / "suite-gamepad.json").write_text(
            json.dumps(
                {
                    "name": "suite controller",
                    "bus": 3,
                    "vendor": 4,
                    "product": 5,
                    "version": 6,
                }
            ),
            encoding="utf-8",
        )
        self.cmdline: Path = root / "cmdline"
        self.cmdline.write_bytes(
            b"/usr/bin/python3\0"
            + os.fsencode(self.runtime / "emulator_probe.py")
            + b"\0"
        )
        self.records: Path = root / "udev-data"
        self.keyboard_codes: tuple[int, ...] = ()
        self.records.mkdir(mode=0o700)
        self.label: bytes = b"ordinary controller"
        self.identity: tuple[int, ...] = (3, 4, 5, 6)
        self.kernel_name: str = "input7"
        self.created: bool = True
        self.nodes: list[TemporaryEventNode] = []
        self.duplicates: list[int] = []
        self.notifications: list[dict[str, str]] = []
        self.classification: str = "ID_INPUT=1\nID_INPUT_KEY=1\n"
        self.after_open: Callable[[], None] = lambda: None
        self.after_duplicate: Callable[[], None] = lambda: None
        self.after_classify: Callable[[], None] = lambda: None
        self.on_notification: Callable[[str], None] = lambda _action: None
        self.failed_notification: str | None = None
        self.duplicate_error: int | None = None
        self.duplicate_from: int | None = None
        self.ioctl_error: int | None = None
        self.original_open: Callable[..., int] = os.open
        self.process: broker.OwnedProcess = broker.OwnedProcess(os.getpid())
        try:
            self.creator: int = os.open(os.devnull, os.O_RDONLY | os.O_CLOEXEC)
        except BaseException:
            self.process.close()
            raise

    def path(self, value: str | os.PathLike[str]) -> Path:
        """Map only device/sysfs/probe paths; leave real proc stat reads intact."""
        path = Path(value)
        if path == Path("/dev/uinput"):
            return Path(os.devnull)
        if str(path).startswith(("/sys/devices/virtual/input", "/dev/input")):
            return self.root / path.relative_to("/")
        if path == Path(f"/proc/{self.process.pid}/cmdline"):
            return self.cmdline
        if path.name == "exe" and path.parent.parent == Path("/proc"):
            return ProbeExecutable(path)
        return path

    def open(
        self,
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        """Confine the real OwnedRecord directory without changing its lifecycle."""
        target = self.records if path == "/run/udev/data" else path
        return self.original_open(target, flags, mode, dir_fd=dir_fd)

    def node(self, path: Path, devt: int, gid: int) -> TemporaryEventNode:
        """Create an ordinary inode at the configured device-creation boundary."""
        del devt, gid
        node = TemporaryEventNode(
            path, created=self.created, after_open=self.after_open
        )
        self.nodes.append(node)
        return node

    def ioctl(
        self,
        descriptor: int,
        request: int,
        data: "bytearray | array.array[int]",
        mutate: Literal[True],
    ) -> int:
        """Fill real mutable ioctl buffers with external device identities."""
        assert mutate is True
        os.fstat(descriptor)
        if self.ioctl_error is not None:
            raise OSError(self.ioctl_error, "kernel ioctl refused")
        if request == 0x80204521:
            assert isinstance(data, bytearray)
            data[:] = bytes(32)
            for code in self.keyboard_codes:
                if 0 <= code < 256:
                    data[code // 8] |= 1 << (code % 8)
            return 0
        if isinstance(data, array.array):
            data[:] = array.array("H", self.identity)
        else:
            value = (
                self.kernel_name.encode("ascii")
                if request == 0x8080552C
                else self.label
            )
            data[: len(value) + 1] = value + b"\0"
        return 0

    def syscall(self, number: int, pidfd: int, descriptor: int, flags: int) -> int:
        """Transfer a real duplicate at pidfd_getfd, never a made-up descriptor."""
        del number, descriptor, flags
        os.fstat(pidfd)
        if self.duplicate_error is not None:
            ctypes.set_errno(self.duplicate_error)
            return -1
        original = self.creator if self.duplicate_from is None else self.duplicate_from
        duplicate = os.dup(original)
        self.duplicates.append(duplicate)
        self.after_duplicate()
        return duplicate

    def run(
        self,
        command: list[str],
        *,
        capture_output: bool,
        timeout: int,
        check: bool,
        text: bool = False,
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        """Supply classifier output and retain decoded external advertisements."""
        del capture_output, timeout, check, text
        if command[0] == "/usr/bin/udevadm":
            self.after_classify()
            return subprocess.CompletedProcess(command, 0, self.classification, "")
        payload = base64.b64decode(command[2]).decode("ascii")
        self.notifications.append(
            dict(field.split("=", 1) for field in payload.split("\0") if field)
        )
        action = self.notifications[-1]["ACTION"]
        self.on_notification(action)
        failed = action == self.failed_notification
        return subprocess.CompletedProcess(
            command, int(failed), b"", b"fixture notification failed" if failed else b""
        )

    def source(
        self, *, suite: bool = False, publish_shortcuts: bool = False
    ) -> broker.Source:
        """Transfer a freshly duplicated creator to production acquisition."""
        return broker.Source(
            self.process,
            (19, os.dup(self.creator)),
            "input7",
            os.getgid(),
            suite=suite,
            publish_shortcuts=publish_shortcuts,
        )

    def close(self) -> None:
        """Release fixture ownership, separately from transferred source ownership."""
        os.close(self.creator)
        self.process.close()


@pytest.fixture
def acquisition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[AcquisitionEnvironment]:
    """Keep all source checks intact while replacing privileged external APIs."""
    environment = AcquisitionEnvironment(tmp_path)
    try:
        monkeypatch.setattr(broker, "Path", environment.path)
        monkeypatch.setattr(broker, "RUNTIME_ROOT", environment.runtime)
        monkeypatch.setattr(broker, "EventNode", environment.node)
        monkeypatch.setattr(broker.LIBC, "syscall", environment.syscall)
        monkeypatch.setattr(fcntl, "ioctl", environment.ioctl)
        monkeypatch.setattr(os, "open", environment.open)
        monkeypatch.setattr(subprocess, "run", environment.run)
        yield environment
    finally:
        environment.close()


def assert_closed(descriptors: list[int]) -> None:
    """Require kernel EBADF, rather than trusting a collaborator's close count."""
    for descriptor in descriptors:
        with pytest.raises(OSError, match="Bad file descriptor") as caught:
            os.fstat(descriptor)
        assert caught.value.errno == errno.EBADF


@pytest.mark.parametrize("owned_node", [False, True])
def test_shortcut_acquisition_retains_reader_and_keeps_private_pins_out_of_summary(
    acquisition: AcquisitionEnvironment, *, owned_node: bool
) -> None:
    """Ordinary devices retain readable data but receive no invented classification."""
    acquisition.created = owned_node
    source = acquisition.source()
    try:
        assert source.valid()
        assert source.reader is not None
        assert source.creator is not None
        assert os.read(source.reader, 64) == b"unconsumed-event-data"
        assert source.summary() == {
            "sysname": "input7",
            "name": "ordinary controller",
            "node": str(acquisition.root / "dev/input/event9"),
            "source_pid": os.getpid(),
            "role": "shortcut",
        }
        assert list(acquisition.records.iterdir()) == []
        assert acquisition.notifications == []
        assert_closed(acquisition.duplicates)
        transferred = [source.creator, source.reader]
    finally:
        source.close()
    assert_closed(transferred)
    assert acquisition.nodes[0].path.exists() is not owned_node
    assert not source.valid()
    os.fstat(acquisition.creator)
    assert acquisition.process.valid()


def test_legacy_broker_publishes_owned_shortcut_and_revokes_before_closing(
    acquisition: AcquisitionEnvironment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep discovering admitted sources past an unreadable candidate."""
    acquisition.keyboard_codes = (139,)

    def application(process: broker.OwnedProcess, uid: int, gid: int) -> None:
        """Model only the appliance credential boundary absent on this test host."""
        assert process.valid()
        assert uid == os.getuid()
        assert gid == os.getgid()

    monkeypatch.setattr(supervision, "verify_application", application)
    owner = supervision.Broker(
        ["fixture-legacy-session"],
        (os.getuid(), os.getgid()),
        broker.start_process,
        lambda: 0.0,
        lambda _seconds: None,
    )
    directory = Path(f"/proc/{acquisition.process.pid}/fd")
    candidate = directory / str(acquisition.creator)
    denied = directory / "0"
    stat_path, list_directory = Path.stat, Path.iterdir

    def metadata(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == denied:
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), path)
        return stat_path(path, follow_symlinks=follow_symlinks)

    def entries(path: Path) -> Iterator[Path]:
        return iter((denied, candidate)) if path == directory else list_directory(path)

    monkeypatch.setattr(Path, "stat", metadata)
    monkeypatch.setattr(Path, "iterdir", entries)
    source: broker.Source | None = None
    try:
        owner.discover_process(acquisition.process, Path(os.devnull).stat().st_rdev)
        source = owner.sources["input7"]
        assert source.reader is not None
        assert source.creator is not None
        transferred = [source.reader, source.creator]
        record = acquisition.records / "c13:73"
        assert record.read_bytes() == b"E:ID_INPUT=1\nE:ID_INPUT_KEY=1\n"
        assert [event["ACTION"] for event in acquisition.notifications] == ["add"]
        assert source.summary()["role"] == "shortcut"
        assert source.summary()["udev_properties"] == {
            "ID_INPUT": "1",
            "ID_INPUT_KEY": "1",
        }
        boundaries: list[tuple[bool, bool]] = []

        def withdrawing(action: str) -> None:
            assert action == "remove"
            for descriptor in transferred:
                os.fstat(descriptor)
            boundaries.append((acquisition.nodes[0].path.exists(), record.exists()))

        acquisition.on_notification = withdrawing
        owner.revoke("input7")
        assert boundaries == [(True, False)]
        assert not owner.sources
        assert not record.exists()
        assert not acquisition.nodes[0].path.exists()
        assert_closed(transferred)
        assert acquisition.process.valid()
    finally:
        owner.close_sources()


@pytest.mark.parametrize(
    ("route", "actor"),
    [
        ("canonical", "direct"),
        ("canonical", "wrong-command"),
        ("canonical", "nested"),
        ("frontend/full", "direct"),
        ("duckstation/unknown", "direct"),
        ("mrboom/wayland", "direct"),
        ("wrong-version", "direct"),
        ("ordinary", "direct"),
        ("raw", "direct"),
    ],
)
def test_legacy_suite_classification_requires_exact_dispatch_and_owned_probe(
    acquisition: AcquisitionEnvironment,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    actor: str,
) -> None:
    """Read the real creator's argv and ancestry before advertising the pad."""
    acquisition.label = b"suite controller"
    acquisition.classification = "ID_INPUT=1\nID_INPUT_JOYSTICK=1\n"
    runtime = acquisition.runtime
    entrypoint = str(runtime / "entrypoint.sh")
    probe = runtime / "emulator_probe.py"
    fixture = EXECUTABLE_FIXTURES / "acquisition_tree.py"
    shutil.copyfile(fixture, probe)
    case = "duckstation/opengl" if route in ("canonical", "wrong-version") else route
    command = [
        entrypoint,
        "/usr/bin/python3",
        str(runtime / "integration.py"),
        "run",
        case,
        "--manifest-version",
        "0" if route == "wrong-version" else "1",
    ]
    if route == "ordinary":
        command = [entrypoint, str(runtime / "frontend.sh")]
    elif route == "raw":
        command = [entrypoint, "/usr/bin/python3", str(probe)]
    monkeypatch.setattr(supervision, "RUNTIME_ROOT", runtime)
    # Appliance UID and capability checks are outside this local process fixture.
    monkeypatch.setattr(supervision, "verify_application", lambda *_args: None)
    # A valid case environment alone must never authorize joystick metadata.
    monkeypatch.setenv("GOW_EMULATOR_CASE", "psx-duckstation")
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "duckstation/opengl")
    owner = supervision.Broker(
        command=command,
        identity=(os.getuid(), os.getgid()),
        process_factory=broker.start_process,
        monotonic=lambda: 0.0,
        sleep=lambda _seconds: None,
    )
    record = acquisition.records / "c13:73"
    with (
        bounded_child(
            [sys.executable, str(fixture), "suite-session", actor, str(probe)]
        ) as session,
        ExitStack() as cleanup,
    ):
        assert session.stdout is not None
        assert select.select([session.stdout], [], [], 5)[0], "probe did not start"
        pid, descriptor = map(int, session.stdout.readline().split())
        tree = broker.ProcessTree(session)
        owner.tree = tree
        cleanup.callback(tree.close)
        cleanup.callback(owner.close_sources)
        tree.scan()
        creator = tree.records[pid]
        owner.acquire_source(
            process=creator,
            descriptor=Path(f"/proc/{pid}/fd/{descriptor}"),
            uinput=Path(os.devnull).stat().st_rdev,
        )
        source = owner.sources["input7"]
        assert source.valid()
        if (route, actor) == ("canonical", "direct"):
            assert record.read_bytes() == b"E:ID_INPUT=1\nE:ID_INPUT_JOYSTICK=1\n"
            assert source.summary()["udev_properties"] == {
                "ID_INPUT": "1",
                "ID_INPUT_JOYSTICK": "1",
            }
        else:
            assert "udev_properties" not in source.summary()
            assert not record.exists()
    assert not record.exists()
    assert not acquisition.nodes[0].path.exists()


def test_legacy_loop_withdraws_publication_after_original_creator_exit(
    acquisition: AcquisitionEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real creator exit drives production revoke before borrowed pins close."""
    acquisition.keyboard_codes = (139,)
    child = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.buffer.read(1)"],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    application = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    acquisition.process.close()
    acquisition.process = broker.OwnedProcess(child.pid)
    owner = supervision.Broker(
        ["fixture-legacy-session"],
        (os.getuid(), os.getgid()),
        broker.start_process,
        lambda: 0.0,
        lambda _seconds: setattr(owner, "stopping", True),
    )
    tree = broker.ProcessTree(application)
    owner.tree = tree
    owner.closing_deadline = 1.0
    monkeypatch.setattr(broker, "STATUS", acquisition.root / "transport-status.json")
    try:
        source = acquisition.source(publish_shortcuts=True)
        owner.sources[source.sysname] = source
        assert (acquisition.records / "c13:73").is_file()
        assert child.stdin is not None
        child.stdin.close()
        assert child.wait(timeout=3) == 0
        assert not source.valid()
        parent, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with parent, peer:
            assert owner.supervise_loop(application, application, parent) == (
                128 + signal.SIGTERM
            )
        assert not owner.sources
        assert not list(acquisition.records.iterdir())
        assert not acquisition.nodes[0].path.exists()
        assert [event["ACTION"] for event in acquisition.notifications] == [
            "add",
            "remove",
        ]
        assert not broker.live(acquisition.process.fd)
    finally:
        owner.close_sources()
        tree.close()
        for process in (child, application):
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=3)


@contextmanager
def legacy_fault_children(
    acquisition: AcquisitionEnvironment,
) -> Iterator[tuple[subprocess.Popen[bytes], subprocess.Popen[bytes]]]:
    """Own real creator/application children and pin the creator independently."""
    with ExitStack() as cleanup:
        creator = subprocess.Popen(
            [sys.executable, "-c", "import sys; sys.stdin.buffer.read(1)"],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cleanup.callback(creator.wait, timeout=3)
        cleanup.callback(creator.terminate)
        assert creator.stdin is not None
        cleanup.callback(creator.stdin.close)
        application = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cleanup.callback(application.wait, timeout=3)
        cleanup.callback(application.terminate)
        acquisition.process.close()
        acquisition.process = broker.OwnedProcess(creator.pid)
        yield creator, application


@contextmanager
def acknowledged_final(
    owner: supervision.Broker,
    source: broker.Source,
    acquisition: AcquisitionEnvironment,
) -> Iterator[tuple[socket.socket, socket.socket]]:
    """Keep a real transferred reader live across acknowledged source withdrawal."""
    with ExitStack() as cleanup:
        parent, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        cleanup.enter_context(parent)
        cleanup.enter_context(peer)
        owner.sources[source.sysname] = source
        owner.connection = parent
        cleanup.callback(owner.close_sources)
        assert source.final
        broker.send_message(peer, {"op": "ready"})
        owner.receive_worker_messages(parent)
        owner.handoff_sources(parent)
        received = array.array("i")
        data, ancillary, _flags, _address = peer.recvmsg(
            8192, socket.CMSG_SPACE(received.itemsize)
        )
        for level, kind, payload in ancillary:
            assert (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS)
            received.frombytes(payload)
        for descriptor in received:
            cleanup.callback(os.close, descriptor)
        assert len(received) == 1
        assert json.loads(data) == {"op": "add", "source": source.sysname}
        broker.send_message(peer, {"op": "source_ready", "source": source.sysname})
        owner.receive_worker_messages(parent)
        owner.publish()
        assert json.loads(broker.STATUS.read_text())["ready"] is True
        transferred = [source.creator, source.reader]
        yield parent, peer
        assert json.loads(peer.recv(8192)) == {
            "op": "remove",
            "source": source.sysname,
        }
        for transferred_descriptor in transferred:
            assert transferred_descriptor is not None
            assert_closed([transferred_descriptor])
        os.fstat(received[0])
        assert json.loads(broker.STATUS.read_text())["ready"] is False
        assert not owner.sources
        assert not list(acquisition.records.iterdir())
        assert not acquisition.nodes[0].path.exists()
        assert [event["ACTION"] for event in acquisition.notifications] == [
            "add",
            "remove",
        ]


@pytest.mark.parametrize(
    ("phase_status", "terminal", "expected_error"),
    [
        pytest.param("terminal-fault", True, None, id="legacy-fault"),
        pytest.param("running", True, None, id="running-terminal"),
        pytest.param("passed", True, None, id="passed-terminal"),
        pytest.param(
            "terminal-fault",
            False,
            "input transport readiness timed out",
            id="nonterminal-fault",
        ),
        pytest.param(
            "failed", True, "input transport readiness timed out", id="failed-terminal"
        ),
        pytest.param(
            "aborted",
            True,
            "input transport readiness timed out",
            id="aborted-terminal",
        ),
        pytest.param(
            "passed",
            False,
            "input transport readiness timed out",
            id="nonterminal-passed",
        ),
        pytest.param(
            "terminal-fault",
            True,
            "input worker closed while application remained running",
            id="worker-closing-bound",
        ),
    ],
)
def test_legacy_diagnostic_withdrawal_preserves_lifecycle_deadlines(
    acquisition: AcquisitionEnvironment,
    monkeypatch: pytest.MonkeyPatch,
    phase_status: str,
    expected_error: str | None,
    *,
    terminal: bool,
) -> None:
    """A real final-creator exit must not restart startup after successful handoff."""
    acquisition.label = b"batocera hotkeys"
    with legacy_fault_children(acquisition) as (creator, application):
        elapsed = 0.0
        phase_calls = 0
        closing_failure = expected_error == (
            "input worker closed while application remained running"
        )

        def sleep(seconds: float) -> None:
            nonlocal elapsed
            elapsed += seconds
            if phase_calls == 2 and not closing_failure:
                application.terminate()
                application.wait(timeout=3)

        owner = supervision.Broker(
            ["fixture-legacy-session"],
            (os.getuid(), os.getgid()),
            broker.start_process,
            lambda: elapsed,
            sleep,
        )
        tree = broker.ProcessTree(application)
        owner.tree = tree
        monkeypatch.setattr(
            broker, "STATUS", acquisition.root / "transport-status.json"
        )
        monkeypatch.setattr(owner, "discover", lambda: None)
        try:
            source = acquisition.source(publish_shortcuts=True)
            with acknowledged_final(owner, source, acquisition) as (parent, peer):
                diagnostic = TransportDiagnostic.__new__(TransportDiagnostic)
                diagnostic.status, diagnostic.terminal = "running", False
                owner.transport = diagnostic

                def complete_phase() -> None:
                    """Supply the diagnostic result, retaining real revoke/poll/IPC."""
                    nonlocal elapsed, phase_calls
                    phase_calls += 1
                    if phase_calls == 1:
                        elapsed = 31.0
                        creator.kill()
                        assert creator.wait(timeout=3) == -signal.SIGKILL
                        assert not source.valid()
                        diagnostic.status, diagnostic.terminal = phase_status, terminal
                        if closing_failure:
                            peer.shutdown(socket.SHUT_WR)
                    elif closing_failure and phase_calls == 3:
                        closing_deadline = owner.closing_deadline
                        assert closing_deadline is not None
                        assert closing_deadline == pytest.approx(35.05)
                        elapsed = closing_deadline

                monkeypatch.setattr(owner, "tick_diagnostic", complete_phase)
                # Both real poll targets remain live through the post-revoke
                # deadline check; neither exit shortcut can hide a false timeout.
                if expected_error is None:
                    assert owner.supervise_loop(application, application, parent) == (
                        -signal.SIGTERM
                    )
                else:
                    with pytest.raises(RuntimeError, match=expected_error):
                        owner.supervise_loop(application, application, parent)
                    assert application.poll() is None
        finally:
            tree.close()


@pytest.mark.parametrize(
    ("publish_shortcuts", "keys", "published"),
    [
        (False, (139,), False),
        (True, (), False),
        (True, (0,), False),
        (True, (1,), True),
        (True, (139,), True),
        (True, (255,), True),
        (True, (256,), False),
        (True, (316,), False),
    ],
)
def test_shortcut_publication_requires_legacy_policy_and_real_keyboard_keys(
    acquisition: AcquisitionEnvironment,
    *,
    publish_shortcuts: bool,
    keys: tuple[int, ...],
    published: bool,
) -> None:
    """Metadata capability dispatch neither consumes events nor classifies buttons."""
    acquisition.keyboard_codes = keys
    source = acquisition.source(publish_shortcuts=publish_shortcuts)
    record = acquisition.records / "c13:73"
    try:
        assert source.reader is not None
        assert os.read(source.reader, 64) == b"unconsumed-event-data"
        assert record.exists() is published
        assert source.summary().get("udev_properties") == (
            {"ID_INPUT": "1", "ID_INPUT_KEY": "1"} if published else None
        )
        assert [event["ACTION"] for event in acquisition.notifications] == (
            ["add"] if published else []
        )
    finally:
        source.close()
    assert not record.exists()
    assert not acquisition.nodes[0].path.exists()
    assert [event["ACTION"] for event in acquisition.notifications] == (
        ["add", "remove"] if published else []
    )


@pytest.mark.parametrize("failure", ["wrong-class", "borrowed-node"])
def test_legacy_keyboard_publication_refuses_unproved_class_or_node(
    acquisition: AcquisitionEnvironment, failure: str
) -> None:
    """A legacy opt-in cannot fabricate classification or adopt an existing node."""
    acquisition.keyboard_codes = (139,)
    if failure == "wrong-class":
        acquisition.classification = "ID_INPUT=1\nID_INPUT_JOYSTICK=1\n"
    else:
        acquisition.created = False
    with pytest.raises(RuntimeError):
        acquisition.source(publish_shortcuts=True)
    assert not list(acquisition.records.iterdir())
    assert not acquisition.notifications
    assert acquisition.nodes[0].path.exists() is (failure == "borrowed-node")
    assert_closed([*acquisition.nodes[0].opened, *acquisition.duplicates])


@pytest.mark.parametrize("suite", [False, True])
def test_owned_final_device_publishes_required_key_class_and_withdraws_it(
    acquisition: AcquisitionEnvironment, *, suite: bool
) -> None:
    """A final hotkey device publishes classifier-derived keys, not joystick flags."""
    acquisition.label = b"batocera hotkeys"
    source = acquisition.source(suite=suite, publish_shortcuts=True)
    record = acquisition.records / "c13:73"
    try:
        assert record.read_bytes() == b"E:ID_INPUT=1\nE:ID_INPUT_KEY=1\n"
        summary = source.summary()
        assert summary["role"] == "final"
        assert summary["udev_properties"] == {"ID_INPUT": "1", "ID_INPUT_KEY": "1"}
        assert summary["udev_classifier_path"] == "/usr/bin/udevadm"
        assert set(summary) == {
            "sysname",
            "name",
            "node",
            "source_pid",
            "role",
            "udev_properties",
            "udev_classifier_path",
        }
        assert acquisition.notifications[0]["ACTION"] == "add"
        assert acquisition.notifications[0]["DEVNAME"] == str(acquisition.nodes[0].path)
    finally:
        source.close()
    assert not record.exists()
    assert [event["ACTION"] for event in acquisition.notifications] == ["add", "remove"]
    assert not acquisition.nodes[0].path.exists()
    assert_closed(acquisition.duplicates)


def test_suite_gamepad_requires_full_identity_and_stock_joystick_class(
    acquisition: AcquisitionEnvironment,
) -> None:
    """The configured probe pad remains shortcut but gains actual parsed metadata."""
    acquisition.label = b"suite controller"
    acquisition.classification = "ID_INPUT=1\nID_INPUT_JOYSTICK=1\n"
    acquisition.keyboard_codes = (139,)
    source = acquisition.source(suite=True, publish_shortcuts=True)
    try:
        assert source.valid()
        assert source.summary()["role"] == "shortcut"
        assert source.summary()["udev_properties"] == {
            "ID_INPUT": "1",
            "ID_INPUT_JOYSTICK": "1",
        }
        assert (acquisition.records / "c13:73").read_bytes() == (
            b"E:ID_INPUT=1\nE:ID_INPUT_JOYSTICK=1\n"
        )
    finally:
        source.close()
    assert list(acquisition.records.iterdir()) == []


def test_invalid_utf8_device_label_is_public_metadata_not_a_decode_failure(
    acquisition: AcquisitionEnvironment,
) -> None:
    """A kernel label is decoded safely without inventing final-device status."""
    acquisition.label = b"controller-\xff"
    source = acquisition.source()
    try:
        assert source.summary()["name"] == "controller-\ufffd"
        assert source.summary()["role"] == "shortcut"
        assert acquisition.notifications == []
    finally:
        source.close()


@pytest.mark.parametrize("shortcut", [False, True])
@pytest.mark.parametrize("failure", ["revoked", "notification"])
def test_publication_failure_rolls_back_node_reader_creator_and_metadata(
    acquisition: AcquisitionEnvironment, failure: str, *, shortcut: bool
) -> None:
    """No consumer-visible record survives a failed live check or advertisement."""
    acquisition.label = b"ordinary keyboard" if shortcut else b"batocera hotkeys"
    acquisition.keyboard_codes = (139,)
    expected: type[Exception] = RuntimeError
    if failure == "revoked":

        def revoke() -> None:
            acquisition.process.start += 1

        acquisition.after_classify = revoke
        expected = ProcessLookupError
    else:
        acquisition.failed_notification = "add"
    creator = os.dup(acquisition.creator)
    with pytest.raises(expected, match=r"ownership lost|fake-udev add failed"):
        broker.Source(
            acquisition.process,
            (19, creator),
            "input7",
            42,
            publish_shortcuts=shortcut,
        )
    assert not acquisition.nodes[0].path.exists()
    assert list(acquisition.records.iterdir()) == []
    assert_closed([creator, *acquisition.nodes[0].opened, *acquisition.duplicates])


@pytest.mark.parametrize("shortcut", [False, True])
def test_failed_withdrawal_still_revokes_source_and_closes_all_owned_resources(
    acquisition: AcquisitionEnvironment, *, shortcut: bool
) -> None:
    """Metadata withdrawal precedes node deletion even when notification fails."""
    acquisition.label = b"ordinary keyboard" if shortcut else b"batocera hotkeys"
    acquisition.keyboard_codes = (139,)
    source = acquisition.source(publish_shortcuts=shortcut)
    assert source.creator is not None
    assert source.reader is not None
    transferred = [source.creator, source.reader]
    boundary: list[tuple[bool, bool, bool]] = []

    def observe(action: str) -> None:
        assert action == "remove"
        for descriptor in transferred:
            os.fstat(descriptor)
        boundary.append(
            (
                source.valid(),
                acquisition.nodes[0].path.exists(),
                (acquisition.records / "c13:73").exists(),
            )
        )

    acquisition.on_notification = observe
    acquisition.failed_notification = "remove"
    try:
        with pytest.raises(RuntimeError, match="fake-udev remove failed"):
            source.close()
    finally:
        source.close()
    assert boundary == [(False, True, False)]
    assert not acquisition.nodes[0].path.exists()
    assert list(acquisition.records.iterdir()) == []
    assert_closed([*transferred, *acquisition.duplicates])


def test_missing_kernel_identity_closes_creator_before_any_node_allocation(
    acquisition: AcquisitionEnvironment,
) -> None:
    """An acquisition failure before reader creation still consumes its creator."""
    (acquisition.event / "dev").unlink()
    creator = os.dup(acquisition.creator)
    with pytest.raises(FileNotFoundError, match="dev"):
        broker.Source(
            acquisition.process, (19, creator), "input7", 42, publish_shortcuts=False
        )
    assert_closed([creator])
    assert acquisition.nodes == []
    assert acquisition.notifications == []


@pytest.mark.parametrize("mismatch", ["name", "bus", "vendor", "product", "version"])
def test_suite_lookalikes_do_not_acquire_publication(
    acquisition: AcquisitionEnvironment, mismatch: str
) -> None:
    """Matching a label alone, or only part of the numeric identity, is insufficient."""
    acquisition.label = b"suite controller"
    if mismatch == "name":
        acquisition.label = b"other controller"
    else:
        identity = list(acquisition.identity)
        identity[("bus", "vendor", "product", "version").index(mismatch)] += 1
        acquisition.identity = tuple(identity)
    source = acquisition.source(suite=True)
    try:
        assert source.valid()
        assert "udev_properties" not in source.summary()
        assert list(acquisition.records.iterdir()) == []
        assert acquisition.notifications == []
    finally:
        source.close()


@pytest.mark.parametrize("label", [b"batocera hotkeys", b"suite controller"])
def test_metadata_is_refused_for_borrowed_nodes_without_deleting_them(
    acquisition: AcquisitionEnvironment, label: bytes
) -> None:
    """A kernel-identified existing node is not adopted for metadata publication."""
    acquisition.label = label
    acquisition.created = False
    creator = os.dup(acquisition.creator)
    with pytest.raises(RuntimeError, match="preexisting input node"):
        broker.Source(
            acquisition.process,
            (19, creator),
            "input7",
            42,
            suite=True,
            publish_shortcuts=False,
        )
    node = acquisition.nodes[0]
    assert node.path.read_bytes() == b"unconsumed-event-data"
    assert_closed([creator, *node.opened])
    assert list(acquisition.records.iterdir()) == []
    assert acquisition.notifications == []


@pytest.mark.parametrize("suite", [False, True])
def test_wrong_stock_class_refuses_publication_and_closes_acquired_resources(
    acquisition: AcquisitionEnvironment, *, suite: bool
) -> None:
    """Final keyboards and suite pads cannot trade their required stock classes."""
    acquisition.label = b"suite controller" if suite else b"batocera hotkeys"
    acquisition.classification = (
        "ID_INPUT=1\nID_INPUT_KEY=1\n" if suite else "ID_INPUT=1\nID_INPUT_JOYSTICK=1\n"
    )
    creator = os.dup(acquisition.creator)
    with pytest.raises(RuntimeError, match="lacks required stock input classification"):
        broker.Source(
            acquisition.process,
            (19, creator),
            "input7",
            42,
            suite=suite,
            publish_shortcuts=False,
        )
    assert_closed([creator, *acquisition.nodes[0].opened, *acquisition.duplicates])
    assert not acquisition.nodes[0].path.exists()
    assert list(acquisition.records.iterdir()) == []
    assert acquisition.notifications == []


@pytest.mark.parametrize("race", ["creator", "device", "process", "ioctl"])
def test_acquisition_rechecks_ownership_before_reading_or_advertising_events(
    acquisition: AcquisitionEnvironment, race: str
) -> None:
    """A stale creator, kernel identity or process cannot become an admitted source."""
    acquisition.label = b"batocera hotkeys"
    expected: type[Exception] = RuntimeError
    if race == "creator":
        acquisition.kernel_name = "input8"
    elif race == "device":

        def change_device() -> None:
            (acquisition.event / "dev").write_text("13:74\n", encoding="utf-8")

        acquisition.after_open = change_device
    elif race == "process":

        def revoke() -> None:
            acquisition.process.start += 1

        acquisition.after_open = revoke
        expected = ProcessLookupError
    else:
        acquisition.ioctl_error = errno.EIO
        expected = OSError
    creator = os.dup(acquisition.creator)
    with pytest.raises(expected):
        broker.Source(
            acquisition.process, (19, creator), "input7", 42, publish_shortcuts=False
        )
    assert_closed([creator, *acquisition.nodes[0].opened])
    assert not acquisition.nodes[0].path.exists()
    assert acquisition.notifications == []
    assert list(acquisition.records.iterdir()) == []


@pytest.mark.parametrize(
    "mismatch", ["regular-fd", "device-number", "new-creator", "old-creator", "event"]
)
def test_validation_refuses_disagreeing_descriptors_and_closes_each_new_duplicate(
    acquisition: AcquisitionEnvironment,
    monkeypatch: pytest.MonkeyPatch,
    mismatch: str,
) -> None:
    """Both creator pins and the event device must still identify one kernel source."""
    source = acquisition.source()
    try:
        if mismatch == "regular-fd":
            acquisition.duplicate_from = os.open(acquisition.cmdline, os.O_RDONLY)
        elif mismatch == "device-number":
            original_path = acquisition.path

            def path(value: str | os.PathLike[str]) -> Path:
                return (
                    Path("/dev/zero")
                    if str(value) == "/dev/uinput"
                    else original_path(value)
                )

            monkeypatch.setattr(broker, "Path", path)
        elif mismatch in ("new-creator", "old-creator"):
            original_ioctl = acquisition.ioctl

            def ioctl(
                descriptor: int,
                request: int,
                data: "bytearray | array.array[int]",
                mutate: Literal[True],
            ) -> int:
                result = original_ioctl(descriptor, request, data, mutate)
                changed = descriptor == source.creator
                if changed == (mismatch == "old-creator") and isinstance(
                    data, bytearray
                ):
                    data[:7] = b"input8\0"
                return result

            monkeypatch.setattr(fcntl, "ioctl", ioctl)
        else:
            (acquisition.event / "dev").write_text("13:74\n", encoding="utf-8")
        assert not source.valid()
        assert_closed(acquisition.duplicates)
        assert source.creator is not None
        os.fstat(source.creator)
    finally:
        source.close()
        if acquisition.duplicate_from is not None:
            os.close(acquisition.duplicate_from)
    assert not acquisition.nodes[0].path.exists()


@pytest.mark.parametrize("boundary", ["ioctl", "descriptor-transfer"])
@pytest.mark.parametrize(
    "error", [errno.ENOENT, errno.ENODEV, errno.EBADF, errno.ESRCH, errno.EINVAL]
)
def test_expected_kernel_revocations_are_invalid_sources_not_broker_failures(
    acquisition: AcquisitionEnvironment, error: int, boundary: str
) -> None:
    """The documented disappearance errors revoke a source without escaping."""
    source = acquisition.source()
    try:
        if boundary == "ioctl":
            acquisition.ioctl_error = error
        else:
            acquisition.duplicate_error = error
        assert not source.valid()
        assert_closed(acquisition.duplicates)
    finally:
        source.close()


@pytest.mark.parametrize("boundary", ["ioctl", "descriptor-transfer"])
def test_unexpected_kernel_errors_escape_but_do_not_leak_validation_duplicates(
    acquisition: AcquisitionEnvironment, boundary: str
) -> None:
    """Permission failures remain actionable instead of being hidden as revocation."""
    source = acquisition.source()
    try:
        if boundary == "ioctl":
            acquisition.ioctl_error = errno.EPERM
        else:
            acquisition.duplicate_error = errno.EPERM
        with pytest.raises(
            OSError, match=r"kernel ioctl refused|Operation not permitted"
        ) as caught:
            source.valid()
        assert caught.value.errno == errno.EPERM
        assert_closed(acquisition.duplicates)
    finally:
        source.close()


@pytest.mark.parametrize("revocation", ["process", "duplicate", "probe-command"])
def test_process_and_probe_revocation_prevent_descriptor_admission(
    acquisition: AcquisitionEnvironment, revocation: str
) -> None:
    """A stale process, lost descriptor or replaced probe command loses authority."""
    source = acquisition.source(suite=True)
    try:
        if revocation == "process":
            acquisition.process.start += 1
        elif revocation == "duplicate":
            acquisition.duplicate_error = errno.ESRCH
        else:
            acquisition.cmdline.write_bytes(
                b"/usr/bin/python3\0private-unrelated-task\0"
            )
        assert not source.valid()
        assert_closed(acquisition.duplicates)
    finally:
        source.close()


def test_descriptor_transfer_race_closes_the_new_pin_before_refusing_source(
    acquisition: AcquisitionEnvironment,
) -> None:
    """A process identity change inside pidfd_getfd cannot leak its returned FD."""
    source = acquisition.source()

    def revoke() -> None:
        acquisition.process.start += 1

    acquisition.after_duplicate = revoke
    try:
        assert not source.valid()
        assert_closed(acquisition.duplicates)
    finally:
        source.close()


def test_reacquiring_a_closed_source_refuses_without_allocating_an_event_node(
    acquisition: AcquisitionEnvironment,
) -> None:
    """Creator ownership is not resurrected after explicit teardown."""
    source = acquisition.source()
    source.close()
    with pytest.raises(RuntimeError, match="creator was already closed"):
        source.acquire(42, suite=False, publish_shortcuts=False)
    assert len(acquisition.nodes) == 1
    assert not acquisition.nodes[0].path.exists()


@pytest.mark.parametrize("name", ["../input7", "input7/event9", "inputx", "input7\n"])
def test_kernel_identity_rejects_noncanonical_names_before_filesystem_access(
    acquisition: AcquisitionEnvironment, name: str
) -> None:
    """Kernel names cannot escape or broaden the confined input identity lookup."""
    with pytest.raises(RuntimeError, match="invalid kernel input identity"):
        broker.device_identity(name)
    assert acquisition.nodes == []


@pytest.mark.parametrize("layout", ["empty", "ambiguous", "parent-link", "event-link"])
def test_kernel_identity_refuses_missing_ambiguous_or_escaped_event_trees(
    acquisition: AcquisitionEnvironment, layout: str
) -> None:
    """Directory names alone do not authorize symlink targets or multiple events."""
    parent = acquisition.event.parent
    if layout == "empty":
        (acquisition.event / "dev").unlink()
        acquisition.event.rmdir()
    elif layout == "ambiguous":
        (parent / "event10").mkdir()
    else:
        target = acquisition.root / "foreign"
        if layout == "parent-link":
            parent.rename(target)
            parent.symlink_to(target, target_is_directory=True)
        else:
            acquisition.event.rename(target)
            acquisition.event.symlink_to(target, target_is_directory=True)
    with pytest.raises(RuntimeError, match=r"expected one|unexpected kernel"):
        broker.device_identity("input7")
    assert acquisition.nodes == []


@pytest.mark.parametrize("number", ["13", "13:73:4", "-1:73", "13: 73", "13:73\nextra"])
def test_kernel_identity_refuses_malformed_character_device_numbers(
    acquisition: AcquisitionEnvironment, number: str
) -> None:
    """Malformed sysfs data cannot select a device node."""
    (acquisition.event / "dev").write_text(number, encoding="utf-8")
    with pytest.raises(RuntimeError, match="invalid kernel character device number"):
        broker.device_identity("input7")
    assert acquisition.nodes == []


@contextmanager
def bounded_child(command: list[str]) -> Iterator[subprocess.Popen[bytes]]:
    """Own one local child and terminate only its pinned pidfd during cleanup."""
    with subprocess.Popen(  # noqa: S603 - fixed local Python fixture argv.
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as child:
        descriptor = os.pidfd_open(child.pid)
        try:
            yield child
        finally:
            try:
                if child.poll() is None:
                    try:
                        child.communicate(input=b"x", timeout=5)
                    except subprocess.TimeoutExpired:
                        signal.pidfd_send_signal(descriptor, signal.SIGTERM)
                        child.wait(timeout=5)
            finally:
                os.close(descriptor)


def test_owned_process_duplicate_is_a_cloexec_descriptor_with_independent_lifetime(
    acquisition: AcquisitionEnvironment,
) -> None:
    """Releasing a transferred duplicate must leave its borrowed process/FD alive."""
    duplicate = acquisition.process.duplicate(19)
    try:
        assert fcntl.fcntl(duplicate, fcntl.F_GETFD) & fcntl.FD_CLOEXEC
        assert os.read(duplicate, 1) == b""
    finally:
        os.close(duplicate)
    assert_closed([duplicate])
    os.fstat(acquisition.creator)
    assert acquisition.process.valid()


def test_owned_process_duplicate_refuses_stale_identity_without_syscall(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An already revoked process may not duplicate even a harmless descriptor."""
    process = broker.OwnedProcess(os.getpid())

    def forbidden(number: int, pidfd: int, descriptor: int, flags: int) -> int:
        del number, pidfd, descriptor, flags
        pytest.fail("revoked process reached pidfd_getfd")

    monkeypatch.setattr(broker.LIBC, "syscall", forbidden)
    try:
        process.start += 1
        with pytest.raises(ProcessLookupError):
            process.duplicate(19)
    finally:
        process.close()
    assert_closed([process.fd])


def test_owned_process_signals_only_its_live_pinned_child() -> None:
    """Pidfd signaling ends the owned child and becomes harmless after its exit."""
    command = [sys.executable, str(EXECUTABLE_FIXTURES / "wait_for_byte.py")]
    with bounded_child(command) as child:
        process = broker.OwnedProcess(child.pid)
        try:
            process.send(signal.SIGTERM)
            assert child.wait(timeout=5) == -signal.SIGTERM
            assert not process.valid()
            process.send(signal.SIGTERM)
        finally:
            process.close()
        assert_closed([process.fd])


@pytest.mark.parametrize("missing", ["cmdline", "exe"])
def test_process_command_disappearance_revokes_publication_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    """A live pidfd does not excuse missing proc command or executable metadata."""
    command = [sys.executable, str(EXECUTABLE_FIXTURES / "wait_for_byte.py")]
    with bounded_child(command) as child:
        process = broker.OwnedProcess(child.pid)

        def path(value: str | os.PathLike[str]) -> Path:
            if str(value) == f"/proc/{child.pid}/{missing}":
                return tmp_path / "disappeared"
            return Path(value)

        monkeypatch.setattr(broker, "Path", path)
        try:
            assert not broker.process_command_matches(process, command)
            assert process.valid()
            assert child.poll() is None
        finally:
            process.close()


@contextmanager
def pidfd_close_failure(
    descriptor: int, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Raise after a real descriptor close to exercise remaining cleanup callbacks."""
    original_close = os.close

    def close(number: int) -> None:
        original_close(number)
        if number == descriptor:
            raise OSError(errno.EIO, "pidfd close failed")

    with monkeypatch.context() as boundary:
        boundary.setattr(os, "close", close)
        yield


@pytest.mark.parametrize("scenario", ["normal", "stale-snapshot", "close-error"])
def test_process_tree_admits_real_multigeneration_ancestry_not_foreign_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    """A confined proc listing still uses actual pidfds, parentage and start ticks."""
    command = [sys.executable, str(EXECUTABLE_FIXTURES / "acquisition_tree.py")]
    with bounded_child(command) as child:
        assert child.stdout is not None
        assert select.select([child.stdout], [], [], 5)[0], "child did not become ready"
        descendant, leaf = map(int, child.stdout.readline().split())
        tree = broker.ProcessTree(child)
        opened: list[int] = []
        original_pidfd_open = os.pidfd_open

        def pidfd_open(pid: int, flags: int = 0) -> int:
            descriptor = original_pidfd_open(pid, flags)
            opened.append(descriptor)
            return descriptor

        monkeypatch.setattr(os, "pidfd_open", pidfd_open)
        try:
            for pid in (leaf, descendant, os.getpid()):
                (tmp_path / str(pid)).mkdir()
            original_stat = broker.process_stat
            sampled: set[int] = set()

            def snapshot(pid: int) -> tuple[int, int]:
                parent, start = original_stat(pid)
                if scenario == "stale-snapshot" and pid == leaf and pid not in sampled:
                    sampled.add(pid)
                    return parent, start + 1
                return parent, start

            def path(value: str | os.PathLike[str]) -> Path:
                return tmp_path if str(value) == "/proc" else Path(value)

            monkeypatch.setattr(broker, "Path", path)
            monkeypatch.setattr(broker, "process_stat", snapshot)
            tree.scan()
            assert descendant in tree.records
            assert (leaf in tree.records) is (scenario != "stale-snapshot")
            assert os.getpid() not in tree.records
            assert all(record.valid() for record in tree.records.values())
            descriptors = [record.fd for record in tree.records.values()]
        finally:
            try:
                if scenario == "close-error":
                    with (
                        pidfd_close_failure(tree.records[leaf].fd, monkeypatch),
                        pytest.raises(OSError, match="pidfd close failed"),
                    ):
                        tree.close()
                else:
                    tree.close()
            finally:
                child.communicate(input=b"x", timeout=5)
        assert child.returncode == 0
        assert tree.records == {}
        assert_closed([*descriptors, *opened])
