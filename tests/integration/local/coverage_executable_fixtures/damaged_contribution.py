"""Leave a real damaged contribution for the consumer's combine operation."""

import sqlite3
from pathlib import Path

from coverage import Coverage, CoverageData


def test_contribution() -> None:
    """Damage the selected shard while retaining its bytes for later comparison."""
    measurement = Coverage.current()
    assert measurement is not None
    measurement.json_report(outfile="coverage.json")
    data = CoverageData(".coverage.contribution")
    data.add_arcs({"src/batocera_gow/application.py": []})
    data.write()
    fragment = Path("fragment-kind").read_text(encoding="utf-8")
    if fragment == "missing-schema":
        with sqlite3.connect(data.data_filename()) as connection:
            connection.execute("DELETE FROM coverage_schema")
    elif fragment == "empty":
        Path(data.data_filename()).write_bytes(b"")
    else:
        Path(data.data_filename()).write_bytes(b"truncated")
    before = Path(data.data_filename()).read_bytes()
    Path("fragment-before").write_bytes(before)
