"""Exercise the synthetic checkout's application through its actual file layout."""

import runpy


def test_answer() -> None:
    """Measure the application without resolving the installed real package."""
    observed = runpy.run_path("src/batocera_gow/application.py")
    assert observed["answer"] == 42


if __name__ == "__main__":
    test_answer()
