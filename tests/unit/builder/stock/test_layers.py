"""Validate whole-root layer collision policy without I/O."""

from batocera_gow.builder.stock import layers


def test_root_conflicts_only_allow_two_real_directories() -> None:
    """Shared directory metadata is legal; all other root collisions fail."""
    assert (
        layers.path_conflicts({"usr": True, "usr/lib/core": False}, {"usr": True}) == []
    )
    assert layers.path_conflicts(
        {"usr": True, "link": False}, {"usr": False, "link": False}
    ) == ["link", "usr"]
