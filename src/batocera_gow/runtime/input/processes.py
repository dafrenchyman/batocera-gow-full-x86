"""Read pinned process receipts and authenticate the owned native session init."""

import os
from pathlib import Path

from batocera_gow.runtime.input.process_pins import OwnedProcess, process_stat
from batocera_gow.runtime.integration_cases import native_session_command
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

from .admission import DiagnosticError

_PROC_START_FIELD = 19
_ANCESTRY_ERROR = "Capability-free non-root app ancestry not observed"
_ID_SLOTS = 4
_NATIVE_INIT_ARGUMENTS = [b"/opt/gow-full-x86/runtime.py", b"entrypoint"]
_LEGACY_TRANSPORT_INIT_ARGUMENTS = [
    b"/opt/gow-full-x86/startup.py",
    b"--",
    b"/opt/gow-full-x86/entrypoint.sh",
    *(os.fsencode(value) for value in native_session_command("transport/lifecycle")),
    b"",
]
_MAX_INIT_COMMAND_BYTES = 4096


def process_receipt(process: OwnedProcess) -> dict[str, object]:
    """Observe a still-pinned live process's kernel and executable identities."""
    if not process.valid():
        raise ProcessLookupError(process.pid)
    try:
        namespace = Path(f"/proc/{process.pid}/ns/pid").stat()
        executable = Path(f"/proc/{process.pid}/exe").stat()
        parent, start = process_stat(process.pid)
    except FileNotFoundError as error:
        raise ProcessLookupError(process.pid) from error
    value: dict[str, object] = {
        "pid": process.pid,
        "parent": parent,
        "start": start,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }
    if parent != process.parent or start != process.start or not process.valid():
        raise ProcessLookupError(process.pid)
    return value


def process_identity(pid: int) -> tuple[int, int]:
    """Read the live parent and start ticks used by the transport ProcessTree.

    Raises:
        DiagnosticError: If proc does not describe a live process.
    """
    if pid <= 0:
        raise DiagnosticError(_ANCESTRY_ERROR)
    value = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    try:
        fields = value[value.rindex(")") + 2 :].split()
        if fields[0] in ("Z", "X", "x"):
            raise DiagnosticError(_ANCESTRY_ERROR)
        identity = int(fields[1]), int(fields[_PROC_START_FIELD])
    except (IndexError, ValueError) as error:
        raise DiagnosticError(_ANCESTRY_ERROR) from error
    return identity


def proc_fields(path: Path) -> dict[str, str]:
    """Read proc status fields without retaining command lines or environments."""
    return dict(
        line.split(":", 1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if ":" in line
    )


def native_init_identity() -> dict[str, int]:
    """Authenticate the immutable root session init, never its PID/name alone."""
    parent, start = process_identity(1)
    fields = proc_fields(Path("/proc/1/status"))
    with Path("/proc/1/cmdline").open("rb") as stream:
        command = stream.read(_MAX_INIT_COMMAND_BYTES + 1)
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    arguments = command.split(b"\0")
    valid_command = (
        arguments[1:] == _LEGACY_TRANSPORT_INIT_ARGUMENTS
        if selection.display_backend == "xwayland-openbox"
        else arguments[1:3] == _NATIVE_INIT_ARGUMENTS
    )
    if (
        parent != 0
        or any(
            fields.get(key, "").split() != ["0"] * _ID_SLOTS for key in ("Uid", "Gid")
        )
        or len(command) > _MAX_INIT_COMMAND_BYTES
        or not valid_command
    ):
        message = "Native owned init identity is not established"
        raise DiagnosticError(message)
    namespace = Path("/proc/1/ns/pid").stat()
    executable = Path("/proc/1/exe").stat()
    return {
        "start_time_ticks": start,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }


_PF_EXITING = 0x00000004
MAX_PACKET = 65536


def pinned_task_exiting(process: OwnedProcess) -> bool:
    """Detect procfs teardown before the original pidfd becomes readable."""
    try:
        raw = Path(f"/proc/{process.pid}/stat").read_text(encoding="utf-8")
        fields = raw[raw.rindex(")") + 2 :].split()
        return int(fields[19]) == process.start and bool(int(fields[6]) & _PF_EXITING)
    except (OSError, ValueError, IndexError):
        return False


class ArgumentsPendingError(ValueError):
    """The process has no readable argv at this observation."""


def command_line(pid: int) -> list[str]:
    """Read bounded actual argv, never trust a request's claimed ancestry."""
    with Path(f"/proc/{pid}/cmdline").open("rb") as stream:
        payload = stream.read(MAX_PACKET + 1)
    if not payload:
        msg = "Process arguments not yet observable"
        raise ArgumentsPendingError(msg)
    if len(payload) > MAX_PACKET or not payload.endswith(b"\0"):
        msg = "Missing or oversized process arguments"
        raise ValueError(msg)
    return [item.decode("utf-8", "strict") for item in payload[:-1].split(b"\0")]
