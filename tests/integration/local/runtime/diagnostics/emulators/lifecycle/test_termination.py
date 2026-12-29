"""Complete stock envelopes classify diagnostics, never establish natural exit."""

from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulators.lifecycle.termination import (
    stock_termination,
)
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.runtime.emulators.output_fixtures import stock_log


@pytest.mark.parametrize(
    ("fault", "kind"),
    [
        ("none", "exited"),
        ("signal", "signaled"),
        ("legacy-selection", None),
        ("private-traceback", None),
        ("nonzero", None),
        ("trailing", None),
        ("duplicate", None),
        ("truncated", None),
        ("wrong-namespace", None),
    ],
)
def test_v44_diagnostic_uses_its_stock_namespace_and_rejects_damaged_envelopes(
    fault: str, kind: str | None
) -> None:
    """Stock44 diagnostics cannot borrow legacy or incomplete successful records."""
    prefix = b"[2026-11-22 01:02:03] "
    first = (
        prefix + b"[INFO   ] (batocera_launch.launch:launch:53): Batocera version: 44\n"
    )
    final = prefix + (
        b"[DEBUG  ] (batocera_launch.launch:launch:87): "
        b"Exiting batocera-launch with status 0\n"
    )
    middle = b""
    if fault == "signal":
        middle = prefix + (
            b"[DEBUG  ] (batocera_launch.launch:launch:84): "
            b"Emulator terminated by signal (Terminated: 15)\n"
        )
    elif fault == "private-traceback":
        middle = b"Traceback (most recent call last):\nprivate content\n"
    elif fault == "nonzero":
        final = final.replace(b"status 0", b"status 1")
    output = first + middle + final
    if fault == "trailing":
        output += b"private trailing output\n"
    elif fault == "duplicate":
        output += final
    elif fault == "truncated":
        output = output[:-1]
    elif fault == "wrong-namespace":
        output = output.replace(b"batocera_launch.launch", b"private.lookalike")
    selection = (
        ImageSelection("43.1", "generic", "xwayland-openbox")
        if fault == "legacy-selection"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    result = stock_termination(output, selection=selection)
    assert result.kind == kind
    assert (result.reason is None) is (kind is not None)
    assert "private" not in repr(result)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "foreign-operand",
        "unknown-frame",
        "additional-fatal",
        "unhandled-outside",
        "native",
        "missing-final-pin",
        "missing-boundary",
    ],
)
def test_stock43_handled_syslog_blocks_remain_warnings_not_launch_failures(
    fault: str,
) -> None:
    """Source-caught errors cannot hide foreign frames, operands or fatal output."""
    blocks = (Path(__file__).with_name("stock43_handled_evmapy.txt")).read_bytes()
    if fault == "foreign-operand":
        blocks = blocks.replace(
            b"/var/run/evmapy/event11.json", b"/private/foreign.json"
        )
    elif fault == "unknown-frame":
        blocks = blocks.replace(b"in _connect_unixsocket", b"in foreign_handler", 1)
    elif fault == "additional-fatal":
        blocks += b"Traceback (most recent call last):\nRuntimeError: fatal\n"
    elif fault == "unhandled-outside":
        blocks += (
            b"Traceback (most recent call last):\n"
            b"FileNotFoundError: [Errno 2] foreign\n"
        )
    elif fault == "missing-boundary":
        blocks = blocks.replace(b"Arguments: ()\n", b"", 1)
    prefix = b"2026-11-30 01:02:03,000 "
    output = (
        prefix
        + b"INFO (emulatorlauncher.py:200):launch Batocera version: 43.1\n"
        + blocks
        + prefix
        + b"DEBUG (emulatorlauncher.py:686):launch Exiting configgen with status 0\n"
    )
    decision = stock_termination(
        output,
        selection=(
            ImageSelection("44", "v3", "stock-labwc")
            if fault == "native"
            else ImageSelection("43.1", "generic", "xwayland-openbox")
        ),
        legacy_final_event=None if fault == "missing-final-pin" else "event11",
    )
    if fault == "none":
        assert decision.kind == "exited"
        assert decision.reason is None
        assert decision.warnings == ("handled-stock-evmapy-syslog-unavailable",)
        assert decision.logging_error is not None
    else:
        assert decision.kind is None


@pytest.mark.parametrize(
    "marker",
    [
        b"unknown prefix --- Logging error ---\n",
        b"--- Logging error --- unknown suffix\n",
    ],
)
@pytest.mark.parametrize("handled", [False, True])
def test_unknown_logging_markers_cannot_borrow_valid_stock_completion(
    marker: bytes, *, handled: bool
) -> None:
    """Every marker must belong to a consumed formal envelope, not a known neighbor."""
    blocks = (
        (Path(__file__).with_name("stock43_handled_evmapy.txt")).read_bytes()
        if handled
        else b""
    )
    output = (
        stock_log(b"INFO (emulatorlauncher.py:200):launch Batocera version: 43.1")
        + blocks
        + marker
        + stock_log(
            b"DEBUG (emulatorlauncher.py:686):launch Exiting configgen with status 0"
        )
    )
    decision = stock_termination(output, legacy_final_event="event11")
    assert decision.kind is None
    assert decision.reason == "logging-error"
    assert decision.warnings == ()


@pytest.mark.parametrize(
    ("output", "expected", "reason"),
    [
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            "exited",
            None,
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:808):launch "
                    b"Emulator terminated by signal (Terminated: 15)"
                ),
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            "signaled",
            None,
        ),
        (b"", None, "unterminated-output"),
        (
            stock_log(
                b"DEBUG (emulatorlauncher.py:810):launch "
                b"Exiting configgen with status 0"
            ),
            None,
            "launch-record-count",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                b"ERROR (emulatorlauncher.py:780):launch configgen exception: ",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            None,
            "exception-record",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            )[:-1],
            None,
            "unterminated-output",
        ),
        (b"--- Logging error ---\n", None, "logging-error"),
        (
            b"private prefix emulatorlauncher.py malformed\n",
            None,
            "malformed-launcher-record",
        ),
        (
            b"private prefix Traceback (most recent call last):\n",
            None,
            "unscoped-termination-marker",
        ),
        (
            stock_log(
                b"DEBUG (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            None,
            "invalid-version-record",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 1"
                ),
            ),
            None,
            "invalid-final-record",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            )
            + b"private trailing output\n",
            None,
            "trailing-output",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                b"WARNING (emulatorlauncher.py:808):launch private unknown record",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            None,
            "unrecognized-launch-record",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            None,
            "launch-record-count",
        ),
    ],
)
def test_stock_termination_requires_complete_unambiguous_launcher_records(
    output: bytes, expected: str | None, reason: str | None
) -> None:
    """Classify only bounded complete stock bytes and retain fixed rejection reasons."""
    classification = stock_termination(output)
    assert classification.kind == expected
    assert classification.reason == reason


@pytest.mark.parametrize("prefix", [b"", b"emulator diagnostic without newline"])
@pytest.mark.parametrize(
    "negative",
    [
        (
            b"DEBUG (emulatorlauncher.py:808):launch "
            b"Emulator terminated by signal (SIGTERM)"
        ),
        (b"ERROR (emulatorlauncher.py:780):launch configgen exception: failure"),
        b"WARNING (emulatorlauncher.py:808):launch ambiguous termination",
        (b"DEBUG (emulatorlauncher.py:808):launch Emulator terminated by signal ("),
        b"DEBUG (emulatorlauncher.py:808:launch incomplete termination",
    ],
)
def test_unterminated_stock_records_remain_diagnostic_not_natural_exit_proof(
    prefix: bytes, negative: bytes
) -> None:
    """Reject negative stock records even when adjacent writes lack a newline."""
    output = (
        stock_log(b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1")
        + prefix
        + stock_log(negative)
        + stock_log(
            b"DEBUG (emulatorlauncher.py:810):launch Exiting configgen with status 0"
        )
    )
    assert stock_termination(output).kind != "exited"
