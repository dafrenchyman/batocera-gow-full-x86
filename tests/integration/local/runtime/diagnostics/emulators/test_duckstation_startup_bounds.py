"""Test duckstation startup bounds."""

import json

import pytest

from .duckstation_diagnostic_fixtures import (
    DUCKSTATION_QT_DISPLAY_FAILURE,
    DUCKSTATION_RENDERER_FAILURE,
    DUCKSTATION_SBI_WARNING,
    DUCKSTATION_STDERR_HEADER,
    duckstation_startup_observation,
)
from .media_resources import (
    DIAGNOSTIC_BYTE_LIMIT,
    DIAGNOSTIC_LINE_LIMIT,
    SMALL_PUBLIC_RECORD_LIMIT,
)


@pytest.mark.parametrize("bound", ["partial", "bytes", "lines"])
def test_duckstation_startup_observation_bounds_work_and_never_matches_cut_lines(
    bound: str,
) -> None:
    """Clipped framing, capped payload lines and unterminated lines never match."""
    if bound == "partial":
        output = DUCKSTATION_STDERR_HEADER + DUCKSTATION_QT_DISPLAY_FAILURE[:-1]
    elif bound == "bytes":
        output = (
            DUCKSTATION_STDERR_HEADER
            + b"x" * 65536
            + b"\n"
            + DUCKSTATION_RENDERER_FAILURE
        )
    else:
        output = (
            DUCKSTATION_STDERR_HEADER
            + b"private_unmatched_line\n" * 256
            + DUCKSTATION_RENDERER_FAILURE
        )
    value = duckstation_startup_observation(output)
    assert value["status"] == "unmatched"
    assert value["roles"] == []
    bytes_scanned, lines_scanned = value["bytes_scanned"], value["lines_scanned"]
    assert isinstance(bytes_scanned, int)
    assert 0 <= bytes_scanned <= DIAGNOSTIC_BYTE_LIMIT
    assert isinstance(lines_scanned, int)
    assert 0 <= lines_scanned <= DIAGNOSTIC_LINE_LIMIT
    assert value["truncated"] is (bound != "partial")
    assert value["partial_line"] is (bound != "lines")
    assert len(json.dumps(value)) < SMALL_PUBLIC_RECORD_LIMIT
    assert "private_" not in json.dumps(value)


@pytest.mark.parametrize("bound", ["bytes", "lines"])
def test_duckstation_startup_observation_keeps_latest_role_with_unrelated_preamble(
    bound: str,
) -> None:
    """Configgen prelude does not consume the selected stderr payload-line budget."""
    preamble = (
        b"private_configgen_prelude\n" * 3000 + b"x" * 65536 + b"\n"
        if bound == "bytes"
        else b"private_configgen_prelude\n" * 300
    )
    value = duckstation_startup_observation(
        preamble + DUCKSTATION_STDERR_HEADER + DUCKSTATION_SBI_WARNING
    )
    assert value["status"] == "matched"
    assert value["roles"] == ["duckstation-required-sbi-missing"]
    assert value["lines_scanned"] == 1
    assert value["truncated"] is (bound == "bytes")
    assert value["partial_line"] is (bound == "bytes")
    bytes_scanned = value["bytes_scanned"]
    assert isinstance(bytes_scanned, int)
    assert 0 < bytes_scanned <= DIAGNOSTIC_BYTE_LIMIT
    assert "private_" not in json.dumps(value)


def test_duckstation_startup_observation_skips_cut_first_source_shaped_line() -> None:
    """A byte-window cut cannot manufacture a complete stock stderr envelope."""
    apparent_record = DUCKSTATION_STDERR_HEADER + DUCKSTATION_RENDERER_FAILURE
    output = b"x" * 65536 + apparent_record
    # The latest window begins within the unterminated x prefix. Its first
    # physical line includes the apparent header and must be discarded whole.
    value = duckstation_startup_observation(output)
    assert value["status"] == "unmatched"
    assert value["roles"] == []
    assert value["truncated"] is True
    assert value["partial_line"] is True
    bytes_scanned, lines_scanned = value["bytes_scanned"], value["lines_scanned"]
    assert isinstance(bytes_scanned, int)
    assert bytes_scanned <= DIAGNOSTIC_BYTE_LIMIT
    assert isinstance(lines_scanned, int)
    assert lines_scanned <= DIAGNOSTIC_LINE_LIMIT


def test_duckstation_startup_observation_keeps_prior_role_at_payload_line_cap() -> None:
    """Keep the last complete known role when the selected payload reaches its cap."""
    value = duckstation_startup_observation(
        DUCKSTATION_STDERR_HEADER
        + DUCKSTATION_SBI_WARNING
        + b"private_unmatched_line\n" * 256
    )
    assert value["roles"] == ["duckstation-required-sbi-missing"]
    assert value["lines_scanned"] == DIAGNOSTIC_LINE_LIMIT
    assert value["truncated"] is True
    assert "private_" not in json.dumps(value)


@pytest.mark.parametrize("output", [None, b""])
def test_duckstation_startup_observation_distinguishes_unavailable_from_unmatched(
    output: bytes | None,
) -> None:
    """Distinguish missing output from an available stream containing no records."""
    assert duckstation_startup_observation(output) == {
        "status": "unavailable" if output is None else "unmatched",
        "roles": [],
        "bytes_scanned": 0,
        "lines_scanned": 0,
        "truncated": False,
        "partial_line": False,
    }
