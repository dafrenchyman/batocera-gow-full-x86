"""Own the supervisor channel and pin while exposing the original stock launcher."""

import array
import errno
import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import BinaryIO

from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.input.process_pins import process_stat

from .protocol import CLEANUP_TIMEOUT, MAX_EXIT_CHILDREN, MAX_PACKET

_PAIR = 2
_MIN_WAIT_STATUS = -64
_MAX_WAIT_STATUS = 255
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
                        "batocera_gow.runtime.diagnostics.emulators.source_logs.supervisor",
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
                        "PYTHONPATH": str(Path(__file__).resolve().parents[5]),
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
            or len(rows) > MAX_EXIT_CHILDREN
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
            or not 0 < len(rows) <= MAX_EXIT_CHILDREN
            or (limited and len(rows) != MAX_EXIT_CHILDREN)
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
                    MAX_PACKET,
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
            self.owner.wait(timeout=CLEANUP_TIMEOUT)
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
