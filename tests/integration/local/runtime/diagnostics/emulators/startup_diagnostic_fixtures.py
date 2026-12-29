"""Startup diagnostic fixtures."""

import json
import subprocess
import sys

from batocera_gow.common.records import (
    record,
)

from .media_resources import HELPERS

# Public stock fixture provenance: bounded exact-member reads from stock-root.tar,
# assembly b48a2301452746b1ee77e951181bd7becde4fb975ed5d7988445fb3ee9e4f3d8.
# logger.py SHA256 322e6ea24d3ce5628d83b9a21ee66b83941ff04b8985535e02e8e05799b0918f
# defines the formatter at109. emulatorlauncher.py SHA256
# 73313380a3d40a44580c2e046eadf1f2b8c315cf475a0d56dd0a916e0b0a6a1f
# logs exactly "configgen exception: " at662/668 in launch, and calls main at660.
# duckstationGenerator.py SHA256
# 00751590cabf239f2cdab37e8edcbe3c7460373beda0b4a59fe60cd1a9e32536
# calls the controller DB writer at436 in generate. These synthetic tracebacks
# model those public locations, not the lost native exception or its cause.
STOCK_STARTUP_HEADER = (
    b"2026-10-30 12:00:00,000 ERROR (emulatorlauncher.py:668):launch "
    b"configgen exception: \n"
)


STOCK_STARTUP_FRAMES = (
    b'  File "/usr/lib/python3.12/site-packages/configgen/'
    b'emulatorlauncher.py", line 660, in launch\n'
    b"    private_source_echo(private_argument)\n"
    b'  File "/usr/lib/python3.12/site-packages/configgen/generators/'
    b'duckstation/duckstationGenerator.py", line 436, in generate\n'
    b"    private_environment_value\n"
)


STOCK_STARTUP_EXCEPTION = (
    STOCK_STARTUP_HEADER
    + b"Traceback (most recent call last):\n"
    + STOCK_STARTUP_FRAMES
    + b"PermissionError: [Errno 13] private_message: '/private_disc_path'\n"
)


# The public reducer admits only the following stock exception categories.
# Only PermissionError, FileNotFoundError, OSError, ValueError, RuntimeError,
# TypeError and KeyError are public categories; everything else is rejected.
# Frames are exact full-path/function/line matches reduced to public role/line.
# Rejections have no category, errno or frames. Reasons and flags are fixed enums
# and booleans. No raw hashes, messages, source echoes or argument fields exist.


def startup_diagnostic(output: bytes) -> dict[str, object]:
    """Reduce private stock-launch output through the installed public reducer.

    Args:
        output: Synthetic logger-framed traceback bytes, including hostile text.

    Returns:
        Bounded public exception categories and frame roles without source text.
    """
    completed = subprocess.run(  # noqa: S603  # Fixed reducer; input is bytes only.
        [sys.executable, "-I", str(HELPERS / "reduce_stock_startup.py")],
        input=output,
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
    return record(json.loads(completed.stdout))
