"""Type-sensitive complete structured preservation comparisons."""

from collections.abc import Mapping

from batocera_gow.host.native.validation.audio_contracts import AudioObservationError


def _equal_unordered(
    left: list[object],
    right: list[object],
    path: tuple[str, ...],
    unordered: frozenset[tuple[str, ...]],
) -> bool:
    """Match complete unordered items one to one, preserving multiplicity."""
    if len(left) != len(right):
        return False
    unmatched = list(right)
    for item in left:
        for index, candidate in enumerate(unmatched):
            if structured_equal(
                left=item, right=candidate, path=(*path, "*"), unordered=unordered
            ):
                unmatched.pop(index)
                break
        else:
            return False
    return True


def structured_equal(
    left: object,
    right: object,
    path: tuple[str, ...],
    unordered: frozenset[tuple[str, ...]],
) -> bool:
    """Compare complete records with exact scalar types and declared unordered paths."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            structured_equal(
                left=left[key],
                right=right[key],
                path=(*path, str(key)),
                unordered=unordered,
            )
            for key in left
        )
    if isinstance(left, list) and isinstance(right, list):
        if path in unordered:
            return _equal_unordered(
                left=left, right=right, path=path, unordered=unordered
            )
        return len(left) == len(right) and all(
            structured_equal(left=a, right=b, path=(*path, "*"), unordered=unordered)
            for a, b in zip(left, right, strict=True)
        )
    return left == right


def assess_preservation(
    before: Mapping[str, object],
    after: Mapping[str, object],
    *,
    unordered_paths: frozenset[tuple[str, ...]] = frozenset(),
) -> dict[str, object]:
    """Compare complete structured facts with only explicitly unordered lists.

    This assessment supplies no waiver. Unknown changed keys, fields and list
    multiplicity refuse. Callers keep original comparisons and failure status.
    Only the inspected Docker Mounts array is a supported resource declaration;
    callers cannot supply arbitrary paths to normalize away meaningful order.
    """
    if not unordered_paths <= frozenset({("Mounts",)}):
        message = "Unsupported unordered preservation declaration"
        raise AudioObservationError(message)
    return {
        "schema": 1,
        "rule": "complete-structured-content-v1",
        "equivalent": structured_equal(
            left=before, right=after, path=(), unordered=unordered_paths
        ),
    }
