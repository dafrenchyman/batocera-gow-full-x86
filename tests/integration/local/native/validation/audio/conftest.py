"""Complete original selected-server Pulse query fixture."""

import pytest

from tests.integration.local.native.validation.audio.fixtures import (
    pulse_response as full_pulse_response,
)


@pytest.fixture
def pulse_response() -> dict[str, object]:
    """Supply complete sanitized selected-server responses."""
    return full_pulse_response()
