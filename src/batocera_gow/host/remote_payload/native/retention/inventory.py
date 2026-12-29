"""Original-resource inventory inspection without removal authority."""

import json
from collections import Counter
from collections.abc import Iterator
from itertools import chain, zip_longest

from batocera_gow.common.records import (
    text,
)

_INVENTORY_PATH_DEPTH = 12


_INVENTORY_PATH_BYTES = 256


def _inventory_mounts_equal(before: object, after: object) -> bool:
    """Compare complete Moby inspect mount records, including duplicate counts."""
    if (
        not isinstance(before, list)
        or not isinstance(after, list)
        or len(before) != len(after)
        or not all(isinstance(mount, dict) for mount in before)
        or not all(isinstance(mount, dict) for mount in after)
    ):
        return False
    # Inspect builds this array from a Go map. Sort object keys, not nested
    # arrays, and keep scalar types distinct (e.g. false is not 0).
    return Counter(json.dumps(mount, sort_keys=True) for mount in before) == Counter(
        json.dumps(mount, sort_keys=True) for mount in after
    )


def _inventory_field_paths(
    before: object, after: object, path: tuple[str | int, ...]
) -> Iterator[tuple[str | int, ...] | None]:
    """Locate changed JSON fields, keeping list indices and literal object keys."""
    if before == after:
        return
    if len(path) == _INVENTORY_PATH_DEPTH:
        yield None
    elif isinstance(before, dict) and isinstance(after, dict):
        for key, value in before.items():
            if key in after:
                yield from _inventory_field_paths(
                    before=value, after=after[key], path=(*path, key)
                )
            else:
                yield (*path, key)
        for key in after:
            if key not in before:
                yield (*path, key)
    elif isinstance(before, list) and isinstance(after, list):
        pairs = zip_longest(before, after, fillvalue=object())
        for index, (left, right) in enumerate(pairs):
            yield from _inventory_field_paths(
                before=left, after=right, path=(*path, index)
            )
    else:
        yield path


def _inventory_row_paths(
    before: dict[str, object], after: dict[str, object]
) -> Iterator[tuple[str | int, ...] | None]:
    """Locate changed fields without assigning unstable indices to inspect mounts."""
    if not _inventory_mounts_equal(before.get("Mounts"), after.get("Mounts")):
        yield ("Mounts",)
    for key, value in before.items():
        if key == "Mounts":
            continue
        if key in after:
            yield from _inventory_field_paths(
                before=value, after=after[key], path=(key,)
            )
        else:
            yield (key,)
    for key in after:
        if key not in before and key != "Mounts":
            yield (key,)


def inventory_difference(
    before: list[dict[str, object]], after: list[dict[str, object]]
) -> dict[str, object]:
    """Describe the strict comparison without copying any inspected field values."""
    opening = {text(row["Id"]): row for row in before}
    closing = {text(row["Id"]): row for row in after}
    missing = [identifier for identifier in opening if identifier not in closing]
    added = [identifier for identifier in closing if identifier not in opening]
    common_open = [identifier for identifier in opening if identifier in closing]
    common_close = [identifier for identifier in closing if identifier in opening]
    row_limit = 16
    path_limit = 8
    truncated = max(len(missing), len(added)) > row_limit
    changed: list[dict[str, object]] = []
    for identifier in common_open:
        field_paths = _inventory_row_paths(opening[identifier], closing[identifier])
        first = next(field_paths, ())
        if first == ():
            continue
        if len(changed) == row_limit:
            truncated = True
            break
        paths = []
        for index, path in enumerate(chain((first,), field_paths)):
            if index == path_limit:
                truncated = True
                break
            if (
                path is None
                or any(
                    isinstance(part, str) and len(part) > _INVENTORY_PATH_BYTES
                    for part in path
                )
                or len(json.dumps(path)) > _INVENTORY_PATH_BYTES
            ):
                truncated = True
            else:
                paths.append(path)
        changed.append({"id": identifier, "field_paths": paths})
    return {
        "missing": missing[:row_limit],
        "added": added[:row_limit],
        "changed": changed,
        "order_changed": common_open != common_close,
        "truncated": truncated,
    }
