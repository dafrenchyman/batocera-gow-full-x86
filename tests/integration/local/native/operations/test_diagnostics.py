"""Test diagnostics."""

import errno
import json
import os
import stat
from pathlib import Path

import pytest

import batocera_gow.common.files as native_files
import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.native import target
from batocera_gow.host.remote_payload.native.observations.failures import (
    InspectionError,
)
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.emulators.media.discovery import inspect_media
from batocera_gow.runtime.emulators.media.records import read_selection, write_selection
from batocera_gow.runtime.emulators.media.selection import select_media
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.native.observations.protocol_fixtures import (
    CONTAINER,
    OWNER_KEY,
    ProcessTranscript,
    allow_owned,
    native_container,
)


@pytest.mark.parametrize("image_profile", ["batocera-v43.1-generic", "batocera-v44-v3"])
def test_native_seed_replays_the_exact_record_at_the_default_guest_path(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    monkeypatch: pytest.MonkeyPatch,
    pytestconfig: pytest.Config,
    image_profile: str,
) -> None:
    """The strict guest reader accepts the disposable home's actual seeded record."""
    request, home, boundary = native_run
    allow_owned(boundary, home)
    packaged = profile_selection(image_profile)
    catalog = pytestconfig.rootpath / "tests/assets/media"
    catalog /= StockContract(packaged).catalog_asset
    roms = home / "userdata/roms"
    (roms / "nes").mkdir(parents=True)
    (roms / "nes/a.nes").write_bytes(b"other eligible content")
    (roms / "nes/b.nes").write_bytes(b"recorded content")
    exact = select_media(
        inspect_media(load_catalog(catalog, selection=packaged).system("nes"), roms),
        lambda count: count - 1,
    )
    assert exact.entry == "nes/b.nes"
    saved = home.parent.parent / "saved.json"
    write_selection(saved, exact)
    requested = json.loads(saved.read_bytes())
    request.update(packaged.record())
    request.update(action="seed_selection", system="nes", selection=requested)

    control = home / ".native-control"
    control_before = control.stat()
    assert target.Operations(request).dispatch() == {"seeded": True}
    probe = EmulatorProbe(home / ".native-evidence", image_selection=packaged)
    seeded = home / probe.reproduction.relative_to("/home/retro")
    assert json.loads(seeded.read_bytes()) == requested
    for path, mode in ((seeded, 0o600), (seeded.parent, 0o700)):
        info = path.stat()
        assert (info.st_uid, info.st_gid) == (request["uid"], request["gid"])
        assert stat.S_IMODE(info.st_mode) == mode
    with monkeypatch.context() as app:
        if os.getuid() == 0:
            # A root test runner can read the bytes; model only the reader's app UID.
            app.setattr(os, "getuid", lambda: int(str(request["uid"])))
        assert (
            read_selection(seeded, roms, catalog_path=catalog, image_selection=packaged)
            == exact
        )
    control_after = control.stat()
    assert native_files.identity(control_after) == native_files.identity(control_before)
    assert stat.S_IMODE(control_after.st_mode) == stat.S_IMODE(control_before.st_mode)
    assert list(control.iterdir()) == []
    with pytest.raises(FileExistsError):
        target.Operations(request).dispatch()
    assert json.loads(seeded.read_bytes()) == requested


@pytest.mark.parametrize("damage", ["image", "token", "home", "case", "schema"])
def test_native_seed_refuses_mismatched_resource_or_replay(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    damage: str,
) -> None:
    """Neither plausible container names nor a foreign replay authorize writes."""
    request, home, boundary = native_run
    container = native_container(home)
    if damage == "image":
        container["Image"] = "sha256:" + "c" * 64
    elif damage == "token":
        container["Config"] = {
            "Labels": {"io.gow.integration.owner": "foreign"},
            # pragma: allowlist nextline secret
            "Env": ["GOW_EMULATOR_CASE=nes-libretro"],
        }
    elif damage == "home":
        container["Mounts"] = [
            {"Destination": "/home/retro", "Source": str(home.parent)}
        ]
    elif damage == "case":
        container["Config"] = {
            "Labels": {"io.gow.integration.owner": OWNER_KEY},
            "Env": ["GOW_EMULATOR_CASE=snes-libretro"],  # pragma: allowlist secret
        }
    boundary.docker("inspect", CONTAINER, output=[container])
    request.update(
        action="seed_selection",
        system="nes",
        selection={"schema": 2 if damage == "schema" else 1, "system": "nes"},
    )
    with pytest.raises(
        native_records.NativeError, match=r"identity mismatch|selected-case"
    ):
        target.Operations(request).dispatch()
    assert list((home / ".native-control").iterdir()) == []
    assert not (home / ".native-replay").exists()


def test_native_seed_refuses_preexisting_replay_symlink(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
) -> None:
    """A preexisting redirect cannot seed outside the pinned disposable home."""
    request, home, boundary = native_run
    allow_owned(boundary, home)
    outside = home.parent.parent / "outside"
    outside.mkdir(mode=0o700)
    replay = home / ".native-replay"
    replay.symlink_to(outside, target_is_directory=True)
    request.update(
        action="seed_selection",
        system="nes",
        selection={"schema": 1, "system": "nes"},
    )
    with pytest.raises(FileExistsError):
        target.Operations(request).dispatch()
    assert replay.is_symlink()
    assert list(outside.iterdir()) == []
    assert list((home / ".native-control").iterdir()) == []


def test_native_integrity_preserves_only_validated_failure_categories(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
) -> None:
    """Packaged read-only failures retain actionable errno but no raw exception."""
    request, home, boundary = native_run
    allow_owned(boundary, home)
    command = (
        "docker",
        "exec",
        "-i",
        CONTAINER,
        "/usr/bin/python3",
        "-B",
        "/opt/gow-full-x86/native_checks.py",
        "inspect",
    )
    boundary.outputs[command] = json.dumps(
        {
            "ok": False,
            "inspection_failure": {
                "code": "os-error",
                "exception_class": "PermissionError",
                "errno": errno.EACCES,
                "message": "private-path",
            },
        }
    )
    request.update(
        action="integrity", inventory={"/stock": {"size": 12, "mode": 0o644}}
    )
    with pytest.raises(InspectionError) as caught:
        target.Operations(request).dispatch()
    assert caught.value.failure == {
        "code": "os-error",
        "exception_class": "PermissionError",
        "errno": 13,
    }
    assert "private-path" not in str(caught.value)
    assert home.exists()
