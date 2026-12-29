"""Preserve seeded userdata, reentry and system-consumer observations."""

import json
import os
import stat
import subprocess
import tarfile
from collections.abc import Callable
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.system import state as system_state
from batocera_gow.runtime.diagnostics.system import validation as system_probe
from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.observations import records
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session import state as runtime

from .state_fixtures import ApplianceFiles, PopulationBoundary


def test_system_initializer_binds_active_home_only_after_valid_selected_state(
    files: ApplianceFiles, population: PopulationBoundary
) -> None:
    """Later app checks use the selected initializer input, never host HOME."""
    directory = files.root / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(ImageSelection("43.1", "generic", "xwayland-openbox"), evidence)
    setup.uid, setup.gid = os.getuid(), os.getgid()
    try:
        assert setup.active_home is None
        state = system_state.initialize(setup, files.home)
        assert setup.active_home == files.home / "userdata/system"
        assert setup.active_home is not None
        assert setup.active_home.is_dir()
        assert population.populations == 1
        selected = setup.active_home
        state.marker.write_bytes(b'{"release":"foreign","puid":1,"pgid":1}')
        with pytest.raises(RuntimeError, match="state release/identity mismatch"):
            system_state.initialize(setup, files.home)
        assert setup.active_home == selected
        assert population.populations == 1
        files("/userdata").unlink()
        files("/usr/share/duckstation/resources/gamecontrollerdb.txt").unlink()
        files.home = files.root / "preexisting"
        initialized = system_state.initialize(setup, files.home)
        assert setup.active_home == files.root / "preexisting/userdata/system"
        assert setup.active_home == initialized.final / "system"
        assert setup.active_home != selected
        assert population.populations == 2
    finally:
        setup.supervisor.close()
        evidence.close()


def test_fresh_lifecycle_observations_survive_actual_reinitialization(
    files: ApplianceFiles,
    population: PopulationBoundary,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The retained fresh record stays admissible after marked-state maintenance."""
    directory = files.root / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(ImageSelection("43.1", "generic", "xwayland-openbox"), evidence)
    setup.uid, setup.gid = os.getuid(), os.getgid()
    for name in ("roms", "bios"):
        (files.home / "userdata" / name).rmdir()
    initialize = system_state.initialize
    monkeypatch.setattr(
        system_state, "initialize", lambda setup: initialize(setup, files.home)
    )
    monkeypatch.setattr(system_state, "Path", files)
    monkeypatch.setattr(system_state, "RUNTIME_ROOT", files.root)
    monkeypatch.setattr(
        system_state,
        "IDENTITIES",
        (files("/etc/machine-id"), files("/var/lib/dbus/machine-id")),
    )
    monkeypatch.setattr(
        system_state,
        "DATABASE",
        files("/usr/share/duckstation/resources/gamecontrollerdb.txt"),
    )
    with tarfile.open(files.root / "stock-share.tar", "w") as archive:
        for name in ("roms", "bios"):
            archive.add(population.archive / name, arcname=name)
    observations: dict[str, dict[str, object]] = {}

    def step(name: str, action: Callable[[], dict[str, object]]) -> None:
        observations[name] = action()
        system_probe.validate_state_observation(
            "system/userdata-lifecycle", name, observations[name]
        )
        if name == "repeat-user-preservation":
            raise StopIteration

    try:
        with pytest.raises(StopIteration):
            system_state.lifecycle(setup, step)
        fresh = observations["fresh-stock-population"]
        assert fresh["phases"] == [
            {"operation": "populate", "marker_exists": False},
            {"operation": "catalog-install-entered", "marker_exists": False},
            {"operation": "catalog-install-completed", "marker_exists": False},
        ]
        assert population.populations == 1
        assert observations["repeat-user-preservation"]["populations"] == 1
        system_probe.validate_state_observation(
            "system/userdata-lifecycle", "fresh-stock-population", fresh
        )
        with pytest.raises(ValueError, match="Fresh stock population"):
            system_probe.validate_state_observation(
                "system/userdata-lifecycle",
                "fresh-stock-population",
                {**fresh, "phases": [{"marker_exists": True}]},
            )
    finally:
        setup.supervisor.close()
        evidence.close()


def test_new_state_is_published_last_and_reentry_preserves_user_changes(
    files: ApplianceFiles, population: PopulationBoundary
) -> None:
    """Seed once, retain library identities and never repopulate marked userdata."""
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    libraries = {name: (state.final / name).stat().st_ino for name in ("roms", "bios")}
    state.run()
    assert json.loads(state.marker.read_text(encoding="utf-8")) == {
        "release": "43.1",
        "puid": os.getuid(),
        "pgid": os.getgid(),
    }
    assert not state.work.exists()
    assert not (files.home / ".gow-full-x86-state.json.partial").exists()
    assert (
        state.final / "saves/default.cfg"
    ).read_bytes() == b"seed save configuration"
    assert (
        state.seed / "roms/new-system/subdir/demo.rom"
    ).read_bytes() == b"legal fixture\n"
    assert (state.seed / "roms/new-system/alias.rom").readlink() == Path(
        "subdir/demo.rom"
    )
    assert not (state.seed / "roms/preexisting/unused.rom").exists()
    assert {name: (state.final / name).stat().st_ino for name in libraries} == libraries
    assert all(not any((state.final / name).iterdir()) for name in libraries)
    assert files("/userdata").readlink() == state.final
    for name in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        assert files(name).readlink() == Path("/userdata/system/machine-id")
    database = (
        state.final / "system/.gow-full-x86-generated/duckstation/gamecontrollerdb.txt"
    )
    assert database.read_bytes() == b""
    assert stat.S_IMODE(database.stat().st_mode) == 0o600
    assert (
        files("/usr/share/duckstation/resources/gamecontrollerdb.txt").readlink()
        == database
    )
    override = (
        state.final / "system/configs/emulationstation/es_systems_gow_duckstation.cfg"
    )
    assert (
        override.read_bytes()
        == files("/assets/es_systems_gow_duckstation.cfg").read_bytes()
    )
    xenia_override = (
        state.final / "system/configs/emulationstation/es_systems_gow_xenia.cfg"
    )
    identity = state.final / "system/machine-id"
    identity_inode = identity.stat().st_ino
    marker_inode = state.marker.stat().st_ino
    database.write_bytes(b"operator controller mapping\n")
    override.write_bytes(b"operator-owned catalog\n")
    xenia_override.write_bytes(b"operator-owned Xbox360 catalog\n")
    (state.final / "system/batocera.conf").write_text(
        "system.language=fr_FR\n", encoding="utf-8"
    )
    saved = state.final / "saves/default.cfg"
    saved.write_bytes(b"operator save bytes\x00\xff\n")
    protected = (
        state.marker,
        identity,
        database,
        override,
        xenia_override,
        saved,
        state.final / "system/batocera.conf",
        files("/userdata"),
        files("/etc/machine-id"),
        files("/var/lib/dbus/machine-id"),
    )
    preserved = records(protected)
    state.run()
    assert records(protected) == preserved
    assert (population.extractions, population.populations) == (1, 1)
    assert identity.stat().st_ino == identity_inode
    assert state.marker.stat().st_ino == marker_inode
    assert identity.read_text(encoding="utf-8") == "stable-fixture-identity\n"
    assert database.read_bytes() == b"operator controller mapping\n"
    assert override.read_bytes() == b"operator-owned catalog\n"
    assert xenia_override.read_bytes() == b"operator-owned Xbox360 catalog\n"
    assert (state.final / "system/batocera.conf").read_text(
        encoding="utf-8"
    ) == "system.language=fr_FR\n"
    assert (files("/usr/share/duckstation/resources/stock.txt")).read_text(
        encoding="utf-8"
    ) == "untouched\n"


def test_v44_startup_installs_xenia_asset_and_preserves_user_destination(
    files: ApplianceFiles,
    population: PopulationBoundary,
    pytestconfig: pytest.Config,
) -> None:
    """The startup seam installs44 Wine-only routing alongside the settled PSX asset."""
    del population
    root = pytestconfig.rootpath / "build-assets/runtime"
    for name in ("es_systems_gow_duckstation_v44.cfg", "es_systems_gow_xenia_v44.cfg"):
        files.file("/assets/" + name, (root / name).read_text(encoding="utf-8"))
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    state.install_emulator_overrides()
    installed = state.final / "system/configs/emulationstation/es_systems_gow_xenia.cfg"
    assert (
        installed.read_bytes() == (root / "es_systems_gow_xenia_v44.cfg").read_bytes()
    )
    psx = state.final / "system/configs/emulationstation/es_systems_gow_duckstation.cfg"
    assert (
        psx.read_bytes() == (root / "es_systems_gow_duckstation_v44.cfg").read_bytes()
    )
    installed.write_bytes(b"operator-owned44 Xbox360 catalog\n")
    before = installed.stat()
    state.install_emulator_overrides()
    after = installed.stat()
    assert installed.read_bytes() == b"operator-owned44 Xbox360 catalog\n"
    assert (before.st_ino, before.st_mtime_ns, before.st_ctime_ns) == (
        after.st_ino,
        after.st_mtime_ns,
        after.st_ctime_ns,
    )


@pytest.mark.parametrize("missing", [("roms",), ("bios",), ("roms", "bios")])
def test_home_libraries_are_seeded_only_when_absent(
    missing: tuple[str, ...], files: ApplianceFiles, population: PopulationBoundary
) -> None:
    """Initialize without library mounts and preserve operator content on reentry."""
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    retained = {}
    for name in ("roms", "bios"):
        library = state.final / name
        if name in missing:
            library.rmdir()
        else:
            content = library / "operator-file"
            content.write_bytes(b"operator library content")
            retained[name] = content.stat().st_ino
    state.run()
    if "roms" in missing:
        assert (
            state.final / "roms/new-system/subdir/demo.rom"
        ).read_bytes() == b"legal fixture\n"
        assert (state.final / "roms/new-system/alias.rom").readlink() == Path(
            "subdir/demo.rom"
        )
    for name in ("roms", "bios"):
        content = state.final / name / "operator-file"
        if name in retained:
            assert content.stat().st_ino == retained[name]
            assert content.read_bytes() == b"operator library content"
        else:
            content.write_bytes(b"added after initialization")
    state.run()
    for name in ("roms", "bios"):
        expected = (
            b"operator library content"
            if name in retained
            else b"added after initialization"
        )
        assert (state.final / name / "operator-file").read_bytes() == expected
    assert (population.extractions, population.populations) == (1, 1)


@pytest.mark.parametrize(
    "damage",
    ["extract", "population", "seed-bytes", "seed-link", "identity", "collision"],
)
def test_failed_initialization_never_publishes_success_or_retries_partial_state(
    damage: str, files: ApplianceFiles, population: PopulationBoundary
) -> None:
    """Retain interrupted evidence and refuse a second population over it."""
    population.damage = damage
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    with pytest.raises((RuntimeError, subprocess.CalledProcessError)):
        state.run()
    assert not state.marker.exists()
    assert state.work.exists() or state.seed.exists()
    assert not (files.home / ".gow-full-x86-state.json.partial").exists()
    if damage == "collision":
        assert (state.final / "saves/foreign").read_bytes() == b"concurrent content"
    elif damage in {"seed-bytes", "seed-link", "population"}:
        assert (state.stage / "system/machine-id").read_text(
            encoding="utf-8"
        ) == "stable-fixture-identity\n"
        assert not (state.final / "system").exists()
    counts = population.extractions, population.populations
    with pytest.raises(RuntimeError, match="interrupted or unrelated initialization"):
        state.run()
    assert (population.extractions, population.populations) == counts


@pytest.mark.parametrize("damage", ["escape", "version-link", "postshare"])
def test_unsafe_seed_or_boot_hook_is_refused_before_population(
    damage: str, files: ApplianceFiles, population: PopulationBoundary
) -> None:
    """Do not execute stock initialization on redirected identity or user hooks."""
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    if damage == "postshare":
        files.file("/boot/postshare.sh", "operator content\n")
        reason = "unexpected /boot/postshare.sh"
    else:
        system = population.archive / "system"
        system.mkdir()
        if damage == "escape":
            (system / "foreign").symlink_to(files.root / "outside")
            reason = "SHARE seed symlink escapes"
        else:
            (system / "version-source").write_text("43.1\n", encoding="utf-8")
            (system / "data.version").symlink_to("version-source")
            reason = "seed data.version is a symlink"
    with pytest.raises(RuntimeError, match=reason):
        state.run()
    assert population.populations == 0
    assert not state.marker.exists()
    if damage == "postshare":
        assert (
            files("/boot/postshare.sh").read_text(encoding="utf-8")
            == "operator content\n"
        )
        assert population.extractions == 0
