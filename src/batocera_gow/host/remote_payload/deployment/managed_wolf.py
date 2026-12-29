"""Observe and restart only the installed root-owned Wolf Compose service."""

import os
import re
import selectors
import shlex
import stat
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.host.remote_payload.json_data import Json

_UNIT_PATH = Path("/etc/systemd/system/wolf.service")
_PROC_ROOT = Path("/proc")
_RUNNER = re.compile(
    r"/nix/store/[0-9abcdfghijklmnpqrsvwxyz]{32}-wolf-compose-runner/bin/wolf-compose-runner"
)
_PROPERTIES = (
    "Id",
    "LoadState",
    "ActiveState",
    "SubState",
    "FragmentPath",
    "DropInPaths",
    "User",
    "Group",
    "DynamicUser",
    "WorkingDirectory",
    "ExecStart",
    "MainPID",
    "NeedDaemonReload",
    "RootDirectory",
    "RootImage",
)
_SAMPLE_BYTES = 4096
_OUTPUT_BYTES = 4 * 1024**2
_MAX_SECONDS = 120
_PROC_FIELDS = 20
_INTERPRETED_ARGC = 2


class ManagedServiceError(RuntimeError):
    """Keep original private failure facts separate from the public refusal."""

    def __init__(self, message: str, *, facts: dict[str, Json]) -> None:
        """Retain original bounded process facts without exposing them publicly."""
        super().__init__(message)
        self.facts = facts


def _sample(value: bytes | str | None) -> str:
    if isinstance(value, str):
        return value.encode("utf-8", errors="replace")[:_SAMPLE_BYTES].decode(
            "utf-8", errors="replace"
        )
    return (value or b"")[:_SAMPLE_BYTES].decode("utf-8", errors="replace")


def _failure(
    error: OSError | ValueError | subprocess.SubprocessError,
) -> ManagedServiceError:
    facts: dict[str, Json] = {
        "class": type(error).__name__,
        "errno": error.errno if isinstance(error, OSError) else None,
        "status": (
            error.returncode
            if isinstance(error, subprocess.CalledProcessError)
            else None
        ),
        "stdout": (
            _sample(error.stdout)
            if isinstance(
                error, (subprocess.CalledProcessError, subprocess.TimeoutExpired)
            )
            else ""
        ),
        "stderr": (
            _sample(error.stderr)
            if isinstance(
                error, (subprocess.CalledProcessError, subprocess.TimeoutExpired)
            )
            else ""
        ),
    }
    return ManagedServiceError("Managed Wolf service operation refused", facts=facts)


class _FixedCapture:
    """Keep sole pipe readers and settlement for one fixed executable invocation."""

    def __init__(self, args: Sequence[str], timeout: float) -> None:
        """Retain per-command buffers and one absolute execution/settlement budget."""
        self.args = args
        self.timeout = timeout
        self.cleanup_budget = min(1.0, timeout / 2)
        self.deadline = time.monotonic() + timeout - self.cleanup_budget
        self.process: subprocess.Popen[bytes] | None = None
        self.stdout = bytearray()
        self.stderr = bytearray()
        self.counts = {"stdout": 0, "stderr": 0}

    def remaining(self) -> float:
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(cmd=self.args, timeout=self.timeout)
        return remaining

    def consume(self, name: str, chunk: bytes) -> None:
        self.counts[name] += len(chunk)
        output = self.stdout if name == "stdout" else self.stderr
        limit = _OUTPUT_BYTES if name == "stdout" else _SAMPLE_BYTES
        output.extend(chunk[: max(0, limit - len(output))])
        _require(
            self.counts["stdout"] <= _OUTPUT_BYTES,
            "Fixed command output exceeds limit",
        )

    def run(self) -> str:
        _require(0 < self.timeout <= _MAX_SECONDS, "Invalid fixed-command deadline")
        self.process = subprocess.Popen(  # noqa: S603  # Source-defined fixed argv only.
            self.args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        with selectors.DefaultSelector() as selector:
            for name, stream in (
                ("stdout", self.process.stdout),
                ("stderr", self.process.stderr),
            ):
                _require(stream is not None, "Fixed command pipes unavailable")
                if stream is not None:
                    selector.register(stream, selectors.EVENT_READ, name)
            while selector.get_map():
                for key, _events in selector.select(self.remaining()):
                    chunk = os.read(key.fd, 65536)
                    if chunk:
                        self.consume(str(key.data), chunk)
                    else:
                        selector.unregister(key.fileobj)
        status = self.process.wait(timeout=self.remaining())
        if status != 0:
            raise subprocess.CalledProcessError(returncode=status, cmd=self.args)
        return self.stdout.decode("utf-8")

    def settle(self) -> None:
        if self.process is None:
            return
        try:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait(timeout=self.cleanup_budget)
        finally:
            for stream in (self.process.stdout, self.process.stderr):
                if stream is not None:
                    stream.close()

    def facts(self) -> dict[str, Json]:
        return {
            "status": self.process.returncode if self.process is not None else None,
            "stdout": _sample(bytes(self.stdout[:_SAMPLE_BYTES])),
            "stderr": _sample(bytes(self.stderr)),
            "stdout_bytes": self.counts["stdout"],
            "stderr_bytes": self.counts["stderr"],
            "stdout_truncated": self.counts["stdout"] > _SAMPLE_BYTES,
            "stderr_truncated": self.counts["stderr"] > _SAMPLE_BYTES,
        }


def capture_fixed(args: Sequence[str], *, timeout: float) -> str:
    """Capture a source-defined fixed command with finite pipes and private errors.

    Args:
        args: Trusted source argv, never a request-supplied executable or command.
        timeout: Positive absolute seconds, at most120, including settlement.

    Returns:
        Complete UTF-8 stdout up to4MiB. Oversize output refuses.

    Raises:
        ManagedServiceError: Original error, status and bounded output remain in
            private facts, separately from a possible settlement error.
    """
    capture = _FixedCapture(args, timeout)
    primary: OSError | ValueError | subprocess.SubprocessError | None = None
    secondary: OSError | ValueError | subprocess.SubprocessError | None = None
    output = ""
    try:
        output = capture.run()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        primary = error
    finally:
        try:
            capture.settle()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            secondary = error
    cause = primary if primary is not None else secondary
    if cause is not None:
        failure = _failure(cause)
        failure.facts.update(capture.facts())
        if primary is not None and secondary is not None:
            failure.facts["cleanup"] = _failure(secondary).facts
        raise failure from cause
    return output


def _require(condition: bool, reason: str) -> None:  # noqa: FBT001  # Internal policy assertion, not a public mode switch.
    if not condition:
        raise ValueError(reason)


def _metadata(path: Path, *, directory: bool = False) -> dict[str, Json]:
    """Check both a symlink's ancestry and its actual target's ancestry."""
    resolved = path.resolve(strict=True)
    for candidate in dict.fromkeys((path, *path.parents, resolved, *resolved.parents)):
        info = candidate.lstat()
        _require(info.st_uid == 0, "Non-root service path owner")
        _require(
            stat.S_ISLNK(info.st_mode) or not info.st_mode & 0o022,
            "Writable service path",
        )
    info = resolved.stat()
    _require(
        stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode),
        "Unexpected service path kind",
    )
    result: dict[str, Json] = {
        "path": str(path),
        "resolved": str(resolved),
        "device": info.st_dev,
        "inode": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
    }
    if not directory:
        result.update(
            size=info.st_size, mtime_ns=info.st_mtime_ns, ctime_ns=info.st_ctime_ns
        )
    entry = path.lstat()
    if stat.S_ISLNK(entry.st_mode):
        result["symlink"] = {
            "device": entry.st_dev,
            "inode": entry.st_ino,
            "uid": entry.st_uid,
            "gid": entry.st_gid,
            "mode": stat.S_IMODE(entry.st_mode),
            "mtime_ns": entry.st_mtime_ns,
            "ctime_ns": entry.st_ctime_ns,
        }
    return result


def _show() -> dict[str, str]:
    output = capture_fixed(
        [
            "systemctl",
            "show",
            "wolf.service",
            "--no-pager",
            "--property=" + ",".join(_PROPERTIES),
        ],
        timeout=10,
    )
    values: dict[str, str] = {}
    for line in output.splitlines():
        key, separator, value = line.partition("=")
        _require(
            bool(separator) and key in _PROPERTIES and key not in values,
            "Invalid service properties",
        )
        values[key] = value
    _require(set(values) == set(_PROPERTIES), "Incomplete service properties")
    return values


def _wrapper(exec_start: str) -> str:
    match = re.fullmatch(
        r"\{ path=(\S+) ; argv\[\]=(\S+) ; ignore_errors=no ; "
        r"start_time=\[[^\]\n]*\] ; stop_time=\[[^\]\n]*\] ; "
        r"pid=[0-9]+ ; code=[^;{}\n]* ; status=[^;{}\n]* \}",
        exec_start,
    )
    if match is None:
        message = "Unknown service ExecStart"
        raise ValueError(message)
    path, argv = match.groups()
    _require(
        path == argv and _RUNNER.fullmatch(path) is not None, "Unknown service wrapper"
    )
    return path


def _start(process: Path, pid: int) -> int:
    raw = (process / "stat").read_text(encoding="utf-8")
    prefix, separator, tail = raw.rpartition(") ")
    _require(bool(separator) and prefix.startswith(f"{pid} ("), "Invalid process stat")
    fields = tail.split()
    _require(
        len(fields) >= _PROC_FIELDS and fields[0] not in {"Z", "X", "x", "T", "t"},
        "Inactive service process",
    )
    return int(fields[19])


def _uids(process: Path) -> list[int]:
    rows = [
        line.split()[1:]
        for line in (process / "status").read_text(encoding="utf-8").splitlines()
        if line.startswith("Uid:")
    ]
    _require(
        len(rows) == 1 and rows[0] == ["0", "0", "0", "0"],
        "Non-root service process",
    )
    _require(process.stat().st_uid == 0, "Non-root proc owner")
    return [int(value) for value in rows[0]]


def _cmdline(process: Path) -> list[str]:
    raw = (process / "cmdline").read_bytes()
    _require(raw.endswith(b"\0"), "Invalid service cmdline")
    return [value.decode("utf-8") for value in raw[:-1].split(b"\0")]


def _snapshot(root: Path) -> dict[str, Json]:
    service = _show()
    for key, expected in {
        "Id": "wolf.service",
        "LoadState": "loaded",
        "ActiveState": "active",
        "SubState": "running",
        "DropInPaths": "",
        "DynamicUser": "no",
        "NeedDaemonReload": "no",
        "RootDirectory": "",
        "RootImage": "",
    }.items():
        _require(service[key] == expected, "Unknown managed service contract")
    _require(
        service["User"] in {"", "root", "0"} and service["Group"] in {"", "root", "0"},
        "Non-root service credentials",
    )
    _require(
        root.is_absolute()
        and service["WorkingDirectory"] == str(root.resolve(strict=True)),
        "Unknown service work directory",
    )
    unit = _metadata(_UNIT_PATH)
    _require(Path(service["FragmentPath"]).is_absolute(), "Invalid unit fragment")
    _require(
        Path(service["FragmentPath"]).resolve(strict=True)
        == _UNIT_PATH.resolve(strict=True),
        "Unknown unit fragment",
    )
    root_metadata = _metadata(root, directory=True)
    wrapper = _wrapper(service["ExecStart"])
    wrapper_path = Path(wrapper)
    wrapper_metadata = _metadata(wrapper_path)
    _require(
        bool(wrapper_path.stat().st_mode & 0o111), "Non-executable service wrapper"
    )
    with wrapper_path.open("rb") as stream:
        first_line = stream.readline(4096)
    interpreter: str | None = None
    interpreter_metadata: Json = None
    if first_line.startswith(b"#!"):
        words = shlex.split(first_line[2:].decode("utf-8").strip())
        _require(
            len(words) == 1 and Path(words[0]).is_absolute(),
            "Unknown wrapper interpreter",
        )
        interpreter = words[0]
        interpreter_metadata = _metadata(Path(interpreter))
    pid = int(service["MainPID"])
    _require(pid > 1, "Missing service MainPID")
    process = _PROC_ROOT / str(pid)
    start = _start(process, pid)
    uids = _uids(process)
    cmdline = _cmdline(process)
    executable = (process / "exe").resolve(strict=True)
    allowed_executables = {wrapper_path.resolve(strict=True)}
    allowed_argv = [[wrapper]]
    if interpreter is not None:
        allowed_executables.add(Path(interpreter).resolve(strict=True))
        allowed_argv.append([interpreter, wrapper])
    _require(
        cmdline in allowed_argv and executable in allowed_executables,
        "Service process is not the exact wrapper",
    )
    if len(cmdline) == _INTERPRETED_ARGC:
        _require(
            executable == Path(cmdline[0]).resolve(strict=True),
            "Interpreter executable mismatch",
        )
    _require(
        (process / "cwd").resolve(strict=True) == root.resolve(strict=True),
        "Service process work directory mismatch",
    )
    executable_metadata = _metadata(executable)
    _require(
        _start(process, pid) == start
        and _uids(process) == uids
        and _cmdline(process) == cmdline
        and (process / "exe").resolve(strict=True) == executable
        and (process / "cwd").resolve(strict=True) == root.resolve(strict=True)
        and _metadata(executable) == executable_metadata
        and _metadata(_UNIT_PATH) == unit
        and _metadata(wrapper_path) == wrapper_metadata
        and _metadata(root, directory=True) == root_metadata
        and (
            interpreter is None or _metadata(Path(interpreter)) == interpreter_metadata
        )
        and _show() == service,
        "Service changed during observation",
    )
    contract: dict[str, Json] = {
        "service": "wolf.service",
        "unit": unit,
        "wrapper": wrapper_metadata,
        "interpreter": interpreter_metadata,
        "workdir": root_metadata,
        "user": service["User"],
        "group": service["Group"],
    }
    process_identity: dict[str, Json] = {
        "pid": pid,
        "start": start,
        "uids": list(uids),
        "cmdline": list(cmdline),
        "executable": executable_metadata,
    }
    return {"contract": contract, "process": process_identity}


def managed_wolf_snapshot(*, root: Path = Path("/etc/wolf")) -> dict[str, Json]:
    """Observe the fixed installed unit and its actual root-owned wrapper process.

    Args:
        root: Trusted source/test work-directory parameter, never request data.

    Returns:
        Stable service contract and separately comparable PID/start/UID/argv identity.

    Raises:
        ManagedServiceError: Unknown, changed or unreadable unit/process identity.
    """
    try:
        return _snapshot(root)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise _failure(error) from error


def restart_managed_wolf(
    expected: dict[str, Json], *, root: Path = Path("/etc/wolf")
) -> dict[str, Json]:
    """Recompare an exact fresh snapshot, restart once, and reobserve its contract.

    Args:
        expected: Entire snapshot authorized before the configuration transaction.
        root: Trusted source/test work-directory parameter, never request data.

    Returns:
        Independently observed active replacement process with the same contract.

    Raises:
        ManagedServiceError: Changed identity, restart failure or changed contract.
            No rollback, alternative restart or retry is attempted.
    """
    try:
        _require(
            managed_wolf_snapshot(root=root) == expected,
            "Service changed before restart",
        )
        capture_fixed(["systemctl", "restart", "wolf.service"], timeout=120)
        observed = managed_wolf_snapshot(root=root)
        _require(
            observed["contract"] == expected.get("contract"),
            "Service contract changed after restart",
        )
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise _failure(error) from error
    return observed
