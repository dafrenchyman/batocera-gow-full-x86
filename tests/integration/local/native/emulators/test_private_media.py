"""Test private media."""

import json
import os
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.host.native.reports.public_summary import public_summary
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.emulator_fixtures import EmulatorWorld
from tests.integration.local.native.validation.session_inputs import FakeClock


@pytest.mark.parametrize(
    "media_identity",
    [
        "nes/private-title.nes",
        '{"entry":"nes/private-title.nes"}',
        "not-a-uuid",
        "1" * 64,
    ],
)
def test_private_media_reference_is_refused_without_public_disclosure(
    tmp_path: Path, media_identity: str
) -> None:
    """Malformed producer references fail without leaking into shareable evidence."""

    class PrivateReferenceWorld(EmulatorWorld):
        @override
        def passing_report(self, captures: list[dict[str, str]]) -> dict[str, object]:
            report = super().passing_report(captures)
            media = record(report["media"])
            media["identity"] = media_identity
            report["media"] = media
            consumption = record(report["native_device_consumption"])
            consumption["configured_files"] = {"dvd_identity": media_identity}
            report["native_device_consumption"] = consumption
            transition = record(report["transition"])
            display = record(transition["stock_launch_display"])
            display["disc_format"] = {"media_identity": media_identity}
            transition["stock_launch_display"] = display
            report["transition"] = transition
            return report

    coordinator, report = execute(
        tmp_path, PrivateReferenceWorld(FakeClock()), selectors=("nes/fceumm",)
    )
    assert report["status"] == "failed"
    assert report["cleanup_complete"] is True
    row = record(sequence(report["cases"])[0])
    assert row["reason"] == "Opaque selected media reference missing or invalid"
    assert record(row["cleanup"])["status"] == "passed"
    directory = coordinator.artifacts.path / str(row["artifact_directory"])
    probe_path = directory / "nes-fceumm-emulator-probe.json"
    assert "private-title" not in json.dumps(public_summary(report))
    assert probe_path.stat().st_mode & 0o777 == 0o600
    probe_text = probe_path.read_text(encoding="utf-8")
    assert "private-title" not in probe_text
    probe = record(json.loads(probe_text))
    assert "identity" not in record(probe["media"])
    consumption = record(probe["native_device_consumption"])
    assert "dvd_identity" not in record(consumption["configured_files"])
    display = record(record(probe["transition"])["stock_launch_display"])
    assert "media_identity" not in record(display["disc_format"])
    private = directory / "nes-fceumm-selection.json"
    assert private.stat().st_mode & 0o777 == 0o600
    assert record(json.loads(private.read_bytes()))["entry"] == "nes/private-title.nes"


def test_private_reproduction_reader_preserves_only_the_owned_record(
    tmp_path: Path,
) -> None:
    """An owner-only reproduction record survives reading without extra fields."""
    tmp_path.chmod(0o700)
    path = tmp_path / "selection.json"
    document = {"schema": 1, "system": "nes", "entry": "nes/private-title.nes"}
    path.write_text(json.dumps(document))
    path.chmod(0o600)
    assert read_reproduction_record(path) == document


@pytest.mark.parametrize(
    "failure", ["symlink", "public-file", "public-parent", "oversize", "special"]
)
def test_private_reproduction_reader_refuses_unsafe_files(
    tmp_path: Path, failure: str
) -> None:
    """Unsafe reproduction files cannot supply authority for a selected run."""
    tmp_path.chmod(0o700)
    path = tmp_path / "selection.json"
    path.write_text('{"schema":1,"system":"nes"}')
    path.chmod(0o600)
    if failure == "symlink":
        target = tmp_path / "target.json"
        path.rename(target)
        path.symlink_to(target)
    elif failure == "public-file":
        path.chmod(0o644)
    elif failure == "public-parent":
        tmp_path.chmod(0o755)
    elif failure == "oversize":
        path.write_bytes(b" " * (1024 * 1024 + 1))
    else:
        path.unlink()
        os.mkfifo(path, 0o600)
    with pytest.raises((NativeError, OSError)):
        read_reproduction_record(path)


def test_failed_probe_keeps_already_published_private_selection(tmp_path: Path) -> None:
    """Final probe loss does not discard the already published private selection."""
    world = EmulatorWorld(FakeClock(), "report-loss")
    coordinator, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "failed"
    assert world.effects[-1] == "remove_state"
    private = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "nes-fceumm-selection.json"
    )
    assert record(json.loads(private.read_text()))["entry"] == "nes/private-title.nes"
    assert private.stat().st_mode & 0o777 == 0o600
    assert "private-title" not in json.dumps(public_summary(report))
