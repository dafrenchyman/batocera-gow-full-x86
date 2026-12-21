"""Owned device-free setup and bounded evidence for installed system probes.

The root dispatcher is the container's init. It borrows the production process
supervisor and sole pipe drains; it does not emulate normal session startup.
"""

import base64
import json
import math
import os
import pwd
import re
import select
import shlex
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from .emulator_lifecycle import PrivateOutput
from .media_catalog import array, object_record
from .resources import RUNTIME_ROOT, publish_json
from .runtime import HOME, account, identity, initialize_library_cache
from .selection import ImageSelection
from .session_process import (
    ProcessSupervisor,
    launch_process,
    unreaped_child_identity,
)
from .system_pipe_scan import PIPE_SCAN_BYTES, PIPE_SCAN_ROWS

T = TypeVar("T")
MAX_OPERATIONS = 128
MAX_CAUSES = 8
PRIVATE_MODE = 0o600
MAX_CHANGED_PATHS = 8
RECORD_TEXT_CHARACTERS = 4096
ERROR_TEXT_CHARACTERS = 8192
ERROR_NOTE_CHARACTERS = 2048
MAX_ERROR_NOTES = 4
MAX_STREAM_BYTES = 65536
APP_UMASK = 0o022
MAX_FILE_BYTES = 1024 * 1024
MAX_REFUSAL_PATHS = 64
_PIPE_CENSUS_WALL_SECONDS = 0.5
_PIPE_CENSUS_REPLY_SECONDS = 0.01


def bridge_environment(text: str) -> dict[str, str]:
    """Read Build.bridge's generated exports as data, never through a shell."""
    result: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            export, assignment = shlex.split(line, comments=True)
            if export != "export":
                message = "Expected one generated export assignment"
                raise ValueError(message)  # noqa: TRY301 - retain the original generated line.
            key, separator, value = assignment.partition("=")
            if (
                separator != "="
                or not value
                or key in result
                or re.fullmatch(r"GOW_[A-Z0-9_]+", key) is None
            ):
                message = "Invalid or duplicate generated bridge variable"
                raise ValueError(message)  # noqa: TRY301 - retain the original generated line.
        except ValueError as error:
            message = "Invalid installed bridge assignment"
            original = RuntimeError(message)
            original.add_note(f"bridge.env line {number}: {line}")
            raise original from error
        result[key] = value
    if "GOW_SETPRIV" not in result:
        message = "Installed bridge lacks GOW_SETPRIV"
        raise RuntimeError(message)
    return result


def _bounded_changed_record(value: object) -> dict[str, object]:
    """Retain flat file/link metadata and explicit bounded original byte samples."""
    if not isinstance(value, dict):
        return {"kind": "unavailable"}
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            continue
        if isinstance(item, str):
            clipped = len(item) > RECORD_TEXT_CHARACTERS
            if key == "bytes_base64":
                result["bytes_base64_truncated"] = clipped
            if clipped:
                half = RECORD_TEXT_CHARACTERS // 2
                result[key + "_sample"] = item[:half] + item[-half:]
                result[key + "_original_characters"] = len(item)
                result[key + "_omitted_characters"] = len(item) - RECORD_TEXT_CHARACTERS
                result[key + "_sample_scope"] = "head-tail"
            else:
                result[key] = item
        elif isinstance(item, int) or item is None:
            result[key] = item
    return result


class StateComparisonError(RuntimeError):
    """A failed preservation predicate with bounded actual changed operands."""

    def __init__(self, before: dict[str, object], after: dict[str, object]) -> None:
        """Keep actual changed paths/records rather than an oversized text note."""
        super().__init__("Protected system fixture changed")
        changed = [
            name
            for name in sorted(before.keys() | after.keys())
            if before.get(name) != after.get(name)
        ]
        selected = changed[:MAX_CHANGED_PATHS]
        self.operands: dict[str, object] = {
            "changed_paths": selected,
            "changed_path_count": len(changed),
            "changed_paths_truncated": len(changed) > MAX_CHANGED_PATHS,
            "changes": {
                name: {
                    "before": _bounded_changed_record(before.get(name)),
                    "after": _bounded_changed_record(after.get(name)),
                }
                for name in selected
            },
        }


class StateRefusalError(RuntimeError):
    """Keep the intended refusal and both actual state operands before cleanup."""

    def __init__(  # noqa: PLR0913 - keep both operands, actual outcome and post-observation failure together.
        self,
        message: str,
        *,
        expected: str,
        before: dict[str, object],
        after: dict[str, object],
        actual: BaseException | None,
        observation_error: BaseException | None = None,
    ) -> None:
        """Retain bounded records; clipping remains explicit failed diagnostics."""
        super().__init__(message)
        names = sorted(before.keys() | after.keys())
        selected = names[:MAX_REFUSAL_PATHS]
        snapshots = {
            phase: {
                name: _bounded_changed_record(source.get(name)) for name in selected
            }
            for phase, source in (("before", before), ("after", after))
        }
        clipped = (
            len(names) > MAX_REFUSAL_PATHS
            or len(expected) > RECORD_TEXT_CHARACTERS
            or any(
                record.get(key) is True
                for snapshot in snapshots.values()
                for record in snapshot.values()
                for key in record
                if key.endswith("_truncated")
            )
            or any(
                key.endswith("_omitted_characters")
                for snapshot in snapshots.values()
                for record in snapshot.values()
                for key in record
            )
        )
        self.operands: dict[str, object] = {
            "expected": expected[:RECORD_TEXT_CHARACTERS],
            "actual": (
                failure(actual) if actual is not None else {"outcome": "accepted"}
            ),
            **snapshots,
            "equal": before == after if observation_error is None else None,
            "path_count": len(names),
            "paths_truncated": len(names) > MAX_REFUSAL_PATHS,
            "diagnostic_truncated": clipped,
        }
        if observation_error is not None:
            self.operands["observation_failure"] = failure(observation_error)


def failure(error: BaseException) -> dict[str, object]:
    """Keep a bounded cycle-safe original private exception/OS cause chain."""

    def entry(original: BaseException) -> dict[str, object]:
        message = str(original)
        value: dict[str, object] = {
            "class": type(original).__name__,
            "message": message[:ERROR_TEXT_CHARACTERS],
            "message_truncated": len(message) > ERROR_TEXT_CHARACTERS,
            "errno": original.errno if isinstance(original, OSError) else None,
        }
        if isinstance(original, (StateComparisonError, StateRefusalError)):
            value["operands"] = original.operands
        if isinstance(original, OSError):
            value["filename"] = (
                str(original.filename)[:4096] if original.filename is not None else None
            )
        notes = getattr(original, "__notes__", None)
        if isinstance(notes, list):
            selected_notes = [str(note) for note in notes[:MAX_ERROR_NOTES]]
            value["notes"] = [note[:ERROR_NOTE_CHARACTERS] for note in selected_notes]
            value["notes_truncated"] = len(notes) > MAX_ERROR_NOTES or any(
                len(note) > ERROR_NOTE_CHARACTERS for note in selected_notes
            )
        return value

    result = entry(error)
    seen = {id(error)}
    current = error.__cause__ or error.__context__
    causes: list[dict[str, object]] = []
    while current is not None and id(current) not in seen and len(causes) < MAX_CAUSES:
        seen.add(id(current))
        causes.append(entry(current))
        current = current.__cause__ or current.__context__
    if causes:
        result["cause"] = causes[0]
        result["causes"] = causes
    result["cause_chain_truncated"] = current is not None
    return result


def file_record(path: Path) -> dict[str, object]:
    """Compare declared bytes and stable metadata without following links.

    This is a selected-path comparison, not recursive home/ACL/xattr integrity.
    Atime and ctime are deliberately excluded: reading changes atime, and an
    allowed link replacement can change ctime without changing protected state.
    """
    try:
        info = path.lstat()
    except FileNotFoundError:
        return {"kind": "absent"}
    result: dict[str, object] = {
        "mode": stat.S_IMODE(info.st_mode),
        "uid": info.st_uid,
        "gid": info.st_gid,
        "device": info.st_dev,
        "inode": info.st_ino,
        "mtime_ns": info.st_mtime_ns,
        "links": info.st_nlink,
    }
    if stat.S_ISLNK(info.st_mode):
        result.update(kind="symlink", target=os.readlink(path))  # noqa: PTH115 - preserve exact lexical link text.
    elif stat.S_ISREG(info.st_mode):
        with path.open("rb") as stream:
            payload = stream.read(MAX_FILE_BYTES + 1)
        if len(payload) > MAX_FILE_BYTES:
            message = "Declared system fixture file exceeds comparison bound"
            raise RuntimeError(message)
        result.update(
            kind="file", bytes_base64=base64.b64encode(payload).decode("ascii")
        )
    elif stat.S_ISDIR(info.st_mode):
        result["kind"] = "directory"
    else:
        result["kind"] = "other"
    return result


def records(paths: Sequence[Path]) -> dict[str, object]:
    """Retain direct records of a finite declared protected set."""
    return {str(path): file_record(path) for path in paths}


def require_unchanged(
    before: dict[str, object], paths: Sequence[Path]
) -> dict[str, object]:
    """Refuse any selected byte, owner, metadata or exact-link change."""
    after = records(paths)
    if before != after:
        raise StateComparisonError(before, after)
    return {"before": before, "after": after, "equal": True}


def observe_state_refusal(
    *, run: Callable[[], None], expected: str, paths: Sequence[Path]
) -> dict[str, object]:
    """Run one state control and require the intended refusal and unchanged paths.

    A failed control retains the actual outcome and before/after operands in
    StateRefusalError so they remain available after fixture cleanup.
    """
    before = records(paths)
    actual: Exception | None = None
    try:
        run()
    except Exception as error:  # noqa: BLE001 - retain every refusal outcome before fixture cleanup.
        actual = error
    observation_error: Exception | None = None
    after: dict[str, object] = {}
    for path in paths:
        try:
            after[str(path)] = file_record(path)
        except Exception as error:  # noqa: BLE001 - collect independent paths despite a failed observation.
            after[str(path)] = {
                "kind": "unavailable",
                "error_class": type(error).__name__,
                "error_message": str(error),
            }
            if observation_error is None:
                observation_error = error
    if actual is None:
        message = "Production accepted deliberate system fixture fault"
    elif not isinstance(actual, RuntimeError) or expected not in str(actual):
        message = "System fixture reached the wrong production refusal"
    elif observation_error is not None:
        message = "System refusal post-state observation failed"
    elif before != after:
        message = "Protected system fixture changed"
    else:
        return {
            "expected": expected,
            "refusal": failure(actual),
            "before": before,
            "after": after,
            "equal": True,
        }
    retained = StateRefusalError(
        message,
        expected=expected,
        before=before,
        after=after,
        actual=actual,
        observation_error=observation_error,
    )
    raise retained from actual


def mount_record(path: Path) -> dict[str, object]:
    """Read the effective mount's execution policy, including nested mounts."""
    resolved = path.resolve(strict=True)
    selected: tuple[int, list[str], list[str]] | None = None
    for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines():
        fields = line.split()
        separator = fields.index("-")
        mount = Path(fields[4].replace("\\040", " ").replace("\\134", "\\"))
        if (resolved == mount or resolved.is_relative_to(mount)) and (
            selected is None or len(mount.parts) > selected[0]
        ):
            selected = (len(mount.parts), fields, fields[separator + 1 :])
    if selected is None:
        message = "Effective system fixture mount unavailable"
        raise RuntimeError(message)
    _, fields, filesystem = selected
    options = set(fields[5].split(",")) | set(filesystem[2].split(","))
    return {
        "path": str(path),
        "resolved": str(resolved),
        "mountpoint": fields[4],
        "filesystem": filesystem[0],
        "options": sorted(options),
        "executable": "noexec" not in options,
    }


class ProbeEvidence:
    """Retain bounded entered/completed operations and original private output."""

    def __init__(self, directory: Path) -> None:
        """Open one exclusive owner-only progress stream before probe actions."""
        info = directory.lstat()
        if (
            directory.is_symlink()
            or not stat.S_ISDIR(info.st_mode)
            or info.st_mode & 0o077
        ):
            message = "Private system evidence directory required"
            raise RuntimeError(message)
        self.directory = directory
        self.operations: list[dict[str, object]] = []
        descriptor = os.open(
            directory / "system-progress.jsonl",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
        )
        self.progress = os.fdopen(descriptor, "wb")
        self.active = "setup"
        self.check_cancelled: Callable[[], None] | None = None
        self.command_records: list[dict[str, object]] | None = None

    def checkpoint(self, name: str, status: str) -> None:
        """Commit the bounded current substep before its fallible operation."""
        payload = (
            json.dumps(
                {"operation": name, "status": status, "monotonic": time.monotonic()}
            ).encode()
            + b"\n"
        )
        self.progress.write(payload)
        self.progress.flush()
        os.fsync(self.progress.fileno())

    def run(  # noqa: PLR0915 - own cancellation, sole drains and publication in one operation.
        self, name: str, action: Callable[[], T], *, cleanup: bool = False
    ) -> T:
        """Capture output and refuse cancelled actions except owned cleanup."""
        if len(self.operations) >= MAX_OPERATIONS:
            message = "System probe operation bound exceeded"
            raise RuntimeError(message)
        self.active = name
        operation: dict[str, object] = {"name": name, "status": "entered"}
        self.operations.append(operation)
        self.command_records = []
        operation["children"] = self.command_records
        self.checkpoint(name, "entered")
        sys.stdout.flush()
        sys.stderr.flush()
        sinks: list[PrivateOutput] = []
        originals: list[int] = []
        try:
            for descriptor in (1, 2):
                original = os.dup(descriptor)
                originals.append(original)
                sink, writer = PrivateOutput.open_pipe()
                sinks.append(sink)
                try:
                    os.dup2(writer, descriptor)
                finally:
                    os.close(writer)
            try:
                if not cleanup and self.check_cancelled is not None:
                    self.check_cancelled()
                value = action()
                if not cleanup and self.check_cancelled is not None:
                    self.check_cancelled()
            except (
                OSError,
                RuntimeError,
                ValueError,
                TypeError,
                ImportError,
                subprocess.SubprocessError,
            ) as error:
                operation.update(status="failed", original_failure=failure(error))
                raise
            else:
                operation["status"] = "passed"
                return value
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            for descriptor, original in zip((1, 2), originals, strict=False):
                os.dup2(original, descriptor)
                os.close(original)
            incomplete = False
            for channel, sink in zip(("stdout", "stderr"), sinks, strict=False):
                try:
                    complete = sink.read_complete(timeout=1)
                    payload, observed = sink.snapshot_original()
                    operation[channel] = {
                        **observed,
                        "bytes_base64": base64.b64encode(payload).decode("ascii"),
                    }
                    incomplete |= complete is None
                finally:
                    sink.close()
            if incomplete and operation["status"] == "passed":
                operation["status"] = "failed"
                message = "System operation output did not reach bounded EOF"
                raise RuntimeError(message)
            self.checkpoint(name, str(operation["status"]))
            self.command_records = None

    def close(self) -> None:
        """Publish original observations even when the scenario itself refused."""
        try:
            publish_json(
                self.directory / "system-operations.json",
                {"schema": 1, "operations": self.operations},
            )
        finally:
            self.progress.close()


def admit_fresh_home(home: Path) -> dict[str, object]:
    """Admit the maintained root-owned host controls, never existing userdata.

    Ownership tokens remain private to their original root-owned files. Fixture
    baselines must not copy/relabel those host controls into application state.
    """
    names = {path.name for path in home.iterdir()}
    if names - {".native-evidence", ".native-owner", ".native-control"}:
        message = "System adapter requires fresh disposable home"
        raise RuntimeError(message)
    if not names.intersection({".native-owner", ".native-control"}):
        return {"allocation": "private-container-layer"}
    if not {".native-owner", ".native-control"}.issubset(names):
        message = "Incomplete maintained system ownership controls"
        raise RuntimeError(message)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    root = os.open(home, flags | os.O_DIRECTORY)
    try:
        owner = os.open(".native-owner", flags, dir_fd=root)
        try:
            info = os.fstat(owner)
            token = os.read(owner, 65)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or (info.st_uid, info.st_gid) != (0, 0)
                or stat.S_IMODE(info.st_mode) != PRIVATE_MODE
                or re.fullmatch(b"[a-f0-9]{64}", token) is None
            ):
                message = "Unsafe maintained system owner marker"
                raise RuntimeError(message)
        finally:
            os.close(owner)
        control = os.open(".native-control", flags | os.O_DIRECTORY, dir_fd=root)
        try:
            metadata = os.fstat(control)
            if (metadata.st_uid, metadata.st_gid) != (0, 0) or metadata.st_mode & 0o022:
                message = "Unsafe maintained system control directory"
                raise RuntimeError(message)
            return {
                "allocation": "maintained-owned-state",
                "control_uid": metadata.st_uid,
                "control_gid": metadata.st_gid,
                "control_mode": stat.S_IMODE(metadata.st_mode),
                "owner_uid": info.st_uid,
                "owner_gid": info.st_gid,
                "owner_mode": stat.S_IMODE(info.st_mode),
            }
        finally:
            os.close(control)
    finally:
        os.close(root)


def _poll_command_reader(sink: PrivateOutput) -> dict[str, object]:
    """Sample kernel pipe state without reading or waiting for the sole drain."""
    try:
        descriptor, _ = sink.pipe_reader_identity()
        poller = select.poll()
        poller.register(descriptor, select.POLLIN)
        ready = poller.poll(0)
    except (OSError, ValueError) as error:
        return _pipe_refusal(error, "poll-reader")
    mask = ready[0][1] if ready else 0
    if mask & select.POLLNVAL:
        return {"status": "invalid", "mask": mask}
    return {"status": "sampled", "mask": mask, "hangup": bool(mask & select.POLLHUP)}


def _complete_command_stream(
    sink: PrivateOutput,
    record: dict[str, object],
    channel: str,
    *,
    deadline: float | None,
) -> bytes | None:
    """Keep each original EOF decision separate from later stream snapshots."""
    entered = time.monotonic()
    timeout = 1.0 if deadline is None else max(0.0, min(1.0, deadline - entered))
    payload = sink.read_complete(timeout=timeout) if timeout else None
    completed = time.monotonic()
    if deadline is not None and completed >= deadline:
        payload = None
    reader_poll = _poll_command_reader(sink) if payload is None else None
    if reader_poll is not None:
        reader_poll["observed_monotonic"] = time.monotonic()
    completion = {
        **sink.observation(),
        "entered_monotonic": entered,
        "completed_monotonic": completed,
        "timeout_seconds": timeout,
        "complete": payload is not None,
    }
    if reader_poll is not None:
        completion["reader_poll"] = reader_poll
    record[channel + "_completion"] = completion
    return payload


def _command_snapshot(
    child: subprocess.Popen[bytes] | None,
    output: PrivateOutput,
    errors: PrivateOutput,
) -> dict[str, object]:
    """Detach actual child/pipe facts before cleanup can change their meaning."""
    observed: dict[str, object] = {
        "observed_monotonic": time.monotonic(),
        "exit": child.returncode if child is not None else None,
    }
    for channel, sink in (("stdout", output), ("stderr", errors)):
        payload, state = sink.snapshot_original()
        observed[channel + "_eof"] = state["eof"]
        observed[channel] = {
            **state,
            "bytes_base64": base64.b64encode(payload).decode("ascii"),
        }
    return observed


def _device_free_proc(observed: Mapping[str, object]) -> Path | None:
    """Require the admitted device-free init and its own procfs PID view."""
    if (
        observed.get("adapter") != "device-free-system"
        or os.getpid() != 1
        or os.geteuid() != 0
    ):
        return None
    proc = Path("/proc")
    if (proc / "self").readlink() != Path("1"):
        message = "Procfs does not expose the device-free PID namespace"
        raise OSError(message)
    return proc


def _pipe_refusal(error: Exception, operation: str) -> dict[str, object]:
    """Retain fixed diagnostic codes without publishing helper argv or stderr."""
    row: dict[str, object] = {
        "status": "unavailable",
        "operation": operation,
        "errno": error.errno if isinstance(error, OSError) else None,
    }
    if isinstance(error, subprocess.CalledProcessError):
        row["exit"] = error.returncode
    return row


@dataclass
class _CommandCapture:
    """Keep one child and its original drains alive until shared cleanup."""

    argv: list[str]
    output: PrivateOutput
    errors: PrivateOutput
    record: dict[str, object]
    child: subprocess.Popen[bytes] | None = None

    def snapshot(self, supervisor: ProcessSupervisor) -> None:
        """Separate pre-cleanup command facts from later pipe state."""
        self.record.update(
            _command_snapshot(child=self.child, output=self.output, errors=self.errors),
            signal=supervisor.signal_number,
        )

    def settle(self) -> None:
        """Record post-cleanup facts and replay bounded bytes into the operation."""
        for sink in (self.output, self.errors):
            sink.read_complete(timeout=1)
        self.record["settled"] = _command_snapshot(
            child=self.child, output=self.output, errors=self.errors
        )
        for descriptor, sink in ((1, self.output), (2, self.errors)):
            payload, _ = sink.snapshot_original()
            view = memoryview(payload)
            while view:
                count = os.write(descriptor, view)
                view = view[count:]


class SystemSetup:
    """Fixed root-only image adapter reusable by supporting-runtime checks."""

    def __init__(self, selection: ImageSelection, evidence: ProbeEvidence) -> None:
        """Borrow the selected stock contract and case evidence owner."""
        self.selection = selection
        self.evidence = evidence
        self.uid, self.gid = identity(os.environ)
        self.environment: dict[str, str] = {}
        self.active_home: Path | None = None
        self.supervisor = ProcessSupervisor(
            process_factory=launch_process, monotonic=time.monotonic, sleep=time.sleep
        )
        self.evidence.check_cancelled = self.check_cancelled
        self.observed: dict[str, object] = {}
        self.children: list[dict[str, object]] = []

    def check_cancelled(self) -> None:
        """Refuse body actions after a recorded termination request."""
        self.supervisor.check(())

    def prepare(self) -> dict[str, object]:
        """Establish real app identity, loader, executable home and PID1 ownership."""
        self.supervisor.install_signals()
        self.check_cancelled()
        if os.geteuid() != 0 or os.getpid() != 1 or not self.uid or not self.gid:
            message = (
                "Device-free system adapter requires root container PID1 "
                "and nonroot app"
            )
            raise RuntimeError(message)
        if (
            Path.cwd() != RUNTIME_ROOT
            or os.environ.get("PYTHONPATH")
            or sys.version_info[:2] != self.selection.python_minor
        ):
            message = "Actual selected stock interpreter and installed cwd required"
            raise RuntimeError(message)
        if HOME.is_symlink() or not HOME.is_dir():
            message = "Owned disposable system home required"
            raise RuntimeError(message)
        ownership = admit_fresh_home(HOME)
        os.umask(APP_UMASK)
        user = account(self.uid, self.gid)
        initialize_library_cache()
        bridge_record = file_record(RUNTIME_ROOT / "bridge.env")
        self.observed["bridge"] = bridge_record
        if bridge_record.get("kind") != "file":
            message = "Installed bridge must be a regular file"
            raise RuntimeError(message)
        bridge = bridge_environment(
            base64.b64decode(str(bridge_record["bytes_base64"])).decode("utf-8")
        )
        os.chown(HOME, self.uid, self.gid)
        self.environment = {
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "HOME": "/userdata/system",
            "USER": user,
            "LOGNAME": user,
            "LANG": "C.UTF-8",
            "PUID": str(self.uid),
            "PGID": str(self.gid),
            "GOW_DEBUG": os.environ.get("GOW_DEBUG", "0"),
            **bridge,
        }
        for path in (HOME, Path("/tmp")):  # noqa: S108 - inspect the effective mount, do not allocate in it.
            if mount_record(path)["executable"] is not True:
                message = "System fixture home/tmp must permit execution"
                raise RuntimeError(message)
        root_policy = dict(
            line.split(":", 1)
            for line in Path("/proc/self/status")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.startswith(("CapEff:", "NoNewPrivs:"))
        )
        self.observed = {
            "root_uid": os.geteuid(),
            "root_gid": os.getegid(),
            "root_pid": os.getpid(),
            "root_groups": os.getgroups(),
            "root_policy": {key: value.strip() for key, value in root_policy.items()},
            "adapter": "device-free-system",
            "owned_state": ownership,
            "entrypoint": ["/usr/bin/python3", "/opt/gow-full-x86/integration.py"],
            "python": sys.version,
            "executable": sys.executable,
            "cwd": str(Path.cwd()),
            "runtime_origin": __file__,
            "app_uid": self.uid,
            "app_gid": self.gid,
            "app_groups": [self.gid],
            "account": pwd.getpwuid(self.uid).pw_name,
            "mounts": [mount_record(HOME), mount_record(Path("/tmp"))],  # noqa: S108 - inspect the effective mount, do not allocate in it.
            "environment": self.environment,
            "loader": "production-ldconfig-X",
            "adoption": "container-pid1-production-ProcessSupervisor",
            "normal_session": False,
        }
        return self.observed

    def _app_argv(self, argv: Sequence[str]) -> list[str]:
        """Use the installed privilege drop for both app commands and census."""
        return [
            self.environment["GOW_SETPRIV"],
            "--reuid",
            str(self.uid),
            "--regid",
            str(self.gid),
            "--groups",
            str(self.gid),
            "--no-new-privs",
            "--",
            *argv,
        ]

    def _scan_command_pipes(
        self, *, proc: Path, app: bool, deadline: float, pipes: Mapping[str, int]
    ) -> dict[str, object]:
        """Run the fixed metadata scanner without inheriting either original pipe."""
        argv = [
            sys.executable,
            "-B",
            "-I",
            "-S",
            "-c",
            # Import from the loaded package's root without site or PYTHONPATH.
            (
                "import sys; sys.path.insert(0, sys.argv.pop(1)); "
                "from batocera_gow.runtime.system_pipe_scan import main; "
                "raise SystemExit(main())"
            ),
            str(Path(__file__).resolve().parents[2]),
            str(proc),
            str(deadline - _PIPE_CENSUS_REPLY_SECONDS),
            str(pipes.get("stdout", 0)),
            str(pipes.get("stderr", 0)),
        ]
        if app:
            argv = self._app_argv(argv)
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
        try:
            try:
                child = self.supervisor.spawn(
                    command=argv,
                    env=self.environment,
                    stdout=write_fd,
                    stderr=subprocess.DEVNULL,
                )
            finally:
                os.close(write_fd)
            try:
                status = child.wait(timeout=max(0.0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                # Kill only the fixed helper. The original supervisor still owns
                # its reap and can start original command cleanup immediately.
                child.kill()
                raise
            self.supervisor.children.remove(child)
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(argv, _PIPE_CENSUS_WALL_SECONDS)
            if status:
                raise subprocess.CalledProcessError(status, argv)
            payload = os.read(read_fd, PIPE_SCAN_BYTES + 1)
        finally:
            os.close(read_fd)
        if len(payload) > PIPE_SCAN_BYTES:
            raise OverflowError
        decoded: object = json.loads(payload)
        reply = object_record(decoded)
        expected = (self.uid, self.gid) if app else (os.geteuid(), os.getegid())
        if (reply.get("scanner_uid"), reply.get("scanner_gid")) != expected:
            message = "Pipe census credential differs"
            raise ValueError(message)
        return reply

    def _original_pipe_writers(
        self,
        record: dict[str, object],
        streams: Mapping[str, PrivateOutput],
    ) -> None:
        """Retain optional pre-cleanup evidence without replacing the EOF error."""
        entered = time.monotonic()
        rows: list[object] = []
        pipes: dict[str, int] = {}
        census: dict[str, object] = {
            "status": "unavailable",
            "pipes": pipes,
            "rows": rows,
            "truncated": False,
            "limited_by": None,
            "entered_monotonic": entered,
        }
        try:
            proc = _device_free_proc(self.observed)
            if proc is None:
                return
            for channel, stream in streams.items():
                try:
                    _, pipes[channel] = stream.pipe_reader_identity()
                except (OSError, ValueError) as error:
                    rows.append(
                        {**_pipe_refusal(error, "identify-reader"), "channel": channel}
                    )
            if pipes:
                reply = self._scan_command_pipes(
                    proc=proc,
                    app=record["app"] is True,
                    deadline=entered + _PIPE_CENSUS_WALL_SECONDS,
                    pipes=pipes,
                )
                sampled = array(reply.pop("rows"))
                space = PIPE_SCAN_ROWS - len(rows)
                if rows and reply["status"] == "sampled":
                    reply["status"] = "partial"
                if len(sampled) > space:
                    reply.update(status="partial", truncated=True, limited_by="rows")
                census.update(
                    {
                        key: reply[key]
                        for key in (
                            "status",
                            "scanner_uid",
                            "scanner_gid",
                            "truncated",
                            "limited_by",
                        )
                    }
                )
                rows.extend(sampled[:space])
        except Exception as error:  # noqa: BLE001 - preserve original failure and cleanup even if the optional census fails.
            rows.append(_pipe_refusal(error, "sample-writers"))
            if isinstance(error, subprocess.TimeoutExpired):
                census.update(truncated=True, limited_by="time")
            elif isinstance(error, OverflowError):
                census.update(truncated=True, limited_by="output")
        census["completed_monotonic"] = time.monotonic()
        record["pipe_writers"] = census

    def _finish_failed_command(
        self,
        record: dict[str, object],
        error: Exception,
        *,
        output: PrivateOutput,
        errors: PrivateOutput,
        incomplete_eof: bool,
    ) -> None:
        """Capture incomplete pipes before settling the failed command."""
        if incomplete_eof:
            incomplete_streams = {
                channel: stream
                for channel, stream in (("stdout", output), ("stderr", errors))
                if record[channel + "_eof"] is False
            }
            if incomplete_streams:
                self._original_pipe_writers(record, incomplete_streams)
        try:
            self.supervisor.close()
        except (OSError, RuntimeError, ExceptionGroup) as cleanup_error:
            error.add_note("Owned child cleanup also failed: " + str(cleanup_error))
            record["cleanup_failure"] = failure(cleanup_error)

    def _start_command(  # noqa: PLR0913 - borrow the operation's shared capture and resource owners.
        self,
        argv: Sequence[str],
        *,
        app: bool,
        env: Mapping[str, str],
        sinks: ExitStack,
        captures: list[_CommandCapture],
        leader_pid: int | None = None,
    ) -> _CommandCapture:
        command = self._app_argv(argv) if app else list(argv)
        with ExitStack() as writers:
            output, writer = PrivateOutput.open_pipe()
            writers.callback(os.close, writer)
            sinks.callback(output.close)
            errors, error_writer = PrivateOutput.open_pipe()
            writers.callback(os.close, error_writer)
            sinks.callback(errors.close)
            record: dict[str, object] = {
                "operation": self.evidence.active,
                "argv": command,
                "clock": "time.monotonic",
                "app": app,
                "pid": None,
                "start": None,
                "output_wait_seconds": 1,
            }
            if leader_pid is not None:
                record["natural_wait_for_pid"] = leader_pid
            self.children.append(record)
            if self.evidence.command_records is not None:
                self.evidence.command_records.append(record)
            capture = _CommandCapture(
                argv=command, output=output, errors=errors, record=record
            )
            captures.append(capture)
            previous_umask = os.umask(APP_UMASK)
            try:
                child = self.supervisor.spawn(
                    command=command, env=env, stdout=writer, stderr=error_writer
                )
                capture.child = child
                record["pid"] = child.pid
            finally:
                os.umask(previous_umask)
        parent, start = unreaped_child_identity(child)
        record.update(parent=parent, start=start)
        return capture

    def _wait_command(
        self, capture: _CommandCapture, *, timeout: float, deadline: float | None
    ) -> int:
        child = capture.child
        if child is None:
            message = "Cannot wait for an unstarted system command"
            raise RuntimeError(message)
        entered = time.monotonic()
        limit = timeout if deadline is None else max(0.0, deadline - entered)
        wait: dict[str, object] = {
            "owner": "ProcessSupervisor.wait_child",
            "entered_monotonic": entered,
            "timeout_seconds": limit,
        }
        if deadline is None:
            wait["deadline_not_before_monotonic"] = entered + timeout
        else:
            wait["deadline_monotonic"] = deadline
        capture.record["wait"] = wait
        try:
            status = self.supervisor.wait_child(child, timeout=limit)
        finally:
            completed = time.monotonic()
            wait["completed_monotonic"] = completed
        if deadline is not None and completed >= deadline:
            raise subprocess.TimeoutExpired(capture.argv, timeout)
        return status

    def _command_streams(
        self, capture: _CommandCapture, *, deadline: float | None
    ) -> tuple[bytes | None, bytes | None]:
        self.check_cancelled()
        stdout = _complete_command_stream(
            sink=capture.output,
            record=capture.record,
            channel="stdout",
            deadline=deadline,
        )
        self.check_cancelled()
        stderr = _complete_command_stream(
            sink=capture.errors,
            record=capture.record,
            channel="stderr",
            deadline=deadline,
        )
        self.check_cancelled()
        return stdout, stderr

    def _natural_wait(  # noqa: PLR0913 - share the leader's credentials, clock and capture lifetimes.
        self,
        argv: Sequence[str],
        *,
        env: Mapping[str, str],
        timeout: float,
        deadline: float,
        sinks: ExitStack,
        captures: list[_CommandCapture],
    ) -> Exception | None:
        leader = captures[0]
        pipes = {
            "stdout": _poll_command_reader(leader.output),
            "stderr": _poll_command_reader(leader.errors),
        }
        closed = all(pipe.get("hangup") is True for pipe in pipes.values())
        natural: dict[str, object] = {
            "status": "not-needed" if closed else "required",
            "sampled_monotonic": time.monotonic(),
            "pipes": pipes,
        }
        leader.record["natural_wait"] = natural
        if closed:
            return None
        try:
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(argv, timeout)
            waiter = self._start_command(
                argv=argv,
                app=leader.record["app"] is True,
                env=env,
                sinks=sinks,
                captures=captures,
                leader_pid=leader.child.pid if leader.child is not None else None,
            )
            status = self._wait_command(
                capture=waiter, timeout=timeout, deadline=deadline
            )
            stdout, stderr = self._command_streams(waiter, deadline=deadline)
            if status:
                raise subprocess.CalledProcessError(
                    returncode=status, cmd=waiter.argv, output=stdout, stderr=stderr
                )
            if stdout is None or stderr is None:
                message = (
                    "System natural waiter output did not reach complete bounded EOF"
                )
                raise RuntimeError(message)  # noqa: TRY301
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            record = captures[-1].record if captures[-1] is not leader else natural
            record["original_failure"] = failure(error)
            return error
        finally:
            if captures[-1] is not leader:
                captures[-1].snapshot(self.supervisor)
        return None

    def command(
        self,
        argv: Sequence[str],
        *,
        app: bool = False,
        environment: Mapping[str, str] | None = None,
        timeout: float = 60,
        natural_wait_argv: Sequence[str] | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        """Run fixed installed argv with owned process groups and bounded output.

        Application commands retain production setpriv, groups, umask and
        no-new-privs. Child receipts describe the original completion/refusal;
        their separate settled record describes facts after owned cleanup.

        Args:
            argv: Fixed command selected by the test scenario.
            app: Run under the device-free application's credentials.
            environment: Exact command environment, or the setup environment.
            timeout: Leader wait in seconds, or the complete original command
                budget when the scenario declares a natural waiter.
            natural_wait_argv: Optional separate waiter under the same credentials
                and environment. Run it once after leader exit if the kernel has
                not proved writer closure, before deciding the original pipe EOF.
        """
        self.check_cancelled()
        deadline = None
        if natural_wait_argv is not None:
            if not math.isfinite(timeout) or timeout < 0:
                message = "Natural command timeout must be finite and nonnegative"
                raise ValueError(message)
            deadline = time.monotonic() + timeout
        env = dict(self.environment if environment is None else environment)
        captures: list[_CommandCapture] = []
        incomplete_eof = False
        with ExitStack() as sinks:
            try:
                leader = self._start_command(
                    argv=argv, app=app, env=env, sinks=sinks, captures=captures
                )
                status = self._wait_command(
                    capture=leader, timeout=timeout, deadline=deadline
                )
                wait_failure = None
                if deadline is not None and natural_wait_argv is not None:
                    wait_failure = self._natural_wait(
                        argv=natural_wait_argv,
                        env=env,
                        timeout=timeout,
                        deadline=deadline,
                        sinks=sinks,
                        captures=captures,
                    )
                stdout, stderr = self._command_streams(leader, deadline=deadline)
                incomplete_eof = stdout is None or stderr is None
                if wait_failure is not None:
                    raise wait_failure
                if stdout is None or stderr is None:
                    message = "System child output did not reach complete bounded EOF"
                    raise RuntimeError(message)  # noqa: TRY301 - settle before propagating EOF failure.
                return subprocess.CompletedProcess(
                    args=leader.argv, returncode=status, stdout=stdout, stderr=stderr
                )
            except (
                OSError,
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                if captures:
                    leader = captures[0]
                    leader.snapshot(self.supervisor)
                    leader.record["original_failure"] = failure(error)
                    self._finish_failed_command(
                        record=leader.record,
                        error=error,
                        output=leader.output,
                        errors=leader.errors,
                        incomplete_eof=incomplete_eof,
                    )
                raise
            finally:
                for capture in captures:
                    if "observed_monotonic" not in capture.record:
                        capture.snapshot(self.supervisor)
                    capture.settle()

    def close(self) -> None:
        """Settle owned groups and require the isolated kernel child set empty."""
        self.supervisor.close()
        try:
            child, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            self.observed["children_reaped"] = True
            return
        message = "Device-free adapter has unreaped or live adopted children: " + str(
            child
        )
        raise RuntimeError(message)
