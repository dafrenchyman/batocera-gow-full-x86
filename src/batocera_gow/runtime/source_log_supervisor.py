"""Own one integration-only stock launcher subtree, independent of container init."""

import array
import ctypes
import errno
import json
import os
import select
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import BinaryIO

from .emulator_lifecycle import ProcessIdentity
from .input_transport import LIBC, process_stat

_MAX_PACKET = 512
_WAIT_ALL = 0x40000000  # Linux __WALL also covers clone children.
_WAIT_NONBLOCKING = os.WEXITED | os.WNOHANG | _WAIT_ALL
_MAX_PROC_STAT = 4096
_PAIR = 2
_MIN_WAIT_STATUS = -64
_MAX_WAIT_STATUS = 255
_TERM_GRACE = 2
_CLEANUP_TIMEOUT = 6
_MAX_EXIT_CHILDREN = 4
_MAX_CHILD_LOCATORS = 64
_EXIT_SAMPLE_FIELDS = 4
_CHILD_SAMPLE_FIELDS = 5
_CHILD_REAP_FIELDS = 5
_ABNORMAL_REAP_PACKET_FIELDS = 3
_ABNORMAL_REAP_FIELDS = 6
_REAP_PHASES = ("before-exit-report", "after-exit-report", "cleanup")
_SAMPLE_RESULTS = ("sampled", "raced", "partial", "limited", "unavailable")


class SourceLogLauncher:
    """Expose the original launcher, never the supervisor, to the stock probe."""

    def __init__(self, owner: subprocess.Popen[bytes], channel: socket.socket) -> None:
        """Take ownership of the child supervisor and its private report socket."""
        self.owner = owner
        self.channel = channel
        self.owner_start = process_stat(owner.pid)[1]
        self.identity: ProcessIdentity | None = None
        self.pidfd: int | None = None
        self.returncode: int | None = None
        self._terminal: bool | None = None
        self._error: int | None = None
        self._eof = False
        self._invalid = False
        self._cancelled = False
        self._unsettled_exit = False
        self._exit_sample: dict[str, object] | None = None
        self._exit_children: dict[int, int] = {}
        self._exit_reaps: list[dict[str, object]] | None = None
        self._abnormal_reaps: list[dict[str, object]] | None = None
        self._abnormal_reaps_limited: bool | None = None
        self._abnormal_reaps_invalid = False
        self._exit_diagnostics_invalid = False

    @classmethod
    def start(
        cls,
        command: Sequence[str],
        *,
        stdout: int | BinaryIO,
        env: Mapping[str, str] | None,
        stdin: int | BinaryIO | None = None,
    ) -> "SourceLogLauncher":
        """Start the dedicated reaper with private, unshared control descriptors."""
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        try:
            with (
                child,
                os.fdopen(
                    os.memfd_create("stock-launch-environment"), "w+b"
                ) as settings,
            ):
                # Python startup can change its own environment (e.g. locale).
                # Pass the original stock environment out of band and verbatim.
                settings.write(
                    json.dumps(dict(os.environ if env is None else env)).encode("ascii")
                )
                settings.seek(0)
                owner = subprocess.Popen(  # noqa: S603 - maintained module and validated stock argv.
                    [
                        sys.executable,
                        "-P",
                        "-S",
                        "-m",
                        __name__,
                        str(child.fileno()),
                        str(settings.fileno()),
                        *command,
                    ],
                    stdin=stdin,
                    stdout=stdout,
                    stderr=subprocess.STDOUT,
                    # The installed probe gets this root from its script path.
                    # A child invoked with -m cannot rely on that root or cwd.
                    env={
                        **os.environ,
                        "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                    },
                    pass_fds=(child.fileno(), settings.fileno()),
                )
            parent.setblocking(False)  # noqa: FBT003 - socket's argument is positional.
            return cls(owner, parent)
        except (OSError, ValueError):
            parent.close()
            raise

    @property
    def pid(self) -> int:
        """Return zero before the original launcher exists in the private report."""
        return self.identity.pid if self.identity is not None else 0

    def _receive_exit_sample(self, values: list[object]) -> None:
        if (
            len(values) != _EXIT_SAMPLE_FIELDS
            or self._exit_sample is not None
            or self._terminal is not None
        ):
            raise ValueError
        _, wait_ns, status, rows = values
        if (
            type(wait_ns) is not int
            or wait_ns <= 0
            or status not in _SAMPLE_RESULTS
            or not isinstance(rows, list)
            or len(rows) > _MAX_EXIT_CHILDREN
            or bool(rows) != (status in ("sampled", "partial"))
        ):
            raise ValueError
        children: dict[int, int] = {}
        candidates: list[dict[str, object]] = []
        for row in rows:
            if (
                not isinstance(row, list)
                or len(row) != _CHILD_SAMPLE_FIELDS
                or not all(type(value) is int and value >= 0 for value in row)
            ):
                raise ValueError
            pid, start, device, inode, seen_ns = row
            if (
                pid in children
                or pid in (0, self.owner.pid, self.pid)
                or not inode
                or seen_ns < wait_ns
            ):
                raise ValueError
            children[pid] = start
            candidates.append(
                {
                    "pid": pid,
                    "start": start,
                    "executable": [device, inode],
                    "seen_ns": seen_ns,
                }
            )
        self._exit_children = children
        self._exit_sample = {
            "waitid_ns": wait_ns,
            "coverage": status,
            "children": candidates,
        }

    def _receive_exit_reaps(self, values: list[object]) -> None:
        if (
            len(values) != _PAIR
            or self._exit_reaps is not None
            or self._terminal is None
            or self._exit_sample is None
        ):
            raise ValueError
        rows = values[1]
        if not isinstance(rows, list) or len(rows) != len(self._exit_children):
            raise ValueError
        reaps: dict[int, dict[str, object]] = {}
        for row in rows:
            if not isinstance(row, list) or len(row) != _CHILD_REAP_FIELDS:
                raise ValueError
            pid, start, ended_ns, code, cleanup = row
            if (
                type(pid) is not int
                or type(start) is not int
                or self._exit_children.get(pid) != start
                or pid in reaps
                or type(ended_ns) is not int
                or ended_ns <= 0
                or type(code) is not int
                or not _MIN_WAIT_STATUS <= code <= _MAX_WAIT_STATUS
                or type(cleanup) is not bool
            ):
                raise ValueError
            reaps[pid] = {
                "pid": pid,
                "start": start,
                "observed_ns": ended_ns,
                "code": code,
                "during_cleanup": cleanup,
            }
        self._exit_reaps = list(reaps.values())

    def _receive_abnormal_reaps(self, values: list[object]) -> None:
        if (
            len(values) != _ABNORMAL_REAP_PACKET_FIELDS
            or self.identity is None
            or self._error is not None
            or self._terminal is not None
            or self._abnormal_reaps is not None
        ):
            raise ValueError
        _, limited, rows = values
        if (
            type(limited) is not bool
            or not isinstance(rows, list)
            or not 0 < len(rows) <= _MAX_EXIT_CHILDREN
            or (limited and len(rows) != _MAX_EXIT_CHILDREN)
        ):
            raise ValueError
        reaps: list[dict[str, object]] = []
        for row in rows:
            if not isinstance(row, list) or len(row) != _ABNORMAL_REAP_FIELDS:
                raise ValueError
            pid, start, executable, code, phase, observed_ns = row
            if (
                type(pid) is not int
                or pid <= 0
                or pid == self.owner.pid
                or (start is not None and (type(start) is not int or start < 0))
                or not _valid_executable(executable)
                or type(code) is not int
                or not _MIN_WAIT_STATUS <= code <= _MAX_WAIT_STATUS
                or code == 0
                or phase not in _REAP_PHASES
                or type(observed_ns) is not int
                or observed_ns <= 0
            ):
                raise ValueError
            reaps.append(
                {
                    "pid": pid,
                    "start": start,
                    "executable": executable,
                    "code": code,
                    "phase": phase,
                    "observed_ns": observed_ns,
                }
            )
        self._abnormal_reaps = reaps
        self._abnormal_reaps_limited = limited

    def _receive_exit_diagnostics(self, values: list[object], *, has_fds: bool) -> None:
        # Supplemental packets can neither validate nor invalidate stock status.
        abnormal = values[0] == "abnormal-reaps"
        try:
            if has_fds:
                raise ValueError  # noqa: TRY301 - mark only the supplemental channel evidence invalid.
            if abnormal:
                self._receive_abnormal_reaps(values)
            elif not self._unsettled_exit:
                raise ValueError  # noqa: TRY301 - the live sample needs an exit report.
            elif values[0] == "adopted-at-exit":
                self._receive_exit_sample(values)
            else:
                self._receive_exit_reaps(values)
        except ValueError:
            if abnormal:
                self._abnormal_reaps_invalid = True
            else:
                self._exit_diagnostics_invalid = True

    def exit_evidence(self) -> dict[str, object]:
        """Return supplemental evidence without changing the frozen exit proof."""
        try:
            latest_status = self.observation()["status"]
        except OSError:
            latest_status = "unavailable"
        if (
            not self._unsettled_exit
            and self._terminal is not False
            and self._abnormal_reaps is None
            and not self._exit_diagnostics_invalid
            and not self._abnormal_reaps_invalid
        ):
            return {}
        return {
            "at_exit": None if self._exit_diagnostics_invalid else self._exit_sample,
            "reaped": None if self._exit_diagnostics_invalid else self._exit_reaps,
            "abnormal_reaps": (
                None if self._abnormal_reaps_invalid else self._abnormal_reaps
            ),
            "abnormal_reaps_limited": (
                None if self._abnormal_reaps_invalid else self._abnormal_reaps_limited
            ),
            "malformed": self._exit_diagnostics_invalid or self._abnormal_reaps_invalid,
            "report_eof": self._eof,
            "latest_status": latest_status,
        }

    def _receive(self, values: object, descriptors: list[int]) -> None:
        if (
            isinstance(values, list)
            and values
            and values[0] in ("adopted-at-exit", "adopted-reaped", "abnormal-reaps")
        ):
            self._receive_exit_diagnostics(values, has_fds=bool(descriptors))
            return
        if (
            not isinstance(values, list)
            or not values
            or self._terminal is not None
            or self._error is not None
        ):
            self._invalid = True
            return
        kind, *fields = values
        if (
            kind == "start"
            and self.identity is None
            and len(descriptors) == 1
            and len(fields) == _PAIR
        ):
            pid, start = fields
            if (
                type(pid) is int
                and pid > 0
                and pid != self.owner.pid
                and type(start) is int
                and start >= self.owner_start
            ):
                self.identity = ProcessIdentity(pid, start)
                self.pidfd = descriptors.pop()
                return
        elif not descriptors and len(fields) == 1:
            value = fields[0]
            if (
                kind == "exit"
                and self.identity is not None
                and self.returncode is None
                and type(value) is int
                and _MIN_WAIT_STATUS <= value <= _MAX_WAIT_STATUS
            ):
                self.returncode = value
                self._unsettled_exit = True
                return
            if kind == "error" and type(value) is int and value > 0:
                self._error = value
                return
        elif (
            kind == "complete"
            and not descriptors
            and self.identity is not None
            and len(fields) == _PAIR
        ):
            code, natural = fields
            if (
                type(code) is int
                and _MIN_WAIT_STATUS <= code <= _MAX_WAIT_STATUS
                and type(natural) is bool
                and (self.returncode is None or code == self.returncode)
            ):
                self.returncode = code
                self._terminal = natural
                return
        self._invalid = True

    def poll(self) -> int | None:
        """Drain finite private reports without waiting; return the stock status."""
        while not self._eof and not self._invalid and self.channel.fileno() >= 0:
            try:
                data, ancillary, flags, _ = self.channel.recvmsg(
                    _MAX_PACKET,
                    socket.CMSG_SPACE(array.array("i").itemsize),
                    socket.MSG_CMSG_CLOEXEC,
                )
            except BlockingIOError:
                break
            descriptors: list[int] = []
            try:
                for level, kind, raw in ancillary:
                    if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                        pins = array.array("i")
                        pins.frombytes(raw)
                        descriptors.extend(pins)
                    else:
                        self._invalid = True
                if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
                    self._invalid = True
                elif not data and not descriptors:
                    self._eof = True
                else:
                    self._receive(json.loads(data), descriptors)
            except (ValueError, UnicodeError):
                self._invalid = True
            finally:
                for descriptor in descriptors:
                    os.close(descriptor)
        return self.returncode

    def observation(self) -> dict[str, object]:
        """Sample this boundary without giving a live child time to complete."""
        self.poll()
        code = self.owner.poll()
        if self._invalid:
            status = "malformed"
        elif self._cancelled:
            status = "forced"
        elif self._error is not None:
            status = "failed"
        elif (code is not None and code != 0) or (self._eof and self._terminal is None):
            status = "lost"
        elif self._terminal is False:
            status = "abnormal-descendant"
        elif self._terminal is True and self._eof and code == 0:
            status = "natural"
        elif self._terminal is True:
            status = "terminal-pending"
        else:
            status = "unsettled"
        return {
            "mechanism": "linux-child-subreaper-waitid-echild",
            "status": status,
            "supervisor": {
                "pid": self.owner.pid,
                "start": self.owner_start,
                "code": code,
            },
            "launcher": {
                "pid": self.pid,
                "start": self.identity.start if self.identity else None,
                "code": self.returncode,
            },
            "report_eof": self._eof,
            "kernel_empty": self._terminal is not None,
            "errno": self._error,
            "observed_monotonic": time.monotonic(),
        }

    def stop(self) -> bool:
        """Request cleanup over the private channel, never use it for acceptance."""
        if self.owner.poll() is None:
            self._cancelled = True
            if self.channel.fileno() >= 0:
                try:
                    self.channel.shutdown(socket.SHUT_WR)
                except OSError as error:
                    if error.errno != errno.ENOTCONN:
                        raise
        try:
            self.owner.wait(timeout=_CLEANUP_TIMEOUT)
        except subprocess.TimeoutExpired:
            return False
        self.poll()
        return (
            self.owner.returncode == 0
            and self._terminal is not None
            and not self._invalid
        )

    def close(self) -> None:
        """Close the report and the launcher pin owned by this boundary."""
        self.channel.close()
        if self.pidfd is not None:
            os.close(self.pidfd)
            self.pidfd = None


def _valid_executable(value: object) -> bool:
    return value is None or (
        isinstance(value, list)
        and len(value) == _PAIR
        and all(type(number) is int and number >= 0 for number in value)
        and value[1] > 0
    )


def _report(
    channel: socket.socket, values: list[object], *, pin: int | None = None
) -> None:
    control = (
        []
        if pin is None
        else [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [pin]))]
    )
    # On probe abandonment, failed delivery cannot cause the reaper to orphan
    # its children. The peer's read EOF separately triggers forced cleanup.
    with suppress(BrokenPipeError, ConnectionResetError):
        channel.sendmsg([json.dumps(values).encode("ascii")], control)


def _report_exit_diagnostics(channel: socket.socket, values: list[object]) -> None:
    # Never delay the original report on a full queue, or retry a dropped sample.
    packet = json.dumps(values).encode("ascii")
    if len(packet) <= _MAX_PACKET:
        with suppress(OSError):
            channel.send(packet, socket.MSG_DONTWAIT)


def _exit_children() -> tuple[str, list[list[int]]]:
    """Sample bounded direct-child locators, never a complete live inventory."""
    owner = os.getpid()
    try:
        with Path(f"/proc/self/task/{owner}/children").open("rb", buffering=0) as fd:
            data = fd.read(_MAX_CHILD_LOCATORS + 1)
        locators = data.split()
        if len(data) > _MAX_CHILD_LOCATORS or len(locators) > _MAX_EXIT_CHILDREN:
            return "limited", []
        pids = [int(locator) for locator in locators]
    except (OSError, ValueError):
        return "unavailable", []
    observed = []
    unavailable = False
    for pid in pids:
        try:
            before = process_stat(pid)
            if before[0] != owner:
                continue
            executable = Path(f"/proc/{pid}/exe").stat()
            seen_ns = time.monotonic_ns()
            if process_stat(pid) == before:
                observed.append(
                    [pid, before[1], executable.st_dev, executable.st_ino, seen_ns]
                )
        except (FileNotFoundError, ProcessLookupError):
            continue
        except (OSError, ValueError, IndexError):
            unavailable = True
    if not observed:
        return ("unavailable" if unavailable else "raced"), []
    return ("sampled" if len(observed) == len(pids) else "partial"), observed


def _waitable_identity(pid: int) -> tuple[int | None, list[int] | None]:
    # The sole waiter still owns this zombie. Its PID cannot be recycled
    # before the consuming wait, but Linux normally no longer exposes its exe.
    process = Path(f"/proc/{pid}")
    try:
        with (process / "stat").open("rb", buffering=0) as stat:
            fields = stat.read(_MAX_PROC_STAT).rsplit(b")", 1)[1].split()
        if int(fields[1]) != os.getpid():
            return None, None
        start = int(fields[19])
    except (OSError, ValueError, IndexError):
        return None, None
    executable = None
    with suppress(OSError):
        info = (process / "exe").stat()
        if info.st_ino > 0:
            executable = [info.st_dev, info.st_ino]
    return start, executable


def _signal_owned_children(number: int) -> None:
    # Teardown only. This thread is the only waiter; even if a sampled direct
    # child dies before kill, its unreaped PID cannot be recycled. Any child
    # missed during adoption is handled in the next pass, or cleanup fails.
    try:
        children = Path(f"/proc/self/task/{os.getpid()}/children").read_text(
            encoding="ascii"
        )
    except OSError:
        return  # Retain ownership; failed acquisition cannot establish cleanup.
    for child in children.split():
        with suppress(OSError):
            os.kill(int(child), number)


class _AdoptedExitEvidence:
    """Track bounded live samples and nonzero descendant reaps independently."""

    def __init__(self, channel: socket.socket) -> None:
        self.channel = channel
        self.sampled: dict[int, int] | None = None
        self.reaped: list[list[object]] = []
        self.abnormal_reaps: list[list[object]] = []
        self.abnormal_reaps_limited = False
        self._peek = True

    def wait(
        self, launcher: int | None
    ) -> tuple[os.waitid_result, tuple[int | None, list[int] | None]] | None:
        if self._peek and len(self.abnormal_reaps) < _MAX_EXIT_CHILDREN:
            ended = os.waitid(os.P_ALL, 0, _WAIT_NONBLOCKING | os.WNOWAIT)
            if ended is None:
                return None
            identity = (
                _waitable_identity(ended.si_pid)
                if ended.si_pid != launcher and ended.si_status != 0
                else (None, None)
            )
            # Consume the exact child left ready for this sole waiter. If the
            # targeted wait fails, abandon sampling, not ownership or the deadline.
            with suppress(OSError):
                consumed = os.waitid(os.P_PID, ended.si_pid, _WAIT_NONBLOCKING)
                if consumed is not None:
                    return consumed, identity if consumed == ended else (None, None)
            self._peek = False
        # Only P_ALL can raise the ECHILD that proves the launch tree is empty.
        ended = os.waitid(os.P_ALL, 0, _WAIT_NONBLOCKING)
        return None if ended is None else (ended, (None, None))

    def sample(self, wait_ns: int, *, cleanup: bool) -> None:
        if not cleanup:
            coverage, children = _exit_children()
            self.sampled = {row[0]: row[1] for row in children}
            _report_exit_diagnostics(
                self.channel, ["adopted-at-exit", wait_ns, coverage, children]
            )

    def reap(self, pid: int, code: int, *, cleanup: bool) -> None:
        # This thread is the sole waiter. A sampled, unreaped direct child
        # cannot have its PID recycled before the matching wait result.
        start = None if self.sampled is None else self.sampled.pop(pid, None)
        if start is not None:
            self.reaped.append([pid, start, time.monotonic_ns(), code, cleanup])

    def abnormal(
        self,
        *,
        pid: int,
        code: int,
        identity: tuple[int | None, list[int] | None],
        phase: str,
    ) -> None:
        if len(self.abnormal_reaps) == _MAX_EXIT_CHILDREN:
            self.abnormal_reaps_limited = True
        else:
            self.abnormal_reaps.append(
                [pid, *identity, code, phase, time.monotonic_ns()]
            )

    def report_abnormal(self) -> None:
        if self.abnormal_reaps:
            _report_exit_diagnostics(
                self.channel,
                ["abnormal-reaps", self.abnormal_reaps_limited, self.abnormal_reaps],
            )

    def complete(self) -> None:
        if self.sampled is not None:
            _report_exit_diagnostics(self.channel, ["adopted-reaped", self.reaped])


def _wait_owned(channel: socket.socket, pid: int, *, force: bool = False) -> int:
    """Only waitid's ECHILD proves absence; None can conceal a live orphan."""
    launcher_status: int | None = None
    reported = False
    natural = not force
    forced_at = time.monotonic() if force else None
    evidence = _AdoptedExitEvidence(channel)
    while True:
        if forced_at is None and select.select([channel], [], [], 0)[0]:
            with suppress(ConnectionResetError):
                channel.recv(1)
            forced_at = time.monotonic()
            natural = False
        try:
            result = evidence.wait(pid if launcher_status is None else None)
        except ChildProcessError:
            if launcher_status is None:
                raise
            # Queue the bounded supplement before the terminal packet, so the
            # probe can collect both at first completion without waiting again.
            evidence.report_abnormal()
            _report(channel, ["complete", launcher_status, natural])
            evidence.complete()
            return launcher_status
        if result is not None:
            ended, identity = result
            code = (
                ended.si_status if ended.si_code == os.CLD_EXITED else -ended.si_status
            )
            if ended.si_pid == pid and launcher_status is None:
                launcher_status = code
            elif code != 0:
                natural = False
                evidence.abnormal(
                    pid=ended.si_pid,
                    code=code,
                    identity=identity,
                    phase=(
                        "cleanup"
                        if forced_at is not None
                        else "after-exit-report"
                        if reported
                        else "before-exit-report"
                    ),
                )
            evidence.reap(pid=ended.si_pid, code=code, cleanup=forced_at is not None)
            continue
        if launcher_status is not None and not reported:
            wait_ns = time.monotonic_ns()
            _report(channel, ["exit", launcher_status])
            reported = True
            evidence.sample(wait_ns, cleanup=forced_at is not None)
        if forced_at is None:
            select.select([channel], [], [], 0.01)
        else:
            _force_owned_since(forced_at)


def _force_owned_since(started: float) -> None:
    elapsed = time.monotonic() - started
    _signal_owned_children(signal.SIGKILL if elapsed >= _TERM_GRACE else signal.SIGTERM)
    # After the observer's deadline, keep adoption ownership without busy looping.
    time.sleep(0.02 if elapsed < _CLEANUP_TIMEOUT else 0.1)


def _become_subreaper() -> None:
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    if LIBC.prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), "Owned stock adoption unavailable")


def main() -> int:
    """Run the subreaper before stock creation, with no stock control FD leak."""
    with socket.socket(fileno=int(sys.argv[1])) as channel:
        channel.set_inheritable(False)
        with os.fdopen(int(sys.argv[2]), "rb") as settings:
            environment = json.load(settings)
        try:
            _become_subreaper()
            command = sys.argv[3:]
            child = subprocess.Popen(command, env=environment)  # noqa: S603 - validated stock argv.
        except OSError as error:
            _report(channel, ["error", error.errno])
            return 1
        # The unreaped child cannot be replaced before this pidfd and start pin.
        pin = None
        force = False
        try:
            pin = os.pidfd_open(child.pid)
            _report(
                channel=channel,
                values=["start", child.pid, process_stat(child.pid)[1]],
                pin=pin,
            )
        except OSError as error:
            force = True
            _report(channel, ["error", error.errno])
        finally:
            if pin is not None:
                os.close(pin)
        # Only stock actors can keep the launcher's stdout/stderr pipe open.
        for descriptor in (0, 1, 2):
            os.close(descriptor)
        child.returncode = _wait_owned(channel=channel, pid=child.pid, force=force)
        return int(force)


if __name__ == "__main__":
    raise SystemExit(main())
