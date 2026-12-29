"""One native transport fixture acquisition, execution and cleanup lifetime."""

import errno
import json
import os
import select
import shutil
import socket
import subprocess
import sys
from contextlib import ExitStack, closing, suppress
from pathlib import Path

import pytest

import batocera_gow.runtime.input.lifecycle as input_lifecycle
import batocera_gow.runtime.input.shortcut.completion as input_shortcut_completion
import batocera_gow.runtime.input.shortcut.controls as input_shortcut_controls
import batocera_gow.runtime.input.shortcut.generation as input_shortcut_generation
import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
import batocera_gow.runtime.input.shortcut.service as input_shortcut_service
import batocera_gow.runtime.input.shortcut.target as input_shortcut_target
import batocera_gow.runtime.input.stock_details as input_stock_details
import tests.integration.local.runtime.input.worker.stock_fixtures as stock_model
from batocera_gow.runtime.diagnostics.input.transport import (
    diagnostic as transport_diagnostic,
)
from batocera_gow.runtime.diagnostics.input.transport import (
    evidence as transport_evidence,
)
from batocera_gow.runtime.diagnostics.input.transport import legacy as transport_legacy
from batocera_gow.runtime.diagnostics.input.transport import (
    observations as transport_observations,
)
from batocera_gow.runtime.diagnostics.input.transport import phases as transport_phases
from batocera_gow.runtime.diagnostics.input.transport import (
    preparation as transport_preparation,
)
from batocera_gow.runtime.diagnostics.input.transport import sender as transport_sender
from batocera_gow.runtime.input import context as stock_context
from batocera_gow.runtime.input import requests
from batocera_gow.runtime.input.process_pins import OwnedProcess
from tests.integration.local.runtime.diagnostics.input.transport.admission import (
    install_peer,
)
from tests.integration.local.runtime.input.transport import scenarios
from tests.integration.local.runtime.input.transport.kernel import Kernel
from tests.integration.local.runtime.input.transport.legacy import run_legacy
from tests.integration.local.runtime.input.transport.legacy_kernel import LegacyKernel
from tests.integration.local.runtime.input.transport.processes import (
    LegacyProcesses,
    Processes,
    cleanup_consumer,
    cleanup_process,
    start_consumer,
)
from tests.integration.local.runtime.input.transport.protocol import MODULE
from tests.integration.local.runtime.input.transport.receipts import (
    binding_files,
    fixture_init_identity,
    read_default_context,
)
from tests.integration.local.runtime.input.transport.resources import (
    FIXTURE_DIRECTORY,
    PROJECT_ROOT,
)
from tests.integration.local.runtime.input.transport.sources import Final


class LifecycleFixture:
    """Drive one owned fixture lifetime with unchanged production protocol steps."""

    def __init__(
        self,
        root: Path,
        mode: str,
        *,
        resources: ExitStack,
        patches: pytest.MonkeyPatch,
    ) -> None:
        """Prepare the same owned stock files and kernel/process boundaries."""
        self.root, self.mode = root, mode
        self.before_fds = len(list(Path("/proc/self/fd").iterdir()))
        self.root.chmod(0o755)
        self.directory = self.root / "stock"
        self._prepare_stock_files()
        self.installed, peer_env = install_peer(self.root)
        self.env = dict(
            peer_env,
            PYTHONPATH=peer_env["PYTHONPATH"] + os.pathsep + str(PROJECT_ROOT),
            DBUS_SYSTEM_BUS_ADDRESS="unix:path=modeled-stock-bus",
        )
        if mode.startswith("legacy-"):
            self._prepare_legacy_environment()
        self.diagnostic_env = binding_files(self.root / "home")
        self.kernel = (
            LegacyKernel(self.root, self.mode)
            if mode.startswith("legacy-")
            else Kernel(self.root, self.mode)
        )
        self.processes = (
            LegacyProcesses(self.kernel)
            if isinstance(self.kernel, LegacyKernel)
            else Processes(self.kernel)
        )
        self.result: dict[str, object] = {}
        self.replies: list[dict[str, object]] = []
        self.teardown_errors: list[str] = []
        self.real_samefile = Path.samefile

        def samefile(path: Path, other: str | os.PathLike[str]) -> bool:
            if (
                str(path).startswith("/proc/")
                and path.name == "exe"
                and str(other) == "/usr/bin/python3"
            ):
                return self.real_samefile(path, sys.executable)
            return self.real_samefile(path, other)

        def duplicate(actor: OwnedProcess, number: int) -> int:
            if not actor.valid():
                raise ProcessLookupError(actor.pid)
            return self.kernel.real_open(
                f"/proc/{actor.pid}/fd/{number}", os.O_RDONLY | os.O_CLOEXEC
            )

        def default_name() -> str:
            return read_default_context(self.root / "default-context")

        self.samefile = samefile
        self.duplicate = duplicate
        self.default_name = default_name
        creator_path = self.root / "final.creator"
        self.creator = os.open(
            creator_path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600
        )
        self.kernel.final.creator = self.kernel.physical_identity(
            os.fstat(self.creator)
        )
        self.final_child = start_consumer(
            descriptor=self.creator, directory=self.directory, env=self.env
        )
        resources.callback(
            cleanup_consumer, self.final_child, self.directory / "completion-events"
        )
        self.kernel.final.process = self.final_child
        self.kernel.sysname(self.creator)
        self.pin = resources.enter_context(closing(OwnedProcess(self.final_child.pid)))
        self._patch_kernel(patches)
        self.final = Final(self.kernel, self.pin, os.dup(self.creator), self.creator)
        os.close(self.creator)
        resources.callback(self.final.close)
        self.log = self.root / "labwc.log"
        self.endpoint = self.root / "shortcut-control"
        self.display_parent, self.compositor = self._start_display_process(resources)
        self.compositor_pin = resources.enter_context(
            closing(OwnedProcess(self.compositor.pid))
        )
        self.display_parent.settimeout(10)
        ready = input_shortcut_protocol.packet(self.display_parent)
        if ready.get("ready") is not True:
            message = "Owned display fixture did not become ready"
            raise RuntimeError(message)
        self.peer_bootstrap = ready.get("owners")
        self.service = self._create_service()
        self.durable = self.root / "home/.native-control/transport-result.json"

    def _prepare_legacy_environment(self) -> None:
        """Install the legacy-only peer environment and fixed consumer helper."""
        self.env["LEGACY_FIXTURE_ROOT"] = str(self.root)
        self.env["LEGACY_FIXTURE_PYTHON"] = str(Path(sys.executable).resolve())
        self.env["LEGACY_FIXTURE_BROKER_PID"] = str(os.getpid())
        self.env["TRANSPORT_FIXTURE_PHASE"] = str(self.directory / "phase")
        self.env["TRANSPORT_FIXTURE_EVENTS"] = str(self.directory / "input-events.json")
        shutil.copyfile(
            FIXTURE_DIRECTORY / "transport_consumer.py",
            self.root
            / "python/batocera_gow/runtime/diagnostics/input/receiver/sdl_consumer.py",
        )

    def _prepare_stock_files(self) -> None:
        self.directory.mkdir(mode=0o700)
        stock_model.prepare(self.directory)
        (self.directory / "event1.json").write_text('{"actions":[]}', encoding="utf-8")
        os.chown(self.directory, 1000, 1000)
        for path in self.directory.iterdir():
            os.chown(path, 1000, 1000)
        (self.root / "context").write_text(
            '{"context":{"name":"emulationstation","keys":{"menu":"KEY_SPACE"}}}',
            encoding="utf-8",
        )
        (self.root / "default-context").write_text(
            '{"name":"emulationstation"}', encoding="utf-8"
        )

    def _patch_kernel(self, patches: pytest.MonkeyPatch) -> None:
        patches.setattr(os, "stat", self.kernel.stat)
        patches.setattr(os, "lstat", self.kernel.lstat)
        patches.setattr(os, "fstat", self.kernel.fstat)
        patches.setattr(os, "open", self.kernel.open)
        patches.setattr(os, "unlink", self.kernel.unlink)
        patches.setattr(os, "read", self.kernel.read)
        patches.setattr(os, "mknod", self.kernel.mknod)
        patches.setattr(OwnedProcess, "duplicate", self.duplicate)
        patches.setattr(Path, "samefile", self.samefile)
        patches.setattr(
            requests,
            "native_init_identity",
            fixture_init_identity,
        )
        patches.setattr(transport_evidence, "HOME", self.root / "home")
        patches.setattr(requests, "HOME", self.root / "home")
        patches.setattr(transport_diagnostic, "RUNTIME_ROOT", self.root)
        patches.setattr(stock_context, "CONTEXT_PATH", self.root / "context")
        patches.setattr(transport_legacy, "read_ioctl_bits", self.kernel.bits)
        patches.setattr(transport_preparation, "read_ioctl_bits", self.kernel.bits)
        patches.setattr(transport_phases, "read_ioctl_bits", self.kernel.bits)
        patches.setattr(transport_observations, "sysname", self.kernel.sysname)
        patches.setattr(
            transport_diagnostic,
            "stock_details",
            lambda *_args, **_kwargs: self.kernel.details(),
        )
        patches.setattr(
            transport_preparation,
            "default_context_name",
            self.default_name,
        )
        patches.setattr(transport_diagnostic, "subprocess", self.processes)
        patches.setattr(transport_legacy, "subprocess", self.processes)
        patches.setattr(transport_sender, "subprocess", self.processes)
        patches.setattr(input_shortcut_service, "RUNTIME_ROOT", self.root)
        patches.setattr(input_shortcut_generation, "RUNTIME_ROOT", self.root)
        patches.setattr(input_shortcut_controls, "RUNTIME_ROOT", self.root)
        patches.setattr(input_shortcut_generation, "EventNode", self.kernel.node_type())
        patches.setattr(
            input_shortcut_target, "UdevPublisher", self.kernel.publisher_type()
        )
        patches.setattr(
            input_shortcut_controls, "SessionGamepad", self.kernel.pad_type()
        )
        patches.setattr(
            input_shortcut_generation, "open_udev_monitor", self.kernel.monitor
        )
        patches.setattr(input_shortcut_generation, "read_ioctl_bits", self.kernel.bits)
        patches.setattr(input_shortcut_target, "read_ioctl_bits", self.kernel.bits)
        patches.setattr(input_shortcut_completion, "read_ioctl_bits", self.kernel.bits)
        patches.setattr(input_shortcut_generation, "sysname", self.kernel.sysname)
        patches.setattr(
            input_shortcut_generation, "device_identity", self.kernel.device_identity
        )
        patches.setattr(input_shortcut_generation, "subprocess", self.processes)
        patches.setattr(input_shortcut_service, "subprocess", self.processes)
        patches.setattr(input_stock_details, "subprocess", self.processes)
        patches.setattr(input_lifecycle, "subprocess", self.processes)

    def _start_display_process(
        self,
        resources: ExitStack,
    ) -> tuple[socket.socket, subprocess.Popen[bytes]]:
        input_fd = self.kernel.stream(self.kernel.final)
        display_parent, display_child = socket.socketpair(
            socket.AF_UNIX, socket.SOCK_SEQPACKET
        )
        resources.callback(display_parent.close)
        log_fd = os.open(
            self.log, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600
        )
        compositor = subprocess.Popen(  # noqa: S603 - fixed owned display module with explicit inherited channel and input descriptors.
            [
                sys.executable,
                "-m",
                MODULE,
                "display",
                str(display_child.fileno()),
                str(input_fd),
                str(log_fd),
                str(self.installed),
                str(self.endpoint),
                str(self.kernel.extra),
            ],
            env=self.env,
            pass_fds=(display_child.fileno(), input_fd, log_fd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )
        resources.callback(cleanup_process, compositor)
        self.kernel.compositor_pid = compositor.pid
        display_child.close()
        os.close(input_fd)
        self.kernel.readers.remove(input_fd)
        os.close(log_fd)
        self.kernel.display = display_parent
        return display_parent, compositor

    def _create_service(self) -> input_shortcut_service.StockShortcutService:
        def check() -> None:
            self.kernel.update()
            if (
                self.compositor.poll() is not None
                or self.final_child.poll() is not None
            ):
                message = "Required stock final/display process exited"
                raise RuntimeError(message)

        def terminal_check() -> None:
            self.kernel.update()
            if self.compositor.poll() is not None:
                message = "Required display process exited"
                raise RuntimeError(message)

        def removal_log(event: str, name: str) -> list[str]:
            return [
                line
                for line in self.log.read_text(encoding="utf-8").splitlines()
                if event in line and name in line and "removed" in line
            ]

        return input_shortcut_service.StockShortcutService(
            root=self.root,
            uid=1000,
            gid=1000,
            groups=[1000],
            env=self.env,
            final=self.final,
            compositor=self.compositor_pin,
            check=check,
            diagnostic_env=self.diagnostic_env,
            terminal_check=terminal_check,
            removal_log=removal_log,
            final_child=self.final_child,
        )

    def drive(
        self, value: dict[str, object], *, peer_index: int = 0
    ) -> dict[str, object]:
        """Route one literal request through the real confined receiver."""
        input_shortcut_protocol.send_packet(
            self.display_parent, {"request": value, "peer": peer_index}
        )
        if not select.select([self.service.listener], [], [], 5)[0]:
            message = "Real receiver did not reach shortcut endpoint"
            raise TimeoutError(message)
        self.service.tick()
        while True:
            response = input_shortcut_protocol.packet(self.display_parent)
            if "response" in response:
                packet = response["response"]
                if not isinstance(packet, dict):
                    raise ValueError(packet)
                self.replies.append(packet)
                return packet

    def _cleanup_input_fds(self, cleanup: dict[str, object]) -> None:
        for descriptor in self.kernel.readers:
            with suppress(OSError):
                if (
                    self.kernel.physical_identity(self.kernel.real_fstat(descriptor))
                    == self.kernel.reader_identities[descriptor]
                ):
                    os.close(descriptor)
        for descriptor in self.kernel.all_writers:
            os.close(descriptor)
        owned_identities = {
            *self.kernel.streams,
            self.kernel.source.creator,
            self.kernel.final.creator,
        }
        remaining: list[int] = []
        for entry in Path("/proc/self/fd").iterdir():
            try:
                physical = self.kernel.physical_identity(
                    self.kernel.real_fstat(int(entry.name))
                )
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
                continue
            if physical in owned_identities:
                remaining.append(int(entry.name))
        cleanup["owned_input_fds_closed"] = not remaining
        cleanup["foreign_input_unchanged"] = (
            self.kernel.extra.read_bytes() == b"foreign modeled input"
        )

    def cleanup(self, cleanup_errors: list[BaseException]) -> dict[str, object]:
        """Retain independent process, metadata and descriptor cleanup evidence."""
        try:
            self.service.close()
        except BaseException as error:  # noqa: BLE001 - retain every independent cleanup failure alongside the primary.
            cleanup_errors.append(error)
            self.teardown_errors.append(str(error))
        self.final.close()
        if self.kernel.retainer is not None:
            self.result["retainer_survived_refusal"] = (
                self.kernel.retainer.poll() is None
            )
            cleanup_process(self.kernel.retainer)
        if self.compositor.poll() is None:
            input_shortcut_protocol.send_packet(self.display_parent, {"stop": True})
        try:
            self.compositor.wait(timeout=3)
        except subprocess.TimeoutExpired:
            cleanup_process(self.compositor)
        self.kernel.display = None
        cleanup_consumer(self.final_child, self.directory / "completion-events")
        for child in self.processes.children:
            cleanup_process(child)
        self.kernel.update()
        self.result["compositor_returncode"] = self.compositor.returncode
        cleanup: dict[str, object] = {
            "pad_absent": not (self.root / "modeled-pad").exists(),
            "control_absent": not self.endpoint.exists(),
            "ordinary_absent": not (self.root / "shortcut-ordinary.json").exists(),
            "source_node_absent": not self.kernel.source.backing.exists(),
            "final_node_absent": not self.kernel.final.backing.exists(),
            "metadata_absent": not any(self.kernel.metadata.iterdir()),
            "children_reaped": all(
                child.poll() is not None
                for child in [
                    self.final_child,
                    self.compositor,
                    *self.processes.children,
                ]
            ),
            "grant_absent": not any(self.root.glob("shortcut-grant-*")),
            "socket_absent": not (self.directory / "evmapy.socket").exists(),
            "errors": self.teardown_errors,
        }
        self._cleanup_input_fds(cleanup)
        self.result["cleanup"] = cleanup
        return cleanup

    def run(
        self,
        resources: ExitStack,
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Keep primary failures and all independently observed cleanup failures."""
        primary: BaseException | None = None
        cleanup_errors: list[BaseException] = []
        try:
            if self.mode == "pointer-observation":
                scenarios.pointer_case(self)
            else:
                raw = scenarios.run_cases(self, resources)
                if self.mode in (
                    "completed-exit",
                    "completed-nonzero",
                    "completed-signal",
                ):
                    scenarios.completed_exit(self, resources, raw)
        except BaseException as error:
            primary = error
            raise
        finally:
            cleanup = self.cleanup(cleanup_errors)
            if cleanup_errors:
                if primary is not None:
                    cleanup_errors.insert(0, primary)
                failure = BaseExceptionGroup(
                    "Lifecycle fixture and independent cleanup failures",
                    cleanup_errors,
                )
                failure.add_note(
                    "Observed lifecycle cleanup: " + json.dumps(cleanup, sort_keys=True)
                )
                raise failure from None
        return self.result, cleanup


def run(root: Path, mode: str) -> dict[str, object]:
    """Drive prepare/all8 and faults through actual public credentialed requests."""
    with ExitStack() as resources, pytest.MonkeyPatch.context() as patches:
        fixture = LifecycleFixture(root, mode, resources=resources, patches=patches)
        result, cleanup = (
            run_legacy(fixture, resources=resources, patches=patches)
            if mode.startswith("legacy-")
            else fixture.run(resources)
        )
    cleanup["root_fds_closed"] = (
        len(list(Path("/proc/self/fd").iterdir())) == fixture.before_fds
    )
    return result
