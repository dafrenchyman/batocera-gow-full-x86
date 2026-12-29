"""Complete structured comparisons preserve order, multiplicity and scalar types."""

import copy

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.validation.audio_contracts import AudioObservationError
from batocera_gow.host.native.validation.structured_preservation import (
    assess_preservation,
)


def test_unordered_fields_keep_complete_items_duplicates_and_nested_order() -> None:
    """Keep duplicates and nested order when comparing declared unordered fields."""
    before: dict[str, object] = {
        "Mounts": [
            {"Source": "/a", "Destination": "/x", "RW": False},
            {"Source": "/a", "Destination": "/x", "RW": False},
        ],
        "argv": ["one", "two"],
        "chord": [1, 2],
        "layers": ["a", "b"],
    }
    unordered = frozenset({("Mounts",)})
    assert (
        assess_preservation(before, copy.deepcopy(before), unordered_paths=unordered)[
            "equivalent"
        ]
        is True
    )
    for key in ("argv", "chord", "layers"):
        after = copy.deepcopy(before)
        after[key] = list(reversed(sequence(after[key])))
        assert (
            assess_preservation(before, after, unordered_paths=unordered)["equivalent"]
            is False
        )
    mounts_before = [record(value) for value in sequence(before["Mounts"])]
    for mounts in (
        [mounts_before[0]],
        [mounts_before[0], {**mounts_before[1], "RW": True}],
    ):
        assert (
            assess_preservation(
                before, {**before, "Mounts": mounts}, unordered_paths=unordered
            )["equivalent"]
            is False
        )
    distinct = {
        "Mounts": [
            {"Source": "/a", "options": [1, 2]},
            {"Source": "/b", "options": [2, 1]},
        ]
    }
    assert (
        assess_preservation(
            distinct,
            {"Mounts": list(reversed(distinct["Mounts"]))},
            unordered_paths=unordered,
        )["equivalent"]
        is True
    )
    assert (
        assess_preservation(
            distinct,
            {"Mounts": [{"Source": "/a", "options": [2, 1]}, distinct["Mounts"][1]]},
            unordered_paths=unordered,
        )["equivalent"]
        is False
    )


@pytest.mark.parametrize("path", [("argv",), ("chord",), ("layers",), ("unknown",)])
def test_saved_annotations_cannot_declare_arbitrary_preservation_waivers(
    path: tuple[str, ...],
) -> None:
    """Refuse undeclared unordered paths rather than waive ordered differences."""
    with pytest.raises(AudioObservationError, match="Unsupported unordered"):
        assess_preservation(
            {"unknown": [1, 2]}, {"unknown": [2, 1]}, unordered_paths=frozenset({path})
        )


def test_unordered_resource_comparison_preserves_nested_scalar_types() -> None:
    """Distinguish nested bools from integers in complete unordered records."""
    before = {"Mounts": [{"Source": "/a", "future": {"levels": [True]}}]}
    after = {"Mounts": [{"Source": "/a", "future": {"levels": [1]}}]}
    assert (
        assess_preservation(before, after, unordered_paths=frozenset({("Mounts",)}))[
            "equivalent"
        ]
        is False
    )
