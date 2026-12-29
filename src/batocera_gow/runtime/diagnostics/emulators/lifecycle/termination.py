"""Classify complete private stock logs independently of observed process exit."""

import re
from dataclasses import dataclass

from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection

from .evmapy_logging import handled_evmapy_output
from .logging_errors import LoggingErrorAttribution, logging_error

_NORMAL_RECORD_COUNT = 2
_SIGNAL_RECORD_COUNT = 3

# The inspected stock launcher logs its child's signal before normalizing the
# negative subprocess status to zero. No strace, ptrace or stock rewrite is used.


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
        warning = logging_error(output)
        reduced = (
            handled_evmapy_output(output, legacy_final_event)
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
