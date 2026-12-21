"""Exercise real Unix peers and owned control transitions without input devices."""

import json
import os
import select
import socket
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import override

import pytest

from batocera_gow.runtime import stock_shortcut_service as shortcut
from batocera_gow.runtime.input_transport import (
    EventNode,
    OwnedProcess,
    Source,
    no_new_privileges,
    node_identity,
)
from batocera_gow.runtime.native_diagnostics import stock_shortcut_inspection
from batocera_gow.runtime.stock_hotkeys import clear_capability_sets, confine_service
from tests.integration.local import shortcut_stock_fixture as stock_model

MODULE = "tests.integration.local.native_executable_fixtures.shortcut_control"

COMMAND_STATUS = """
import json
import os
from pathlib import Path
fields = dict(line.split(':', 1) for line in
              Path('/proc/self/status').read_text().splitlines() if ':' in line)
denied = False
try:
    os.setuid(0)
except PermissionError:
    denied = True
print(json.dumps({
    'uids': list(os.getresuid()), 'gids': list(os.getresgid()),
    'groups': os.getgroups(),
    'caps': {key: int(fields[key], 16) for key in
             ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')},
    'nnp': int(fields['NoNewPrivs']), 'root_restore_denied': denied,
}), flush=True)
"""


@dataclass
class FinalFixture(Source):
    """Model only the external final device; keep its ordinary-file identity real."""

    path: Path
    identity: tuple[int, int] = field(init=False)

    def __post_init__(self) -> None:
        """Allocate an ordinary-file final boundary, never a kernel device."""
        self.path.write_bytes(b"unchanged-final")
        info = self.path.stat()
        self.identity = info.st_dev, info.st_ino
        self.reader = None
        self.node = object.__new__(EventNode)
        self.node.path = self.path

    @override
    def valid(self) -> bool:
        """Model the final kernel lifetime with an independently pinned inode."""
        info = self.path.stat()
        return self.identity == (info.st_dev, info.st_ino)

    @override
    def summary(self) -> dict[str, object]:
        """Keep this actual file identity unchanged across lifecycle operations."""
        return {"node": str(self.path), "identity": list(self.identity)}


class GenerationFixture(shortcut.StockShortcutGeneration):
    """Replace kernel construction only, retaining observable file/FD ownership."""

    descriptor: int | None = None

    @property
    def resource(self) -> Path:
        """Name only the concrete resource owned by this generation."""
        return self.root / ("owned-generation-" + str(self.generation))

    @override
    def start(self) -> dict[str, object]:
        """Read the current configuration before allocating a real file and FD."""
        self.resource.write_bytes((self.root / "configuration").read_bytes())
        self.descriptor = os.open(self.resource, os.O_RDONLY | os.O_CLOEXEC)
        self.receipt = {"output": "usable"}
        if self.resource.read_bytes() == b"fail-after-allocation":
            message = "modeled external constructor failure"
            raise OSError(message)
        return self.state()

    @override
    def state(self) -> dict[str, object]:
        """Expose observed file contents rather than an echoed start request."""
        return {
            "schema": 1,
            "generation": self.generation,
            "phase": "running",
            "uid": self.uid,
            "gid": self.gid,
            "modeled_capabilities": self.resource.read_text(),
        }

    @override
    def close(self, *, fatal: bool = False) -> None:
        """Close the actual descriptor and remove only this generation's file."""
        del fatal  # This fixture models file ownership, not fatal kernel destruction.
        if self.closed:
            return
        self.closed = True
        if self.descriptor is not None:
            os.close(self.descriptor)
            self.descriptor = None
            self.resource.unlink()


def child_request(path: Path, payload: bytes, mode: str) -> None:
    """Connect only after actual identity selection so SO_PEERCRED is meaningful."""
    if mode.startswith("disconnect-"):
        confine_service(uid=1000, gid=1000, groups=[1000])
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
            channel.connect(str(path))
            if mode != "disconnect-before-request":
                channel.send(payload)
            sys.stdout.write("ready\n")
            sys.stdout.flush()
            if mode != "disconnect-before-request":
                sys.stdin.buffer.read(1)
            channel.close()
            sys.stdout.write("closed\n")
            sys.stdout.flush()
            sys.stdin.buffer.read()
        return
    if mode == "confined":
        confine_service(uid=1000, gid=1000, groups=[1000])
    elif mode == "root-group":
        confine_service(uid=1000, gid=1000, groups=[0, 1000])
    elif mode == "bounding-ceiling":
        os.setgroups([1000])
        os.setgid(1000)
        os.setuid(1000)
        clear_capability_sets()
        no_new_privileges()
    elif mode == "unconfined":
        os.setgroups([1000])
        os.setgid(1000)
        os.setuid(1000)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
        channel.settimeout(5)
        channel.connect(str(path))
        channel.send(payload)
        try:
            data = channel.recv(65536)
        except ConnectionResetError:
            data = b""
        if data:
            json.loads(data)


def run_client(path: Path, payload: bytes, mode: str) -> subprocess.Popen[bytes]:
    """Own one fixed fixture process without stdin or extra descriptors."""
    return subprocess.Popen(  # noqa: S603 - fixed local fixture executable and literal role.
        [sys.executable, "-m", MODULE, "client", str(path), payload.hex(), mode],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def reap(child: subprocess.Popen[bytes], *, check: bool = True) -> None:
    """Never leak a failed peer or its inherited pipe endpoints."""
    try:
        stdout, stderr = child.communicate(timeout=5)
        if check and child.returncode:
            raise RuntimeError((child.returncode, stdout, stderr))
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate(timeout=5)
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()


def credentials(mode: str, root: Path) -> dict[str, object]:
    """Admit the actual socket peer, not a claimed PID or credential dictionary."""
    path = root / "control"
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(path))
        path.chmod(0o666)
        listener.listen(1)
        listener.settimeout(5)
        child = run_client(path, b'{"command":"start"}', mode)
        try:
            connection, _address = listener.accept()
            with connection:
                connection.settimeout(5)
                request = shortcut.packet(connection)
                try:
                    peer = shortcut.admit_client(connection, 1000, 1000)
                except PermissionError:
                    result: dict[str, object] = {"accepted": False, "request": request}
                else:
                    try:
                        result = {
                            "accepted": True,
                            "peer_pid": peer.pid,
                            "expected_pid": child.pid,
                            "request": request,
                            "live": peer.valid(),
                        }
                    finally:
                        peer.close()
                result["status"] = {
                    name: value.strip()
                    for line in Path(f"/proc/{child.pid}/status")
                    .read_text()
                    .splitlines()
                    if ":" in line
                    for name, value in [line.split(":", 1)]
                    if name in {"CapBnd", "Groups", "NoNewPrivs"}
                }
                shortcut.send_packet(connection, {"ack": True})
        finally:
            reap(child)
    path.unlink()
    return result


def transitions(root: Path) -> dict[str, object]:
    """Drive real control requests through start/stop/clear and failed allocation."""
    final = FinalFixture(root / "final")
    initial = final.summary()
    configuration = root / "configuration"
    configuration.write_text("139")
    with (
        pytest.MonkeyPatch.context() as patch,
        closing(OwnedProcess(os.getpid())) as compositor,
    ):
        patch.setattr(shortcut, "StockShortcutGeneration", GenerationFixture)
        service = shortcut.StockShortcutService(
            root=root,
            uid=1000,
            gid=1000,
            groups=[1000],
            env={},
            final=final,
            compositor=compositor,
            check=lambda: None,
        )
        service.path.chmod(0o666)
        states: list[dict[str, object]] = []
        try:
            for operation in ("start", "start", "stop", "clear"):
                if len(states) == 1:
                    configuration.write_text("139,114")
                child = run_client(
                    service.path,
                    json.dumps({"command": operation}).encode(),
                    "confined",
                )
                try:
                    readable, _, _ = select.select([service.listener], [], [], 5)
                    if not readable:
                        message = "control client did not connect"
                        raise TimeoutError(message)
                    service.tick()
                finally:
                    reap(child)
                state = json.loads((root / "shortcut-state.json").read_text())
                states.append(
                    {
                        "state": state,
                        "resources": sorted(
                            path.name for path in root.glob("owned-generation-*")
                        ),
                    }
                )
            configuration.write_bytes(b"fail-after-allocation")
            child = run_client(service.path, b'{"command":"start"}', "confined")
            try:
                select.select([service.listener], [], [], 5)
                try:
                    service.tick()
                except OSError:
                    failed = True
                else:
                    failed = False
            finally:
                reap(child)
            return {
                "states": states,
                "constructor_failure_refused": failed,
                "failed_resources": [
                    path.name for path in root.glob("owned-generation-*")
                ],
                "same_final": final.summary() == initial
                and final.path.read_bytes() == b"unchanged-final",
            }
        finally:
            service.close()


class ProtocolKernel:
    """Model only input syscalls/publication around the real parent and helper."""

    def __init__(self, directory: Path) -> None:
        """Keep ordinary backing inodes separate from modeled input metadata."""
        self.directory = directory
        self.grant: tuple[int, int] | None = None
        self.notifications: list[str] = []
        self.real_stat = os.stat

    def mknod(self, *, path: str, mode: int, device: int, dir_fd: int) -> None:
        """Allocate an ordinary grant file, never a character device."""
        if (path, mode, device) != (
            "uinput",
            stat.S_IFCHR | 0o600,
            os.makedev(10, 223),
        ):
            raise AssertionError((path, mode, device))
        descriptor = os.open(
            path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600, dir_fd=dir_fd
        )
        try:
            info = os.fstat(descriptor)
            self.grant = info.st_dev, info.st_ino
        finally:
            os.close(descriptor)

    def stat(
        self,
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes] | int,
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        """Corroborate the exact ordinary inode, changing only kernel fields."""
        reader = str(path) in (
            "/dev/input/event91",
            "/sys/class/input/input91/event91",
        )
        info = self.real_stat(
            self.directory / "reader" if reader else path,
            dir_fd=dir_fd,
            follow_symlinks=follow_symlinks,
        )
        creator = (info.st_dev, info.st_ino) == self.grant
        if not reader and not creator:
            return info
        values = list(info)
        values[0] = stat.S_IFCHR | 0o640
        return os.stat_result(
            values, {"st_rdev": os.makedev(10, 223) if creator else os.makedev(13, 91)}
        )

    def node_type(self) -> type[object]:
        """Bind ordinary backing files to the production EventNode dependency."""
        kernel = self

        class Node:
            def __init__(self, path: Path, devt: int, gid: int) -> None:
                del gid
                if str(path) != "/dev/input/event91" or devt != os.makedev(13, 91):
                    raise AssertionError((path, devt))
                self.path = path
                self.identity = node_identity(path.stat())
                os.chown(kernel.directory / "reader", 0, 1000)
                self.created = True

            def open(self) -> int:
                return os.open(kernel.directory / "reader", os.O_RDONLY | os.O_CLOEXEC)

            def close(self) -> None:
                if self.created:
                    (kernel.directory / "reader").unlink()
                    self.created = False

        return Node

    def publisher_type(self) -> type[object]:
        """Record modeled ADD/REMOVE only if the parent actually advertises."""
        kernel = self

        class Publisher:
            def __init__(
                self,
                *,
                syspath: Path,
                node: Path,
                devt: int,
                valid: object,
                required_class: str,
                _ignored_seat: str,
            ) -> None:
                del syspath, node, devt, valid, _ignored_seat
                if required_class != "ID_INPUT_KEY":
                    raise AssertionError(required_class)
                kernel.notifications.append("add")

            def close(self) -> None:
                kernel.notifications.append("remove")

        return Publisher


class ProtocolProcesses:
    """Launch the real helper protocol with explicit external stock models."""

    DEVNULL = subprocess.DEVNULL
    TimeoutExpired = subprocess.TimeoutExpired

    def __init__(self, directory: Path, mode: str) -> None:
        """Retain one independently owned working directory and closed mode."""
        self.directory, self.mode = directory, mode
        self.children: list[subprocess.Popen[bytes]] = []

    def Popen(  # noqa: N802, PLR0913 - exact external subprocess boundary.
        self,
        args: list[str],
        *,
        env: Mapping[str, str],
        pass_fds: tuple[int, ...],
        stdin: int,
        stdout: int,
        start_new_session: bool = False,
    ) -> subprocess.Popen[bytes]:
        """Keep actual process/channel/credential ownership, not echoed receipts."""
        helper = [
            sys.executable,
            "-m",
            "tests.integration.local.shortcut_stock_service_fixture",
        ]
        if args[5] == "clear":
            helper.extend([*args[5:], str(self.directory)])
        else:
            reader = self.directory / "reader"
            if not reader.exists():
                reader.write_bytes(b"modeled kernel reader")
                os.chown(reader, 1000, 1000)
            helper.extend(
                [
                    args[5],
                    args[6],
                    str(self.directory),
                    str(self.directory / "outcome"),
                    self.mode,
                ]
            )
        with (self.directory / "helper.stderr").open("ab") as errors:
            process = subprocess.Popen(  # noqa: S603 - fixed maintained model helper with numeric descriptors.
                helper,
                env=env,
                pass_fds=pass_fds,
                stdin=stdin,
                stdout=stdout,
                stderr=errors,
                start_new_session=start_new_session,
            )
        self.children.append(process)
        return process


def prepared_refusal(root: Path, mode: str) -> dict[str, object]:
    """Reject unsafe real prepared state before the modeled stock constructor."""
    before_fds = len(list(Path("/proc/self/fd").iterdir()))
    with protocol_service(root, "parent-action-only") as (
        service,
        final,
        kernel,
        processes,
    ):
        directory = kernel.directory
        first = directory / "event1.json"
        if mode == "prepared-count":
            for number in range(2, 258):
                path = directory / f"event{number}.json"
                path.write_bytes(b"{}")
                os.chown(path, 1000, 1000)
        elif mode == "prepared-total":
            first.write_bytes(b" " * 524289)
            second = directory / "event2.json"
            second.write_bytes(b" " * 524288)
            os.chown(second, 1000, 1000)
        elif mode == "prepared-size":
            first.write_bytes(b" " * 1048577)
        elif mode == "prepared-owner":
            os.chown(first, 0, 0)
            # Keep it readable after confinement so the owner check, not DAC,
            # refuses it even when the fixture inherits a private creation mask.
            first.chmod(0o644)
        elif mode == "prepared-links":
            os.link(first, directory / "linked")
        else:
            raise ValueError(mode)
        before = {path.name: path.read_bytes() for path in directory.glob("*.json")}
        with pytest.raises(ExceptionGroup):
            drive(service, "start")
        failure = (directory / "outcome.failure").read_text().splitlines()
        result: dict[str, object] = {
            "unchanged": before
            == {path.name: path.read_bytes() for path in directory.glob("*.json")},
            "same_final": final.valid(),
            "actions": failure[1:],
            "error": failure[0],
            "error_type": failure[0].split(":", 1)[0],
            "inactive": service.active is None,
        }
    result.update(
        reaped=all(process.poll() is not None for process in processes.children),
        control_absent=not service.path.exists(),
        socket_absent=not (directory / "evmapy.socket").exists(),
        grants_absent=not list(root.glob("shortcut-grant-*")),
        fds_closed=len(list(Path("/proc/self/fd").iterdir())) == before_fds,
    )
    return result


def prepared_clear(root: Path, mode: str) -> dict[str, object]:
    """Clear real prepared receipts after stop, preserving later foreign state."""
    before_fds = len(list(Path("/proc/self/fd").iterdir()))
    with protocol_service(root, "parent-action-only") as (
        service,
        final,
        kernel,
        processes,
    ):
        directory = kernel.directory
        for number in range(2, 7):
            path = directory / f"event{number}.json"
            path.write_bytes(b'{"actions":[]}')
            os.chown(path, 1000, 1000)
        drive(service, "start")
        active = service.active
        assert active is not None
        records = list(active.configuration)
        drive(service, "stop")
        stopped_records = list(service.configuration)
        if mode == "clear-preserve":
            (directory / "event2.json").write_bytes(b'{"actions":["new"]}')
            (directory / "event3.json").rename(directory / "saved")
            (directory / "event3.json").write_bytes(b'{"actions":[]}')
            os.chown(directory / "event3.json", 1000, 1000)
            (directory / "event4.json").unlink()
            (directory / "event4.json").symlink_to(directory / "saved")
            os.link(directory / "event5.json", directory / "linked")
            os.chown(directory / "event6.json", 0, 0)
            (directory / "unknown.json").write_bytes(b"unknown")
        drive(service, "clear")
        result: dict[str, object] = {
            "records": records,
            "stopped_records": stopped_records,
            "remaining": sorted(path.name for path in directory.glob("*.json")),
            "cleared_records": service.configuration,
            "clear_children": len(processes.children),
            "same_final": final.valid(),
            "saved": (directory / "saved").read_bytes().decode()
            if mode == "clear-preserve"
            else None,
            "changed": (directory / "event2.json").read_bytes().decode()
            if mode == "clear-preserve"
            else None,
            "symlink": (directory / "event4.json").is_symlink(),
            "unknown": (directory / "unknown.json").read_bytes().decode()
            if mode == "clear-preserve"
            else None,
        }
    result.update(
        reaped=all(process.poll() == 0 for process in processes.children),
        control_absent=not service.path.exists(),
        socket_absent=not (directory / "evmapy.socket").exists(),
        grants_absent=not list(root.glob("shortcut-grant-*")),
        fds_closed=len(list(Path("/proc/self/fd").iterdir())) == before_fds,
    )
    return result


@contextmanager
def protocol_service(  # noqa: C901, PLR0915 - keep the owned service, consumer handshake and cleanup in one fixture lifetime.
    root: Path, mode: str
) -> Iterator[
    tuple[
        shortcut.StockShortcutService, FinalFixture, ProtocolKernel, ProtocolProcesses
    ]
]:
    """Run real service/generation/helper code, modeling only external input APIs."""
    directory = root / "stock"
    directory.mkdir(mode=0o700)
    stock_model.prepare(directory)
    (directory / "event1.json").write_text('{"actions":[]}', encoding="utf-8")
    os.chown(directory, 1000, 1000)
    for path in directory.iterdir():
        os.chown(path, 1000, 1000)
    kernel, processes = ProtocolKernel(directory), ProtocolProcesses(directory, mode)
    final = FinalFixture(root / "final")
    consumer = subprocess.Popen(  # noqa: S603 - fixed confined fixture module and owned directory.
        [
            sys.executable,
            "-m",
            "tests.integration.local.native_executable_fixtures.completion_consumer",
            str(directory),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert consumer.stdin is not None
    assert consumer.stdout is not None
    assert select.select([consumer.stdout], [], [], 5)[0]
    assert consumer.stdout.readline() == b"ready\n"
    announced: set[int] = set()

    def duplicate(actor: OwnedProcess, number: int) -> int:
        return os.open(f"/proc/{actor.pid}/fd/{number}", os.O_RDONLY | os.O_CLOEXEC)

    def bits(descriptor: int, request: int, size: int) -> list[int]:
        del size
        if descriptor == final.reader:
            if request == 0x80804521:
                return [57]
            if request == 0x80804522:
                return [0, 1, 8]
            return []
        return [57] if request == 0x80804521 and mode == "parent-usable" else []

    def details(generation: shortcut.StockShortcutGeneration) -> dict[str, object]:
        live = generation.child is not None and generation.child.poll() is None
        if (
            generation.completion_listener is not None
            and generation.completion_token not in announced
        ):
            assert consumer.stdin is not None
            assert consumer.stdout is not None
            consumer.stdin.write(
                json.dumps(
                    {
                        "root": str(root),
                        "route": json.loads(
                            (root / "shortcut-ordinary.json").read_bytes()
                        ),
                    }
                ).encode()
                + b"\n"
            )
            consumer.stdin.flush()
            assert select.select([consumer.stdout], [], [], 3)[0]
            assert consumer.stdout.readline() == b"connected\n"
            announced.add(generation.completion_token)
        return {
            "context": ["libretro", {}],
            "mappings": [[["/dev/input/event91"], [{}, {}]]]
            if live and mode == "parent-usable"
            else [],
        }

    with (
        pytest.MonkeyPatch.context() as patch,
        closing(OwnedProcess(os.getpid())) as compositor,
        closing(OwnedProcess(consumer.pid)) as final_process,
        (root / "final").open("rb") as final_reader,
    ):
        final.process = final_process
        final.reader = final_reader.fileno()
        final.number = final.reader
        final.sysname = "input-local-final"
        if final.node is None:
            message = "Ordinary final backing node is absent"
            raise RuntimeError(message)
        final.node.identity = node_identity(final.path.stat())
        patch.setattr(os, "mknod", kernel.mknod)
        patch.setattr(os, "stat", kernel.stat)
        patch.setattr(shortcut, "EventNode", kernel.node_type())
        patch.setattr(shortcut, "UdevPublisher", kernel.publisher_type())
        patch.setattr(
            shortcut,
            "open_udev_monitor",
            lambda: SimpleNamespace(
                poll=lambda **_: SimpleNamespace(
                    action=kernel.notifications[-1], device_node="/dev/input/event91"
                )
            ),
        )
        patch.setattr(shortcut, "sysname", lambda _: "input91")
        patch.setattr(
            shortcut, "device_identity", lambda _: ("event91", os.makedev(13, 91))
        )
        patch.setattr(shortcut, "final_input_descriptors", lambda *_: [1])
        patch.setattr(shortcut, "read_ioctl_bits", bits)
        patch.setattr(shortcut, "subprocess", processes)
        patch.setattr(OwnedProcess, "duplicate", duplicate)
        patch.setattr(shortcut.StockShortcutGeneration, "_stock_details", details)
        service = shortcut.StockShortcutService(
            root=root,
            uid=1000,
            gid=1000,
            groups=[1000],
            env=dict(
                os.environ, DBUS_SYSTEM_BUS_ADDRESS="unix:path=" + str(root / "bus")
            ),
            final=final,
            compositor=compositor,
            check=lambda: None,
        )
        try:
            yield service, final, kernel, processes
        finally:
            try:
                service.close()
            finally:
                with ExitStack() as cleanup:
                    for process in processes.children:
                        cleanup.callback(reap, process, check=False)
                    if consumer.stdin is not None:
                        consumer.stdin.close()
                        consumer.stdin = None
                    cleanup.callback(reap, consumer)


def drive(service: shortcut.StockShortcutService, operation: str) -> None:
    """Deliver one actual confined CLI request and reap its process."""
    child = run_client(
        service.path, json.dumps({"command": operation}).encode(), "confined"
    )
    try:
        if not select.select([service.listener], [], [], 5)[0]:
            raise TimeoutError(operation)
        service.tick()
    finally:
        reap(child)


def protocol(root: Path, mode: str) -> dict[str, object]:
    """Observe actual producer receipts consumed by parent start/state/stop/clear."""
    with protocol_service(root, mode) as (service, final, kernel, processes):
        initial = final.summary()
        drive(service, "start")
        state = json.loads((root / "shortcut-state.json").read_text())
        active = service.active
        assert active is not None
        assert active.child is not None
        deadline = time.monotonic() + 5
        while not (kernel.directory / "outcome.running").exists():
            if time.monotonic() >= deadline or active.child.poll() is not None:
                message = "stock processing"
                raise TimeoutError(message)
            time.sleep(0.01)
        running_notifications = list(kernel.notifications)
        drive(service, "stop")
        stopped = json.loads((root / "shortcut-state.json").read_text())
        drive(service, "clear")
        return {
            "state": state,
            "stopped": stopped,
            "notifications": kernel.notifications,
            "running_notifications": running_notifications,
            "actions": (kernel.directory / "outcome").read_text().splitlines(),
            "prepared_absent": not (kernel.directory / "event1.json").exists(),
            "socket_absent": not (kernel.directory / "evmapy.socket").exists(),
            "grant_absent": not list(root.glob("shortcut-grant-*")),
            "reaped": all(child.poll() == 0 for child in processes.children),
            "same_final": final.valid() and final.summary() == initial,
        }


def disconnected(root: Path, mode: str) -> dict[str, object]:  # noqa: C901, PLR0915 - synchronize real peer exit at each boundary while owning all processes.
    """Keep actual parent/helper/final resources alive across an abandoned CLI."""
    operation = mode.removeprefix("disconnect-after-") if "-after-" in mode else "start"
    with protocol_service(root, "parent-action-only") as (
        service,
        final,
        kernel,
        processes,
    ):
        drive(service, "start")
        if operation == "clear":
            drive(service, "stop")
        before = json.loads((root / "shortcut-state.json").read_text())
        initial = final.summary()
        child = subprocess.Popen(  # noqa: S603 - maintained confined CLI fixture with a synchronization pipe.
            [
                sys.executable,
                "-m",
                MODULE,
                "client",
                str(service.path),
                json.dumps({"command": operation}).encode().hex(),
                mode,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        assert child.stdin is not None
        assert child.stdout is not None

        def exit_client() -> None:
            assert child.stdin is not None
            assert child.stdout is not None
            child.stdin.write(b"x")
            child.stdin.flush()
            assert child.stdout.readline() == b"closed\n"
            child.stdin.close()
            child.stdin = None
            child.wait(timeout=5)

        original_inspection = stock_shortcut_inspection
        original_send = shortcut.send_packet

        @contextmanager
        def inspection(*, root: Path) -> Iterator[None]:
            with original_inspection(root=root):
                exit_client()
                yield

        def reply(channel: socket.socket, value: Mapping[str, object]) -> None:
            if value.get("ok") is True:
                exit_client()
            original_send(channel, value)

        try:
            assert child.stdout.readline() == b"ready\n"
            if mode == "disconnect-before-request":
                assert child.stdout.readline() == b"closed\n"
            elif mode == "disconnect-peer-gone":
                exit_client()
            with pytest.MonkeyPatch.context() as patch:
                if mode == "disconnect-before-dispatch":
                    patch.setattr(shortcut, "stock_shortcut_inspection", inspection)
                elif "-after-" in mode:
                    patch.setattr(shortcut, "send_packet", reply)
                service.tick()
            after = json.loads((root / "shortcut-state.json").read_text())
            service.tick()
            result: dict[str, object] = {
                "before": before,
                "after": after,
                "same_final": final.valid() and final.summary() == initial,
                "prepared_exists": (kernel.directory / "event1.json").exists(),
                "running_children": sum(
                    child.poll() is None for child in processes.children
                ),
            }
        finally:
            if child.stdin is not None:
                child.stdin.close()
                child.stdin = None
            reap(child)
    result["cleanup_reaped"] = all(child.poll() == 0 for child in processes.children)
    result["cleanup_grants_absent"] = not list(root.glob("shortcut-grant-*"))
    result["cleanup_socket_absent"] = not (kernel.directory / "evmapy.socket").exists()
    result["cleanup_control_absent"] = not service.path.exists()
    return result


def command_credentials() -> dict[str, object]:
    """Exec a genuine descendant after the production confinement helper."""
    result = subprocess.run(  # noqa: S603 - fixed fixture interpreter and script only.
        [sys.executable, "-m", MODULE, "command-parent"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        timeout=5,
        check=True,
    )
    value: object = json.loads(result.stdout)
    if not isinstance(value, dict):
        message = "command credential fixture returned no object"
        raise TypeError(message)
    return {str(key): item for key, item in value.items()}


def main() -> None:
    """Run one bounded fixture mode and publish its actual process observations."""
    if len(sys.argv) > 1 and sys.argv[1] == "client":
        child_request(Path(sys.argv[2]), bytes.fromhex(sys.argv[3]), sys.argv[4])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "command-parent":
        executable = str(Path(sys.executable).resolve())
        confine_service(uid=1000, gid=1000, groups=[1000])
        response = subprocess.run(  # noqa: S603 - fixed fixture exec inherits the confined app identity.
            [executable, "-c", COMMAND_STATUS],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            timeout=5,
            check=True,
            close_fds=False,
        )
        sys.stdout.write(response.stdout.decode())
        sys.stdout.flush()
        return
    if os.geteuid() != 0:
        message = "numeric credential fixture requires bounded sudo"
        raise PermissionError(message)
    with tempfile.TemporaryDirectory(
        prefix="gow-shortcut-control-", dir="/run"
    ) as temporary:
        root = Path(temporary)
        root.chmod(0o755)
        result = (
            transitions(root)
            if sys.argv[1] == "transitions"
            else command_credentials()
            if sys.argv[1] == "command"
            else prepared_clear(root, sys.argv[1])
            if sys.argv[1].startswith("clear-")
            else prepared_refusal(root, sys.argv[1])
            if sys.argv[1].startswith("prepared-")
            else protocol(root, sys.argv[1])
            if sys.argv[1].startswith("parent-")
            else disconnected(root, sys.argv[1])
            if sys.argv[1].startswith("disconnect-")
            else credentials(sys.argv[1], root)
        )
        sys.stdout.write(json.dumps(result) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
