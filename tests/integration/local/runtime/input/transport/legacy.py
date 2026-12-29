"""One legacy Broker, app creator and diagnostic-control fixture lifetime."""

import base64
import fcntl
import json
import os
import select
import signal
import socket
import stat
import subprocess
import time
from collections.abc import Mapping
from contextlib import ExitStack, closing
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

import batocera_gow.runtime.input.child_process as input_child_process
import batocera_gow.runtime.input.legacy as input_legacy
import batocera_gow.runtime.input.legacy_control as input_legacy_control
import batocera_gow.runtime.input.process_pins as input_process_pins
import batocera_gow.runtime.input.processes as input_processes
import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.diagnostics.input.transport import (
    destruction as transport_destruction,
)
from batocera_gow.runtime.diagnostics.input.transport import (
    diagnostic as transport_diagnostic,
)
from batocera_gow.runtime.diagnostics.input.transport import legacy as transport_legacy
from batocera_gow.runtime.diagnostics.input.transport import (
    observations as transport_observations,
)
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.selection import LEGACY_SELECTION
from tests.integration.local.runtime.diagnostics.input.transport.admission import (
    legacy_dispatch_command,
)
from tests.integration.local.runtime.input.transport.devices import BorrowedChild
from tests.integration.local.runtime.input.transport.legacy_kernel import LegacyKernel
from tests.integration.local.runtime.input.transport.processes import cleanup_process
from tests.integration.local.runtime.input.transport.protocol import CASES
from tests.integration.local.runtime.input.transport.sources import LegacySource

if TYPE_CHECKING:
    from tests.integration.local.runtime.input.transport.contracts import FixtureContext


class LegacyRun:
    """Keep legacy owner preparation, peer driving and cleanup in one lifetime."""

    def __init__(
        self,
        fixture: "FixtureContext",
        *,
        resources: ExitStack,
        patches: pytest.MonkeyPatch,
    ) -> None:
        """Pin actual app creators before opening the production Broker endpoint."""
        kernel = fixture.kernel
        bootstrap = fixture.peer_bootstrap
        if not isinstance(kernel, LegacyKernel) or not isinstance(bootstrap, dict):
            message = "Legacy kernel/app bootstrap missing"
            raise TypeError(message)
        self.fixture, self.kernel = fixture, kernel
        self.pidfile = fixture.root / "hotkeygen.pid"
        fixture.service.close()
        self.owner = input_legacy.Broker(
            command=legacy_dispatch_command(fixture.root),
            identity=(1000, 1000),
            process_factory=input_child_process.start_process,
            monotonic=time.monotonic,
            sleep=time.sleep,
        )
        fixture.result["broker_pid"] = os.getpid()
        self.peer = resources.enter_context(
            closing(OwnedProcess(int(bootstrap["pid"])))
        )
        self.source_pin = resources.enter_context(
            closing(OwnedProcess(int(bootstrap["source_pid"])))
        )
        resources.callback(self.stop_worker)
        resources.callback(self.owner.close_sources)
        self.prepare_sources(
            descriptors=(int(bootstrap["source_fd"]), int(bootstrap["pad_fd"])),
            resources=resources,
        )
        self.real_command = input_processes.command_line
        self.source_command = self.real_command(self.source_pin.pid)
        self.scan_creators = transport_observations.creator_descriptors
        self.send_packet = input_shortcut_protocol.send_packet
        self.configure(patches)
        self.owner.diagnostic.open()
        resources.callback(self.owner.diagnostic.close)

    def stop_worker(self) -> None:
        """Bound the actual borrowed Worker shutdown without claiming app waits."""
        fixture = self.fixture
        if fixture.compositor.poll() is None:
            input_shortcut_protocol.send_packet(fixture.display_parent, {"stop": True})
            try:
                fixture.compositor.wait(timeout=3)
            except subprocess.TimeoutExpired:
                cleanup_process(fixture.compositor)

    def prepare_sources(
        self, *, descriptors: tuple[int, int], resources: ExitStack
    ) -> None:
        """Borrow actual app creators and keep Source's real revoke/close contract."""
        fixture, kernel, owner = self.fixture, self.kernel, self.owner
        kernel.source.process = BorrowedChild(self.source_pin)
        kernel.pad.process = BorrowedChild(self.peer)
        for device, actor, number in (
            (kernel.source, self.source_pin, descriptors[0]),
            (kernel.pad, self.peer, descriptors[1]),
        ):
            # Only the pad reopen is writable, as with actual pidfd_getfd.
            descriptor = (
                kernel.real_open(
                    f"/proc/{actor.pid}/fd/{number}", os.O_RDWR | os.O_CLOEXEC
                )
                if device is kernel.pad
                else fixture.duplicate(actor, number)
            )
            device.creator = kernel.physical_identity(kernel.real_fstat(descriptor))
            kernel.sysname(descriptor)
            source = LegacySource(
                kernel=kernel,
                device=device,
                process=actor,
                creator=(number, descriptor),
                name="evmapy" if device is kernel.source else "gow input trial gamepad",
            )
            owner.sources[source.sysname] = source
        owner.sources[fixture.final.sysname] = fixture.final
        owner.acknowledged.add(fixture.final.sysname)
        owner.worker_identity, owner.worker_ready = fixture.compositor_pin, True
        owner.tree = input_process_pins.ProcessTree(self.peer)
        resources.callback(owner.tree.close)
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        resources.callback(parent.close)
        resources.callback(child.close)
        owner.connection = parent
        self.pidfile.write_text(str(fixture.final_child.pid), encoding="ascii")
        os.chown(self.pidfile, 1000, 1000)
        (fixture.root / "image-selection.json").write_text(
            json.dumps(LEGACY_SELECTION.record()), encoding="utf-8"
        )

    def command_line(self, pid: int) -> list[str]:
        """Model stock evmapy's installed spelling, retaining actual peer argv."""
        observed = self.real_command(pid)
        return (
            ["/usr/bin/python", "/usr/bin/evmapy"]
            if pid == self.source_pin.pid and observed == self.source_command
            else observed
        )

    def discover(self, process: OwnedProcess, _device: int) -> None:
        """Admit only the real helper pin and its independently observed creator."""
        diagnostic_owner = self.owner.diagnostic.diagnostic_owner
        if (
            diagnostic_owner is None
            or process is not diagnostic_owner.helper_pin
            or not process.valid()
        ):
            message = "Wrong actual helper process"
            raise RuntimeError(message)
        if (
            self.kernel.mode.startswith("helper-exec")
            and "helper_exec" not in self.fixture.result
        ):
            before = process_receipt(process)
            os.kill(process.pid, signal.SIGUSR1)
            expires = time.monotonic() + 3
            while process.valid() and time.monotonic() < expires:
                after = process_receipt(process)
                if after["executable_inode"] != before["executable_inode"]:
                    self.fixture.result["helper_exec"] = {
                        "before": before,
                        "after": after,
                    }
                    break
            else:
                message = "Real helper did not cross the gated executable transition"
                raise RuntimeError(message)
        for entry in Path(f"/proc/{process.pid}/fd").iterdir():
            number = int(entry.name)
            if (
                self.kernel.physical_identity(self.kernel.real_stat(entry))
                == self.kernel.helper.creator
            ):
                descriptor = self.fixture.duplicate(process, number)
                source = LegacySource(
                    kernel=self.kernel,
                    device=self.kernel.helper,
                    process=process,
                    creator=(number, descriptor),
                    name="virtual keyboard",
                )
                self.owner.sources[source.sysname] = source
                return
        message = "Real helper creator descriptor absent"
        raise RuntimeError(message)

    def namespace_creators(
        self, process: OwnedProcess, name: str
    ) -> list[dict[str, object]]:
        """Model only installed root PID1, retaining real scanned FD identities."""
        rows = self.scan_creators(process, name)
        for row in rows:
            if row["pid"] == os.getpid():
                row["pid"] = 1
        return rows

    def configure(self, patches: pytest.MonkeyPatch) -> None:
        """Replace only installed stock/kernel paths and externally observed actors."""
        fixture, kernel = self.fixture, self.kernel
        patches.setattr(transport_diagnostic, "command_line", self.command_line)
        patches.setattr(transport_legacy, "command_line", self.command_line)
        patches.setattr(
            transport_legacy,
            "read_pidfile",
            lambda _path, uid: input_process_pins.read_pidfile(self.pidfile, uid),
        )
        patches.setattr(
            transport_legacy.LegacyDiagnosticOwner,
            "context_path",
            fixture.root / "legacy-context",
        )
        patches.setattr(input_legacy, "RUNTIME_ROOT", fixture.root)
        patches.setattr(input_legacy_control, "RUNTIME_ROOT", fixture.root)
        patches.setattr(input_shortcut_protocol, "ROOT", fixture.root)
        patches.setattr(
            transport_destruction,
            "creator_descriptors",
            self.namespace_creators,
        )
        patches.setattr(input_legacy, "sysname", kernel.sysname)
        patches.setattr(
            input_legacy,
            "write_status",
            lambda value: (fixture.root / "broker-status.json").write_text(
                json.dumps(value), encoding="utf-8"
            ),
        )
        patches.setattr(fcntl, "ioctl", kernel.ioctl)
        patches.setattr(os, "write", kernel.write)
        patches.setattr(self.owner, "discover_process", self.discover)
        for key, value in fixture.diagnostic_env.items():
            patches.setenv(key, value)
        if fixture.mode.startswith("legacy-reply-"):
            patches.setattr(input_legacy_control, "send_packet", self.send_reply)

    def send_reply(
        self, connection: socket.socket, value: Mapping[str, object]
    ) -> None:
        """Corrupt only the successful wire reply, never the real dispatch or client."""
        reply = dict(value)
        if reply.get("command") == "prepare-transport-diagnostic":
            damage = self.fixture.mode.removeprefix("legacy-reply-")
            if damage == "missing-command":
                reply.pop("command")
            elif damage == "wrong-command":
                reply["command"] = "transport-diagnostic"
            elif damage == "refused":
                reply = {"ok": False, "error": "fixture wire refusal"}
            elif damage == "malformed":
                connection.send(b"[]")
                return
            else:
                raise ValueError(damage)
        self.send_packet(connection, reply)

    def drive(
        self, value: dict[str, object], *, local: bool = False
    ) -> dict[str, object]:
        """Route one actual app request through Broker and retain its real reply."""
        fixture = self.fixture
        input_shortcut_protocol.send_packet(
            fixture.display_parent, {"request": value, "peer": 0}
        )
        if not local:
            listener = self.owner.diagnostic.diagnostic_listener
            if listener is None or not select.select([listener], [], [], 5)[0]:
                message = "Legacy receiver did not reach Broker endpoint"
                raise TimeoutError(message)
            self.owner.diagnostic.tick()
        while True:
            response = input_shortcut_protocol.packet(fixture.display_parent)
            if "response" in response:
                result = response["response"]
                if not isinstance(result, dict):
                    raise TypeError(result)
                fixture.replies.append(result)
                return result

    def run_consumers(self) -> None:
        """Drive actual consumer requests within the original response boundaries."""
        fixture, kernel = self.fixture, self.kernel
        input_shortcut_protocol.send_packet(
            fixture.display_parent,
            {
                "request": {
                    "fixture": "run-consumers",
                    "final": fixture.final.summary(),
                },
                "peer": 0,
            },
        )
        listener = self.owner.diagnostic.diagnostic_listener
        if listener is None:
            message = "Legacy diagnostic listener missing"
            raise RuntimeError(message)
        while True:
            ready, _, _ = select.select([listener, fixture.display_parent], [], [], 15)
            if not ready:
                message = "Legacy ConsumerDiagnostic stopped issuing bounded requests"
                raise TimeoutError(message)
            if listener in ready:
                self.owner.diagnostic.tick()
            if fixture.display_parent in ready:
                response = input_shortcut_protocol.packet(fixture.display_parent)
                if (
                    response.get("removed") is True
                    and not kernel.final_release_observed
                ):
                    kernel.final_release_observed = True
                    kernel.record_delivery(0)
                if "response" in response:
                    report = response["response"]
                    if not isinstance(report, dict):
                        raise TypeError(report)
                    fixture.result.update(report)
                    consumer_raw = (
                        fixture.directory / "native-transport-consumers.json"
                    ).read_bytes()
                    fixture.result["consumer_receipt"] = json.loads(consumer_raw)
                    fixture.result["consumer_bytes"] = base64.b64encode(
                        consumer_raw
                    ).decode()
                    return

    def run_operations(self) -> None:
        """Keep early-complete and replay refusals on the production ordered API."""
        self.drive({"command": "prepare-transport-diagnostic"})
        operations = (
            ["complete"] if self.fixture.mode == "legacy-early-complete" else CASES
        )
        for name in operations:
            response = self.drive(
                {"command": "transport-diagnostic", "operation": name}
            )
            if name == "remove-source":
                self.fixture.result.update(
                    self.drive({"fixture": "wait-source"}, local=True)
                )
            if response.get("ok") is not True:
                break
            if self.fixture.mode == "legacy-replay":
                self.drive({"command": "transport-diagnostic", "operation": name})
                break

    def run(self) -> tuple[dict[str, object], dict[str, object]]:
        """Retain durable evidence and attempt all independent cleanup on failure."""
        fixture = self.fixture
        try:
            if fixture.mode in (
                "legacy-no-session",
                "legacy-stuck-source",
            ) or fixture.mode.startswith("legacy-reply-"):
                self.run_consumers()
            else:
                self.run_operations()
            if not fixture.durable.exists():
                message = json.dumps(
                    {"consumer_result": fixture.result, "replies": fixture.replies},
                    indent=2,
                )
                raise RuntimeError(message)
            raw = fixture.durable.read_bytes()
            info = fixture.durable.stat()
            fixture.result.update(
                receipt=json.loads(raw),
                durable_bytes=base64.b64encode(raw).decode(),
                durable_owner=[info.st_uid, info.st_gid],
                durable_mode=stat.S_IMODE(info.st_mode),
                durable_nlink=info.st_nlink,
                replies=fixture.replies,
            )
        finally:
            self.owner.diagnostic.close()
            for name in list(self.owner.sources):
                self.owner.revoke(name)
            cleanup = fixture.cleanup([])
        return fixture.result, cleanup


def run_legacy(
    fixture: "FixtureContext",
    *,
    resources: ExitStack,
    patches: pytest.MonkeyPatch,
) -> tuple[dict[str, object], dict[str, object]]:
    """Exercise the existing Broker API with actual confined app-owned creators."""
    return LegacyRun(fixture, resources=resources, patches=patches).run()
