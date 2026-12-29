"""Shared private-output executable location and stock diagnostic record bytes."""

from pathlib import Path

EXECUTABLE_FIXTURES = Path(__file__).with_name("output_executable_fixtures")


def stock_log(*messages: bytes) -> bytes:
    """Use the inspected stock logger envelope, without native-proof claims."""
    return b"".join(
        b"2026-10-29 12:00:00,000 " + message + b"\n" for message in messages
    )
