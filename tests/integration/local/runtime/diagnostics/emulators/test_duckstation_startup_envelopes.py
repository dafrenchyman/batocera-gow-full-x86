"""Test duckstation startup envelopes."""

import json

import pytest

from .duckstation_diagnostic_fixtures import (
    DUCKSTATION_GPU_DEVICE_FAILURE,
    DUCKSTATION_QT_DISPLAY_FAILURE,
    DUCKSTATION_RENDERER_FAILURE,
    DUCKSTATION_SBI_WARNING,
    DUCKSTATION_STDERR_HEADER,
    duckstation_startup_observation,
)
from .media_resources import SMALL_PUBLIC_RECORD_LIMIT


@pytest.mark.parametrize(
    "variant",
    [
        "unframed",
        "wrong-stock-line",
        "wrong-stock-level",
        "wrong-stock-function",
        "private-command-echo",
        "logging-arguments",
        "wrong-engine-function",
        "wrong-engine-level",
        "wrong-qt-category",
        "near-miss-message",
        "following-stock-record",
        "unlogged-boot-errors",
        "wrong-sbi-function",
        "sbi-private-echo",
        "sbi-warning-near-miss",
    ],
)
def test_duckstation_startup_observation_rejects_near_misses_and_private_echoes(
    variant: str,
) -> None:
    """Source-shaped substrings and dialog-only errors are not emitted records."""
    renderer_output = DUCKSTATION_STDERR_HEADER + DUCKSTATION_RENDERER_FAILURE
    outputs = {
        "unframed": DUCKSTATION_RENDERER_FAILURE,
        "wrong-stock-line": renderer_output.replace(b":596)", b":595)"),
        "wrong-stock-level": renderer_output.replace(b" ERROR ", b" DEBUG "),
        "wrong-stock-function": renderer_output.replace(b":runCommand ", b":launch "),
        "private-command-echo": (
            DUCKSTATION_STDERR_HEADER
            + b"env: {'private_environment_value': "
            + repr(DUCKSTATION_RENDERER_FAILURE).encode("ascii")
            + b"}\n"
        ),
        "logging-arguments": (
            b"--- Logging error ---\nMessage: "
            + repr(renderer_output).encode("ascii")
            + b"\nArguments: ('private_argument_value',)\n"
        ),
        "wrong-engine-function": renderer_output.replace(
            b"E(CreateGPU):", b"E(BootSystem):"
        ),
        "wrong-engine-level": renderer_output.replace(
            b"E(CreateGPU):", b"I(CreateGPU):"
        ),
        "wrong-qt-category": (
            DUCKSTATION_STDERR_HEADER
            + DUCKSTATION_QT_DISPLAY_FAILURE.replace(
                b"qt.qpa.xcb:", b"private.qt.qpa.xcb:"
            )
        ),
        "near-miss-message": renderer_output.replace(
            b"renderer.", b"renderer recovered."
        ),
        "following-stock-record": (
            DUCKSTATION_STDERR_HEADER
            + b"private_unmatched_line\n"
            + b"2026-10-30 12:00:00,001 DEBUG (emulatorlauncher.py:595):runCommand \n"
            + DUCKSTATION_RENDERER_FAILURE
        ),
        "unlogged-boot-errors": (
            DUCKSTATION_STDERR_HEADER
            + b"Failed to boot system: Failed to open CD image 'private_disc':\n"
            + b"No BIOS image found for NTSC-U region.\n"
        ),
        "wrong-sbi-function": (
            DUCKSTATION_STDERR_HEADER
            + DUCKSTATION_SBI_WARNING.replace(b"W(CheckForSBIFile):", b"W(BootSystem):")
        ),
        "sbi-private-echo": (
            DUCKSTATION_STDERR_HEADER
            + b"Message: "
            + repr(DUCKSTATION_SBI_WARNING).encode("ascii")
            + b"\n"
        ),
        "sbi-warning-near-miss": (
            DUCKSTATION_STDERR_HEADER
            + DUCKSTATION_SBI_WARNING.replace(
                b"missing but required", b"found and not required"
            )
        ),
    }
    output = outputs[variant]
    value = duckstation_startup_observation(output)
    assert value["status"] == "unmatched"
    assert value["roles"] == []
    assert set(value) == {
        "status",
        "roles",
        "bytes_scanned",
        "lines_scanned",
        "truncated",
        "partial_line",
    }
    assert len(json.dumps(value)) < SMALL_PUBLIC_RECORD_LIMIT
    assert "private_" not in json.dumps(value)


@pytest.mark.parametrize(
    "line",
    [
        DUCKSTATION_GPU_DEVICE_FAILURE,
        b"*************** Unhandled SIGSEGV at 0x12345678 ***************\n",
        (
            b"DuckStation compatibility wrapper: OpenGL launch refused: "
            b"Cannot initialize EGL on the current X11 display. "
            b"No uncorrected or renderer fallback was attempted.\n"
        ),
        (
            b"DuckStation compatibility wrapper: launch refused. "
            b"Cannot read final generated GPU/Renderer or exec the absolute "
            b"stock emulator. No fallback was attempted.\n"
        ),
    ],
)
@pytest.mark.parametrize(
    "boundary",
    ["prelude", "wrong-record", "following-record", "partial", "line-cap", "byte-cap"],
)
def test_duckstation_failure_roles_require_complete_selected_payload(
    line: bytes, boundary: str
) -> None:
    """Emulator and wrapper failures retain the same bounded stock-record isolation."""
    if boundary == "prelude":
        output = line + DUCKSTATION_STDERR_HEADER + b"private_unmatched\n"
    elif boundary == "wrong-record":
        output = DUCKSTATION_STDERR_HEADER.replace(b":596)", b":595)") + line
    elif boundary == "following-record":
        output = (
            DUCKSTATION_STDERR_HEADER
            + b"private_unmatched\n"
            + b"2026-10-30 12:00:00,001 INFO (emulatorlauncher.py:600):runCommand "
            + line
        )
    elif boundary == "partial":
        output = DUCKSTATION_STDERR_HEADER + line[:-1]
    elif boundary == "byte-cap":
        output = DUCKSTATION_STDERR_HEADER + b"x" * 65536 + b"\n" + line
    else:
        output = DUCKSTATION_STDERR_HEADER + b"private_unmatched\n" * 256 + line
    value = duckstation_startup_observation(output)
    assert value["status"] == "unmatched"
    assert value["roles"] == []
    assert "private_" not in json.dumps(value)


@pytest.mark.parametrize(
    "line",
    [
        b"eglInitialize() failed: 12289 (0x3001)\n",
        b"Failed to load GL functions for GLAD\n",
        (
            b"E(Initialize): Failed to create GPU device: "
            b"Loading GLAD EGL functions failed\n"
        ),
        (
            b"I(CreateGPUDevice): Failed to create GPU device: "
            b"Loading GLAD EGL functions failed\n"
        ),
        b"*************** Unhandled SIGABRT at 0x12345678 ***************\n",
    ],
)
def test_duckstation_unemitted_graphics_and_crash_envelopes_stay_unmatched(
    line: bytes,
) -> None:
    """Error values and unsupported signal headers are not guessed emitted logs."""
    value = duckstation_startup_observation(DUCKSTATION_STDERR_HEADER + line)
    assert value["status"] == "unmatched"
    assert value["roles"] == []


def test_duckstation_repeated_nested_gpu_error_keeps_only_specific_role() -> None:
    """A duplicate nested failure must not fall through to generic device failure."""
    value = duckstation_startup_observation(
        DUCKSTATION_STDERR_HEADER + DUCKSTATION_GPU_DEVICE_FAILURE * 2
    )
    assert value["roles"] == ["duckstation-egl-initialize-failed"]
    expected_lines = 2
    assert value["lines_scanned"] == expected_lines


def test_duckstation_crash_frames_never_export_symbols_paths_or_module_claims() -> None:
    """Linux libbacktrace emits source filenames, not authenticated module names."""
    value = duckstation_startup_observation(
        DUCKSTATION_STDERR_HEADER
        + b"*************** Unhandled SIGSEGV at 0x12345678 ***************\n"
        + b"  0x00000012345678 private_symbol [/private/libEGL_nvidia.so:123]\n"
        + b"*******************************************************************\n"
        + b"Aborting application.\n"
    )
    assert value["roles"] == [
        "duckstation-crash-handler-sigsegv",
        "duckstation-crash-handler-aborting",
    ]
    expected_lines = 4
    assert value["lines_scanned"] == expected_lines
    public = json.dumps(value)
    assert all(
        marker not in public
        for marker in (
            "12345678",
            "private_symbol",
            "/private",
            "libEGL_nvidia",
            "123]",
        )
    )


def test_duckstation_startup_observation_matches_complete_continuation_lines_once() -> (
    None
):
    """The stock logger frames a whole stderr block, not each individual line."""
    value = duckstation_startup_observation(
        DUCKSTATION_STDERR_HEADER
        + b"private_unmatched_line\n"
        + DUCKSTATION_RENDERER_FAILURE * 3
        + DUCKSTATION_QT_DISPLAY_FAILURE
        + b"private_incomplete_value"
    )
    assert value["status"] == "matched"
    assert value["roles"] == [
        "duckstation-software-renderer-create-failed",
        "qt-xcb-display-connect-failed",
    ]
    expected_lines = 5
    assert value["lines_scanned"] == expected_lines
    assert value["partial_line"] is True
    assert value["truncated"] is False
    assert "private_" not in json.dumps(value)
