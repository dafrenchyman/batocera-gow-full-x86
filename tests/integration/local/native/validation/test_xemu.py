"""Preserve native xemu admission and original failure contracts."""

import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.reports.public_summary import public_summary
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.evidence_fixtures import (
    alter_observations,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.xemu_fixtures import (
    XemuWorld,
    xemu_config,
)


@pytest.mark.parametrize("diagnostic", ["no-stream", "signaled-log"])
def test_xemu_observed_exit_retains_its_own_standalone_evidence(
    tmp_path: Path, diagnostic: str
) -> None:
    """Diagnostic classification and final keyboard FDs are not Xbox exit gates."""
    world = XemuWorld(FakeClock(), diagnostic)
    coordinator, report = execute(tmp_path, world, native_config=xemu_config())
    assert report["status"] == "passed"
    assert report["full_frontend_receiver_gate"] is False
    rows = [record(row) for row in sequence(report["cases"])]
    assert len(rows) == 1
    assert rows[0]["case_id"] == "xemu/stock"
    assert rows[0]["status"] == "passed"
    assert record(report["counts"])["passed"] == 1
    observed = record(rows[0]["report"])
    assert record(record(observed["transition"])["emulator"]) == {
        "pid": 91,
        "start": 9100,
    }
    assert record(record(observed["prerequisites"])["hdd"])["route"] == "stock"
    assert record(observed["native_device_consumption"])["input_source"] == "SDL3"
    media_reference = record(observed["media"])["identity"]
    assert media_reference == world.media_reference
    assert (
        record(record(observed["native_device_consumption"])["configured_files"])[
            "dvd_identity"
        ]
        == media_reference
    )
    assert (
        record(
            record(record(observed["transition"])["stock_launch_display"])[
                "disc_format"
            ]
        )["media_identity"]
        == media_reference
    )
    assert report["emulator_exit_coverage"] != "No emulator exit coverage"
    assert (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "xbox-xemu-emulator-before-exit.png"
    ).is_file()
    private = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "xbox-xemu-selection.json"
    )
    assert private.stat().st_mode & 0o777 == 0o600
    assert json.loads(private.read_text())["identity"] == media_reference
    assert "private-xbox-disc" not in json.dumps(public_summary(report))
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert record(rows[0]["cleanup"])["state_removed"] is True


@pytest.mark.parametrize(
    "dvd_identity",
    [
        "0" * 32,
        "1" * 64,
        "xbox/private-xbox-disc.iso",
        None,
    ],
)
def test_xemu_configured_disc_must_match_recorded_selection_reference(
    tmp_path: Path, dvd_identity: object
) -> None:
    """A declared path, old digest or different reference cannot prove consumption."""

    class WrongDiscWorld(XemuWorld):
        """Keep actual-consumer and XISO evidence intact except the TOML disc."""

        @override
        def _configure_xemu_inputs(self, report: dict[str, object]) -> None:
            super()._configure_xemu_inputs(report)
            alter_observations(
                report,
                {
                    (
                        "native_device_consumption",
                        "configured_files",
                        "dvd_identity",
                    ): dvd_identity,
                },
            )

    world = WrongDiscWorld(FakeClock())
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["status"] == "failed"
    assert "xemu stock TOML/disc/SDL3 consumer evidence incomplete" in sequence(
        row["errors"]
    )
    observed = record(row["report"])
    display = record(record(observed["transition"])["stock_launch_display"])
    assert (
        record(display["disc_format"])["media_identity"]
        == record(observed["media"])["identity"]
    )
    assert record(observed["native_device_consumption"])["input_source"] == "SDL3"
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


def test_xemu_media_absence_is_nonblocking_and_never_exit_coverage(
    tmp_path: Path,
) -> None:
    """Xbox absence stays an untested skip despite complete owned cleanup."""
    world = XemuWorld(FakeClock(), "absence")
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "incomplete"
    assert row["case_id"] == "xemu/stock"
    assert row["status"] == "blocked"
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["blocked"] == 1
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    probe = record(row["report"])
    assert probe["status"] == "skipped-no-media"
    consumption = record(probe["native_device_consumption"])
    assert consumption["status"] == "untested"
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize("extension", [".iso", ".squashfs"])
@pytest.mark.parametrize(
    ("root_sector", "root_size", "image_size"),
    [
        (33, 28, 71680),
        (264, 2048, 544768),
        (47, 4097, 102400),
        (0, 0, 67584),
        (10, 0, 67584),
        (33, 0, 67584),
        (34, 28, 69660),
    ],
)
def test_xemu_xiso_structure_accepts_supported_extents_on_stock_media_routes(
    tmp_path: Path,
    extension: str,
    root_sector: int,
    root_size: int,
    image_size: int,
) -> None:
    """The host accepts public extent evidence without private paths or bytes.

    For stock squashfs this is evidence about its already resolved inner ISO,
    not the compressed archive. This models host validation only, not a mount,
    emulator launch, executable image or successful guest boot.
    """
    world = XemuWorld(FakeClock())
    world.selection_entry = "xbox/private-xbox-disc" + extension
    world.disc_format = {
        **record(world.disc_format),
        "root_directory_sector": root_sector,
        "root_directory_size": root_size,
        "image_size": image_size,
    }
    coordinator, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "passed"
    assert row["status"] == "passed"
    display = record(
        record(record(row["report"])["transition"])["stock_launch_display"]
    )
    assert display["disc_format"] == world.disc_format
    private = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "xbox-xemu-selection.json"
    )
    assert json.loads(private.read_text())["entry"] == world.selection_entry
    assert "private-xbox-disc" not in json.dumps(public_summary(report))
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize("extension", [".iso", ".squashfs"])
@pytest.mark.parametrize(
    "missing",
    [
        "disc_format",
        "format",
        "sector_size",
        "volume_offset",
        "image_size",
        "root_directory_sector",
        "root_directory_size",
        "media_identity",
    ],
)
def test_xemu_xiso_structure_missing_evidence_cannot_pass_or_be_media_absence(
    tmp_path: Path, extension: str, missing: str
) -> None:
    """An open selected CD and render booleans do not establish Xbox format."""
    world = XemuWorld(FakeClock())
    world.selection_entry = "xbox/private-xbox-disc" + extension
    if missing == "disc_format":
        world.disc_format = None
    else:
        evidence = record(world.disc_format)
        del evidence[missing]
        world.disc_format = evidence
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["status"] == "failed"
    observed = record(row["report"])
    display = record(record(observed["transition"])["stock_launch_display"])
    assert all(
        display[key] is True
        for key in (
            "selected_disc_open",
            "render_window",
            "non_dialog",
            "rendered_content",
        )
    )
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("disc_format", True),
        ("disc_format", {}),
        ("format", "iso9660"),
        ("format", True),
        ("media_identity", "0" * 64),
        ("media_identity", "0" * 32),
        ("media_identity", "xbox/private-xbox-disc.iso"),
        ("sector_size", 2352),
        ("sector_size", "2048"),
        ("sector_size", 2048.0),
        ("sector_size", True),
        ("volume_offset", 67584),
        ("volume_offset", True),
        ("volume_offset", 65536.0),
        ("image_size", 67583),
        ("image_size", -1),
        ("image_size", False),
        ("image_size", 73728.0),
        ("root_directory_sector", -1),
        ("root_directory_sector", True),
        ("root_directory_sector", 0x100000000),
        ("root_directory_sector", 34.0),
        ("root_directory_sector", "34"),
        ("root_directory_sector", 36),
        ("root_directory_size", -1),
        ("root_directory_size", True),
        ("root_directory_size", "28"),
        ("root_directory_size", 28.0),
        ("root_directory_size", 0x100000000),
        ("root_directory_size", 4097),
    ],
)
def test_xemu_xiso_structure_invalid_evidence_cannot_pass_or_be_media_absence(
    tmp_path: Path, field: str, value: object
) -> None:
    """Validate format, integer units, supported offset, extent and selection."""
    world = XemuWorld(FakeClock())
    if field == "disc_format":
        world.disc_format = value
    else:
        world.disc_format = {**record(world.disc_format), field: value}
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["status"] == "failed"
    display = record(
        record(record(row["report"])["transition"])["stock_launch_display"]
    )
    assert all(
        display[key] is True
        for key in (
            "selected_disc_open",
            "render_window",
            "non_dialog",
            "rendered_content",
        )
    )
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    "failure",
    [
        "missing-mcpx",
        "missing-bios",
        "missing-hdd",
        "wrong-executable",
        "package-version-only",
        "metadata-helper-failed",
        "wrong-case",
        "unopened-pad",
        "sdl2-only",
        "wrong-port",
        "wrong-environment",
        "wrong-config-path",
        "wrong-disc",
        "writable-firmware",
        "production-hdd",
        "wrong-hdd-seed",
        "unqualified-hdd",
        "missing-sdl3-guid",
        "ambiguous-sdl3-guid",
        "boot-failed",
        "pre-chord-death",
    ],
)
def test_xemu_eligible_backend_or_prerequisite_failure_cannot_pass_or_skip(
    tmp_path: Path, failure: str
) -> None:
    """A nominal pass must not hide missing Xbox inputs or ineffective stock setup."""
    world = XemuWorld(FakeClock(), failure)
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["case_id"] == "xemu/stock"
    assert row["status"] == "failed"
    assert row["report"] is not None
    assert row["isolation"] is not None
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"
