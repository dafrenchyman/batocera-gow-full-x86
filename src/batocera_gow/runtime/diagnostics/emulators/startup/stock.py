"""Bounded launch failure observations for owned emulator diagnostics."""

import re

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    MAX_ERRNO,
    MAX_EXCEPTION_BYTES,
    MAX_EXCEPTION_FRAMES,
    MAX_EXCEPTION_LINES,
)

_STOCK_TRACEBACK_FRAMES: dict[bytes, tuple[str, int]] = {
    (
        b'  File "/usr/lib/python3.12/site-packages/configgen/emulatorlauncher.py", '
        b"line 660, in launch"
    ): ("stock-launch-main", 660),
    (
        b'  File "/usr/lib/python3.12/site-packages/configgen/generators/'
        b'duckstation/duckstationGenerator.py", line 436, in generate'
    ): ("stock-duckstation-controller-db", 436),
}


_STOCK_EXCEPTION_CATEGORIES = {
    name.encode("ascii"): name
    for name in (
        "PermissionError",
        "FileNotFoundError",
        "OSError",
        "ValueError",
        "RuntimeError",
        "TypeError",
        "KeyError",
    )
}


def launch_exception_observation(status: str) -> dict[str, object]:
    """Return a text-free startup diagnostic with no selected exception."""
    return {
        "status": status,
        "reason": None,
        "exception": None,
        "errno": None,
        "frames": [],
        "unknown_frames": False,
        "frames_truncated": False,
        "additional_exceptions": False,
    }


class _LaunchTraceback:
    """Reduce the traceback grammar without retaining private source or messages."""

    def __init__(self) -> None:
        """Initialize one isolated exception envelope's bounded public evidence."""
        self.frames: list[list[str | int]] = []
        self.unknown_frames: bool = False
        self.frames_truncated: bool = False
        self.saw_frame: bool = False
        self.category: str | None = None
        self.number: int | None = None

    def consume(self, line: bytes) -> str | None:
        """Return a fixed rejection reason, retaining only allowlisted metadata."""
        if self.category is not None:
            return "malformed-envelope" if line else None
        if re.fullmatch(rb'  File "[^"\r\n]+", line [1-9][0-9]*, in [^\r\n]+', line):
            self.saw_frame = True
            public = _STOCK_TRACEBACK_FRAMES.get(line)
            if public is None:
                self.unknown_frames = True
            elif len(self.frames) < MAX_EXCEPTION_FRAMES:
                self.frames.append(list(public))
            else:
                self.frames_truncated = True
            return None
        if line.startswith(b"    ") and self.saw_frame:
            # Python's source echoes and caret annotations are never retained.
            return None
        terminal = re.fullmatch(rb"([A-Za-z_][A-Za-z_0-9]*):[^\r\n]*", line)
        if terminal is None or not self.saw_frame:
            return "malformed-envelope"
        self.category = _STOCK_EXCEPTION_CATEGORIES.get(terminal[1])
        if self.category is None:
            return "unknown-exception"
        errno = re.match(rb"[A-Za-z_][A-Za-z_0-9]*: \[Errno (-?[0-9]{1,5})\] ", line)
        if errno is not None:
            candidate = int(errno[1])
            if 1 <= candidate <= MAX_ERRNO:
                self.number = candidate
        return None


def _reduce_launch_traceback(
    envelope: bytes, result: dict[str, object]
) -> dict[str, object]:
    """Validate one complete bounded traceback before publishing its metadata."""
    lines = envelope.split(b"\n")
    if len(lines) > MAX_EXCEPTION_LINES:
        result["reason"] = "oversized-envelope"
        return result
    if (
        any(
            line
            in (
                b"During handling of the above exception, another exception occurred:",
                b"The above exception was the direct cause of the following exception:",
            )
            for line in lines
        )
        or lines.count(b"Traceback (most recent call last):") > 1
    ):
        result.update(reason="additional-exceptions", additional_exceptions=True)
        return result
    result["reason"] = "malformed-envelope"
    if (
        not envelope.endswith(b"\n")
        or lines[0] != b"Traceback (most recent call last):"
    ):
        return result
    traceback = _LaunchTraceback()
    for line in lines[1:]:
        reason = traceback.consume(line)
        if reason is not None:
            result["reason"] = reason
            return result
    if traceback.category is not None:
        result.update(
            status="recognized",
            reason=None,
            exception=traceback.category,
            errno=traceback.number,
            frames=traceback.frames,
            unknown_frames=traceback.unknown_frames,
            frames_truncated=traceback.frames_truncated,
        )
    return result


def stock_launch_failure(output: bytes) -> dict[str, object]:
    """Reduce the first exact stock configgen exception logger envelope.

    Args:
        output: Complete bytes from the existing bounded private launcher reader.

    Returns:
        Fixed diagnostic fields only, never messages, source echoes or paths.
        Public frame roles match the pinned stock locations documented by the
        startup fixtures. Even exact log matches are untrusted observations,
        not authenticated provenance or launch/exit acceptance evidence.
    """
    timestamp = rb"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2},[0-9]{3}"
    header = re.compile(
        rb"^" + timestamp + rb" ERROR \(emulatorlauncher\.py:(?:662|668)\):"
        rb"launch configgen exception: \n",
        re.MULTILINE,
    )
    result = launch_exception_observation("not-found")
    first = header.search(output)
    if first is None:
        return result
    result["status"] = "rejected"
    if header.search(output, first.end()) is not None:
        result.update(reason="additional-exceptions", additional_exceptions=True)
        return result
    # Only the selected logger record is bounded, not preceding unrelated output.
    next_record = re.compile(
        rb"^"
        + timestamp
        + rb" (?:DEBUG|INFO|WARNING|ERROR|CRITICAL) \([^\r\n]+\):[^\r\n ]+ ",
        re.MULTILINE,
    ).search(output, first.end())
    end = next_record.start() if next_record else len(output)
    if end - first.start() > MAX_EXCEPTION_BYTES:
        result["reason"] = "oversized-envelope"
        return result
    return _reduce_launch_traceback(output[first.end() : end], result)
