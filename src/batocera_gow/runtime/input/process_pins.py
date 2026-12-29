"""Pin process identities and retain verified descendant and pidfile ownership."""

import ctypes
import fcntl
import os
import re
import select
import signal
import stat
from collections.abc import Collection
from contextlib import ExitStack, suppress
from pathlib import Path
from typing import Protocol

MAX_COMMAND_BYTES = 4096
MAX_PIDFILE_BYTES = 32
LIBC = ctypes.CDLL(None, use_errno=True)
LIBC.syscall.restype = ctypes.c_long


def live(pidfd: int) -> bool:
    """Report whether the pinned process has not exited."""
    return not select.select([pidfd], [], [], 0)[0]


def process_stat(pid: int) -> tuple[int, int]:
    """Read a live process's parent PID and immutable kernel start tick."""
    text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    fields = text[text.rindex(")") + 2 :].split()
    if fields[0] in ("Z", "X", "x"):
        raise ProcessLookupError(pid)
    return int(fields[1]), int(fields[19])


class OwnedProcess:
    """Own a pidfd and authorize operations only against its original process."""

    def __init__(self, pid: int, parent: "OwnedProcess | None" = None) -> None:
        """Pin a live process, optionally requiring an already admitted parent."""
        self.pid: int = pid
        self.fd: int = os.pidfd_open(pid)
        # Admission errors must unwind through the same pidfd cleanup.
        try:
            if not live(self.fd):
                raise ProcessLookupError(pid)  # noqa: TRY301
            self.parent: int
            self.start: int
            self.parent, self.start = process_stat(pid)
            if parent is not None and (not parent.valid() or self.parent != parent.pid):
                error_message = "unverified ancestry"
                raise ProcessLookupError(error_message)  # noqa: TRY301
            if not self.valid() or (parent is not None and not parent.valid()):
                error_message = "process identity changed"
                raise ProcessLookupError(error_message)  # noqa: TRY301
        except BaseException:
            os.close(self.fd)
            raise

    def valid(self) -> bool:
        """Require both the pinned pidfd and unchanged kernel start identity."""
        if not live(self.fd):
            return False
        try:
            _, start = process_stat(self.pid)
            return start == self.start and live(self.fd)
        except (FileNotFoundError, ProcessLookupError):
            return False

    def duplicate(self, number: int) -> int:
        """Duplicate a creator descriptor while retaining pinned process identity."""
        if not self.valid():
            error_message = self.pid
            raise ProcessLookupError(error_message)
        result: int = LIBC.syscall(438, self.fd, number, 0)
        if result < 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        fcntl.fcntl(result, fcntl.F_SETFD, fcntl.FD_CLOEXEC)
        if not self.valid():
            os.close(result)
            error_message = self.pid
            raise ProcessLookupError(error_message)
        return result

    def send(self, number: int) -> None:
        """Signal only this still-live pidfd, never a reused numeric PID."""
        if live(self.fd):
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(self.fd, number)

    def close(self) -> None:
        """Release the owned pidfd."""
        os.close(self.fd)


class ProcessRoot(Protocol):
    """Identify the actual child whose ancestry the process tree pins."""

    @property
    def pid(self) -> int:
        """Read the root process identifier."""
        ...


class ProcessTree:
    """Own pidfds discovered through verified application ancestry."""

    def __init__(self, child: ProcessRoot) -> None:
        """Pin the borrowed child process without taking ownership of its Popen."""
        self._root: OwnedProcess = OwnedProcess(child.pid)
        self.records: dict[int, OwnedProcess] = {child.pid: self._root}

    def direct_child(self, process: OwnedProcess) -> bool:
        """Check the original parent against the still-owned session process."""
        root = self._root
        return (
            process.parent == root.pid
            and self.records.get(process.pid) is process
            and self.records.get(root.pid) is root
            and root.valid()
        )

    def scan(self, *, retained: Collection[OwnedProcess] = ()) -> None:
        """Retire exited pins and admit live descendants, including new sessions.

        Args:
            retained: Process pins still borrowed by input sources. Keep these
                open until the caller revokes those sources and stops retaining
                their pins, even when the creator has exited.
        """
        for pid, record in list(self.records.items()):
            if record not in retained and not live(record.fd):
                del self.records[pid]
                record.close()
        candidates: dict[int, tuple[int, int]] = {}
        for entry in Path("/proc").iterdir():
            if entry.name.isdecimal() and int(entry.name) not in self.records:
                with suppress(FileNotFoundError, ProcessLookupError, PermissionError):
                    candidates[int(entry.name)] = process_stat(int(entry.name))
        # A scan may see several generations before their first discovery.
        while candidates:
            added = False
            for pid, (ppid, start) in list(candidates.items()):
                parent = self.records.get(ppid)
                if parent is None:
                    continue
                del candidates[pid]
                with suppress(FileNotFoundError, ProcessLookupError):
                    record = OwnedProcess(pid, parent)
                    if record.start != start:
                        record.close()
                        continue
                    self.records[pid] = record
                    added = True
            if not added:
                break

    def close(self) -> None:
        """Release every admitted process handle even if one close fails."""
        records, self.records = self.records, {}
        with ExitStack() as cleanup:
            for record in records.values():
                cleanup.callback(record.close)


def process_command_matches(process: OwnedProcess, command: list[str]) -> bool:
    """Narrow metadata publication to the live, already admitted probe creator."""
    if not process.valid():
        return False
    try:
        with Path(f"/proc/{process.pid}/cmdline").open("rb") as stream:
            actual = stream.read(4097)
        expected = b"".join(os.fsencode(value) + b"\0" for value in command)
        return (
            len(actual) <= MAX_COMMAND_BYTES
            and actual == expected
            and Path(f"/proc/{process.pid}/exe").samefile(command[0])
            and process.valid()
        )
    except (FileNotFoundError, ProcessLookupError):
        return False


def read_pidfile(path: str | Path, uid: int) -> int | None:
    """Read an owned stock PID record; an unflushed empty file is not a PID."""
    path = Path(path)
    directory = os.open(
        path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        info = os.fstat(directory)
        if info.st_uid not in (0, uid) or info.st_mode & 0o022:
            error_message = "unsafe stock pidfile directory"
            raise RuntimeError(error_message)
        fd = os.open(
            path.name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=directory,
        )
        try:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != uid
                or info.st_nlink != 1
                or info.st_mode & 0o022
                or info.st_size > MAX_PIDFILE_BYTES
            ):
                error_message = "unsafe stock hotkeygen pidfile"
                raise RuntimeError(error_message)
            data = os.read(fd, 33)
            if not data:
                return None  # The stock writer has created but not flushed it yet.
            if len(data) > MAX_PIDFILE_BYTES or not re.fullmatch(
                rb"[1-9][0-9]*\n?", data
            ):
                error_message = "invalid stock hotkeygen pidfile"
                raise RuntimeError(error_message)
            return int(data)
        finally:
            os.close(fd)
    finally:
        os.close(directory)
