"""Test startup diagnostic."""

import errno
import json
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .media_resources import (
    HELPERS,
    PRIVATE_FILE_MODE,
    PUBLIC_ERRNO_MAX,
    PUBLIC_RECORD_LIMIT,
)
from .startup_diagnostic_fixtures import (
    STOCK_STARTUP_EXCEPTION,
    STOCK_STARTUP_FRAMES,
    STOCK_STARTUP_HEADER,
    startup_diagnostic,
)


def test_startup_diagnostic_selects_stock_exception_without_private_text() -> None:
    """Arbitrary traceback-like output before the logger envelope is not authority."""
    value = startup_diagnostic(
        b"private_prefix\nTraceback (most recent call last):\n"
        b"RuntimeError: private_unframed_exception\n"
        + STOCK_STARTUP_EXCEPTION
        + b"2026-10-30 12:00:00,000 DEBUG (emulatorlauncher.py:686):launch "
        b"Exiting configgen with status 0\n"
    )
    assert value == {
        "status": "recognized",
        "reason": None,
        "exception": "PermissionError",
        "errno": 13,
        "frames": [
            ["stock-launch-main", 660],
            ["stock-duckstation-controller-db", 436],
        ],
        "unknown_frames": False,
        "frames_truncated": False,
        "additional_exceptions": False,
    }


@pytest.mark.parametrize("line", [662, 668])
@pytest.mark.parametrize("number", [1, 4095, 0, 4096, -1])
def test_startup_diagnostic_limits_errno_in_both_stock_handlers(
    line: int, number: int
) -> None:
    """Publish errno only in the supported Linux range for either stock handler."""
    output = (
        STOCK_STARTUP_HEADER.replace(b":668)", f":{line})".encode("ascii"))
        + b"Traceback (most recent call last):\n"
        + STOCK_STARTUP_FRAMES
        + f"OSError: [Errno {number}] private_message\n".encode("ascii")
    )
    value = startup_diagnostic(output)
    assert value["status"] == "recognized"
    assert value["exception"] == "OSError"
    assert value["errno"] == (number if 1 <= number <= PUBLIC_ERRNO_MAX else None)
    assert "private_" not in json.dumps(value)


@pytest.mark.parametrize(
    "frame",
    [
        b'  File "/private/emulatorlauncher.py", line 660, in launch\n',
        (
            b'  File "/usr/lib/python3.12/site-packages/configgen/'
            b'emulatorlauncher.py", line 661, in launch\n'
        ),
        (
            b'  File "/usr/lib/python3.12/site-packages/configgen/'
            b'emulatorlauncher.py", line 660, in private_function\n'
        ),
    ],
)
def test_startup_diagnostic_never_promotes_lookalike_frames(frame: bytes) -> None:
    """Reject private or near-match traceback paths without exporting frame text."""
    value = startup_diagnostic(
        STOCK_STARTUP_HEADER
        + b"Traceback (most recent call last):\n"
        + frame
        + b"    private_source_echo\n"
        + b"ValueError: private_message\n"
    )
    assert value["status"] == "recognized"
    assert value["exception"] == "ValueError"
    assert value["frames"] == []
    assert value["unknown_frames"] is True
    assert "private_" not in json.dumps(value)


def test_startup_diagnostic_caps_public_frames_without_copying_source_lines() -> None:
    """Bound reduced stock frames and discard echoed source and private arguments."""
    value = startup_diagnostic(
        STOCK_STARTUP_HEADER
        + b"Traceback (most recent call last):\n"
        + STOCK_STARTUP_FRAMES * 5
        + b"RuntimeError: private_message\n"
    )
    assert value["status"] == "recognized"
    assert (
        value["frames"]
        == [
            ["stock-launch-main", 660],
            ["stock-duckstation-controller-db", 436],
        ]
        * 4
    )
    assert value["frames_truncated"] is True
    assert "private_" not in json.dumps(value)


@pytest.mark.parametrize(
    ("variant", "reason"),
    [
        ("unknown-category", "unknown-exception"),
        ("truncated", "malformed-envelope"),
        ("bytes", "oversized-envelope"),
        ("lines", "oversized-envelope"),
        ("chained", "additional-exceptions"),
        ("second-envelope", "additional-exceptions"),
    ],
)
def test_startup_diagnostic_rejects_unsafe_envelopes_without_text(
    variant: str, reason: str
) -> None:
    """Reject ambiguous, clipped and chained envelopes without leaking their bytes."""
    output = STOCK_STARTUP_EXCEPTION
    if variant == "unknown-category":
        output = output.replace(b"PermissionError:", b"PrivateExceptionName:")
    elif variant == "truncated":
        output = output.rsplit(b"PermissionError:", 1)[0]
    elif variant == "bytes":
        output = output.replace(b"private_message", b"x" * 8192)
    elif variant == "lines":
        output = output.replace(b"    private_environment_value\n", b"    x\n" * 129)
    elif variant == "chained":
        output += (
            b"\nDuring handling of the above exception, another exception occurred:\n\n"
            b"Traceback (most recent call last):\n"
            + STOCK_STARTUP_FRAMES
            + b"TypeError: private_second_message\n"
        )
    elif variant == "second-envelope":
        output += STOCK_STARTUP_EXCEPTION.replace(b"PermissionError:", b"TypeError:")
    value = startup_diagnostic(output)
    assert value["status"] == "rejected"
    assert value["reason"] == reason
    assert value["exception"] is None
    assert value["errno"] is None
    assert value["frames"] == []
    assert value["additional_exceptions"] is (variant in ("chained", "second-envelope"))
    assert len(json.dumps(value)) < PUBLIC_RECORD_LIMIT
    assert "private" not in json.dumps(value).lower()


@pytest.mark.parametrize("variant", ["unframed", "wrong-emitter", "logging-arguments"])
def test_startup_diagnostic_does_not_search_arbitrary_messages_for_exceptions(
    variant: str,
) -> None:
    """Require the stock logger envelope instead of searching arbitrary output."""
    output = STOCK_STARTUP_EXCEPTION
    if variant == "unframed":
        output = output[len(STOCK_STARTUP_HEADER) :]
    elif variant == "wrong-emitter":
        output = output.replace(b":668):launch", b":596):runCommand")
    else:
        output = (
            b"--- Logging error ---\n"
            b"Message: "
            + repr(STOCK_STARTUP_EXCEPTION).encode("ascii")
            + b"\nArguments: ('private_argument',)\n"
        )
    value = startup_diagnostic(output)
    assert value["status"] == "not-found"
    assert value["exception"] is None
    assert value["errno"] is None
    assert value["frames"] == []
    assert "private" not in json.dumps(value).lower()


@pytest.mark.parametrize("variant", ["complete", "no-eof", "overflow"])
def test_startup_diagnostic_survives_early_unpinned_launcher_and_reader_cleanup(
    tmp_path: Path, variant: str
) -> None:
    """The real failure boundary retains a reduction before the only reader closes."""
    completed = subprocess.run(  # noqa: S603  # Fixed probe; owned fixture argv.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_startup.py"),
            str(tmp_path),
            variant,
        ],
        input=STOCK_STARTUP_EXCEPTION,
        capture_output=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
    final = record(json.loads((tmp_path / "emulator-probe.json").read_bytes()))
    diagnostic = record(final["launch_failure_diagnostic"])
    assert diagnostic["launcher_code"] == 0
    exception = record(diagnostic["exception_observation"])
    stream = record(diagnostic["private_output"])
    assert stream["cancelled"] is False
    assert stream["eof"] is (variant != "no-eof")
    assert stream["overflow"] is (variant == "overflow")
    if variant == "complete":
        assert exception["status"] == "recognized"
        assert exception["exception"] == "PermissionError"
        assert exception["errno"] == errno.EACCES
        assert exception["frames"] == [
            ["stock-launch-main", 660],
            ["stock-duckstation-controller-db", 436],
        ]
    else:
        assert exception["status"] == "stream-unavailable"
        assert exception["exception"] is None
        assert exception["errno"] is None
        assert exception["frames"] == []
    assert final["status"] == "failed"
    assert "chord" not in final
    assert "transition" not in final
    assert "termination_observation" not in final
    confidential_markers = (
        "private_source_echo",
        "private_argument",
        "private_environment_value",
        "private_message",
        "/private_disc_path",
    )
    for name in ("failure", "cleanup-returned"):
        path = tmp_path / ("emulator-" + name + ".json")
        boundary = record(json.loads(path.read_bytes()))
        assert boundary["status"] == "incomplete"
        assert boundary["emulator"] is None
        assert (
            record(boundary["observations"])["launch_failure_diagnostic"] == diagnostic
        )
        assert path.stat().st_mode & 0o777 == PRIVATE_FILE_MODE
        assert all(
            marker not in json.dumps(boundary) for marker in confidential_markers
        )
    cleared = record(boundary["private_output"])
    assert cleared["retained_bytes"] == 0
    assert cleared["cancelled"] is True
    assert all(marker not in json.dumps(final) for marker in confidential_markers)
