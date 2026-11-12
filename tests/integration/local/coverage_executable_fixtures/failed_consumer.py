"""Make a real consumer test fail so measurement cannot publish a receipt."""

import pytest


def test_result() -> None:
    """Fail inside pytest rather than synthesizing a failed measurement record."""
    pytest.fail("intentional consumer failure")
