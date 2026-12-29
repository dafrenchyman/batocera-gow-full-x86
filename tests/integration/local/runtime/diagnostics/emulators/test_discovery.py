"""Test discovery."""

import errno
import json
import os
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .discovery_fixtures import discover, observe_discovery
from .media_resources import PUBLIC_RECORD_LIMIT


def test_forwarded_readable_device_without_metadata_is_not_sdl_discovery(
    tmp_path: Path,
) -> None:
    """Require actual SDL discovery even when the event node itself is readable."""
    value = discover(tmp_path, [[], ["/dev/zero", None], ["/dev/null"]])
    assert value["matches"] == [None, None, 1]
    device = record(value["device"])
    assert device["node"] == {"status": "opened", "identity_matches": True}
    assert device["udev"] == {"status": "missing"}
    sdl = record(value["sdl"])
    expected_polls = 3
    assert sdl["polls"] == expected_polls
    assert record(sdl["first"])["joysticks"] == 0
    assert record(sdl["latest"])["matching_index"] == 0
    assert "private SDL diagnostic" not in json.dumps(value)


def test_discovery_failure_keeps_only_bounded_first_and_latest_observations(
    tmp_path: Path,
) -> None:
    """Retain bounded first and latest discovery evidence without exporting paths."""
    missing = str(tmp_path / "private-path-must-not-be-exported")
    polls: list[list[str | None]] = [[None]] * 250
    polls.append([missing])
    value = discover(tmp_path, polls)
    assert value["matches"] == [None] * 250 + ["os-error"]
    evidence = record(value["sdl"])
    assert evidence["polls"] == len(polls)
    assert set(evidence) == {"polls", "first", "latest"}
    assert record(evidence["first"])["pathless"] == 1
    assert record(evidence["latest"])["path_stat_errno"] == errno.ENOENT
    assert "private-path" not in json.dumps(value)
    assert len(json.dumps(evidence)) < PUBLIC_RECORD_LIMIT


def test_udev_observation_exports_only_exact_classification_flags(
    tmp_path: Path,
) -> None:
    """Export only fixed udev classifications, never arbitrary property values."""
    value = discover(
        tmp_path,
        [[]],
        metadata=(
            b"E:ID_INPUT=1\nE:ID_INPUT_JOYSTICK=1\n"
            b"E:ID_INPUT_KEY=private-value\nE:PRIVATE=private-value\n"
            b"E:ID_CLASS=joystick\n"
        ),
    )
    metadata = record(record(value["device"])["udev"])
    assert metadata["status"] == "read"
    properties = record(metadata["properties"])
    assert properties["ID_INPUT"] == "1"
    assert properties["ID_INPUT_JOYSTICK"] == "1"
    assert properties["ID_INPUT_KEY"] == "other"
    assert properties["ID_INPUT_KEYBOARD"] == "absent"
    assert properties["ID_CLASS"] == "joystick"
    assert value["matches"] == [None]
    assert "private-value" not in json.dumps(value)


@pytest.mark.parametrize("failure", ["oversize", "duplicate", "symlink", "wrong-node"])
def test_metadata_and_node_observations_do_not_authorize_a_discovery_match(
    tmp_path: Path, failure: str
) -> None:
    """Keep unsafe metadata and mismatched node identities from authorizing input."""
    metadata = {
        "oversize": b"E:ID_INPUT_JOYSTICK=1\n" + b"x" * 4096,
        "duplicate": b"E:ID_INPUT_JOYSTICK=1\nE:ID_INPUT_JOYSTICK=1\n",
        "symlink": b"E:ID_INPUT_JOYSTICK=1\n",
        "wrong-node": b"E:ID_INPUT_JOYSTICK=1\n",
    }[failure]
    value = discover(
        tmp_path,
        [[]],
        metadata=metadata,
        node="/dev/zero" if failure == "wrong-node" else "/dev/null",
    )
    device = record(value["device"])
    if failure == "oversize":
        assert device["udev"] == {"status": "oversize"}
    elif failure == "duplicate":
        properties = record(record(device["udev"])["properties"])
        assert properties["ID_INPUT_JOYSTICK"] == "ambiguous"
    elif failure == "wrong-node":
        assert record(device["node"])["identity_matches"] is False
    else:
        data = tmp_path / "udev-data"
        identifier = Path("/dev/null").stat().st_rdev
        path = data / f"c{os.major(identifier)}:{os.minor(identifier)}"
        target = tmp_path / "private-foreign-record"
        path.rename(target)
        path.symlink_to(target)
        observed = observe_discovery(data, [[]])
        assert record(record(observed["device"])["udev"])["status"] == "unavailable"
        assert target.read_bytes() == metadata
        assert path.is_symlink()
    assert value["matches"] == [None]
