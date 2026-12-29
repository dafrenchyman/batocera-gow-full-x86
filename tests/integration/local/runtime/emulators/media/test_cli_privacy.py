"""Private media command-consumer contracts."""

import json
import os
import shutil
from pathlib import Path

import pytest

from batocera_gow.host.media import main as media_main


@pytest.fixture
def media_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copy the authenticated stock catalog and create one private ROM candidate."""
    for key in tuple(os.environ):
        if key.startswith("BATOCERA_GOW_"):
            monkeypatch.delenv(key)
    catalog = tmp_path / "tests/assets/media/stock-es_systems-v43.1.cfg"
    catalog.parent.mkdir(parents=True)
    shutil.copyfile(
        Path(__file__).parents[5] / "assets/media/stock-es_systems-v43.1.cfg",
        catalog,
    )
    (tmp_path / "roms/nes").mkdir(parents=True)
    (tmp_path / "roms/nes/private-title.nes").write_bytes(b"synthetic selected bytes")
    return tmp_path


def test_media_cli_select_reproduce_and_drift_keep_content_private(
    media_project: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The public CLI retains a private immutable choice, not ROM names or bytes."""
    record = media_project / "selection.json"
    common = ["--project-root", str(media_project)]
    assert media_main([*common, "catalog", "--system", "nes"]) == 0
    catalog = json.loads(capsys.readouterr().out)
    assert catalog["directory"] == "/userdata/roms/nes"
    assert catalog["extensions"] == [".nes", ".unif", ".unf", ".zip", ".7z"]
    assert catalog["backends"] == [
        ["libretro", "fceumm"],
        ["libretro", "mesen"],
        ["libretro", "nestopia"],
    ]
    select = [
        *common,
        "select",
        "--system",
        "nes",
        "--roms-view",
        str(media_project / "roms"),
        "--record",
        str(record),
    ]
    assert media_main(select) == 0
    output = capsys.readouterr().out
    assert json.loads(output) == {
        "status": "selected privately",
        "native_executed": False,
    }
    assert "private-title" not in output
    assert record.stat().st_mode & 0o777 == 0o600
    original = record.read_bytes()
    reproduce = [
        *common,
        "reproduce",
        "--roms-view",
        str(media_project / "roms"),
        "--record",
        str(record),
    ]
    assert media_main(reproduce) == 0
    assert json.loads(capsys.readouterr().out) == {
        "status": "private identity reproduced",
        "native_executed": False,
    }
    assert media_main(select) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "error"
    assert record.read_bytes() == original
    (media_project / "roms/nes/private-title.nes").write_bytes(b"modified media")
    assert media_main(reproduce) == 2
    failure = capsys.readouterr().out
    assert json.loads(failure)["status"] == "error"
    assert "private-title" not in failure
    assert str(media_project) not in failure
    assert record.read_bytes() == original
