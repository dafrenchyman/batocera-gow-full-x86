"""Contribute a schema-valid shard with no executed application arcs."""

from coverage import CoverageData


def test_zero_contribution() -> None:
    """Record the unimported module without claiming it executed."""
    data = CoverageData(".coverage.zero")
    try:
        data.add_arcs({"src/batocera_gow/unimported.py": []})
        data.write()
    finally:
        data.close(force=True)
