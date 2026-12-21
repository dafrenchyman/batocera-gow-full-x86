"""Run the bound receiver's closed stock-input destruction diagnostic.

The existing shortcut owner lends its pad, generation and SAME final. This module
creates no service, accepts no target identifiers and never grants an app an FD.
"""

import base64
import errno
import fcntl
import json
import os
import signal
import stat
import struct
import subprocess
import time
from collections.abc import Callable, Mapping
from contextlib import suppress
from pathlib import Path
from typing import Protocol

from .input_transport import (
    INPUT_DEVICE_MAJOR,
    EventNode,
    OwnedProcess,
    Source,
    final_input_descriptors,
    no_new_privileges,
    node_identity,
    process_stat,
    read_pidfile,
    sysname,
    verify_application,
)
from .native_diagnostics import read_root_control_file, require_input_lease
from .native_gamepad import SessionGamepad
from .native_keyboard import (
    HOME,
    filesystem_identity,
    load_native_request,
    process_receipt,
    read_ioctl_bits,
)
from .native_stock_lifecycle import (
    StockGameLifecycle,
    command_line,
    default_context_name,
    stock_details,
)
from .resources import RUNTIME_ROOT
from .transport_input_events import MAX_PHASE_EVENTS, drain_input_events

TRANSPORT_MODE = "stock-eight"
TRANSPORT_CASES = (
    "normal-native-initial",
    "normal-x11-active",
    "normal-native-return",
    "hold-source",
    "remove-source",
    "hold-final",
    "remove-final",
    "complete",
)
RECEIPT_NAME = "transport-diagnostic.json"
CONTEXT_PATH = Path("/var/run/hotkeygen.state")
MAX_RECEIPT = 65536
KEY_MENU = 139
KEY_SPACE = 57
_EVENT = struct.Struct("llHHi")
PRIVATE_FILE_MODE = 0o600
PAIR_SIZE = 2
REMOVAL_SECONDS = 2
REMOVAL_NS = 2_000_000_000
MUTATE_IOCTL_BUFFER = True


class LegacyBroker(Protocol):
    """Borrow supervisor resources needed by the closed legacy diagnostic."""

    uid: int
    gid: int
    sources: dict[str, Source]
    acknowledged: set[str]
    worker_identity: OwnedProcess | None
    worker_ready: bool

    def discover_process(self, process: OwnedProcess, uinput: int) -> None:
        """Inspect this already admitted creator."""
        ...

    def reload(self) -> None:
        """Notify only the pinned stock daemon."""
        ...

    def revoke(self, name: str) -> None:
        """Release this source through the supervisor's reset/remove protocol."""
        ...


class DiagnosticGeneration(Protocol):
    """Borrow only the generation facts and operations used by the diagnostic."""

    @property
    def pin(self) -> OwnedProcess | None:
        """Borrow the generation's pin."""
        ...

    @property
    def child(self) -> subprocess.Popen[bytes] | None:
        """Borrow the generation's child."""
        ...

    @property
    def node(self) -> EventNode | None:
        """Borrow the generation's node."""
        ...

    @property
    def kernel_name(self) -> str | None:
        """Borrow the generation's kernel name."""
        ...

    @property
    def events(self) -> dict[str, list[int]] | None:
        """Borrow the generation's events."""
        ...

    def state(self) -> dict[str, object]:
        """Read the generation's existing raw state."""
        ...


class DiagnosticOwner(Protocol):
    """Borrow existing authority without depending on the service implementation."""

    @property
    def diagnostic_env(self) -> dict[str, str]:
        """Borrow the owner's diagnostic env."""
        ...

    @property
    def env(self) -> dict[str, str]:
        """Borrow the owner's env."""
        ...

    @property
    def compositor(self) -> OwnedProcess:
        """Borrow the owner's compositor."""
        ...

    @property
    def final(self) -> Source:
        """Borrow the owner's final."""
        ...

    @property
    def final_child(self) -> subprocess.Popen[bytes] | None:
        """Borrow the owner's final child."""
        ...

    @property
    def stock(self) -> StockGameLifecycle:
        """Borrow the owner's stock."""
        ...

    @property
    def pad(self) -> SessionGamepad | None:
        """Borrow the owner's pad."""
        ...

    @property
    def root(self) -> Path:
        """Borrow the owner's root."""
        ...

    @property
    def uid(self) -> int:
        """Borrow the owner's uid."""
        ...

    @property
    def last_stop(self) -> dict[str, object]:
        """Borrow the owner's last stop."""
        ...

    @property
    def check(self) -> Callable[[], None]:
        """Borrow the owner's check."""
        ...

    @property
    def terminal_check(self) -> Callable[[], None]:
        """Borrow the owner's terminal check."""
        ...

    @property
    def removal_log(self) -> Callable[[str, str], list[str]]:
        """Borrow the owner's removal log."""
        ...

    @property
    def active(self) -> DiagnosticGeneration | None:
        """Read the current generation without replacing it."""
        ...

    def close_diagnostic_pad(self) -> None:
        """Withdraw the owner's fixed source."""
        ...

    def stop_generation(self, *, fatal: bool = False) -> None:
        """Run the owner's independent generation cleanup."""
        ...


def context_file(uid: int, path: Path | None = None) -> dict[str, object] | None:
    """Observe stock's private persisted bytes without transferring write access."""
    path = CONTEXT_PATH if path is None else path
    try:
        descriptor = os.open(
            path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        )
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(descriptor)
        payload = os.read(descriptor, MAX_RECEIPT + 1)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid not in (0, uid)
            or info.st_nlink != 1
            or info.st_mode & 0o022
            or len(payload) > MAX_RECEIPT
        ):
            message = "Stock persisted context ownership is unsafe"
            raise PermissionError(message)
    finally:
        os.close(descriptor)
    after = path.stat(follow_symlinks=False)
    if (
        node_identity(after) != node_identity(info)
        or after.st_mtime_ns != info.st_mtime_ns
    ):
        message = "Stock context changed during ownership observation"
        raise RuntimeError(message)
    return {
        "path": str(path),
        "identity": [info.st_dev, info.st_ino],
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "nlink": info.st_nlink,
        "size": len(payload),
        "bytes_base64": base64.b64encode(payload).decode("ascii"),
        "value": json.loads(payload),
    }


def transport_binding(
    env: Mapping[str, str], home: Path | None = None
) -> dict[str, object]:
    """Require the actual root-seeded receiver binding and renewable lease."""
    home = HOME if home is None else home
    if env.get("GOW_NATIVE_TRANSPORT") != TRANSPORT_MODE:
        message = "Installed transport probe has no bound diagnostic grant"
        raise PermissionError(message)
    binding = load_native_request(
        env, prefix="GOW_NATIVE_TRANSPORT", filename="transport-request.json", home=home
    )
    require_input_lease(home / ".native-control/lease")
    return binding


def close_creator_duplicates(name: str) -> list[int]:
    """Close every creator copy in this owner after the pinned creator is killed.

    UI_GET_SYSNAME identifies the actual created device, not just /dev/uinput's
    shared device number. Readers are not creators and remain open for ENODEV.
    """
    duplicates: list[int] = []
    for entry in Path("/proc/self/fd").iterdir():
        number = int(entry.name)
        try:
            info = os.fstat(number)
            if not stat.S_ISCHR(info.st_mode):
                continue
            try:
                current = sysname(number)
            except OSError as error:
                if error.errno in (
                    errno.ENOTTY,
                    errno.EINVAL,
                    errno.ENOENT,
                    errno.ENODEV,
                ):
                    continue
                raise
            if current == name:
                duplicates.append(number)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
    for number in duplicates:
        os.close(number)
    return duplicates


def creator_descriptors(process: OwnedProcess, name: str) -> list[dict[str, object]]:
    """Inspect all retained target creators in the killed actor and root owner."""
    rows: list[dict[str, object]] = []
    for pid in dict.fromkeys((process.pid, os.getpid())):
        if pid == process.pid and not process.valid():
            continue
        for entry in Path(f"/proc/{pid}/fd").iterdir():
            try:
                info = entry.stat()
                if not stat.S_ISCHR(info.st_mode):
                    continue
                number = int(entry.name)
                descriptor = (
                    os.dup(number) if pid == os.getpid() else process.duplicate(number)
                )
                try:
                    try:
                        current = sysname(descriptor)
                    except OSError as error:
                        if error.errno in (
                            errno.ENOTTY,
                            errno.EINVAL,
                            errno.ENOENT,
                            errno.ENODEV,
                        ):
                            continue
                        raise
                    if current == name:
                        rows.append(
                            {
                                "pid": pid,
                                "start": (
                                    process.start
                                    if pid == process.pid
                                    else process_stat(os.getpid())[1]
                                ),
                                "fd": number,
                                "identity": list(node_identity(os.fstat(descriptor))),
                                "sysname": current,
                            }
                        )
                finally:
                    os.close(descriptor)
            except FileNotFoundError:
                continue
    return rows


def kernel_paths(
    *, node: Path, name: str, devt: int, publication: Path | None
) -> dict[str, object]:
    """Retain named inode observations, including exact absent paths."""
    paths = {
        "node": node,
        "sysfs": Path("/sys/devices/virtual/input") / name,
        "metadata": Path("/run/udev/data") / f"c{os.major(devt)}:{os.minor(devt)}",
        "publication": publication,
    }
    result: dict[str, object] = {}
    for key, path in paths.items():
        if path is None:
            result[key] = None
            continue
        try:
            info = path.stat(follow_symlinks=False)
        except FileNotFoundError:
            identity = None
        else:
            identity = [
                info.st_dev,
                info.st_ino,
                info.st_rdev,
                stat.S_IFMT(info.st_mode),
                info.st_uid,
                info.st_gid,
            ]
        result[key] = {"path": str(path), "identity": identity}
    return result


class LegacyGeneration:
    """Borrow the app-owned evmapy source without claiming its Popen."""

    def __init__(self, source: Source) -> None:
        """Borrow source facts and observe its existing capability reader."""
        self.source = source
        self.pin = source.process
        self.child = None
        self.node = source.node
        self.kernel_name = source.sysname
        if source.reader is None:
            message = "Legacy shortcut reader is absent"
            raise RuntimeError(message)
        self.events = {
            "1": read_ioctl_bits(descriptor=source.reader, request=0x80604521, size=96),
            "2": read_ioctl_bits(descriptor=source.reader, request=0x80084522, size=8),
        }

    def state(self) -> dict[str, object]:
        """Retain actual creator/node facts, leaving wait ownership with the app."""
        if self.node is None:
            message = "Legacy shortcut node is absent"
            raise RuntimeError(message)
        if not self.pin.valid() or self.source.reader is None:
            message = "Legacy shortcut creator or reader is absent"
            raise RuntimeError(message)
        actor = Path(f"/proc/{self.pin.pid}").stat()
        node = self.node.path.stat()
        return {
            "source": self.source.summary(),
            "child": process_receipt(self.pin),
            "phase": "running",
            "uid": actor.st_uid,
            "gid": actor.st_gid,
            "sysname": self.source.sysname,
            "event": str(self.node.path),
            "devt": node.st_rdev,
            "node_identity": list(node_identity(node)),
            "events": self.events,
            "app_wait_required": True,
        }


def _legacy_sources(
    broker: LegacyBroker, peer: OwnedProcess
) -> tuple[Source, Source, Source]:
    """Select the exact existing final, app-owned shortcut and pinned suite pad."""
    final = [source for source in broker.sources.values() if source.final]
    shortcut = [
        source
        for source in broker.sources.values()
        if source.name == "evmapy" and source.process.parent == peer.pid
    ]
    pads = [
        source
        for source in broker.sources.values()
        if source.name == "gow input trial gamepad"
        and source.process.pid == peer.pid
        and source.process.start == peer.start
    ]
    if len(final) != 1 or len(shortcut) != 1 or len(pads) != 1:
        message = "Legacy diagnostic requires exact owned pad/source/final"
        raise RuntimeError(message)
    return final[0], shortcut[0], pads[0]


class LegacyDiagnosticOwner:
    """Borrow only the existing Broker's bound diagnostic resources.

    Worker scans occur at prepare and requested final withdrawal only. Ordinary
    input forwarding still uses Broker's unchanged add/reset/remove protocol.
    """

    context_path = Path("/var/run/hotkeygen.context")

    def __init__(self, broker: LegacyBroker, peer: OwnedProcess, root: Path) -> None:
        """Require the existing app, Worker, pad/source/final and admission."""
        self.broker, self.root = broker, root
        self.uid = broker.uid
        verify_application(process=peer, uid=broker.uid, gid=broker.gid)
        status = Path(f"/proc/{peer.pid}/status").read_text(encoding="utf-8")
        self.groups = [
            int(value)
            for line in status.splitlines()
            if line.startswith("Groups:")
            for value in line.split()[1:]
        ]
        self.env = dict(os.environ)
        self.diagnostic_env = self.env
        self.last_stop: dict[str, object] = {}
        self.helper_pin: OwnedProcess | None = None
        self.helper_source: Source | None = None
        self.held = False
        worker = broker.worker_identity
        if worker is None or not worker.valid():
            message = "Legacy diagnostic Worker pin is absent"
            raise RuntimeError(message)
        self.compositor = worker
        self.final, shortcut, self.pad_source = _legacy_sources(broker, peer)
        self.active: LegacyGeneration | None = LegacyGeneration(shortcut)
        if (
            self.final.sysname not in broker.acknowledged
            or read_pidfile("/var/run/hotkeygen.pid", self.uid)
            != self.final.process.pid
            or command_line(shortcut.process.pid)
            != ["/usr/bin/python", "/usr/bin/evmapy"]
            or not Path(f"/proc/{shortcut.process.pid}/exe").samefile(
                "/usr/bin/python3"
            )
            or not shortcut.process.valid()
        ):
            message = "Legacy diagnostic creator or Worker admission differs"
            raise PermissionError(message)
        reader = self.pad_source.reader
        if reader is None or self.pad_source.creator is None:
            message = "Legacy diagnostic pad creator is absent"
            raise RuntimeError(message)
        identity = bytearray(8)
        fcntl.ioctl(reader, 0x80084502, identity, MUTATE_IOCTL_BUFFER)
        if (
            list(struct.unpack("4H", identity))[1:3] != [0x1209, 0x4301]
            or read_ioctl_bits(descriptor=reader, request=0x80604521, size=96)
            != [304, 305, 307, 315, 316]
            or read_ioctl_bits(descriptor=reader, request=0x80604518, size=96)
        ):
            message = "Legacy diagnostic pad identity/capabilities differ"
            raise PermissionError(message)
        if self.final.node is None:
            message = "Legacy diagnostic final node is absent"
            raise RuntimeError(message)
        self.node_info = self.final.node.path.stat()
        descriptors = final_input_descriptors(worker.pid, self.node_info)
        if len(descriptors) != 1 or not worker.valid():
            message = "Legacy diagnostic requires the sole Worker final FD"
            raise RuntimeError(message)
        self.admission: list[dict[str, object]] = [
            {"fd": number, "node_identity": list(node_identity(self.node_info))}
            for number in descriptors
        ]
        self.device = self._device()

    def _device(self) -> dict[str, object]:
        source = self.final
        if source.node is None or source.udev is None:
            message = "Legacy final publication is absent"
            raise RuntimeError(message)
        record = source.udev.record
        if record is None or record.identity is None:
            message = "Legacy final publication identity is absent"
            raise RuntimeError(message)
        if record.fd is None:
            message = "Legacy final publication directory is absent"
            raise RuntimeError(message)
        descriptor = os.open(
            record.name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=record.fd,
        )
        try:
            info = os.fstat(descriptor)
            if (
                (info.st_dev, info.st_ino) != record.identity
                or info.st_uid != 0
                or info.st_mode & 0o022
                or os.read(descriptor, MAX_RECEIPT + 1) != record.content
            ):
                message = "Legacy final publication changed"
                raise RuntimeError(message)
        finally:
            os.close(descriptor)
        return {
            "source": source.summary(),
            "creator": process_receipt(source.process),
            "creator_fd": source.number,
            "node_identity": list(node_identity(source.node.path.stat())),
            "devt": source.devt,
            "metadata_identity": list(record.identity),
            "metadata": record.content.decode("ascii"),
        }

    def final_state(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        """Check the existing final pin without scanning Worker on every edge."""
        if not self.final.valid() or self._device() != self.device:
            message = "Legacy diagnostic lost SAME final"
            raise RuntimeError(message)
        return self.device, self.admission

    def state(self) -> dict[str, object]:
        """Read stock43's actual effective file-backed default context."""
        if context_file(self.uid, self.context_path) is not None:
            message = "Legacy diagnostic requires restored stock default"
            raise RuntimeError(message)
        result = subprocess.run(
            [
                "/usr/bin/python3",
                "-c",
                (
                    "import json,runpy; "
                    "print(json.dumps("
                    "runpy.run_path('/usr/bin/hotkeygen')['get_context']()))"
                ),
            ],
            env=self.env,
            capture_output=True,
            check=True,
            timeout=1,
            user=self.uid,
            group=self.broker.gid,
            extra_groups=self.groups,
            preexec_fn=no_new_privileges,
        )
        if len(result.stdout) > MAX_RECEIPT:
            message = "Legacy effective context exceeded its bound"
            raise RuntimeError(message)
        value: object = json.loads(result.stdout)
        if (
            not isinstance(value, dict)
            or not isinstance(value.get("name"), str)
            or not isinstance(value.get("keys"), dict)
            or value["keys"].get("menu") not in (KEY_SPACE, [KEY_SPACE])
        ):
            message = "Legacy stock default must map menu to SPACE"
            raise RuntimeError(message)
        return {"numeric_context": [value["name"], value["keys"]]}

    def check(self) -> None:
        """Keep the same pinned Worker, application tree and live sources."""
        self.terminal_check()
        if not self.final.valid():
            message = "Legacy diagnostic final creator changed"
            raise RuntimeError(message)
        if (
            self.helper_source is None
            and self.helper_pin is not None
            and self.helper_pin.valid()
        ):
            self.broker.discover_process(
                self.helper_pin, Path("/dev/uinput").stat().st_rdev
            )
            self.broker.reload()
            matches = [
                source
                for source in self.broker.sources.values()
                if source.process is self.helper_pin
            ]
            if len(matches) > 1:
                message = "Legacy send created multiple helper sources"
                raise RuntimeError(message)
            if matches:
                self.helper_source = matches[0]

    def terminal_check(self) -> None:
        """Observe liveness without waiting or reaping an app-owned child."""
        if not self.compositor.valid() or not self.broker.worker_ready:
            message = "Legacy diagnostic Worker changed or disconnected"
            raise RuntimeError(message)

    def chord(self, *, pressed: bool) -> None:
        """Write only the fixed Guide+A chord to the already-owned creator copy."""
        source = self.pad_source
        if pressed == self.held or not source.valid() or source.creator is None:
            message = "Legacy diagnostic pad changed or duplicate chord"
            raise RuntimeError(message)
        for code in (316, 304) if pressed else (304, 316):
            payload = _EVENT.pack(0, 0, 1, code, int(pressed))
            if os.write(source.creator, payload) != len(payload):
                message = "Truncated legacy diagnostic pad event"
                raise OSError(message)
        payload = _EVENT.pack(0, 0, 0, 0, 0)
        if os.write(source.creator, payload) != len(payload):
            message = "Truncated legacy diagnostic pad frame"
            raise OSError(message)
        self.held = pressed

    def close_diagnostic_pad(self) -> None:
        """Release our chord only; the application still owns the pad creator."""
        if self.held:
            self.chord(pressed=False)

    def stop_generation(self, *, fatal: bool = False) -> None:
        """Withdraw Broker copies, never wait/reap the app's evmapy Popen."""
        del fatal
        active, self.active = self.active, None
        if active is not None:
            if active.source.sysname in self.broker.sources:
                self.broker.revoke(active.source.sysname)
            self.last_stop = {
                "pid": active.pin.pid,
                "root_wait": "not-child",
                "root_reaped": False,
                "app_wait_required": True,
                "creator_absent": not active.pin.valid(),
                "broker_reader_closed": active.source.reader is None,
            }


class TransportDiagnostic:
    """Own exactly one receiver, eight ordered steps and independent root proof."""

    def __init__(
        self, service: DiagnosticOwner | LegacyDiagnosticOwner, peer: OwnedProcess
    ) -> None:
        """Prepare only after five-case cleanup, default context and live admission."""
        self.service = service
        self.binding = transport_binding(service.diagnostic_env)
        self.final: dict[str, object] = {}
        self.admission: list[dict[str, object]] = []
        self.compositor = process_receipt(service.compositor)
        self.node_info: os.stat_result | None = None
        self.peer = OwnedProcess(peer.pid)
        self.peer_identity = process_receipt(peer)
        self.source_removed = False
        self.final_removed = False
        self.shortcut_killed = False
        self.terminal = False
        self.terminal_deadline: float | None = None
        self.durable_identity: tuple[int, int, int] | None = None
        self.durable_payload: bytes | None = None
        self.cases: list[dict[str, object]] = []
        self.status = "running"
        self.error: str | None = None
        self.api: subprocess.Popen[bytes] | None = None
        self.api_pin: OwnedProcess | None = None
        self.final_reader: int | None = None
        self.shortcut_reader: int | None = None
        self.shortcut: dict[str, object] = {}
        self.removals: dict[str, object] = {}
        self.preparation: dict[str, object] | None = None
        self.context: list[object]
        self.context_file: dict[str, object] | None
        try:
            self.context, self.context_file = self._prepare()
            self.preparation = self.prepared()
            self._publish()
        except Exception as error:
            self.status, self.error = "failed", str(error)
            try:
                self.close()
            except Exception as cleanup_error:  # noqa: BLE001 - preserve every teardown failure while re-raising preparation failure.
                self.error += "; cleanup: " + str(cleanup_error)
            finally:
                try:
                    self._publish()
                finally:
                    self.peer.close()
            raise

    def _prepare(self) -> tuple[list[object], dict[str, object] | None]:
        service = self.service
        self.final, self.admission = self._final_state()
        if service.final.node is not None:
            self.node_info = service.final.node.path.stat()
        state = (
            service.state()
            if isinstance(service, LegacyDiagnosticOwner)
            else service.stock.state()
        )
        context = state["numeric_context"]
        if (
            service.active is None
            or service.active.node is None
            or service.active.events is None
            or KEY_MENU not in service.active.events["1"]
            or (
                not isinstance(service, LegacyDiagnosticOwner)
                and (service.pad is None or service.pad.edges.held)
            )
            or (
                not isinstance(service, LegacyDiagnosticOwner)
                and service.stock.launcher is not None
            )
            or not isinstance(context, list)
            or len(context) != PAIR_SIZE
            or (
                not isinstance(service, LegacyDiagnosticOwner)
                and context[0] != default_context_name()
            )
            or not isinstance(context[1], dict)
            or context[1].get("menu") not in (KEY_SPACE, [KEY_SPACE])
            or service.final.node is None
            or (
                not isinstance(service, LegacyDiagnosticOwner)
                and service.final_child is None
            )
        ):
            message = (
                "Transport prepare requires restored stock default "
                "and neutral owned source"
            )
            raise RuntimeError(message)
        observed_context_file = self._context_file()
        self.shortcut = service.active.state()
        self.shortcut_reader = service.active.node.open()
        self.final_reader = service.final.node.open()
        if read_ioctl_bits(
            descriptor=self.shortcut_reader, request=0x80604518, size=96
        ) or read_ioctl_bits(descriptor=self.final_reader, request=0x80604518, size=96):
            message = "Transport prepare requires neutral shortcut and SAME final"
            raise RuntimeError(message)
        for descriptor in (self.shortcut_reader, self.final_reader):
            events, removed = drain_input_events(descriptor)
            if events or removed:
                message = "Transport prepare found pre-case events or removed reader"
                raise RuntimeError(message)
        return context, observed_context_file

    def _final_state(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        if isinstance(self.service, LegacyDiagnosticOwner):
            return self.service.final_state()
        return self.service.stock.final_state()

    def _observer(self) -> dict[str, object]:
        if isinstance(self.service, LegacyDiagnosticOwner):
            return {
                "backend": "x11",
                "release": "43.1",
                "observer_kind": "worker-xtest",
                "admission_observation": "prepare-retained",
                "worker": self.compositor,
                "native_subfacts": {
                    "wayland": "not-applicable",
                    "labwc_admission": "not-applicable",
                    "labwc_removal_log": "not-applicable",
                },
            }
        return {"compositor": self.compositor}

    def _context_file(self) -> dict[str, object] | None:
        path = (
            self.service.context_path
            if isinstance(self.service, LegacyDiagnosticOwner)
            else None
        )
        return context_file(self.service.uid, path)

    def prepared(self) -> dict[str, object]:
        """Return pinned identities, never device descriptors or injection authority."""
        value: dict[str, object] = {
            "phase": "prepared",
            "binding": self.binding,
            "final": self.final,
            "admission": self.admission,
            **self._observer(),
            "context": self.context,
            "context_file": self.context_file,
            "shortcut": self.shortcut,
        }
        if isinstance(self.service, LegacyDiagnosticOwner):
            value["readers"] = {
                "shortcut": self.shortcut_reader,
                "final": self.final_reader,
                "broker_final": self.service.final.reader,
            }
        return value

    def _publish(self) -> None:
        value = {
            "schema": 1,
            "binding": self.binding,
            "status": self.status,
            "peer": self.peer_identity,
            "final": self.final,
            **self._observer(),
            "shortcut": self.shortcut,
            "admission": self.admission,
            "cases": self.cases,
            "removals": self.removals,
            "error": self.error,
            "preparation": self.preparation,
        }
        payload = json.dumps(value, separators=(",", ":")).encode("utf-8")
        if len(payload) > MAX_RECEIPT:
            message = "Transport root receipt exceeded its bound"
            raise RuntimeError(message)
        staged = self.service.root / ".transport-diagnostic.tmp"
        descriptor = os.open(
            staged,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
        )
        try:
            if os.write(descriptor, payload) != len(payload):
                message = "Truncated transport root receipt"
                raise OSError(message)
            os.fchmod(descriptor, 0o644)
            staged.replace(self.service.root / RECEIPT_NAME)
        finally:
            os.close(descriptor)
            with suppress(FileNotFoundError):
                staged.unlink()
        self._publish_durable(payload)

    def _publish_durable(self, payload: bytes) -> None:
        """Retain the exact receipt after the ordinary session runtime is gone."""
        directory = os.open(
            HOME / ".native-control",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
        )
        try:
            if filesystem_identity(os.fstat(directory)) != self.binding["control"]:
                message = "Transport result control directory changed"
                raise PermissionError(message)
            path = Path(f"/proc/self/fd/{directory}/transport-result.json")
            if os.path.lexists(path):
                if (
                    self.durable_identity is None
                    or node_identity(path.lstat()) != self.durable_identity
                ):
                    message = "Transport result already belongs to another run"
                    raise PermissionError(message)
                old, info = read_root_control_file(path, MAX_RECEIPT)
                if (
                    old != self.durable_payload
                    or stat.S_IMODE(info.st_mode) != PRIVATE_FILE_MODE
                ):
                    message = "Owned transport result bytes or mode changed"
                    raise PermissionError(message)
            staged = Path(f"/proc/self/fd/{directory}/.transport-result.tmp")
            descriptor = os.open(
                staged,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
            )
            try:
                if os.write(descriptor, payload) != len(payload):
                    message = "Truncated durable transport receipt"
                    raise OSError(message)
                os.fchmod(descriptor, 0o600)
                identity = node_identity(os.fstat(descriptor))
                staged.replace(path)
                self.durable_identity = identity
                self.durable_payload = payload
            finally:
                os.close(descriptor)
                with suppress(FileNotFoundError):
                    staged.unlink()
        finally:
            os.close(directory)

    def guard(self) -> None:
        """Revalidate live authority, or leave terminal legacy shutdown to its owner."""
        # Legacy deliberately faults a required app-owned daemon. Its ordinary
        # supervisor, not a surviving diagnostic Worker, now owns shutdown.
        if (
            isinstance(self.service, LegacyDiagnosticOwner)
            and self.status == "terminal-fault"
        ):
            return
        if transport_binding(self.service.diagnostic_env) != self.binding:
            message = "Transport diagnostic binding changed"
            raise PermissionError(message)
        if process_receipt(self.peer) != self.peer_identity or command_line(
            self.peer.pid
        )[:2] != ["/usr/bin/python3", str(RUNTIME_ROOT / "transport_probe.py")]:
            message = "Transport diagnostic receiver changed"
            raise PermissionError(message)
        if process_receipt(self.service.compositor) != self.compositor:
            message = "Transport diagnostic compositor changed"
            raise RuntimeError(message)
        if self.terminal:
            if self.status == "running" and (
                self.terminal_deadline is None
                or time.monotonic() >= self.terminal_deadline
            ):
                message = "Transport terminal completion exceeded receiver deadline"
                raise TimeoutError(message)
            self.service.terminal_check()
            self._terminal_observation()
        else:
            self.service.check()
            device, admission = self._final_state()
            if device != self.final or admission != self.admission:
                message = "Transport diagnostic lost SAME final or admission"
                raise RuntimeError(message)
            current_context = (
                self.service.state()["numeric_context"]
                if isinstance(self.service, LegacyDiagnosticOwner)
                else stock_details(
                    self.service.env, self.service.final, self.service.uid
                )["context"]
            )
            if (
                current_context != self.context
                or self._context_file() != self.context_file
            ):
                message = "Transport stock context changed after prepare"
                raise RuntimeError(message)

    def _collect(
        self, duration: float
    ) -> tuple[dict[str, list[list[int]]], dict[str, bool]]:
        events: dict[str, list[list[int]]] = {"shortcut": [], "final": []}
        removed = {"shortcut": self.source_removed, "final": self.final_removed}
        deadline = time.monotonic() + duration
        while True:
            for name, descriptor in (
                ("shortcut", self.shortcut_reader),
                ("final", self.final_reader),
            ):
                if descriptor is not None and not removed[name]:
                    rows, gone = drain_input_events(descriptor)
                    events[name].extend(rows)
                    removed[name] = gone
                    if len(events[name]) > MAX_PHASE_EVENTS:
                        message = "Transport phase exceeded kernel event bound"
                        raise RuntimeError(message)
            if time.monotonic() >= deadline:
                break
            if self.terminal:
                self.service.terminal_check()
            else:
                self.service.check()
            time.sleep(0.01)
        return events, removed

    def _chord(self, *, pressed: bool) -> None:
        if isinstance(self.service, LegacyDiagnosticOwner):
            self.service.chord(pressed=pressed)
            return
        pad = self.service.pad
        if pad is None:
            message = "Transport diagnostic pad disappeared"
            raise RuntimeError(message)
        guide = pad.definition.get("guide_code")
        if type(guide) is not int:
            message = "Transport pad Guide identity differs"
            raise ValueError(message)
        for code in (guide, 304) if pressed else (304, guide):
            pad.edges.edge(kind=1, code=code, value=int(pressed))
        pad.edges.writer.syn()

    def _terminal_observation(self) -> dict[str, object]:
        if isinstance(self.service, LegacyDiagnosticOwner):
            message = "Legacy final loss requires terminal shutdown observation"
            raise TypeError(message)
        source = self.service.final
        if self.node_info is None or source.node is None:
            message = "Transport terminal final pin is absent"
            raise RuntimeError(message)
        metadata = Path("/run/udev/data") / (
            f"c{os.major(self.node_info.st_rdev)}:{os.minor(self.node_info.st_rdev)}"
        )
        fds: list[dict[str, object]] = []
        for entry in Path(f"/proc/{self.service.compositor.pid}/fd").iterdir():
            try:
                info = entry.stat()
            except FileNotFoundError:
                continue
            if (
                stat.S_ISCHR(info.st_mode)
                and os.major(info.st_rdev) == INPUT_DEVICE_MAJOR
            ):
                fds.append(
                    {"fd": int(entry.name), "node_identity": list(node_identity(info))}
                )
        lines = self.service.removal_log(source.node.path.name, source.name)
        if "final" in self.removals:
            removal = self.removals["final"]
            if isinstance(removal, dict):
                removal.update(input_fds_after=fds, log_lines=lines)
        if (
            source.process.valid()
            or fds
            or os.path.lexists(source.node.path)
            or Path("/sys/devices/virtual/input", source.sysname).exists()
            or os.path.lexists(metadata)
        ):
            message = (
                "Transport final withdrawal retained creator/device/metadata/input FDs"
            )
            raise RuntimeError(message)
        if not lines:
            message = "LabWC named final removal evidence is absent"
            raise RuntimeError(message)
        # This proves final evdev withdrawal, not native parent-seat delivery.
        return {
            "creator_absent": True,
            "sysfs_absent": True,
            "node_absent": True,
            "metadata_absent": True,
            "input_fds": fds,
            "log_lines": lines,
        }

    def _remove_source(self) -> dict[str, object]:
        active = self.service.active
        if (
            active is None
            or active.pin is None
            or (
                not isinstance(self.service, LegacyDiagnosticOwner)
                and active.child is None
            )
            or active.node is None
            or active.kernel_name is None
        ):
            message = "Transport shortcut creator pin is absent"
            raise RuntimeError(message)
        creator = process_receipt(active.pin)
        descriptors = creator_descriptors(active.pin, active.kernel_name)
        paths_before = kernel_paths(
            node=active.node.path,
            name=active.kernel_name,
            devt=active.node.path.stat().st_rdev,
            publication=(
                None
                if isinstance(self.service, LegacyDiagnosticOwner)
                else self.service.root / "shortcut-ordinary.json"
            ),
        )
        admission_before = self._final_state()[1]
        pin, node, name = active.pin, active.node, active.kernel_name
        devt = active.node.path.stat().st_rdev
        evidence: dict[str, object] = {
            "creator": creator,
            "creator_descriptors_before": descriptors,
            "input_fds_before": admission_before,
            "kernel_before": paths_before,
        }
        self.removals["shortcut"] = evidence
        started = time.monotonic()
        active.pin.send(signal.SIGKILL)
        evidence["signal"] = int(signal.SIGKILL)
        self.shortcut_killed = True
        duplicates = close_creator_duplicates(active.kernel_name)
        evidence["creator_duplicates_closed"] = duplicates
        if isinstance(self.service, LegacyDiagnosticOwner):
            evidence.update(
                root_wait="not-child",
                root_reaped=False,
                app_wait_required=True,
                worker=self.compositor,
                admission_observation="prepare-retained",
            )
            # Forget the closed creator number before Source.close can encounter
            # a reused descriptor.
            if isinstance(active, LegacyGeneration):
                active.source.creator = None
        else:
            if active.child is None:
                message = "Transport shortcut child ownership is absent"
                raise RuntimeError(message)
            status = active.child.wait(
                timeout=max(0.01, 2 - (time.monotonic() - started))
            )
            evidence["returncode"] = status
            if status != -signal.SIGKILL:
                message = "Transport shortcut creator was not SIGKILLed"
                raise RuntimeError(message)
        while (
            active.pin.valid()
            or Path("/sys/devices/virtual/input", active.kernel_name).exists()
        ):
            if time.monotonic() - started >= REMOVAL_SECONDS:
                message = "Transport shortcut device did not disappear within2s"
                raise TimeoutError(message)
            time.sleep(0.01)
        disappeared = time.monotonic() - started
        disappeared_ns = time.monotonic_ns()
        descriptors_after = creator_descriptors(pin, name)
        evidence.update(
            disappeared_monotonic_ns=disappeared_ns,
            disappearance_seconds=disappeared,
            creator_descriptors_after=descriptors_after,
        )
        if descriptors_after:
            message = "Transport shortcut creator duplicates survived SIGKILL"
            raise RuntimeError(message)
        try:
            self.service.stop_generation(fatal=True)
        finally:
            evidence.update(self.service.last_stop)
            evidence["kernel_after"] = kernel_paths(
                node=node.path,
                name=name,
                devt=devt,
                publication=(
                    None
                    if isinstance(self.service, LegacyDiagnosticOwner)
                    else self.service.root / "shortcut-ordinary.json"
                ),
            )
            evidence["input_fds_after"] = self._final_state()[1]
        return evidence

    def _remove_final(self) -> dict[str, object]:
        source = self.service.final
        if self.service.active is not None or not self.source_removed:
            message = "Transport final removal requires destroyed shortcut generation"
            raise RuntimeError(message)
        creator = process_receipt(source.process)
        if source.node is None or self.node_info is None:
            message = "Transport final kernel pin disappeared"
            raise RuntimeError(message)
        descriptors = creator_descriptors(source.process, source.sysname)
        metadata_path = Path("/run/udev/data") / (
            f"c{os.major(self.node_info.st_rdev)}:{os.minor(self.node_info.st_rdev)}"
        )
        paths_before = kernel_paths(
            node=source.node.path,
            name=source.sysname,
            devt=self.node_info.st_rdev,
            publication=metadata_path,
        )
        admission_before = self._final_state()[1]
        evidence: dict[str, object] = {
            "creator": creator,
            "creator_descriptors_before": descriptors,
            "input_fds_before": admission_before,
            "kernel_before": paths_before,
            "observation_completed_monotonic_ns": None,
            "observation_attempt_monotonic_ns": None,
        }
        self.removals["final"] = evidence
        if isinstance(self.service, LegacyDiagnosticOwner):
            evidence["metadata_directory"] = filesystem_identity(
                metadata_path.parent.stat()
            )
            evidence["lifecycle"] = "required-daemon-terminal-fault"
            self.status = "terminal-fault"
            # Publish the exact live pins before the destructive signal. The
            # independent host must join shutdown; this process cannot witness
            # its own eventual absence.
            self._publish()
        self.service.close_diagnostic_pad()
        if not isinstance(self.service, LegacyDiagnosticOwner):
            self.service.stock.close()
        self.terminal = True
        self.terminal_deadline = time.monotonic() + 3
        started_ns = time.monotonic_ns()
        deadline_ns = started_ns + 2_000_000_000
        self._kill_final_creator(
            source=source, evidence=evidence, deadline_ns=deadline_ns
        )
        deadline = deadline_ns / 1_000_000_000
        while (
            source.process.valid()
            or Path("/sys/devices/virtual/input", source.sysname).exists()
        ):
            if time.monotonic() >= deadline:
                message = "Transport final creator/device did not disappear within2s"
                raise TimeoutError(message)
            time.sleep(0.01)
        disappeared_ns = time.monotonic_ns()
        descriptors_after = creator_descriptors(source.process, source.sysname)
        evidence.update(
            disappeared_monotonic_ns=disappeared_ns,
            creator_descriptors_after=descriptors_after,
        )
        if descriptors_after:
            message = "Transport final creator duplicates survived SIGKILL"
            raise RuntimeError(message)
        if isinstance(self.service, LegacyDiagnosticOwner):
            evidence.update(
                creator_absent=not source.process.valid(),
                kernel_after=kernel_paths(
                    node=source.node.path,
                    name=source.sysname,
                    devt=self.node_info.st_rdev,
                    publication=metadata_path,
                ),
                shutdown_observation="pending-independent-host",
            )
            return evidence
        # Do not pre-neutralize. Keep our independent reader for actual ENODEV.
        source.close()
        evidence["kernel_after"] = kernel_paths(
            node=source.node.path,
            name=source.sysname,
            devt=self.node_info.st_rdev,
            publication=metadata_path,
        )
        self._observe_final_removal(
            evidence,
            started_ns=started_ns,
            deadline_ns=deadline_ns,
            metadata_path=metadata_path,
            kernel=(source.node, self.node_info),
        )
        self._stop_api()
        return evidence

    def _kill_final_creator(
        self, *, source: Source, evidence: dict[str, object], deadline_ns: int
    ) -> None:
        source.process.send(signal.SIGKILL)
        evidence["signal"] = int(signal.SIGKILL)
        if (
            not isinstance(self.service, LegacyDiagnosticOwner)
            and self.service.final_child is None
        ):
            message = "Transport final child ownership is absent"
            raise RuntimeError(message)
        duplicates = close_creator_duplicates(source.sysname)
        evidence["creator_duplicates_closed"] = duplicates
        source.creator = None
        deadline = deadline_ns / 1_000_000_000
        if isinstance(self.service, LegacyDiagnosticOwner):
            evidence.update(
                root_wait="not-child",
                root_reaped=False,
                worker=self.compositor,
            )
        else:
            if self.service.final_child is None:
                message = "Transport final child ownership is absent"
                raise RuntimeError(message)
            status = self.service.final_child.wait(
                timeout=max(0.01, deadline - time.monotonic())
            )
            evidence["returncode"] = status
            if status != -signal.SIGKILL:
                message = "Transport final creator was not SIGKILLed"
                raise RuntimeError(message)

    def _observe_final_removal(
        self,
        evidence: dict[str, object],
        *,
        started_ns: int,
        deadline_ns: int,
        metadata_path: Path,
        kernel: tuple[EventNode, os.stat_result],
    ) -> None:
        source = self.service.final
        node, info = kernel
        deadline = deadline_ns / 1_000_000_000
        while True:
            evidence["observation_attempt_monotonic_ns"] = time.monotonic_ns()
            try:
                observed = self._terminal_observation()
            except RuntimeError:
                evidence["observation_attempt_monotonic_ns"] = time.monotonic_ns()
                evidence["disappearance_seconds"] = (
                    time.monotonic_ns() - started_ns
                ) / 1_000_000_000
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.01)
            else:
                evidence.update(
                    input_fds_after=observed["input_fds"],
                    kernel_after=kernel_paths(
                        node=node.path,
                        name=source.sysname,
                        devt=info.st_rdev,
                        publication=metadata_path,
                    ),
                    **observed,
                )
                completed_ns = time.monotonic_ns()
                evidence.update(
                    observation_attempt_monotonic_ns=completed_ns,
                    observation_completed_monotonic_ns=completed_ns,
                    disappearance_seconds=(completed_ns - started_ns) / 1_000_000_000,
                )
                if completed_ns > deadline_ns:
                    message = "Transport complete withdrawal observation exceeded2s"
                    raise TimeoutError(message)
                break

    def _pending(self, record: dict[str, object]) -> None:
        pending, _removed = self._collect(0)
        record["pending_events"] = pending
        if any(pending.values()):
            message = "Transport diagnostic found inter-phase kernel events"
            raise RuntimeError(message)

    @staticmethod
    def _removal_bounds(operation: str, record: dict[str, object]) -> None:
        removal = record.get("removal")
        if isinstance(removal, dict):
            disappeared_ns = removal.get("disappeared_monotonic_ns")
            began_ns = record["begin_monotonic_ns"]
            if (
                type(disappeared_ns) is not int
                or type(began_ns) is not int
                or not 0 <= disappeared_ns - began_ns <= REMOVAL_NS
            ):
                message = (
                    "Transport creator/device disappearance exceeded phase2s bound"
                )
                raise TimeoutError(message)
            if operation == "remove-final":
                completed_ns = removal.get("observation_completed_monotonic_ns")
                if (
                    type(completed_ns) is not int
                    or not disappeared_ns <= completed_ns <= began_ns + 2_000_000_000
                ):
                    message = (
                        "Transport complete withdrawal observation "
                        "exceeded phase2s bound"
                    )
                    raise TimeoutError(message)

    @staticmethod
    def _phase_values(operation: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
        shortcut_values = (
            (1, 0)
            if operation.startswith("normal-")
            else (1,)
            if operation == "hold-source"
            else (0,)
            if operation == "remove-source"
            else ()
        )
        final_values = (
            (1, 0)
            if operation.startswith("normal-")
            else (1,)
            if operation in ("hold-source", "hold-final")
            else (0,)
            if operation == "remove-source"
            else ()
        )
        return shortcut_values, final_values

    def _phase_state(
        self,
        operation: str,
        record: dict[str, object],
        events: dict[str, list[list[int]]],
        removed: dict[str, bool],
    ) -> None:
        self.guard()
        active_keys = {
            name: (
                read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96)
                if descriptor is not None and not removed[name]
                else []
            )
            for name, descriptor in (
                ("shortcut", self.shortcut_reader),
                ("final", self.final_reader),
            )
        }
        if operation == "hold-final" and isinstance(
            self.service, LegacyDiagnosticOwner
        ):
            helper = self.service.helper_source
            api = record.get("api")
            if (
                helper is None
                or self.api_pin is None
                or helper.process is not self.api_pin
                or not self.api_pin.valid()
                or helper.node is None
                or helper.reader is None
                or helper.name != "virtual keyboard"
                or not helper.valid()
                or read_ioctl_bits(
                    descriptor=helper.reader, request=0x80604521, size=96
                )
                != [KEY_MENU]
                or read_ioctl_bits(
                    descriptor=helper.reader, request=0x80604518, size=96
                )
                != [KEY_MENU]
                or not isinstance(api, dict)
            ):
                message = "Legacy send helper source/held state differs"
                raise RuntimeError(message)
            # The stock shebang can exec its interpreter after Popen returns.
            # Bind both receipts to the live helper only after source readiness.
            api["process"] = process_receipt(self.api_pin)
            api["helper_source"] = {
                "sysname": helper.sysname,
                "node": str(helper.node.path),
                "node_identity": list(node_identity(helper.node.path.stat())),
                "devt": helper.devt,
                "creator": process_receipt(helper.process),
            }
        shortcut_values, final_values = self._phase_values(operation)
        expected_shortcut = [[1, KEY_MENU, value] for value in shortcut_values]
        expected_final = [[1, KEY_SPACE, value] for value in final_values]
        # Evdev can provide the shortcut kernel's cancellation release before ENODEV.
        shortcut_ok = events["shortcut"] == expected_shortcut
        if operation == "remove-source":
            shortcut_ok = events["shortcut"] in ([], [[1, KEY_MENU, 0]])
        final_ok = events["final"] == expected_final
        if operation == "remove-final":
            final_ok = events["final"] in ([], [[1, KEY_SPACE, 0]])
            record["release_origin"] = (
                "kernel-evdev-release-before-disconnect"
                if events["final"]
                else (
                    "consumer-observation-required"
                    if isinstance(self.service, LegacyDiagnosticOwner)
                    else "compositor-removal-without-final-evdev-release"
                )
            )
        wanted = [KEY_SPACE] if operation in ("hold-source", "hold-final") else []
        shortcut_wanted = [KEY_MENU] if operation == "hold-source" else []
        if (
            not shortcut_ok
            or not final_ok
            or active_keys != {"shortcut": shortcut_wanted, "final": wanted}
        ):
            message = "Transport stock events or exact held state differ"
            raise RuntimeError(message)
        record.update(
            events=events,
            active_keys=active_keys,
            device_removed=removed,
            status="passed",
        )

    def _source_reader_removed(
        self, record: dict[str, object], removed: dict[str, bool]
    ) -> None:
        if not removed["shortcut"]:
            message = "Removed shortcut event reader did not report ENODEV"
            raise RuntimeError(message)
        removal = record["removal"]
        if isinstance(removal, dict):
            removal["enodev"] = True
            removal["reader_result"] = {
                "descriptor": self.shortcut_reader,
                "errno": errno.ENODEV,
                "name": "ENODEV",
            }
            cleanup = removal.get("cleanup")
            if isinstance(cleanup, dict):
                removal.update(cleanup)
        self.source_removed = True
        self.removals["shortcut"] = record["removal"]
        self._chord(pressed=False)

    def _final_reader_removed(
        self, record: dict[str, object], removed: dict[str, bool]
    ) -> None:
        if not removed["final"]:
            message = "Removed final event reader did not report ENODEV"
            raise RuntimeError(message)
        removal = record["removal"]
        if isinstance(removal, dict):
            removal["enodev"] = True
            removal["reader_result"] = {
                "descriptor": self.final_reader,
                "errno": errno.ENODEV,
                "name": "ENODEV",
            }
        self.final_removed = True
        self.removals["final"] = record["removal"]

    def _complete_events(self) -> tuple[dict[str, list[list[int]]], dict[str, bool]]:
        if (
            not self.source_removed
            or not self.final_removed
            or len(self.cases) != len(TRANSPORT_CASES) - 1
        ):
            message = "Transport completion lacks both destructive cases"
            raise RuntimeError(message)
        return self._collect(0)

    def _source_chord(
        self, operation: str, events: dict[str, list[list[int]]]
    ) -> dict[str, bool]:
        self._chord(pressed=True)
        rows, removed = self._collect(0.22)
        events.update(rows)
        if operation.startswith("normal-"):
            self._chord(pressed=False)
            more, removed = self._collect(0.22)
            for name, event_rows in events.items():
                event_rows.extend(more[name])
        return removed

    def _hold_final(self, record: dict[str, object]) -> None:
        if isinstance(self.service, LegacyDiagnosticOwner):
            self.api = subprocess.Popen(
                ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
                env=self.service.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                user=self.service.uid,
                group=self.service.broker.gid,
                extra_groups=self.service.groups,
                # The private owner is single-threaded and confines before exec.
                preexec_fn=no_new_privileges,  # noqa: PLW1509
            )
            self.api_pin = OwnedProcess(self.api.pid)
            self.service.helper_pin = self.api_pin
            record["api"] = {
                "argv": ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
                "process": process_receipt(self.api_pin),
                "injection_kind": "stock43-send-helper-source",
            }
            return
        self.api = subprocess.Popen(
            ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
            env=self.service.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.api_pin = OwnedProcess(self.api.pid)
        record["api"] = {
            "argv": ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
            "process": process_receipt(self.api_pin),
        }

    def _finish_case(self, operation: str, record: dict[str, object]) -> None:
        role = (
            "shortcut"
            if operation == "remove-source"
            else "final"
            if operation == "remove-final"
            else None
        )
        if role is not None and role in self.removals:
            record["removal"] = self.removals[role]
        record["end_monotonic_ns"] = time.monotonic_ns()
        self.cases.append(record)
        self._publish()

    def _admit_phase(self, peer: OwnedProcess, operation: str) -> None:
        self.guard()
        if (peer.pid, peer.start) != (self.peer.pid, self.peer.start):
            message = "Transport phase belongs to another receiver"
            raise PermissionError(message)
        if operation != "abort" and (
            self.status != "running"
            or len(self.cases) >= len(TRANSPORT_CASES)
            or operation != TRANSPORT_CASES[len(self.cases)]
        ):
            message = "Transport diagnostic phase is repeated or out of order"
            raise ValueError(message)

    def _legacy_terminal_phase(self, record: dict[str, object]) -> dict[str, object]:
        """Retain only actual immediate kernel observations after required failure."""
        events, removed = self._collect(0)
        if removed["final"]:
            self._final_reader_removed(record, removed)
        try:
            self._phase_state("remove-final", record, events, removed)
        except RuntimeError as error:
            record["terminal_observation_error"] = str(error)
        record.update(
            status="terminal-fault",
            lifecycle="required-daemon-terminal-fault",
            events=events,
            device_removed=removed,
        )
        self.status = "terminal-fault"
        return {
            "phase": "remove-final",
            "name": "remove-final",
            "status": "terminal-fault",
            "record": record,
        }

    def perform(self, peer: OwnedProcess, operation: str) -> dict[str, object]:
        """Execute only the next literal step, retaining failure and raw evidence."""
        self._admit_phase(peer, operation)
        if operation == "abort":
            self.status = "aborted"
            self.close()
            self._publish()
            return {"phase": "aborted", "status": self.status}
        record: dict[str, object] = {
            "name": operation,
            "status": "failed",
            "begin_monotonic_ns": time.monotonic_ns(),
            "final": self.final,
            **self._observer(),
            "admission": self.admission,
        }
        events: dict[str, list[list[int]]] = {"shortcut": [], "final": []}
        try:
            self._pending(record)
            if operation.startswith("normal-") or operation == "hold-source":
                removed = self._source_chord(operation, events)
            elif operation == "remove-source":
                record["removal"] = self._remove_source()
                events, removed = self._collect(0.3)
                self._source_reader_removed(record, removed)
            elif operation == "hold-final":
                self._hold_final(record)
                events, removed = self._collect(0.3)
            elif operation == "remove-final":
                record["removal"] = self._remove_final()
                if isinstance(self.service, LegacyDiagnosticOwner):
                    return self._legacy_terminal_phase(record)
                events, removed = self._collect(0.3)
                self._final_reader_removed(record, removed)
            else:
                events, removed = self._complete_events()
            self._removal_bounds(operation, record)
            self._phase_state(operation, record, events, removed)
            if operation == "complete":
                self.status = "passed"
                self.close()
        except (
            OSError,
            ValueError,
            RuntimeError,
            subprocess.SubprocessError,
            ExceptionGroup,
        ) as error:
            record.update(status="failed", events=events, error=str(error))
            self.status, self.error = "failed", str(error)
            try:
                self.close()
            except Exception as cleanup_error:  # noqa: BLE001 - retain every cleanup failure alongside the failed phase.
                record["cleanup_error"] = str(cleanup_error)
            raise
        finally:
            self._finish_case(operation, record)
        return {
            "phase": operation,
            "name": operation,
            "status": "passed",
            "record": record,
        }

    def fail(self, error: Exception) -> None:
        """Retain a failed admission/lease/order boundary and attempt all cleanup."""
        self.status, self.error = "failed", str(error)
        try:
            self.close()
        except Exception as cleanup_error:  # noqa: BLE001 - retain every independent cleanup failure in the durable error.
            self.error += "; cleanup: " + str(cleanup_error)
        finally:
            self._publish()

    def _stop_api(self) -> None:
        if self.api is not None:
            if self.api.poll() is None and self.api_pin is not None:
                self.api_pin.send(signal.SIGTERM)
            try:
                self.api.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                if self.api_pin is not None:
                    self.api_pin.send(signal.SIGKILL)
                self.api.wait(timeout=0.5)
            if isinstance(self.service, LegacyDiagnosticOwner):
                helper = self.service.helper_source
                api, self.api = self.api, None
                pin, self.api_pin = self.api_pin, None
                self.service.helper_pin = None
                try:
                    if (
                        helper is not None
                        and helper.sysname in self.service.broker.sources
                    ):
                        if self.status == "terminal-fault":
                            # Root owns this helper reader, not the dead Worker's
                            # input authority. Close it without a later reset.
                            self.service.broker.sources.pop(helper.sysname)
                            self.service.broker.acknowledged.discard(helper.sysname)
                            helper.close()
                        else:
                            self.service.broker.revoke(helper.sysname)
                finally:
                    self.removals["helper"] = {
                        "creator": (
                            {"pid": pin.pid, "start": pin.start}
                            if pin is not None
                            else None
                        ),
                        "sysname": helper.sysname if helper is not None else None,
                        "devt": helper.devt if helper is not None else None,
                        "returncode": api.returncode,
                        "root_reaped": True,
                        "creator_absent": pin is not None and not pin.valid(),
                        "broker_reader_closed": (
                            helper is None or helper.reader is None
                        ),
                    }
                    if pin is not None:
                        pin.close()
                return
            self.api = None
        if self.api_pin is not None:
            self.api_pin.close()
            self.api_pin = None

    def close(self) -> None:
        """Attempt all independently owned teardown even after a failed phase."""
        errors: list[Exception] = []
        for action in (
            self._stop_api,
            self.service.close_diagnostic_pad,
            lambda: self.service.stop_generation(fatal=self.shortcut_killed),
        ):
            try:
                action()
            except Exception as error:  # noqa: BLE001 - attempt every independent owned cleanup and raise all failures together.
                errors.append(error)
        shortcut_child = self.shortcut.get("child")
        removal = self.removals.get("shortcut")
        if (
            isinstance(removal, dict)
            and isinstance(shortcut_child, dict)
            and self.service.last_stop.get("pid") == shortcut_child.get("pid")
        ):
            removal.update(self.service.last_stop)
        for name in ("shortcut_reader", "final_reader"):
            descriptor = getattr(self, name)
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError as error:
                    errors.append(error)
                setattr(self, name, None)
        if self.status == "terminal-fault":
            try:
                self._publish()
            except Exception as error:  # noqa: BLE001 - retain publication failure alongside owned cleanup.
                errors.append(error)
        if errors:
            message = "Transport diagnostic cleanup failed"
            raise ExceptionGroup(message, errors)
