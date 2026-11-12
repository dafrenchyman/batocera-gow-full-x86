"""Create the contribution later changed by a consumer pytest plugin."""

from coverage import CoverageData


def test_contribution() -> None:
    """Write a valid shard before its original bytes change during combine."""
    data = CoverageData(".coverage.changing")
    data.add_arcs({"src/batocera_gow/application.py": []})
    data.write()
