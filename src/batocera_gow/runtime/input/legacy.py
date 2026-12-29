"""Own the complete legacy input broker and ordered session teardown."""

import errno
import json
import os
import select
import signal
import socket
import stat
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import ExitStack, suppress
from pathlib import Path
from types import FrameType, TracebackType

from batocera_gow.runtime.input.child_process import (
    ProcessFactory,
    no_new_privileges,
    start_process,
    verify_application,
)
from batocera_gow.runtime.input.packets import send_message, write_status
from batocera_gow.runtime.input.process_pins import (
    OwnedProcess,
    ProcessTree,
    live,
    process_command_matches,
    process_stat,
    read_pidfile,
)
from batocera_gow.runtime.input.sources import Source, sysname
from batocera_gow.runtime.integration_cases import emulator_probe_command
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import LEGACY_SELECTION

from .legacy_control import LegacyControl
from .legacy_recipe import configured_recipe


class Broker:
    """Own input sources and child processes for one private container session."""

    def __init__(
        self,
        command: list[str],
        identity: tuple[int, int],
        process_factory: ProcessFactory,
        monotonic: Callable[[], float],
        sleep: Callable[[float], None],
    ) -> None:
        """Borrow configured collaborators without allocating process resources."""
        self.process_factory: ProcessFactory = process_factory
        self.monotonic: Callable[[], float] = monotonic
        self.sleep: Callable[[float], None] = sleep
        self.command: list[str] = command
        definition = configured_recipe(command, root=RUNTIME_ROOT)
        self.suite_probe: list[str] | None = (
            emulator_probe_command(RUNTIME_ROOT)
            if definition is not None
            and definition.adapter == "session"
            and definition.probe == "emulator"
            and definition.applicable(LEGACY_SELECTION)
            else None
        )
        self.uid: int
        self.gid: int
        self.uid, self.gid = identity
        self.sources: dict[str, Source] = {}
        self.acknowledged: set[str] = set()
        self.stopping: bool = False
        self.worker_ready: bool
        self.reload_pending: bool
        self.worker_ready, self.reload_pending = False, False
        self.last_status: dict[str, object] | None = None
        self.failure: str | None = None
        self.closing_deadline: float | None = None
        self.tree: ProcessTree | None = None
        self.connection: socket.socket | None = None
        self.worker_identity: OwnedProcess | None = None

        self.diagnostic = LegacyControl(self)

    def stop(self, number: int, frame: FrameType | None) -> None:
        """Request orderly teardown from the signal boundary."""
        del number, frame
        self.stopping = True

    def worker_closed(self) -> None:
        """Allow the normal frontend to return after Xwayland teardown begins."""
        if self.closing_deadline is None:
            # The unchanged session tears Xwayland down before returning its
            # frontend's exit code. Keep revoking sources during that interval.
            self.closing_deadline = self.monotonic() + 4
            self.worker_ready = False
            self.acknowledged.clear()

    def publish(self, error: BaseException | str | None = None) -> None:
        """Publish status only when consumer-visible state changes."""
        sources = [source.summary() for source in self.sources.values()]
        value: dict[str, object] = {
            "ready": bool(self.acknowledged),
            "worker_connected": self.worker_ready,
            "sources": sources,
            "pid": os.getpid(),
            "start": process_stat(os.getpid())[1],
            "app_uid": self.uid,
            "approved_process_ids": sorted(self.tree.records)
            if self.tree is not None
            else [],
            "strict_device_lifetime_isolation": False,
        }
        if self.worker_identity is not None:
            value["worker_pid"] = self.worker_identity.pid
            value["worker_start"] = self.worker_identity.start
        if error is not None:
            self.failure = str(error)
        if self.failure is not None:
            value.update(ready=False, error=self.failure)
        if value != self.last_status:
            write_status(value)
            self.last_status = value

    def revoke(self, name: str) -> None:
        """Revoke worker holds and close the source even if the socket has failed."""
        source = self.sources.pop(name)
        try:
            if self.worker_ready and self.connection is not None:
                send_message(
                    self.connection,
                    {"op": "remove" if source.final else "reset", "source": name},
                )
        finally:
            self.acknowledged.discard(name)
            source.close()

    def close_sources(self) -> Exception | None:
        """Attempt all source teardowns, returning the first cleanup failure."""
        failure: Exception | None = None

        def remember_failure(
            kind: type[BaseException] | None,
            error: BaseException | None,
            traceback: TracebackType | None,
        ) -> bool:
            """Record operational failures while still attempting every owned close."""
            nonlocal failure
            del kind, traceback
            if isinstance(error, Exception):
                if failure is None:
                    failure = error
                return True
            return False

        # Each close has its own exception consumer; LIFO registration keeps the
        # original source order and does not let one failure hide later cleanup.
        with ExitStack() as cleanup:
            for source in reversed(self.sources.values()):
                cleanup.push(remember_failure)
                cleanup.callback(source.close)
        self.sources.clear()
        self.acknowledged.clear()
        return failure

    def discover(self) -> None:
        """Discover only live admitted descendants' created uinput devices."""
        if self.tree is None:
            message = "application ancestry is not initialized"
            raise RuntimeError(message)
        uinput = Path("/dev/uinput").stat().st_rdev
        for process in self.tree.records.values():
            if process.valid():
                self.discover_process(process, uinput)

    def discover_process(self, process: OwnedProcess, uinput: int) -> None:
        """Inspect readable descriptors of one admitted process."""
        try:
            descriptors = list(Path(f"/proc/{process.pid}/fd").iterdir())
        except (FileNotFoundError, PermissionError):
            return
        for descriptor in descriptors:
            try:
                self.acquire_source(process, descriptor, uinput)
            except ProcessLookupError:
                pass
            except OSError as error:
                if error.errno not in (
                    errno.ENOENT,
                    errno.ESRCH,
                    errno.EBADF,
                    errno.ENODEV,
                    errno.EINVAL,
                ):
                    raise

    def acquire_source(
        self, process: OwnedProcess, descriptor: Path, uinput: int
    ) -> None:
        """Transfer an admitted creator FD exactly once, including setup failure."""
        try:
            info = descriptor.stat()
        except PermissionError:
            # Procfs can deny metadata for a descendant during a credential
            # change. No readable identity means no candidate, not a source.
            # Permission failures after identifying a uinput FD stay fatal.
            return
        if not stat.S_ISCHR(info.st_mode) or info.st_rdev != uinput:
            return
        number = int(descriptor.name)
        if any(
            source.process is process and source.number == number
            for source in self.sources.values()
        ):
            return
        fd = process.duplicate(number)
        transferred = False
        try:
            actual = os.fstat(fd)
            if not stat.S_ISCHR(actual.st_mode) or actual.st_rdev != uinput:
                return
            name = sysname(fd)
            if name in self.sources:
                return
            verify_application(process, self.uid, self.gid)
            # The legacy session spawns the dispatcher as its direct child.
            # That child execs the probe in place; its own children get no grant.
            suite = (
                self.suite_probe is not None
                and self.tree is not None
                and self.tree.direct_child(process)
                and process_command_matches(process, self.suite_probe)
            )
            transferred = True  # Source owns fd even when its constructor fails.
            self.sources[name] = Source(
                process=process,
                creator=(number, fd),
                name=name,
                gid=self.gid,
                publish_shortcuts=True,
                suite=suite,
            )
            self.reload_pending = True
        finally:
            if not transferred:
                os.close(fd)

    def reload(self) -> None:
        """Notify only the pinned stock daemon once its reload handler is ready."""
        if not self.reload_pending or self.tree is None:
            return
        with suppress(FileNotFoundError):
            pid = read_pidfile("/var/run/hotkeygen.pid", self.uid)
            if pid is None:
                return
            daemon = self.tree.records.get(pid)
            if daemon is None or not daemon.valid():
                return
            if not any(
                source.final and source.process is daemon
                for source in self.sources.values()
            ):
                error_message = "hotkeygen pid does not own the final output"
                raise RuntimeError(error_message)
            status = Path(f"/proc/{daemon.pid}/status").read_text(encoding="utf-8")
            caught = next(
                int(line.split()[1], 16)
                for line in status.splitlines()
                if line.startswith("SigCgt:")
            )
            if not caught & (1 << (signal.SIGHUP - 1)):
                return
            # Stock --reload is SIGHUP; use the verified pidfd, not a PID.
            daemon.send(signal.SIGHUP)
            self.reload_pending = False

    def run(self) -> int:
        """Supervise one session and deterministically release owned input resources."""
        with ExitStack() as resources:
            previous_term = signal.signal(signal.SIGTERM, self.stop)
            resources.callback(signal.signal, signal.SIGTERM, previous_term)
            previous_int = signal.signal(signal.SIGINT, self.stop)
            resources.callback(signal.signal, signal.SIGINT, previous_int)
            parent, child_socket = socket.socketpair(
                socket.AF_UNIX, socket.SOCK_SEQPACKET
            )
            resources.callback(parent.close)
            resources.callback(child_socket.close)
            return self.run_children(parent, child_socket)

    def run_children(self, parent: socket.socket, child_socket: socket.socket) -> int:
        """Borrow socket endpoints and own the worker/application process lifetimes."""
        self.connection = parent
        worker: subprocess.Popen[bytes] | None = None
        worker_identity: OwnedProcess | None = None
        application: subprocess.Popen[bytes] | None = None
        try:
            worker = self.process_factory(
                [
                    sys.executable,
                    str(RUNTIME_ROOT / "input_worker.py"),
                    str(child_socket.fileno()),
                    str(self.uid),
                    str(self.gid),
                ],
                pass_fds=(child_socket.fileno(),),
            )
            child_socket.close()
            worker_identity = OwnedProcess(worker.pid)
            self.worker_identity = worker_identity
            self.diagnostic.open()
            application = self.process_factory(
                self.command,
                preexec_fn=no_new_privileges,
            )
            self.tree = ProcessTree(application)
            return self.supervise_loop(application, worker, parent)
        except BaseException as error:
            self.publish(error)
            raise
        finally:
            self.shutdown_children(parent, worker, worker_identity, application)

    def supervise_loop(
        self,
        application: subprocess.Popen[bytes],
        worker: subprocess.Popen[bytes],
        parent: socket.socket,
    ) -> int:
        """Poll owned processes and preserve ordered source discovery and handoff."""
        tree = self.tree
        if tree is None:
            reason = "application ancestry is not initialized"
            raise RuntimeError(reason)
        deadline = self.monotonic() + 30
        while not self.stopping:
            result = application.poll()
            if result is not None:
                return result
            worker_result = worker.poll()
            if worker_result is not None and self.closing_deadline is None:
                self.worker_closed()
            tree.scan(
                retained=tuple(source.process for source in self.sources.values())
                + (
                    (self.diagnostic.diagnostic_owner.final.process,)
                    if self.diagnostic.diagnostic_owner is not None
                    else ()
                )
            )
            for name, source in list(self.sources.items()):
                if not source.valid():
                    self.revoke(name)
            if self.closing_deadline is None:
                self.discover()
                self.reload()
            self.receive_worker_messages(parent)
            self.handoff_sources(parent)
            self.publish()
            self.diagnostic.tick()
            self.check_deadlines(deadline)
            self.sleep(0.05)
        return 128 + signal.SIGTERM

    def check_deadlines(self, readiness_deadline: float) -> None:
        """Bound startup and worker closure, not armed final-device withdrawal."""
        if self.closing_deadline is not None:
            if self.monotonic() >= self.closing_deadline:
                message = "input worker closed while application remained running"
                raise RuntimeError(message)
        elif (
            not self.acknowledged
            and self.monotonic() > readiness_deadline
            and not (
                self.diagnostic.transport is not None
                and self.diagnostic.transport.terminal
                and self.diagnostic.transport.status
                in ("running", "passed", "terminal-fault")
            )
        ):
            message = "input transport readiness timed out"
            raise RuntimeError(message)

    def receive_worker_messages(self, parent: socket.socket) -> None:
        """Accept ordered readiness acknowledgements from the capability-free worker."""
        while self.closing_deadline is None and select.select([parent], [], [], 0)[0]:
            data = parent.recv(8192)
            if not data:
                self.worker_closed()
                break
            message: object = json.loads(data)
            if not isinstance(message, dict):
                reason = "invalid input worker message"
                raise TypeError(reason)
            if "error" in message:
                error_message = "input worker: " + str(message["error"])
                raise RuntimeError(error_message)
            if message.get("op") == "ready":
                self.worker_ready = True
            elif message.get("op") == "source_ready":
                source_name = message.get("source")
                if isinstance(source_name, str) and source_name in self.sources:
                    self.acknowledged.add(source_name)

    def handoff_sources(self, parent: socket.socket) -> None:
        """Transfer live final event descriptors after worker authentication."""
        if self.worker_ready:
            for source in self.sources.values():
                if source.final and not source.sent:
                    if not source.valid():
                        continue
                    send_message(
                        parent,
                        {"op": "add", "source": source.sysname},
                        source.reader,
                    )
                    source.sent = True

    def shutdown_children(
        self,
        parent: socket.socket,
        worker: subprocess.Popen[bytes] | None,
        worker_identity: OwnedProcess | None,
        application: subprocess.Popen[bytes] | None,
    ) -> None:
        """Attempt process and input teardown after successful or partial startup."""
        with ExitStack() as cleanup:
            cleanup.callback(self.release_connection)
            if worker_identity is not None:
                cleanup.callback(worker_identity.close)
            if self.tree is not None:
                cleanup.callback(self.tree.close)
            cleanup.callback(self.finish_sources)
            cleanup.callback(self.diagnostic.close)
            self.request_shutdown(parent, worker_identity)
            self.wait_for_shutdown(worker_identity)
            self.kill_children(worker, worker_identity, application)
            if worker is not None:
                worker.wait()
            if application is not None:
                application.wait()
            self.reap_adopted_children()

    def request_shutdown(
        self, parent: socket.socket, worker_identity: OwnedProcess | None
    ) -> None:
        """Ask admitted descendants to exit and the authenticated worker to close."""
        if self.tree is not None:
            for record in self.tree.records.values():
                record.send(signal.SIGTERM)
        if (
            self.worker_ready
            and worker_identity is not None
            and live(worker_identity.fd)
        ):
            with suppress(OSError):
                send_message(parent, {"op": "close"})

    def wait_for_shutdown(self, worker_identity: OwnedProcess | None) -> None:
        """Allow owned descendants and the worker a bounded graceful exit."""
        limit = self.monotonic() + 3
        while self.monotonic() < limit:
            records = () if self.tree is None else self.tree.records.values()
            worker_live = worker_identity is not None and live(worker_identity.fd)
            if not any(live(record.fd) for record in records) and not worker_live:
                break
            self.sleep(0.05)

    def kill_children(
        self,
        worker: subprocess.Popen[bytes] | None,
        worker_identity: OwnedProcess | None,
        application: subprocess.Popen[bytes] | None,
    ) -> None:
        """Force remaining admitted processes down without trusting recycled PIDs."""
        if self.tree is not None:
            for record in self.tree.records.values():
                record.send(signal.SIGKILL)
        if worker_identity is not None:
            worker_identity.send(signal.SIGKILL)
        elif worker is not None and worker.poll() is None:
            worker.kill()
        if application is not None and self.tree is None and application.poll() is None:
            application.kill()

    @staticmethod
    def reap_adopted_children() -> None:
        """Reap exited descendants adopted by this private PID-one supervisor."""
        while True:
            try:
                if os.waitpid(-1, os.WNOHANG)[0] == 0:
                    break
            except ChildProcessError:
                break

    def release_connection(self) -> None:
        """Forget the borrowed broker connection after children release their inputs."""
        self.connection = None

    def finish_sources(self) -> None:
        """Release source allocations and retain cleanup failure in public status."""
        cleanup_error = self.close_sources()
        self.publish(self.failure or cleanup_error)
        if cleanup_error is not None:
            raise cleanup_error


def run(command: list[str], identity: tuple[int, int]) -> int:
    """Run the selected legacy integration with its ordinary owned input worker."""
    return Broker(command, identity, start_process, time.monotonic, time.sleep).run()
