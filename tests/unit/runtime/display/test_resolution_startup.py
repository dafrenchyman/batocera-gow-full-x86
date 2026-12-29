"""Establish real native producer pixels before ordinary output consumers."""

import json

import pytest

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.resolution_adapter import ResolutionAdapter

from .backend import Backend


@pytest.mark.parametrize("refresh", [60, 120])
def test_startup_establishes_real_producer_pixels_before_queries(
    backend: Backend, refresh: int
) -> None:
    """Resize the discovered raw0 output, not the nominal producer rate."""
    path = backend.root / "state.json"
    expected = json.loads(path.read_text(encoding="utf-8"))
    expected[0]["name"] = "nested-discovered"
    path.write_text(json.dumps(expected), encoding="utf-8")
    expected[0]["modes"][0].update(width=1920, height=1080)
    (backend.root / "next-state.json").write_text(
        json.dumps(expected), encoding="utf-8"
    )
    adapter = ResolutionAdapter(
        mode=ProducerMode(width=1920, height=1080, refresh=refresh),
        backend=backend.command,
        environment=backend.environment,
    )
    result = adapter.synchronize_startup()
    assert result.returncode == 0
    assert json.loads(path.read_text(encoding="utf-8")) == expected
    assert backend.commands() == [
        ["--json"],
        ["--output", "nested-discovered", "--custom-mode", "1920x1080"],
        ["--json"],
    ]
    assert backend.receipts()[0]["verified"] is True
    actual = json.loads(adapter.query(json_output=True).stdout)
    assert actual[0]["modes"][0]["refresh"] == refresh
    assert json.loads(path.read_text(encoding="utf-8"))[0]["modes"][0]["refresh"] == 0


def test_startup_matching_output_is_independently_verified_without_apply(
    backend: Backend,
) -> None:
    """Already matching real pixels need two reads, not a no-op mutation."""
    path = backend.root / "state.json"
    before = path.read_bytes()
    result = backend.adapter(120).synchronize_startup()
    assert result.returncode == 0
    assert backend.commands() == [["--json"], ["--json"]]
    assert path.read_bytes() == before
    assert not (backend.root / "applied").exists()
    receipt = backend.receipts()[0]
    assert receipt["before"] == receipt["after"]
    assert receipt["verified"] is True
    assert receipt["forwarded"] == []
