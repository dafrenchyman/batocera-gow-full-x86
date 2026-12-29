"""Test xemu media."""

import json
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .media_resources import FAILURE_EXIT, HELPERS
from .media_selection_fixtures import select


def test_xemu_packaged_selection_preserves_private_disc_and_absence(
    tmp_path: Path,
    stock_catalog: Path,
) -> None:
    """Real stock-format selection/reproduction never asserts boot or guest input."""
    library = tmp_path / "library"
    folder = library / "xbox"
    folder.mkdir(parents=True)
    (folder / "default.xbe").write_bytes(b"Not a supported stock launch format")
    code, value = select(
        tmp_path / "absent",
        library,
        tmp_path / "no-record",
        catalog=stock_catalog,
        case="xbox-xemu",
    )
    assert code == 0
    assert value["selected"] is False
    assert record(value["report"])["status"] == "skipped-no-media"
    media = folder / "selected.iso"
    media.write_bytes(b"Synthetic selection bytes, not an XISO or native proof")
    code, value = select(
        tmp_path / "first",
        library,
        tmp_path / "no-record",
        catalog=stock_catalog,
        case="xbox-xemu",
    )
    assert code == 0
    assert value["selected"] is True
    report = record(value["report"])
    assert report["case"] == "xbox-xemu"
    assert report["backend"] == "xemu"
    assert report["status"] == "failed"
    assert "selected.iso" not in json.dumps(report)
    selection = tmp_path / "first/selection.json"
    code, value = select(
        tmp_path / "second",
        library,
        selection,
        catalog=stock_catalog,
        required=True,
        case="xbox-xemu",
    )
    assert code == 0
    assert value["selected"] is True
    assert (tmp_path / "second/selection.json").read_bytes() == selection.read_bytes()
    media.write_bytes(b"Changed content must not be rerolled")
    code, value = select(
        tmp_path / "changed",
        library,
        selection,
        catalog=stock_catalog,
        required=True,
        case="xbox-xemu",
    )
    assert code == FAILURE_EXIT
    assert value["failure"] == "MediaError"


@pytest.mark.parametrize(
    "condition",
    [
        "missing-seed",
        "wrong-seed",
        "symlink-save",
        "existing-hdd",
        "existing-eeprom",
        "existing-config",
    ],
)
def test_xemu_hdd_refuses_unqualified_inputs_and_existing_or_escaped_state(
    tmp_path: Path, condition: str
) -> None:
    """Actual filesystem refusals preserve foreign state and never seed from it."""
    userdata = tmp_path / "userdata"
    occupied: Path | None = None
    userdata.mkdir()
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    sentinel = foreign / "keep"
    sentinel.write_bytes(b"Unrelated state must survive")
    seed = tmp_path / "seed.qcow2"
    if condition != "missing-seed":
        seed.write_bytes(b"Unqualified seed")
    if condition == "symlink-save":
        (userdata / "saves").symlink_to(foreign, target_is_directory=True)
    elif condition in ("existing-hdd", "existing-eeprom", "existing-config"):
        relative = {
            "existing-hdd": "saves/xbox/xbox_hdd.qcow2",
            "existing-eeprom": "saves/xbox/xemu_eeprom.bin",
            "existing-config": "system/configs/xemu/xemu.toml",
        }[condition]
        occupied = userdata / relative
        occupied.parent.mkdir(parents=True)
        occupied.write_bytes(b"Preexisting state must not be overwritten")
    original_seed = seed.read_bytes() if seed.exists() else None
    completed = subprocess.run(  # noqa: S603  # Fixed probe; owned userdata and seed.
        [
            sys.executable,
            "-I",
            str(HELPERS / "prepare_xemu_hdd.py"),
            str(userdata),
            str(seed),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == FAILURE_EXIT
    assert "failure" in record(json.loads(completed.stdout))
    assert sentinel.read_bytes() == b"Unrelated state must survive"
    if original_seed is not None:
        assert seed.read_bytes() == original_seed
    if occupied is not None:
        assert occupied.read_bytes() == b"Preexisting state must not be overwritten"
    else:
        assert not (userdata / "saves/xbox/xbox_hdd.qcow2").exists()
