"""Bounded stock-emulator exit assertions shared by packaged native cases."""

import math
import os
import re
import select
import stat
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from threading import Event, Lock, Thread
from typing import TYPE_CHECKING, Protocol

from .selection import LEGACY_SELECTION, ImageSelection
from .stock_contract import StockContract

if TYPE_CHECKING:
    from _thread import LockType

_LOGGING_BYTE_LIMIT = 8192
_LOGGING_LINE_LIMIT = 128
_LOGGING_MINIMUM_LINES = 4
_LOGGING_FRAME_LIMIT = 8
_MAX_ERRNO = 4095
_NORMAL_RECORD_COUNT = 2
_SIGNAL_RECORD_COUNT = 3
_PRIVATE_BYTE_LIMIT = 8 * 1024 * 1024
_SNAPSHOT_BYTE_LIMIT = 65536
_MRBOOM_HOOK_SECONDS = 4.0
_CONTEXT_FIELDS = 2

# The inspected stock launcher logs its child's signal before normalizing the
# negative subprocess status to zero. No strace, ptrace or stock rewrite is used.

# Exact frame identities from the hash-checked public stock files. Unknown
# paths/functions/lines are never copied, including same-basename lookalikes.
_STDLIB_LOGGING = b"/usr/lib/python3.12/logging/__init__.py"
_STOCK_LOGGER = b"/usr/lib/python3.12/site-packages/configgen/utils/logger.py"
_STOCK_LAUNCHER = b"/usr/lib/python3.12/site-packages/configgen/emulatorlauncher.py"
_LOGGING_FRAMES = {
    (_STDLIB_LOGGING, b"emit", 1160): "stdlib-stream-emit",
    (_STDLIB_LOGGING, b"emit", 1163): "stdlib-stream-emit",
    (_STDLIB_LOGGING, b"emit", 1164): "stdlib-stream-emit",
    (_STDLIB_LOGGING, b"format", 999): "stdlib-handler-format",
    (_STDLIB_LOGGING, b"format", 703): "stdlib-message-format",
    (_STDLIB_LOGGING, b"getMessage", 392): "stdlib-message-interpolation",
    (_STDLIB_LOGGING, b"flush", 1144): "stdlib-stream-flush",
    (_STOCK_LOGGER, b"emit", 17): "stock-handler-emit",
    (_STOCK_LOGGER, b"flush", 27): "stock-handler-flush",
    (_STOCK_LOGGER, b"write", 47): "stock-stream-write",
    (_STOCK_LOGGER, b"flush", 57): "stock-stream-flush",
    (_STOCK_LAUNCHER, b"runCommand", 595): "stock-emulator-stdout-log",
    (_STOCK_LAUNCHER, b"runCommand", 596): "stock-emulator-stderr-log",
    (_STOCK_LAUNCHER, b"launch", 683): "stock-signal-log",
    (_STOCK_LAUNCHER, b"launch", 686): "stock-final-log",
}
_LOGGING_EXCEPTIONS = {
    name.encode("ascii"): name
    for name in (
        "TypeError",
        "ValueError",
        "KeyError",
        "IndexError",
        "AttributeError",
        "UnicodeEncodeError",
        "UnicodeDecodeError",
        "UnicodeTranslateError",
        "OSError",
        "BrokenPipeError",
        "BlockingIOError",
        "PermissionError",
        "FileNotFoundError",
        "IsADirectoryError",
        "NotADirectoryError",
        "InterruptedError",
        "TimeoutError",
        "RuntimeError",
        "RecursionError",
    )
}
_OS_EXCEPTIONS = {
    "OSError",
    "BrokenPipeError",
    "BlockingIOError",
    "PermissionError",
    "FileNotFoundError",
    "IsADirectoryError",
    "NotADirectoryError",
    "InterruptedError",
    "TimeoutError",
}


@dataclass(frozen=True)
class LoggingErrorAttribution:
    """Describe only the first bounded logging envelope, never its private text.

    Frame roles are exact public-stock locations, not verified runtime stack
    provenance. This diagnostic cannot establish emulator death or natural exit.
    Additional errors are indicated, not parsed into an unbounded report.
    """

    status: str = "unknown"
    exception: str = "unknown"
    condition: str = "unknown"
    errno: int | None = None
    frames: tuple[tuple[str, int], ...] = ()
    unknown_frames: bool = False
    additional_markers: bool = False


def _logging_error(output: bytes) -> LoggingErrorAttribution:
    """Reduce one private error to allowlisted categories within 8 KiB/128 lines."""
    marker = b"--- Logging error ---"
    start = output.index(marker)
    end = output.find(marker, start + len(marker))
    additional = end != -1
    if end == -1:
        end = len(output)
    block = output[start : min(end, start + _LOGGING_BYTE_LIMIT + 1)]
    # Stop before Message/Arguments, even when either contains fake traceback.
    message_marker = b"\nMessage: "
    message = block.find(message_marker)
    if message != -1 and message + len(message_marker) <= _LOGGING_BYTE_LIMIT:
        block = block[:message]
    if len(block) > _LOGGING_BYTE_LIMIT:
        return LoggingErrorAttribution(
            status="truncated", additional_markers=additional
        )
    lines = block.splitlines()
    if len(lines) > _LOGGING_LINE_LIMIT:
        return LoggingErrorAttribution(
            status="truncated", additional_markers=additional
        )
    if (
        (start > 0 and output[start - 1 : start] != b"\n")
        or len(lines) < _LOGGING_MINIMUM_LINES
        or lines[0] != marker
        or lines[1] != b"Traceback (most recent call last):"
        or b"Call stack:" not in lines
        or message == -1
    ):
        return LoggingErrorAttribution(additional_markers=additional)
    return _attribute_logging_lines(lines, additional=additional)


def _logging_exception(line: bytes) -> tuple[str, str, int | None]:
    """Discard exception text after matching fixed public error categories."""
    name, separator, detail = line.partition(b": ")
    exception = _LOGGING_EXCEPTIONS.get(name, "unknown") if separator else "unknown"
    condition = "unknown"
    number = None
    if exception == "ValueError" and detail == b"I/O operation on closed file.":
        condition = "closed-stream"
    elif exception == "TypeError" and detail in (
        b"not all arguments converted during string formatting",
        b"not enough arguments for format string",
        b"format requires a mapping",
    ):
        condition = "format-arguments"
    elif exception in (
        "UnicodeEncodeError",
        "UnicodeDecodeError",
        "UnicodeTranslateError",
    ):
        condition = "encoding-error"
    elif exception in _OS_EXCEPTIONS:
        match = re.match(rb"\[Errno ([0-9]{1,4})\](?: |$)", detail)
        if match is not None and 1 <= int(match[1]) <= _MAX_ERRNO:
            condition = "os-error"
            number = int(match[1])
    return exception, condition, number


def _attribute_logging_lines(
    lines: list[bytes], *, additional: bool
) -> LoggingErrorAttribution:
    """Map bounded traceback locations without retaining private source text."""
    stack = lines.index(b"Call stack:")
    exception, condition, number = _logging_exception(lines[stack - 1])
    frames: list[tuple[str, int]] = []
    unknown_frames = False
    for line in lines[2:]:
        if not line.startswith(b'  File "'):
            continue
        match = re.fullmatch(
            rb'  File "([^"\r\n]+)", line ([0-9]{1,4}), in ([A-Za-z_][A-Za-z0-9_]*)',
            line,
        )
        role = None
        frame_line = 0
        if match is not None:
            frame_line = int(match[2])
            role = _LOGGING_FRAMES.get((match[1], match[3], frame_line))
        if role is None:
            unknown_frames = True
        elif len(frames) < _LOGGING_FRAME_LIMIT:
            frames.append((role, frame_line))
        else:
            return LoggingErrorAttribution(
                status="truncated", additional_markers=additional
            )
    return LoggingErrorAttribution(
        status="recognized" if exception != "unknown" else "unknown",
        exception=exception,
        condition=condition,
        errno=number,
        frames=tuple(frames),
        unknown_frames=unknown_frames,
        additional_markers=additional,
    )


@dataclass(frozen=True)
class TerminationClassification:
    """Retain a diagnostic stock-log classification or fixed rejection category.

    A reason describes a parser predicate, not the emulator's cause of death.
    No field contains launcher messages, paths or private exception text.
    """

    kind: str | None
    reason: str | None
    logging_error: LoggingErrorAttribution | None = None
    warnings: tuple[str, ...] = ()


# Exact stock43 call sites. These form the startup call graph, not a general
# traceback exception allowlist. The original bytes remain in private evidence.
_EVMAPY_CALLS = {
    "__main__:122:main": (
        "logger.info(\"%s %s initializing\", info['name'], info['version'])"
    ),
    "__main__:123:main": 'logger.info("running as user %s", "root")',
    "__main__:124:main": (
        "logger.info(\"using configuration directory %s\", info['config_dir'])"
    ),
    "__main__:125:main": "x = evmapy.multiplexer.Multiplexer()",
    "multiplexer:86:__init__": "self._controller = evmapy.controller.Controller(self)",
    "multiplexer:89:__init__": "target_keys = self._scan_devices()",
    "multiplexer:139:_log_device_count": (
        'self._logger.info("handling %d device(s)", len(self.devices))'
    ),
    "multiplexer:148:_scan_devices": 'self._logger.info("scanning devices...")',
    "multiplexer:153:_scan_devices": "target_keys_dev = self._add_device(dev_path)",
    "multiplexer:156:_scan_devices": "self._log_device_count()",
    "multiplexer:171:_add_device": "source = evmapy.source.Source(device)",
    "multiplexer:177:_add_device": "self._logger.error(str(exc))",
    "source:63:__init__": "self.load_config()",
    "source:92:load_config": "(self._config, self._raw_config) = evmapy.config.load(",
    "config:201:load": "config_input = read(path)",
    "config:208:load": "raise ConfigError(exc, path)",
    "config:209:load": 'logging.getLogger().info("%s: loaded %s", device.fn, path)',
    "config:223:read": "with open(path) as config_file:",
    "controller:76:send_request": (
        "client_socket.sendto(request_data, _get_control_socket_path())"
    ),
    "controller:129:__init__": "send_request({",
    "controller:136:__init__": 'self._logger.info("removing stale control socket")',
}
_EVMAPY_START = ("__main__:125:main", "multiplexer:89:__init__")
_EVMAPY_SCAN = (*_EVMAPY_START, "multiplexer:153:_scan_devices")
_EVMAPY_SOURCE = (
    "multiplexer:171:_add_device",
    "source:63:__init__",
    "source:92:load_config",
)
_EVMAPY_STACKS: dict[tuple[str, ...], bytes] = {
    ("__main__:122:main",): b"'%s %s initializing'",
    ("__main__:123:main",): b"'running as user %s'",
    ("__main__:124:main",): b"'using configuration directory %s'",
    (
        "__main__:125:main",
        "multiplexer:86:__init__",
        "controller:136:__init__",
    ): b"'removing stale control socket'",
    (*_EVMAPY_START, "multiplexer:148:_scan_devices"): b"'scanning devices...'",
    (
        *_EVMAPY_START,
        "multiplexer:156:_scan_devices",
        "multiplexer:139:_log_device_count",
    ): b"'handling %d device(s)'",
    (*_EVMAPY_SCAN, *_EVMAPY_SOURCE, "config:209:load"): b"'%s: loaded %s'",
}
_EXCEPTION_CHAIN = (
    b"\nDuring handling of the above exception, another exception occurred:\n\n"
)
_SYSLOG_ERROR = (
    b"Traceback (most recent call last):\n"
    b'  File "/usr/lib/python3.12/logging/handlers.py", line 1004, in emit\n'
    b"    self.socket.send(msg)\n"
    b"OSError: [Errno 9] Bad file descriptor\n"
    + _EXCEPTION_CHAIN
    + b"Traceback (most recent call last):\n"
    b'  File "/usr/lib/python3.12/logging/handlers.py", '
    b"line 872, in _connect_unixsocket\n"
    b"    self.socket.connect(address)\n"
    b"FileNotFoundError: [Errno 2] No such file or directory\n"
    + _EXCEPTION_CHAIN
    + b"Traceback (most recent call last):\n"
    b'  File "/usr/lib/python3.12/logging/handlers.py", line 1007, in emit\n'
    b"    self._connect_unixsocket(self.address)\n"
    b'  File "/usr/lib/python3.12/logging/handlers.py", '
    b"line 883, in _connect_unixsocket\n"
    b"    self.socket.connect(address)\n"
    b"FileNotFoundError: [Errno 2] No such file or directory\n"
)


def _evmapy_frames(lines: list[bytes]) -> tuple[str, ...] | None:
    """Validate exact source-pinned frames and statements, including caret rows."""
    frames: list[str] = []
    index = 0
    while index < len(lines):
        match = re.fullmatch(
            rb'  File "/usr/lib/python3.12/site-packages/evmapy/([a-z_]+)\.py", '
            rb"line ([0-9]+), in ([A-Za-z_]+)",
            lines[index],
        )
        if match is None or index + 1 >= len(lines):
            return None
        key = b":".join(match.groups()).decode("ascii")
        statement = _EVMAPY_CALLS.get(key)
        if statement is None or lines[index + 1] != b"    " + statement.encode():
            return None
        frames.append(key)
        index += 2
        if index < len(lines) and re.fullmatch(rb" +[~^]+", lines[index]):
            index += 1
    return tuple(frames)


def _evmapy_context(prefix: bytes, stack: tuple[str, ...], event: str | None) -> bool:
    """Recognize only source-caught stale-control and SAME final-config contexts."""
    if not prefix:
        return stack[-1] not in (
            "controller:136:__init__",
            "multiplexer:177:_add_device",
        )
    parts = prefix.split(_EXCEPTION_CHAIN)
    if parts[-1] != b"":
        return False
    traces: list[tuple[tuple[str, ...] | None, bytes]] = []
    for part in parts[:-1]:
        lines = part.splitlines()
        if not lines or lines[0] != b"Traceback (most recent call last):":
            return False
        traces.append((_evmapy_frames(lines[1:-1]), lines[-1]))
    if stack[-1] == "controller:136:__init__":
        return traces == [
            (
                ("controller:129:__init__", "controller:76:send_request"),
                b"FileNotFoundError: [Errno 2] No such file or directory",
            )
        ]
    if (
        stack != (*_EVMAPY_SCAN, "multiplexer:177:_add_device")
        or event is None
        or re.fullmatch(r"event[0-9]+", event) is None
    ):
        return False
    path = b"/var/run/evmapy/" + event.encode("ascii") + b".json"
    detail = b"[Errno 2] No such file or directory: '" + path + b"'"
    return traces == [
        (("config:201:load", "config:223:read"), b"FileNotFoundError: " + detail),
        (
            (*_EVMAPY_SOURCE, "config:208:load"),
            b"evmapy.config.ConfigError: " + path + b": " + detail,
        ),
    ]


def _handled_evmapy_output(output: bytes, event: str | None) -> bytes | None:
    """Remove only complete handled stock blocks from the classification view."""
    lines = output.splitlines(keepends=True)
    retained: list[bytes] = []
    index = 0
    while index < len(lines):
        if lines[index] != b"--- Logging error ---\n":
            retained.append(lines[index])
            index += 1
            continue
        end = index + 1
        while end < len(lines) and not lines[end].startswith(b"Arguments: "):
            end += 1
        block = b"".join(lines[index + 1 : end + 1])
        if (
            end == len(lines)
            or len(block) > _LOGGING_BYTE_LIMIT
            or end - index > _LOGGING_LINE_LIMIT
        ):
            return None
        body, separator, callstack = block.partition(b"Call stack:\n")
        if not separator or not body.endswith(_SYSLOG_ERROR):
            return None
        prefix = body[: -len(_SYSLOG_ERROR)]
        stack_lines = callstack.splitlines()
        if stack_lines[:2] != [
            b'  File "/usr/bin/evmapy", line 8, in <module>',
            b"    sys.exit(main())",
        ] or not stack_lines[-2].startswith(b"Message: "):
            return None
        stack = _evmapy_frames(stack_lines[2:-2])
        if not stack or not _evmapy_context(prefix, stack, event):
            return None
        message = _EVMAPY_STACKS.get(stack)
        if (
            stack == (*_EVMAPY_SCAN, "multiplexer:177:_add_device")
            and event is not None
        ):
            path = b"/var/run/evmapy/" + event.encode("ascii") + b".json"
            message = (
                b'"'
                + path
                + b": [Errno 2] No such file or directory: '"
                + path
                + b"'\""
            )
        if message is None or stack_lines[-2] != b"Message: " + message:
            return None
        index = end + 1
    return b"".join(retained)


def stock_termination(
    output: bytes,
    selection: ImageSelection = LEGACY_SELECTION,
    *,
    legacy_final_event: str | None = None,
) -> TerminationClassification:
    """Classify bounded private stock output for diagnostics, never acceptance.

    The caller binds the stream to the pinned launcher's child and the preserved
    stock payload in its selected image. Missing, truncated, exceptional or
    ambiguous records leave the mechanism unknown without vetoing independently
    observed shortcut exit.
    Raw output can contain private configuration and is never exported.

    Args:
        output: Complete private bytes from the selected preserved stock launcher.
        selection: Verified stock release selecting the inspected logging format.
        legacy_final_event: Exact pinned stock43 final event basename, if observed.

    Returns:
        An exited/signaled classification, or no kind with the first fixed
        rejection category. Only complete bounded private bytes may be supplied.
    """
    if not output.endswith(b"\n"):
        return TerminationClassification(None, "unterminated-output")
    warning: LoggingErrorAttribution | None = None
    warnings: tuple[str, ...] = ()
    if b"--- Logging error ---" in output:
        warning = _logging_error(output)
        reduced = (
            _handled_evmapy_output(output, legacy_final_event)
            if selection == LEGACY_SELECTION
            else None
        )
        if reduced is None or b"--- Logging error ---" in reduced:
            return TerminationClassification(None, "logging-error", warning)
        output = reduced
        warnings = ("handled-stock-evmapy-syslog-unavailable",)
    if selection.release == "44":
        return _v44_termination(output.splitlines())
    lines = output.splitlines()
    records, reason = _launch_records(lines)
    if reason is not None:
        return TerminationClassification(None, reason)
    decision = _classify_launch_records(records, lines)
    return TerminationClassification(decision.kind, decision.reason, warning, warnings)


def _v44_termination(lines: list[bytes]) -> TerminationClassification:
    """Reduce the inspected44 namespace/format without using legacy envelopes."""
    records: list[tuple[bytes, bytes]] = []
    for line in lines:
        match = re.fullmatch(
            rb"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] "
            rb"\[([A-Z]+) *\] \(batocera_launch\.launch:launch:[0-9]+\): (.*)",
            line,
        )
        if match:
            level, message = match.groups()
            if level == b"DEBUG" and message.startswith(b"Arguments: "):
                continue
            records.append((level, message))
        elif b"batocera_launch.launch:launch" in line or any(
            marker in line
            for marker in (
                b"Emulator terminated by signal",
                b"batocera-launch exception",
                b"Traceback (most recent call last):",
            )
        ):
            return TerminationClassification(None, "malformed-launcher-record")
    if (
        len(records) not in (_NORMAL_RECORD_COUNT, _SIGNAL_RECORD_COUNT)
        or records[0][0] != b"INFO"
        or not records[0][1].startswith(b"Batocera version: ")
        or records[-1] != (b"DEBUG", b"Exiting batocera-launch with status 0")
        or not lines[-1].endswith(b"): Exiting batocera-launch with status 0")
    ):
        return TerminationClassification(None, "invalid-launch-envelope")
    if len(records) == _NORMAL_RECORD_COUNT:
        return TerminationClassification("exited", None)
    if records[1][0] == b"DEBUG" and re.fullmatch(
        rb"Emulator terminated by signal \([^\r\n]+\)", records[1][1]
    ):
        return TerminationClassification("signaled", None)
    return TerminationClassification(None, "unrecognized-launch-record")


def _launch_records(
    lines: list[bytes],
) -> tuple[list[tuple[bytes, bytes]], str | None]:
    """Collect scoped launcher records while rejecting damaged or stray markers."""
    records: list[tuple[bytes, bytes]] = []
    for line in lines:
        match = re.fullmatch(
            rb"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3} "
            rb"([A-Z]+) \(emulatorlauncher.py:[0-9]+\):([A-Za-z_][A-Za-z0-9_]*) (.*)",
            line,
        )
        if match is not None and match[2] == b"launch":
            records.append((match[1], match[3]))
        elif match is None and b"emulatorlauncher.py" in line:
            # Emulator stdout/stderr may prefix or damage a launcher record.
            return records, "malformed-launcher-record"
        elif any(
            marker in line
            for marker in (
                b"Emulator terminated by signal",
                b"configgen exception",
                b"Traceback (most recent call last):",
            )
        ):
            return records, "unscoped-termination-marker"
    return records, None


def _launch_record_rejection(
    records: list[tuple[bytes, bytes]], lines: list[bytes]
) -> str | None:
    """Check bounded launch envelope ordering before indexing its middle record."""
    if len(records) not in (_NORMAL_RECORD_COUNT, _SIGNAL_RECORD_COUNT):
        return "launch-record-count"
    if records[0][0] != b"INFO" or not records[0][1].startswith(b"Batocera version: "):
        return "invalid-version-record"
    if records[-1] != (b"DEBUG", b"Exiting configgen with status 0"):
        return "invalid-final-record"
    if not lines[-1].endswith(b"):launch Exiting configgen with status 0"):
        return "trailing-output"
    return None


def _classify_launch_records(
    records: list[tuple[bytes, bytes]], lines: list[bytes]
) -> TerminationClassification:
    """Classify a validated stock envelope without treating it as exit proof."""
    reason = _launch_record_rejection(records, lines)
    if reason is not None:
        return TerminationClassification(None, reason)
    if len(records) == _NORMAL_RECORD_COUNT:
        return TerminationClassification("exited", None)
    if records[1][0] == b"DEBUG" and re.fullmatch(
        rb"Emulator terminated by signal \([^\r\n]+\)", records[1][1]
    ):
        return TerminationClassification("signaled", None)
    if b"configgen exception" in records[1][1]:
        return TerminationClassification(None, "exception-record")
    return TerminationClassification(None, "unrecognized-launch-record")


class OutputPipe(Protocol):
    """Owned output pipe operations required by the private consumer."""

    def fileno(self) -> int:
        """Return the descriptor owned by this pipe."""
        ...

    def close(self) -> None:
        """Close the owned descriptor."""
        ...


class PrivateOutput:
    """Drain an owned child's pipe while retaining at most 8 MiB in memory.

    Excess middle bytes are discarded while a bounded tail stays available.
    Oversize, read failure and cancellation invalidate classification.
    The original bounded window remains available until close. Complete reads
    require EOF; snapshots distinguish incomplete streams explicitly.
    The caller owns process deadlines and must close this sink during cleanup.
    Raw bytes must stay private. Explicitly admitted owner-only retention belongs
    in separate diagnostic files, never public observation summaries.
    """

    def __init__(self, stream: OutputPipe) -> None:
        """Take ownership of the pipe and start its bounded background reader.

        Args:
            stream: Child output pipe whose ownership transfers to this sink.
        """
        self._stream: OutputPipe = stream
        self._buffer: bytearray = bytearray()
        self._tail: bytearray = bytearray()
        self._observed_bytes: int = 0
        self.started_monotonic: float = time.monotonic()
        self._overflow: bool = False
        self._eof: bool = False
        self._failed: bool = False
        self._failure: dict[str, object] | None = None
        self._lock: LockType = Lock()
        self._stop: Event = Event()
        self._thread: Thread = Thread(target=self._drain, daemon=True)
        try:
            self._thread.start()
        except BaseException:
            self._stream.close()
            raise

    @classmethod
    def open_pipe(cls) -> tuple["PrivateOutput", int]:
        """Start the sole reader before handing the writer to an owned child.

        The caller closes its writer immediately after spawn, including when
        spawn fails. No parent copy may keep the child's EOF open.
        """
        reader, writer = os.pipe()
        stream = os.fdopen(reader, "rb", buffering=0)
        try:
            return cls(stream), writer
        except BaseException:
            stream.close()
            os.close(writer)
            raise

    def pipe_reader_identity(self) -> tuple[int, int]:
        """Identify the owned reader without duplicating it or consuming bytes."""
        descriptor = self._stream.fileno()
        metadata = os.fstat(descriptor)
        if not stat.S_ISFIFO(metadata.st_mode):
            message = "Private output reader is not a pipe"
            raise ValueError(message)
        return descriptor, metadata.st_ino

    @property
    def retained_bytes(self) -> int:
        """Return retained size without copying or disclosing private bytes."""
        with self._lock:
            return len(self._buffer) + len(self._tail)

    def observation(self) -> dict[str, object]:
        """Expose bounded consumer state, never raw bytes or termination proof."""
        with self._lock:
            return self._observation()

    def _observation(self) -> dict[str, object]:
        """Capture consumer metadata while the caller holds the buffer lock."""
        return {
            "retained_bytes": len(self._buffer) + len(self._tail),
            "observed_bytes": self._observed_bytes,
            "reader_started_monotonic": self.started_monotonic,
            "overflow": self._overflow,
            "eof": self._eof,
            "read_failed": self._failed,
            "cancelled": self._stop.is_set(),
            "draining": self._thread.is_alive(),
        }

    def snapshot_available(self) -> tuple[bytes | None, dict[str, object]]:
        """Copy the latest available 64 KiB without waiting for the reader.

        Returns:
            Detached private bytes and metadata captured under the same lock.
            A clipped first physical line is discarded and clipping remains
            explicit even if this leaves a shorter window. Overflow, read
            failure or cancellation returns None with zero snapshot bytes.
            EOF is not required. Apart from explicitly admitted owner-only
            diagnostic retention, discard these bytes after reduction; never
            publish them or their content digest in public observations.
        """
        with self._lock:
            state = self._observation()
            start = max(0, len(self._buffer) - _SNAPSHOT_BYTE_LIMIT)
            truncated = start > 0
            available = not (self._overflow or self._failed or self._stop.is_set())
            output = None
            if available:
                if start and self._buffer[start - 1] != ord("\n"):
                    end = self._buffer.find(b"\n", start)
                    start = end + 1 if end != -1 else len(self._buffer)
                with memoryview(self._buffer) as view:
                    output = bytes(view[start:])
            state.update(
                available=available,
                snapshot_bytes=len(output) if output is not None else 0,
                truncated=truncated,
            )
            return output, state

    def snapshot_original(self) -> tuple[bytes, dict[str, object]]:
        """Retain original private bytes even when classification is unavailable."""
        with self._lock:
            half = _SNAPSHOT_BYTE_LIMIT // 2
            payload = (
                bytes(self._buffer[:half]) + bytes(self._tail)
                if self._overflow
                else bytes(self._buffer)
                if len(self._buffer) <= _SNAPSHOT_BYTE_LIMIT
                else bytes(self._buffer[:half]) + bytes(self._buffer[-half:])
            )
            state = self._observation()
            state.update(
                snapshot_bytes=len(payload),
                truncated=self._overflow or len(self._buffer) > len(payload),
                sample_scope="head-tail" if self._overflow else "observed-stream",
                omitted_bytes=self._observed_bytes - len(payload),
                original_total_unknown=self._overflow or not self._eof,
                original_failure=self._failure,
            )
            return payload, state

    def _drain(self) -> None:
        """Drain readable chunks, recording failure without exposing output."""
        try:
            descriptor = self._stream.fileno()
            while not self._stop.is_set():
                if not select.select([descriptor], [], [], 0.05)[0]:
                    continue
                chunk = os.read(descriptor, _SNAPSHOT_BYTE_LIMIT)
                if not chunk:
                    with self._lock:
                        self._eof = True
                    return
                with self._lock:
                    self._observed_bytes += len(chunk)
                    remaining = (
                        0 if self._overflow else _PRIVATE_BYTE_LIMIT - len(self._buffer)
                    )
                    if len(chunk) > remaining and not self._overflow:
                        half = _SNAPSHOT_BYTE_LIMIT // 2
                        self._tail.extend(self._buffer[-half:])
                        del self._buffer[-half:]
                        self._overflow = True
                    if self._overflow:
                        self._tail.extend(chunk)
                        del self._tail[: -(_SNAPSHOT_BYTE_LIMIT // 2)]
                    if remaining and not self._overflow:
                        self._buffer.extend(chunk[:remaining])
        except (OSError, ValueError) as error:
            with self._lock:
                self._failed = True
                self._failure = {
                    "operation": "read-owned-child-output",
                    "class": type(error).__name__,
                    "message": str(error)[:8192],
                    "errno": error.errno if isinstance(error, OSError) else None,
                }

    def read_complete(self, *, timeout: float) -> bytes | None:
        """Return complete bounded bytes only after EOF within finite seconds.

        Args:
            timeout: Positive finite seconds to wait for the reader.

        Returns:
            Private bytes, or None if completion or bounded retention failed.

        Raises:
            ValueError: If timeout is not positive and finite.
        """
        if not math.isfinite(timeout) or timeout <= 0:
            message = "Private output completion requires a finite timeout"
            raise ValueError(message)
        self._thread.join(timeout=timeout)
        with self._lock:
            if (
                self._thread.is_alive()
                or not self._eof
                or self._overflow
                or self._failed
                or self._stop.is_set()
            ):
                return None
            return bytes(self._buffer)

    def close(self) -> None:
        """Cancel draining and close the owned pipe within one second.

        Raises:
            RuntimeError: If the reader does not stop within the deadline.
        """
        with self._lock:
            self._stop.set()
        self._thread.join(timeout=1)
        if self._thread.is_alive():
            message = "Private output consumer did not stop"
            raise RuntimeError(message)
        try:
            self._stream.close()
        finally:
            with self._lock:
                self._buffer.clear()
                self._tail.clear()


class TransitionError(RuntimeError):
    """A stock launch, native chord or pinned-process exit observation failed."""


class BlankCheckpointError(TransitionError):
    """The owned display capture succeeded but did not contain rendered output."""

    def __init__(self) -> None:
        """Report the rejected frame without including private capture details."""
        super().__init__("Emulator output became blank at exit barrier")


@dataclass(frozen=True)
class ProcessIdentity:
    """A process identity pinned by a live pidfd, not a numeric PID alone."""

    pid: int
    start: int


@dataclass(frozen=True)
class Observation:
    """Independent runtime observations at a single monotonic instant."""

    emulator: ProcessIdentity | None
    alive: bool
    launcher_code: int | None
    active_pid: int | None
    core_loaded: bool
    rendered_content: bool
    transport_ready: bool = False
    forced_teardown: bool = False
    emulator_termination: str | None = None
    backend_display: dict[str, object] | None = None
    emulator_pinned_at: float | None = None


class Runtime(Protocol):
    """Borrowed native operations; no final-key or exit-command operation exists."""

    def observe(self) -> Observation:
        """Observe actual processes, display, core and stock readiness."""
        ...

    def checkpoint(self, name: str) -> dict[str, object]:
        """Capture the authenticated owned display, or raise."""
        ...

    def guide_start(self) -> bool:
        """Press/release owned native controls; return whether both completed."""
        ...

    def permission(self) -> None:
        """Require the coordinator's current inspection/discovery lease."""
        ...


class Clock(Protocol):
    """Inject monotonic seconds and bounded observation intervals."""

    def now(self) -> float:
        """Return monotonic seconds."""
        ...

    def sleep(self, seconds: float) -> None:
        """Wait for the requested bounded interval in seconds."""
        ...


@dataclass(frozen=True)
class ExitBudgets:
    """Finite seconds for optional preparation, output and shortcut exit."""

    startup: float = 40
    before_chord: float = 2
    exit: float = 15
    poll: float = 0.05
    preparation: float | None = None

    def __post_init__(self) -> None:
        """Reject budgets that cannot enforce positive finite deadlines.

        Raises:
            ValueError: If any interval is nonpositive or nonfinite.
        """
        if any(
            not math.isfinite(value) or value <= 0
            for value in (
                self.startup,
                self.before_chord,
                self.exit,
                self.poll,
            )
        ):
            message = "Exit deadlines must be positive finite seconds"
            raise ValueError(message)
        if self.preparation is not None and (
            not math.isfinite(self.preparation) or self.preparation <= 0
        ):
            message = "Emulator preparation deadline must be positive and finite"
            raise ValueError(message)


class EmulatorLifecycle:
    """Require live output, a native chord and observed same-process exit.

    Runtime owns and pins resources; this class never terminates a process.
    A caller must independently release input and clean up on every outcome.
    """

    def __init__(
        self,
        runtime: Runtime,
        clock: Clock,
        budgets: ExitBudgets,
        *,
        preparation_started: float | None = None,
        before_output: Callable[[float], None] | None = None,
    ) -> None:
        """Borrow runtime operations and a clock for the supplied exit budgets.

        Args:
            runtime: Pinned-process observations and owned native input operations.
            clock: Monotonic time and waiting operations.
            budgets: Positive finite transition limits, in seconds.
            preparation_started: Phase-entry monotonic time, before launch work.
            before_output: Required observations within this same startup deadline.
        """
        self.runtime: Runtime
        self.clock: Clock
        self.budgets: ExitBudgets
        self.runtime, self.clock, self.budgets = runtime, clock, budgets
        self.startup_timing: dict[str, float] | None = None
        self.preparation_started: float | None = preparation_started
        self.before_output = before_output
        self.exit_deadline: float | None = None

    def _startup_deadline(self) -> float:
        """Anchor optional preparation at phase entry, otherwise use normal startup."""
        clock, budgets = self.clock, self.budgets
        started = (
            clock.now()
            if self.preparation_started is None
            else self.preparation_started
        )
        if (
            not math.isfinite(started)
            or isinstance(started, bool)
            or started > clock.now()
            or (self.preparation_started is not None and budgets.preparation is None)
        ):
            message = "Invalid emulator preparation phase entry"
            raise TransitionError(message)
        deadline = started + (
            budgets.startup if budgets.preparation is None else budgets.preparation
        )
        if budgets.preparation is not None:
            self.startup_timing = {
                "preparation_started": started,
                "preparation_deadline": deadline,
            }
        return deadline

    def _check_startup_deadline(self, deadline: float) -> None:
        """Reject expired selected preparation/render work before another callback."""
        if self.startup_timing is not None and self.clock.now() >= deadline:
            message = "Emulator transition deadline expired"
            raise TransitionError(message)

    def _observe_startup_deadline(self, row: Observation, deadline: float) -> float:
        """Transition once at the original validated pin, never after first use."""
        timing = self.startup_timing
        if timing is None:
            return deadline
        if "emulator_pinned" in timing:
            if (
                row.emulator is None
                or row.emulator_pinned_at != timing["emulator_pinned"]
            ):
                message = "Original emulator pin disappeared or changed"
                raise TransitionError(message)
        elif row.emulator is not None:
            pinned_at = row.emulator_pinned_at
            if (
                pinned_at is None
                or isinstance(pinned_at, bool)
                or not math.isfinite(pinned_at)
                or not timing["preparation_started"] <= pinned_at < deadline
                or pinned_at > self.clock.now()
            ):
                message = "Original emulator pin missed preparation boundary"
                raise TransitionError(message)
            deadline = pinned_at + self.budgets.startup
            timing["emulator_pinned"] = pinned_at
            timing["render_deadline"] = deadline
        self._check_startup_deadline(deadline)
        return deadline

    @staticmethod
    def _pin_startup_observation(
        row: Observation, pinned: ProcessIdentity | None
    ) -> ProcessIdentity | None:
        """Retain the first emulator identity and refuse launcher or actor loss."""
        if row.forced_teardown or row.launcher_code is not None:
            message = "Launcher exited before native chord"
            raise TransitionError(message)
        if row.emulator is not None:
            if pinned is None:
                pinned = row.emulator
            if row.emulator != pinned or not row.alive:
                message = "Pinned emulator changed or died before chord"
                raise TransitionError(message)
        return pinned

    def _ready_output(self) -> Iterator[tuple[ProcessIdentity, float]]:
        """Yield continuously live output for the same pinned emulator."""
        runtime, clock, budgets = self.runtime, self.clock, self.budgets
        deadline = self._startup_deadline()
        if self.before_output is not None:
            self.before_output(deadline)
            if clock.now() >= deadline:
                message = "Emulator transition deadline expired"
                raise TransitionError(message)
        pinned: ProcessIdentity | None = None
        ready_since: float | None = None
        while True:
            runtime.permission()
            self._check_startup_deadline(deadline)
            row = runtime.observe()
            pinned = self._pin_startup_observation(row, pinned)
            deadline = self._observe_startup_deadline(row, deadline)
            output = (
                pinned is not None
                and row.alive
                and row.active_pid == pinned.pid
                and row.core_loaded
                and row.rendered_content
                and row.transport_ready
            )
            if output and pinned is not None:
                if ready_since is None:
                    ready_since = clock.now()
                if clock.now() - ready_since >= budgets.before_chord:
                    if self.startup_timing is not None:
                        self.startup_timing["output_ready"] = clock.now()
                    yield pinned, deadline
                    ready_since = None
            else:
                ready_since = None
            self.pause(deadline)

    def _capture_live_output(
        self, pinned: ProcessIdentity, *, name: str = "emulator-before-exit"
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Capture then recheck the same live emulator at the input boundary."""
        runtime = self.runtime
        before = runtime.checkpoint(name)
        # Capture may block or race an exit. Re-observe at the injection boundary.
        row = runtime.observe()
        if (
            row.emulator != pinned
            or not row.alive
            or row.launcher_code is not None
            or row.active_pid != pinned.pid
            or not row.core_loaded
            or not row.rendered_content
            or not row.transport_ready
            or row.forced_teardown
        ):
            message = "Emulator lost live/output barrier during capture"
            raise TransitionError(message)
        # Retain the final pre-chord sample, not output observed during shutdown.
        display: dict[str, object] = {
            "active_pid": pinned.pid,
            "exact_core_loaded": True,
            "rendered_content": True,
            "live": True,
            **(row.backend_display or {}),
        }
        return before, display

    def _wait_for_exit(self, pinned: ProcessIdentity) -> None:
        """Observe bounded same-process death without forcing teardown."""
        runtime, clock, budgets = self.runtime, self.clock, self.budgets
        deadline = clock.now() + budgets.exit
        while True:
            runtime.permission()
            row = runtime.observe()
            if row.emulator != pinned or row.forced_teardown:
                message = "Exit process identity changed or was forcibly torn down"
                raise TransitionError(message)
            if row.launcher_code is not None and row.launcher_code != 0:
                message = "Stock launcher failed after chord"
                raise TransitionError(message)
            if not row.alive and row.launcher_code == 0:
                self.exit_deadline = deadline
                break
            if row.launcher_code == 0 and row.alive:
                message = "Launcher completed while pinned emulator remained live"
                raise TransitionError(message)
            self.pause(deadline)

    def run(self) -> dict[str, object]:
        """Require live output, one native chord and the pinned emulator's exit.

        Returns:
            Nonprivate process, display, input and capture evidence.

        Raises:
            TransitionError: If readiness, input or exit proof fails.
        """
        ready = self._ready_output()
        while True:
            pinned, deadline = next(ready)
            self.runtime.permission()
            try:
                before, display = self._capture_live_output(pinned)
            except BlankCheckpointError:
                continue
            if self.clock.now() >= deadline:
                message = "Emulator transition deadline expired"
                raise TransitionError(message)
            break
        self.runtime.permission()
        if self.runtime.guide_start() is not True:
            message = "Native Guide+Start press/release incomplete"
            raise TransitionError(message)
        self._wait_for_exit(pinned)
        result: dict[str, object] = {
            "emulator": {"pid": pinned.pid, "start": pinned.start},
            "stock_launch_display": display,
            "live_before_chord_seconds": self.budgets.before_chord,
            "native_guide_start": True,
            "same_emulator_exited": True,
            "launcher_code": 0,
            "forced_teardown": False,
            "captures": [before],
        }
        if self.startup_timing is not None:
            result["startup_timing"] = self.startup_timing
        return result

    def pause(self, deadline: float) -> None:
        """Wait one poll interval without crossing an expired deadline.

        Args:
            deadline: Absolute monotonic transition deadline, in seconds.

        Raises:
            TransitionError: If the deadline expires before or during the wait.
        """
        remaining = deadline - self.clock.now()
        if remaining <= 0:
            message = "Emulator transition deadline expired"
            raise TransitionError(message)
        self.clock.sleep(min(self.budgets.poll, remaining))
        if self.clock.now() >= deadline:
            message = "Emulator transition deadline expired"
            raise TransitionError(message)


@dataclass(frozen=True)
class MrBoomCompletion:
    """Independent post-exit window, context and stock-dispatcher observations."""

    window_absent: bool
    default_context_reset: bool
    hook_receipt: dict[str, object] | None


class MrBoomRuntime(Runtime, Protocol):
    """The existing native runtime with stock menu and read-only completion."""

    def menu(self) -> bool:
        """Press/release the ordinary stock Guide menu combination."""
        ...

    def completion(self) -> MrBoomCompletion:
        """Read independent completion evidence without waking or retiring input."""
        ...


def _completed_mrboom_hook(receipt: dict[str, object] | None) -> bool:
    """Reject incomplete callbacks independently of stock ignoring hook exits."""
    if receipt is None:
        return False
    duration = receipt.get("request_seconds")
    notification = receipt.get("notification_observed")
    baseline = receipt.get("baseline_context")
    required = (
        "stock_dispatched",
        "independent",
        "effective_executable",
        "request_accepted",
        "metadata_change",
        "emulator_exited",
        "default_context_reset",
    )
    return (
        receipt.get("status") == "passed"
        and receipt.get("event") == "gameStop"
        and receipt.get("arguments")
        == [
            "gameStop",
            "mrboom",
            "libretro",
            "mrboom",
            "/userdata/roms/mrboom/MrBoom.libretro",
        ]
        and isinstance(duration, (int, float))
        and not isinstance(duration, bool)
        and 0 <= duration <= _MRBOOM_HOOK_SECONDS
        and isinstance(baseline, list)
        and len(baseline) == _CONTEXT_FIELDS
        and isinstance(baseline[0], str)
        and bool(baseline[0])
        and isinstance(baseline[1], dict)
        and bool(baseline[1])
        and baseline == receipt.get("reset_context")
        and all(receipt.get(field) is True for field in required)
        and bool(receipt.get("device_before"))
        and receipt.get("device_before") == receipt.get("device_after")
        and bool(receipt.get("admission_before"))
        and receipt.get("admission_before") == receipt.get("admission_after")
        and isinstance(notification, dict)
        and notification.get("action") == "change"
    )


class MrBoomLifecycle(EmulatorLifecycle):
    """Observe title/menu/title and assisted stock exit without forced teardown.

    Captures remain explicitly unreviewed. A host-side digest-bound visual review
    must separately identify the real title and Quick Menu before qualification.
    """

    def __init__(
        self,
        *,
        runtime: MrBoomRuntime,
        clock: Clock,
        selection: ImageSelection,
        before_output: Callable[[float], None] | None = None,
    ) -> None:
        """Reuse normal readiness but retain the original ten-second exit bound."""
        super().__init__(
            runtime=runtime,
            clock=clock,
            budgets=ExitBudgets(exit=10),
            before_output=before_output,
        )
        self.interaction_runtime: MrBoomRuntime = runtime
        self.stock = StockContract(selection)

    def _completion(
        self, *, pinned: ProcessIdentity, started: float
    ) -> tuple[MrBoomCompletion, float]:
        """Require every completion fact before the same absolute exit deadline."""
        deadline = started + self.budgets.exit
        while True:
            self.runtime.permission()
            row = self.runtime.observe()
            if row.emulator != pinned or row.forced_teardown:
                message = "MrBoom original emulator changed or was forcibly stopped"
                raise TransitionError(message)
            if row.launcher_code is not None and row.launcher_code != 0:
                message = "MrBoom stock launcher failed after exit input"
                raise TransitionError(message)
            if row.launcher_code == 0 and row.alive:
                message = "MrBoom launcher returned while the original emulator lived"
                raise TransitionError(message)
            completion = self.interaction_runtime.completion()
            now = self.clock.now()
            if now >= deadline:
                message = "MrBoom ten-second exit deadline expired"
                raise TransitionError(message)
            if (
                not row.alive
                and row.launcher_code == 0
                and completion.window_absent
                and completion.default_context_reset
                and (
                    completion.hook_receipt is None
                    if self.stock.legacy
                    else _completed_mrboom_hook(completion.hook_receipt)
                )
            ):
                return completion, now - started
            self.pause(deadline)

    def run(self) -> dict[str, object]:
        """Retain separate captures and fail closed on any later observer error."""
        pinned, _ = next(self._ready_output())
        title, display = self._capture_live_output(pinned, name="mrboom-title")
        self.runtime.permission()
        if self.interaction_runtime.menu() is not True:
            message = "MrBoom stock menu press/release incomplete"
            raise TransitionError(message)
        first, _ = self._capture_live_output(pinned, name="mrboom-menu-open-1")
        # Two distinct bounded observations do not claim measured frame cadence.
        self.clock.sleep(1)
        self.runtime.permission()
        second, _ = self._capture_live_output(pinned, name="mrboom-menu-open-2")
        if self.interaction_runtime.menu() is not True:
            message = "MrBoom stock return-to-title press/release incomplete"
            raise TransitionError(message)
        closed, _ = self._capture_live_output(pinned, name="mrboom-menu-closed")
        self.runtime.permission()
        started = self.clock.now()
        if self.runtime.guide_start() is not True:
            message = "MrBoom stock exit press/release incomplete"
            raise TransitionError(message)
        completion, seconds = self._completion(pinned=pinned, started=started)
        captures = [title, first, second, closed]
        return {
            "emulator": {"pid": pinned.pid, "start": pinned.start},
            "stock_launch_display": display,
            "live_before_chord_seconds": self.budgets.before_chord,
            "native_guide_start": True,
            "same_emulator_exited": True,
            "launcher_code": 0,
            "forced_teardown": False,
            "captures": captures,
            "interaction": {
                "passed": True,
                "observer_error": None,
                "visual_acceptance": "unreviewed",
                "menu_open": {"delivered": True, "captures": [first, second]},
                "menu_closed": {"delivered": True, "capture": closed},
                "exit_seconds": seconds,
                "window_absent": completion.window_absent,
                "default_context_reset": completion.default_context_reset,
                "hook_receipt": completion.hook_receipt,
                "compatibility_path": self.stock.completion_path,
                "autonomous_launcher_exit": self.stock.legacy,
            },
        }
