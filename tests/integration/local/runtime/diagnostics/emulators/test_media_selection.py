"""Test media selection."""

import json
from pathlib import (
    Path,
)
from uuid import (
    UUID,
)

import pytest

from batocera_gow.common.records import (
    record,
)
from batocera_gow.runtime.selection import (
    profile_selection,
)
from batocera_gow.runtime.stock_contract import (
    StockContract,
)

from .disc_selection_fixtures import assert_media_metadata_preserved
from .media_resources import FAILURE_EXIT, PRIVATE_FILE_MODE, RANDOM_UUID_VERSION
from .media_selection_fixtures import select


@pytest.mark.parametrize("profile", ["batocera-v43.1-generic", "batocera-v44-v3"])
def test_selected_release_catalog_reaches_real_isolated_probe_and_exact_replay(
    tmp_path: Path, pytestconfig: pytest.Config, profile: str
) -> None:
    """Both complete stock inputs compose with the actual selection subprocess."""
    selection = profile_selection(profile)
    contract = StockContract(selection)
    catalog = pytestconfig.rootpath / "tests/assets/media" / contract.catalog_asset
    library = tmp_path / "library"
    (library / "nes").mkdir(parents=True)
    media = library / "nes/private-title.nes"
    original = b"Synthetic selection bytes, not a playable ROM"
    media.write_bytes(original)
    media.chmod(0o444)
    before = media.stat()
    code, value = select(
        output=tmp_path / "first",
        library=library,
        reproduction=tmp_path / "absent",
        catalog=catalog,
        profile=profile,
    )
    assert code == 0
    assert value["selected"] is True
    report = record(value["report"])
    assert report["image_selection"] == selection.record()
    assert record(report["media"])["catalog_id"] == contract.catalog_id
    assert "private-title" not in json.dumps(report)
    assert str(library) not in json.dumps(report)
    saved = tmp_path / "first/selection.json"
    assert saved.stat().st_mode & 0o777 == PRIVATE_FILE_MODE
    code, replayed = select(
        output=tmp_path / "replayed",
        library=library,
        reproduction=saved,
        catalog=catalog,
        required=True,
        profile=profile,
    )
    assert code == 0
    assert replayed["selected"] is True
    assert (tmp_path / "replayed/selection.json").read_bytes() == saved.read_bytes()
    assert media.read_bytes() == original
    assert_media_metadata_preserved((media,), {media.name: before})
    # A compatible alternative cannot replace a changed recorded selection.
    media.unlink()
    media.write_bytes(b"Changed identity")
    (library / "nes/alternative.nes").write_bytes(b"Never reroll to this entry")
    code, refused = select(
        output=tmp_path / "refused",
        library=library,
        reproduction=saved,
        catalog=catalog,
        required=True,
        profile=profile,
    )
    assert code == FAILURE_EXIT
    assert refused == {"failure": "MediaError"}
    assert not (tmp_path / "refused/selection.json").exists()


@pytest.mark.parametrize("contents", ["absent", "empty", "unsupported"])
def test_absence_alone_skips_and_leaves_native_consumption_untested(
    tmp_path: Path, contents: str, stock_catalog: Path
) -> None:
    """Keep absent or unsupported media separate from native-consumption proof."""
    library = tmp_path / "library"
    library.mkdir()
    if contents != "absent":
        (library / "nes").mkdir()
    if contents == "unsupported":
        (library / "nes/notes.txt").write_text("Not media", encoding="utf-8")
    code, value = select(
        tmp_path / "output", library, tmp_path / "no-record", catalog=stock_catalog
    )
    report = record(value["report"])
    assert code == 0
    assert value["selected"] is False
    assert report["status"] == "skipped-no-media"
    assert report["reason"] == "Skipped: no compatible mounted media"
    assert record(report["native_device_consumption"])["status"] == "untested"
    assert not (tmp_path / "output/selection.json").exists()


def test_eligible_bytes_are_not_promoted_to_a_working_native_case(
    tmp_path: Path,
    stock_catalog: Path,
) -> None:
    """Retain private media identity without claiming the selected game works."""
    library = tmp_path / "library"
    (library / "nes").mkdir(parents=True)
    (library / "nes/private-title.nes").write_bytes(b"Synthetic non-ROM bytes")
    code, value = select(
        tmp_path / "first", library, tmp_path / "no-record", catalog=stock_catalog
    )
    assert code == 0
    assert value["selected"] is True
    report = record(value["report"])
    assert report["status"] == "failed"
    public_identity = record(report["media"])["identity"]
    assert isinstance(public_identity, str)
    assert UUID(public_identity).version == RANDOM_UUID_VERSION
    assert record(report["native_device_consumption"])["status"] == "untested"
    serialized = json.dumps(report)
    assert "private-title" not in serialized
    assert str(library) not in serialized
    selection = tmp_path / "first/selection.json"
    assert selection.stat().st_mode & 0o777 == PRIVATE_FILE_MODE
    private = record(json.loads(selection.read_bytes()))
    assert private["identity"] == public_identity
    assert private["entry"] == "nes/private-title.nes"
    assert private["members"]
    code, reproduced = select(
        tmp_path / "second", library, selection, catalog=stock_catalog, required=True
    )
    assert code == 0
    assert reproduced["selected"] is True
    assert record(record(reproduced["report"])["media"])["identity"] == public_identity
    assert (tmp_path / "second/selection.json").read_bytes() == selection.read_bytes()


@pytest.mark.parametrize(
    ("case", "system", "filename"),
    [
        ("snes-snes9x", "snes", "selected.sfc"),
        ("megadrive-genesisplusgx", "megadrive", "selected.md"),
        ("atari2600-stella", "atari2600", "selected.a26"),
    ],
)
def test_remaining_libretro_packaged_selection_and_reproduction_are_case_local(
    tmp_path: Path, case: str, system: str, filename: str, stock_catalog: Path
) -> None:
    """Actual probe selection preserves stock route and private identity, not proof."""
    library = tmp_path / "library"
    folder = library / system
    folder.mkdir(parents=True)
    media = folder / filename
    media.write_bytes(b"Synthetic non-ROM bytes")
    code, value = select(
        tmp_path / "first",
        library,
        tmp_path / "no-record",
        catalog=stock_catalog,
        case=case,
    )
    assert code == 0
    assert value["selected"] is True
    report = record(value["report"])
    assert report["case"] == case
    assert report["system"] == system
    assert report["status"] == "failed"
    assert record(report["native_device_consumption"])["status"] == "untested"
    assert filename not in json.dumps(report)
    original = tmp_path / "first/selection.json"
    selected = record(json.loads(original.read_bytes()))
    assert selected["system"] == system
    assert selected["entry"] == system + "/" + filename
    code, value = select(
        tmp_path / "reproduced",
        library,
        original,
        catalog=stock_catalog,
        case=case,
        required=True,
    )
    assert code == 0
    assert value["selected"] is True
    assert (
        tmp_path / "reproduced/selection.json"
    ).read_bytes() == original.read_bytes()
    media.unlink()
    code, value = select(
        tmp_path / "changed",
        library,
        original,
        catalog=stock_catalog,
        case=case,
        required=True,
    )
    assert code == FAILURE_EXIT
    assert "failure" in value
    code, value = select(
        tmp_path / "absent",
        library,
        tmp_path / "no-record",
        catalog=stock_catalog,
        case=case,
    )
    assert code == 0
    assert value["selected"] is False
    absent = record(value["report"])
    assert absent["case"] == case
    assert absent["system"] == system
    assert absent["status"] == "skipped-no-media"
    assert record(absent["native_device_consumption"])["status"] == "untested"


@pytest.mark.parametrize(
    "case",
    ["snes-fceumm", "megadrive-picodrive", "atari2600-stella2014", "psx-pcsx_rearmed"],
)
def test_unsupported_packaged_case_cannot_select_media(
    tmp_path: Path, case: str, stock_catalog: Path
) -> None:
    """A stock-advertised alternative is not an implemented exit case."""
    library = tmp_path / "library"
    library.mkdir()
    code, value = select(
        tmp_path / "output",
        library,
        tmp_path / "no-record",
        catalog=stock_catalog,
        case=case,
    )
    assert code == FAILURE_EXIT
    assert value == {"failure": "ValueError"}
    assert not (tmp_path / "output/selection.json").exists()


def test_nes_reproduction_cannot_skip_or_reroll_snes(
    tmp_path: Path, stock_catalog: Path
) -> None:
    """A valid other-system record fails even when the requested folder is empty."""
    library = tmp_path / "library"
    (library / "nes").mkdir(parents=True)
    (library / "nes/selected.nes").write_bytes(b"Synthetic non-ROM bytes")
    code, _ = select(
        tmp_path / "nes", library, tmp_path / "no-record", catalog=stock_catalog
    )
    assert code == 0
    (library / "snes").mkdir()
    code, value = select(
        tmp_path / "snes",
        library,
        tmp_path / "nes/selection.json",
        catalog=stock_catalog,
        case="snes-snes9x",
        required=True,
    )
    assert code == FAILURE_EXIT
    assert value["failure"] == "ProbeError"
    assert not (tmp_path / "snes/selection.json").exists()


@pytest.mark.parametrize("contents", ["absent", "unsupported"])
def test_duckstation_stock_disc_absence_stays_untested(
    tmp_path: Path, contents: str, stock_catalog: Path
) -> None:
    """A loose SDK executable is not stock PS1 disc media."""
    library = tmp_path / "library"
    library.mkdir()
    if contents == "unsupported":
        (library / "psx").mkdir()
        (library / "psx/private-title.psexe").write_bytes(b"Synthetic executable")
    code, value = select(
        tmp_path / "output",
        library,
        tmp_path / "no-record",
        catalog=stock_catalog,
        case="psx-duckstation",
    )
    assert code == 0
    assert value["selected"] is False
    report = record(value["report"])
    assert report["case"] == "psx-duckstation"
    assert report["system"] == "psx"
    assert report["backend"] == "duckstation"
    assert report["status"] == "skipped-no-media"
    assert report["reason"] == "Skipped: no compatible mounted media"
    assert record(report["native_device_consumption"])["status"] == "untested"
    assert not (tmp_path / "output/selection.json").exists()
