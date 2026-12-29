"""Preserve native captures admission and original failure contracts."""

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.validation.captures import png_identity
from tests.integration.local.native.validation.evidence_fixtures import fixture_png


def test_png_validation_rejects_empty_forged_and_corrupt_capture() -> None:
    """A .png filename or signature alone supplies no accepted capture."""
    assert png_identity(fixture_png()) == (1, 1)
    for value in (
        b"",
        b"\x89PNG\r\n\x1a\n",
        fixture_png()[:-1],
        fixture_png()[:30] + b"x" + fixture_png()[31:],
    ):
        with pytest.raises(NativeError):
            png_identity(value)
