"""Bounded private logging errors export only fixed categories and known frames."""

import dataclasses

import pytest

from batocera_gow.runtime.diagnostics.emulators.lifecycle.termination import (
    stock_termination,
)


@pytest.mark.parametrize(
    ("exception", "category", "condition", "number"),
    [
        (
            b"TypeError: not all arguments converted during string formatting",
            "TypeError",
            "format-arguments",
            None,
        ),
        (
            b"ValueError: I/O operation on closed file.",
            "ValueError",
            "closed-stream",
            None,
        ),
        (
            b"UnicodeEncodeError: private-title-secret",
            "UnicodeEncodeError",
            "encoding-error",
            None,
        ),
        (
            b"BrokenPipeError: [Errno 32] private-title-secret",
            "BrokenPipeError",
            "os-error",
            32,
        ),
        (b"OSError: [Errno 5] private-title-secret", "OSError", "os-error", 5),
        (b"OSError: [Errno 99999] private-title-secret", "OSError", "unknown", None),
        (b"OSError: [Errno 0] private-title-secret", "OSError", "unknown", None),
        (b"TypeError: private-title-secret", "TypeError", "unknown", None),
        (b"ValueError: private-title-secret", "ValueError", "unknown", None),
        (b"PrivateError: private-title-secret", "unknown", "unknown", None),
    ],
)
def test_logging_error_retains_only_fixed_categories_and_pinned_frames(
    exception: bytes, category: str, condition: str, number: int | None
) -> None:
    """Exception messages and unknown frame identities cannot cross the parser."""
    output = (
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        b'  File "/usr/lib/python3.12/logging/__init__.py", line 1163, in emit\n'
        b"    private-title-secret\n"
        b'  File "/private-title-secret", line 123, in private_function\n'
        + exception
        + (
            b"\nCall stack:\n"
            b'  File "/usr/lib/python3.12/site-packages/configgen/utils/'
            b'logger.py", line 47, in write\n'
            b"Message: 'private-title-secret'\nArguments: ('private-title-secret',)\n"
        )
    )
    decision = stock_termination(output)
    assert decision.kind is None
    assert decision.reason == "logging-error"
    evidence = decision.logging_error
    assert evidence is not None
    assert evidence.exception == category
    assert evidence.condition == condition
    assert evidence.errno == number
    assert evidence.frames == (("stdlib-stream-emit", 1163), ("stock-stream-write", 47))
    assert evidence.unknown_frames is True
    assert "private-title-secret" not in repr(dataclasses.asdict(decision))
    assert "private_function" not in repr(dataclasses.asdict(decision))


@pytest.mark.parametrize(
    ("body", "status"),
    [
        (b"Traceback (most recent call last):\nTypeError: private\n", "unknown"),
        (b"x" * 8193, "truncated"),
        (b"\n" * 129, "truncated"),
        (
            (
                b"Traceback (most recent call last):\nTypeError: private\n"
                b"Call stack:\nMessage: private\n"
            ),
            "recognized",
        ),
    ],
)
def test_logging_error_bounds_and_missing_envelope_never_supply_exit(
    body: bytes, status: str
) -> None:
    """Missing boundaries and oversized diagnostics stay explicitly incomplete."""
    decision = stock_termination(b"--- Logging error ---\n" + body + b"\n")
    assert decision.kind is None
    assert decision.reason == "logging-error"
    assert decision.logging_error is not None
    assert decision.logging_error.status == status


def test_logging_error_does_not_read_message_arguments_as_traceback() -> None:
    """A second error or private payload cannot become the first exception."""
    decision = stock_termination(
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        b"PrivateError: private\nCall stack:\nMessage: private\n"
        b"TypeError: not all arguments converted during string formatting\n"
        b"--- Logging error ---\nValueError: I/O operation on closed file.\n"
    )
    assert decision.logging_error is not None
    assert decision.logging_error.exception == "unknown"
    assert decision.logging_error.condition == "unknown"
    assert decision.logging_error.additional_markers is True


@pytest.mark.parametrize(("count", "status"), [(8, "recognized"), (9, "truncated")])
def test_logging_error_bounds_known_frames(count: int, status: str) -> None:
    """Even repeated recognized frames cannot grow the published record."""
    output = (
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        + b'  File "/usr/lib/python3.12/logging/__init__.py", line 1163, in emit\n'
        * count
        + b"OSError: [Errno 5] private\nCall stack:\nMessage: private\n"
    )
    decision = stock_termination(output)
    assert decision.kind is None
    evidence = decision.logging_error
    assert evidence is not None
    assert evidence.status == status
    maximum_frames = 8
    assert len(evidence.frames) == (maximum_frames if count == maximum_frames else 0)


@pytest.mark.parametrize(
    "frame",
    [
        b'  File "/private/logging/__init__.py", line 1163, in emit',
        b'  File "/usr/lib/python3.12/logging/__init__.py", line 1162, in emit',
        (
            b'  File "/usr/lib/python3.12/logging/__init__.py", '
            b"line 1163, in private_function"
        ),
    ],
)
def test_logging_error_rejects_public_frame_lookalikes(frame: bytes) -> None:
    """A basename, line or function match alone cannot identify a stock frame."""
    decision = stock_termination(
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        + frame
        + b"\nValueError: private\nCall stack:\nMessage: private\n"
    )
    evidence = decision.logging_error
    assert evidence is not None
    assert evidence.frames == ()
    assert evidence.unknown_frames is True


@pytest.mark.parametrize(
    ("size", "status"), [(8192, "recognized"), (8193, "truncated")]
)
def test_logging_error_byte_boundary_includes_message_delimiter(
    size: int, status: str
) -> None:
    """The envelope limit accepts its boundary, not one extra private byte."""
    prefix = b"--- Logging error ---\nTraceback (most recent call last):\n"
    suffix = b"\nTypeError: private\nCall stack:\nMessage: "
    output = (
        prefix
        + b" " * (size - len(prefix) - len(suffix))
        + suffix
        + b"private-title-secret\n"
    )
    decision = stock_termination(output)
    evidence = decision.logging_error
    assert decision.kind is None
    assert evidence is not None
    assert evidence.status == status
    assert "private-title-secret" not in repr(dataclasses.asdict(decision))


@pytest.mark.parametrize(("count", "status"), [(128, "recognized"), (129, "truncated")])
def test_logging_error_line_boundary_is_finite(count: int, status: str) -> None:
    """Short-line diagnostics obey the line limit independently of byte size."""
    output = (
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        + b" \n" * (count - 4)
        + b"TypeError: private\nCall stack:\nMessage: private\n"
    )
    decision = stock_termination(output)
    assert decision.kind is None
    assert decision.logging_error is not None
    assert decision.logging_error.status == status
