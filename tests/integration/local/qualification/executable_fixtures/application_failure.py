"""Make the synthetic checkout's real pytest phase fail before later phases."""

import pytest


def test_failure() -> None:
    """Fail deliberately to exercise the qualification phase barrier."""
    pytest.fail("intentional qualification failure")


if __name__ == "__main__":
    test_failure()
