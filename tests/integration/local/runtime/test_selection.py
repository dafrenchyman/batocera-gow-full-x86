"""Release/profile identities and immutable packaged configuration boundaries."""

import json
import os
from pathlib import Path

import pytest

from batocera_gow.runtime.selection import ImageSelection, profile_selection


def test_profiles_share_source_without_colliding() -> None:
    """One exact source builds distinct release/variant immutable references."""
    old = profile_selection("batocera-v43.1-generic")
    new = profile_selection("batocera-v44-v3")
    assert old.immutable_tag("a" * 32) == "batocera-v43.1-generic-build-" + "a" * 32
    assert new.immutable_tag("a" * 32) == "batocera-v44-v3-build-" + "a" * 32
    assert old.immutable_tag("b" * 32) != new.immutable_tag("b" * 32)
    assert old.python_minor == (3, 12)
    assert new.python_minor == (3, 14)


@pytest.mark.parametrize(
    "selection",
    [
        ("44", "generic", "stock-labwc"),
        ("44", "v3", "xwayland-openbox"),
        ("43.1", "v3", "stock-labwc"),
        ("45", "v3", "stock-labwc"),
    ],
)
def test_unsupported_combinations_refuse(selection: tuple[str, str, str]) -> None:
    """CPU level and installed binaries cannot silently select another integration."""
    with pytest.raises(ValueError, match="Unsupported"):
        ImageSelection(*selection)


@pytest.mark.parametrize("build_id", ["a" * 40, "b" * 64, "", "G" * 32])
def test_invalid_build_ids_refuse(build_id: str) -> None:
    """A build name is a UUID hex attempt identifier, not a source digest."""
    with pytest.raises(ValueError, match="build attempt identity"):
        profile_selection("batocera-v44-v3").immutable_tag(build_id)


def test_missing_selection_does_not_assume_old_release() -> None:
    """Historical source-only records are not relabeled as new build evidence."""
    with pytest.raises(ValueError, match="Missing"):
        ImageSelection.from_record({"release": "43.1"})
    with pytest.raises(ValueError, match="Unsupported"):
        profile_selection("batocera-v44-generic")


def test_configuration_refuses_writable_or_linked_files(tmp_path: Path) -> None:
    """Unsafe configuration cannot authorize state initialization or display startup."""
    path = tmp_path / "image-selection.json"
    path.write_text(
        json.dumps(
            {"release": "44", "cpu_variant": "v3", "display_backend": "stock-labwc"}
        ),
        encoding="utf-8",
    )
    path.chmod(0o666)
    with pytest.raises(ValueError, match="Unsafe"):
        ImageSelection.load(path)
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="Unsafe"):
        ImageSelection.load(link)
    path.chmod(0o644)
    if os.getuid() == 0:
        assert ImageSelection.load(path).release == "44"
    else:
        with pytest.raises(ValueError, match="Unsafe"):
            ImageSelection.load(path)
