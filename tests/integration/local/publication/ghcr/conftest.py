"""Feature-specific adapters for owned disk and loopback TLS fixtures."""

import ssl
from pathlib import Path

import pytest

from .fixtures import Case, create_case
from .tls_fixture import create_loopback_tls


@pytest.fixture
def case(tmp_path: Path) -> Case:
    """Allocate the original private tiny-layer fixture for this test."""
    return create_case(tmp_path)


@pytest.fixture
def loopback_tls(tmp_path: Path) -> tuple[Path, ssl.SSLContext]:
    """Supply only the maintained owned loopback certificate and server context."""
    return create_loopback_tls(tmp_path)
