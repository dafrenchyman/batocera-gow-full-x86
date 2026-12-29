"""Bounded allowlisted attribution without exposing private logging text."""

import re
from dataclasses import dataclass

LOGGING_BYTE_LIMIT = 8192
LOGGING_LINE_LIMIT = 128
_LOGGING_MINIMUM_LINES = 4
_LOGGING_FRAME_LIMIT = 8
_MAX_ERRNO = 4095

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


def logging_error(output: bytes) -> LoggingErrorAttribution:
    """Reduce one private error to allowlisted categories within 8 KiB/128 lines."""
    marker = b"--- Logging error ---"
    start = output.index(marker)
    end = output.find(marker, start + len(marker))
    additional = end != -1
    if end == -1:
        end = len(output)
    block = output[start : min(end, start + LOGGING_BYTE_LIMIT + 1)]
    # Stop before Message/Arguments, even when either contains fake traceback.
    message_marker = b"\nMessage: "
    message = block.find(message_marker)
    if message != -1 and message + len(message_marker) <= LOGGING_BYTE_LIMIT:
        block = block[:message]
    if len(block) > LOGGING_BYTE_LIMIT:
        return LoggingErrorAttribution(
            status="truncated", additional_markers=additional
        )
    lines = block.splitlines()
    if len(lines) > LOGGING_LINE_LIMIT:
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
