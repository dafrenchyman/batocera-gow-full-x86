"""Borrow the legacy Broker without adopting its app-owned creators."""

import fcntl
import json
import os
import struct
import subprocess
from pathlib import Path

from batocera_gow.runtime.input.child_process import (
    no_new_privileges,
    verify_application,
)
from batocera_gow.runtime.input.context import context_file
from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.process_pins import OwnedProcess, read_pidfile
from batocera_gow.runtime.input.processes import command_line, process_receipt
from batocera_gow.runtime.input.sources import (
    Source,
    final_input_descriptors,
    node_identity,
)

from .contracts import KEY_SPACE, MAX_RECEIPT, MUTATE_IOCTL_BUFFER, LegacyBroker

_EVENT = struct.Struct("llHHi")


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
