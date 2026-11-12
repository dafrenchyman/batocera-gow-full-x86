"""Exercise the owned application through the consumer's real pytest process."""

import runpy


def test_result() -> None:
    """The default application branch produces the consumer's expected result."""
    result = runpy.run_path("src/batocera_gow/application.py")["result"]
    assert result == 2
