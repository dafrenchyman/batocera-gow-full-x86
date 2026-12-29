"""Duckstation diagnostic fixtures."""

import json
import subprocess
import sys

from batocera_gow.common.records import (
    record,
)

from .media_resources import HELPERS

# Public protocol and limits are sourced in research/duckstation-startup-failure.md.
# These are observations, not authenticated causes or shortcut acceptance.
DUCKSTATION_STDERR_HEADER = (
    b"2026-10-30 12:00:00,000 ERROR (emulatorlauncher.py:596):runCommand "
)


DUCKSTATION_RENDERER_FAILURE = (
    b"[    0.1250] \x1b[1;31mE(CreateGPU): "
    b"Failed to create fallback software renderer.\x1b[0m\n"
)


DUCKSTATION_QT_DISPLAY_FAILURE = (
    b"qt.qpa.xcb: could not connect to display private_display_value\n"
)


DUCKSTATION_SBI_WARNING = (
    b"[    0.1250] \x1b[1;33mW(CheckForSBIFile): "
    b"SBI file missing but required for private_serial (private_title)\x1b[0m\n"
)


DUCKSTATION_GPU_DEVICE_FAILURE = (
    b"[    0.1250] \x1b[1;31mE(CreateGPUDevice): "
    b"Failed to create GPU device: eglInitialize() failed: 12289 (0x3001)\x1b[0m\n"
)


def duckstation_startup_observation(output: bytes | None) -> dict[str, object]:
    """Reduce synthetic output without running DuckStation or reading private logs.

    Args:
        output: Stock-framed stderr bytes, or None when the stream is unavailable.

    Returns:
        Fixed diagnostic roles with bounded scan counts and availability flags.
    """
    completed = subprocess.run(  # noqa: S603  # Fixed reducer; input is bytes only.
        [
            sys.executable,
            "-I",
            str(HELPERS / "reduce_duckstation_startup.py"),
            "unavailable" if output is None else "available",
        ],
        input=output or b"",
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
    return record(json.loads(completed.stdout))
