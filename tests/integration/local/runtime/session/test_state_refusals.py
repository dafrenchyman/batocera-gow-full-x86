"""Refuse conflicting, redirected and interrupted userdata without mutation."""

import errno
import json
import os
import stat
from pathlib import Path

import pytest

from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session import state as runtime

from .environment_fixtures import RootedPaths
from .state_fixtures import ApplianceFiles, PopulationBoundary


def prepared_state(paths: RootedPaths) -> runtime.StateInitializer:
    """Create valid local state for refusal scenarios.

    Args:
        paths: Isolated filesystem receiving all appliance file accesses.

    Returns:
        An initializer using the test process's existing UID and GID.
    """
    home = paths.root / "home/retro"
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    for name in ("roms", "bios", "system"):
        (state.final / name).mkdir(parents=True, exist_ok=True)
    for name, text in (
        ("data.version", "43.1\n"),
        ("batocera.conf", "system.language=en_US\n"),
        ("machine-id", "fixture-machine-identity\n"),
    ):
        (state.final / "system" / name).write_text(text, encoding="utf-8")
    paths.file("/usr/share/batocera/batocera.version", "43.1\n")
    return state


@pytest.mark.parametrize("damage", ["release", "empty", "symlink", "escape"])
def test_state_outputs_refuse_stale_missing_or_aliased_identity(
    damage: str, appliance: RootedPaths
) -> None:
    """Require nonempty contained regular outputs matching the packaged release."""
    state = prepared_state(appliance)
    state.validate_outputs()
    output = state.final / "system/machine-id"
    if damage == "release":
        (state.final / "system/data.version").write_text("42\n", encoding="utf-8")
    elif damage == "empty":
        output.write_bytes(b"")
    else:
        destination = (
            state.final / "system/batocera.conf"
            if damage == "symlink"
            else appliance.file("/outside/identity")
        )
        output.unlink()
        output.symlink_to(destination)
    with pytest.raises(RuntimeError, match="initialized"):
        state.validate_outputs()


@pytest.mark.parametrize("damage", ["identity", "marker-link", "work", "content"])
def test_state_startup_refusal_preserves_foreign_and_interrupted_content(
    damage: str, appliance: RootedPaths
) -> None:
    """Refuse incompatible or interrupted homes before stock mutation begins."""
    state = prepared_state(appliance)
    if damage in {"identity", "marker-link"}:
        marker = json.dumps(
            {"release": "43.1", "puid": os.getuid() + 1, "pgid": os.getgid()}
        )
        if damage == "identity":
            state.marker.write_text(marker, encoding="utf-8")
        else:
            foreign = appliance.file("/foreign-marker", marker)
            state.marker.symlink_to(foreign)
        reason = "state release/identity mismatch"
    elif damage == "work":
        state.work.mkdir()
        (state.work / "evidence").write_bytes(b"interrupted population")
        reason = "interrupted or unrelated"
    else:
        reason = "unrecognized contents"
    configuration = state.final / "system/batocera.conf"
    with pytest.raises(RuntimeError, match=reason):
        state.run()
    assert configuration.read_text(encoding="utf-8") == "system.language=en_US\n"
    if damage == "work":
        assert (state.work / "evidence").read_bytes() == b"interrupted population"
    if damage == "marker-link":
        assert state.marker.is_symlink()
    assert not state.seed.exists()


@pytest.mark.parametrize("existing", ["missing", "empty", "recognized"])
def test_safe_link_replaces_only_recognized_empty_destinations(
    existing: str, tmp_path: Path
) -> None:
    """Allow an absent name, empty directory or explicit previous link target."""
    link = tmp_path / "userdata"
    target = tmp_path / "final"
    previous = tmp_path / "stage"
    if existing == "empty":
        link.mkdir()
    elif existing == "recognized":
        link.symlink_to(previous)
    runtime.safe_link(link, target, allowed=(previous,))
    assert link.is_symlink()
    assert link.readlink() == target


@pytest.mark.parametrize(
    "existing", ["file", "nonempty", "foreign-link", "normalized-link"]
)
def test_safe_link_preserves_conflicts_including_different_target_spelling(
    existing: str, tmp_path: Path
) -> None:
    """Never erase content or accept a lexically different link as recognized."""
    link = tmp_path / "userdata"
    target = tmp_path / "final"
    if existing == "file":
        link.write_bytes(b"operator file")
    elif existing == "nonempty":
        link.mkdir()
        (link / "keep").write_bytes(b"operator directory")
    else:
        link.symlink_to(
            str(target) + "/" if existing == "normalized-link" else "foreign"
        )
    inode = link.lstat().st_ino
    with pytest.raises(RuntimeError, match=r"conflicting path|unrecognized symlink"):
        runtime.safe_link(link, target)
    assert link.lstat().st_ino == inode
    if existing == "file":
        assert link.read_bytes() == b"operator file"
    elif existing == "nonempty":
        assert (link / "keep").read_bytes() == b"operator directory"
    else:
        # Path.readlink drops the trailing slash that this contract distinguishes.
        assert os.readlink(link) == (  # noqa: PTH115
            str(target) + "/" if existing == "normalized-link" else "foreign"
        )


@pytest.mark.parametrize(
    "damage", ["symlink", "hardlink", "fifo", "parent-link", "stock-link"]
)
def test_marked_state_refuses_unsafe_generated_database_without_leaking_descriptors(
    damage: str, files: ApplianceFiles, population: PopulationBoundary
) -> None:
    """Retain foreign files and the successful marker when a later path is unsafe."""
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    state.run()
    marker = state.marker.read_bytes(), state.marker.stat().st_ino
    generated = state.final / "system/.gow-full-x86-generated"
    database = generated / "duckstation/gamecontrollerdb.txt"
    outside = files.file("/foreign/controller-db", "operator database\n")
    if damage == "parent-link":
        generated.rename(state.final / "system/displaced-generated")
        generated.symlink_to(outside.parent)
    elif damage == "stock-link":
        destination = files("/usr/share/duckstation/resources/gamecontrollerdb.txt")
        destination.unlink()
        destination.symlink_to(outside)
    else:
        database.unlink()
        if damage == "symlink":
            database.symlink_to(outside)
        elif damage == "hardlink":
            os.link(outside, database)
        else:
            os.mkfifo(database, 0o600)
    descriptors = set(Path("/proc/self/fd").iterdir())
    with pytest.raises(RuntimeError, match="controller database"):
        state.run()
    assert set(Path("/proc/self/fd").iterdir()) == descriptors
    assert outside.read_text(encoding="utf-8") == "operator database\n"
    assert (state.marker.read_bytes(), state.marker.stat().st_ino) == marker
    assert (population.extractions, population.populations) == (1, 1)
    if damage == "parent-link":
        assert generated.is_symlink()
    elif damage == "stock-link":
        assert (
            files("/usr/share/duckstation/resources/gamecontrollerdb.txt").readlink()
            == outside
        )
    elif damage == "fifo":
        assert stat.S_ISFIFO(database.lstat().st_mode)
    elif damage == "symlink":
        assert database.readlink() == outside
    else:
        assert database.stat().st_ino == outside.stat().st_ino
        assert outside.stat().st_nlink == 2


@pytest.mark.parametrize("damage", ["link", "directory"])
def test_machine_identity_destination_conflict_keeps_interrupted_state_unmarked(
    damage: str, files: ApplianceFiles, population: PopulationBoundary
) -> None:
    """Never erase a foreign identity link or directory while publishing state."""
    destination = files("/etc/machine-id")
    destination.unlink()
    foreign = files.file("/foreign/machine-id", "foreign machine identity\n")
    if damage == "link":
        destination.symlink_to(foreign)
    else:
        destination.mkdir()
        (destination / "keep").write_bytes(b"foreign directory")
    identity = destination.lstat().st_ino
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    with pytest.raises(RuntimeError, match="machine-id"):
        state.run()
    assert destination.lstat().st_ino == identity
    assert foreign.read_text(encoding="utf-8") == "foreign machine identity\n"
    assert not state.seed.exists()
    assert not state.work.exists()
    assert not (state.final / "system").exists()
    assert (population.extractions, population.populations) == (0, 0)
    if damage == "directory":
        assert (destination / "keep").read_bytes() == b"foreign directory"


@pytest.mark.parametrize("failure", ["existing-partial", "fsync"])
def test_marker_publication_failure_keeps_installed_state_uncommitted(
    failure: str,
    files: ApplianceFiles,
    population: PopulationBoundary,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An interrupted final commit never becomes a reusable successful home."""
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    partial = files.home / ".gow-full-x86-state.json.partial"
    original_fsync = os.fsync
    if failure == "existing-partial":
        partial.write_bytes(b"foreign partial marker")
    else:

        def reject_marker_flush(descriptor: int) -> None:
            if Path(f"/proc/self/fd/{descriptor}").readlink() == partial:
                raise OSError(errno.ENOSPC, "owned marker flush failed")
            original_fsync(descriptor)

        monkeypatch.setattr(os, "fsync", reject_marker_flush)
    expected_message = (
        "interrupted marker publication"
        if failure == "existing-partial"
        else r"\[Errno 28\] owned marker flush failed"
    )
    expected_error = RuntimeError if failure == "existing-partial" else OSError
    with pytest.raises(expected_error, match=expected_message) as error:
        state.run()
    if isinstance(error.value, OSError):
        assert error.value.errno == errno.ENOSPC
    assert not state.marker.exists()
    assert partial.is_file()
    if failure == "existing-partial":
        assert partial.read_bytes() == b"foreign partial marker"
    else:
        assert json.loads(partial.read_text(encoding="utf-8")) == {
            "release": "43.1",
            "puid": os.getuid(),
            "pgid": os.getgid(),
        }
    if failure == "existing-partial":
        assert not state.seed.exists()
        assert not state.work.exists()
        assert (population.extractions, population.populations) == (0, 0)
    else:
        assert not state.work.exists()
        assert (
            state.seed / "roms/new-system/subdir/demo.rom"
        ).read_bytes() == b"legal fixture\n"
        assert (state.final / "system/machine-id").read_text(
            encoding="utf-8"
        ) == "stable-fixture-identity\n"
    with pytest.raises(RuntimeError, match="interrupted"):
        state.run()
    assert (population.extractions, population.populations) == (
        (0, 0) if failure == "existing-partial" else (1, 1)
    )


def test_marked_state_with_unowned_home_is_refused_before_reinitialization(
    files: ApplianceFiles,
    population: PopulationBoundary,
) -> None:
    """A matching marker identity cannot authorize another account's filesystem."""
    state = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    state.run()
    other_uid = os.getuid() + 1
    state.marker.write_text(
        json.dumps({"release": "43.1", "puid": other_uid, "pgid": os.getgid()}),
        encoding="utf-8",
    )
    before = state.marker.read_bytes(), (state.final / "system/machine-id").read_bytes()
    other = runtime.StateInitializer(
        other_uid,
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    with pytest.raises(RuntimeError, match="state ownership mismatch"):
        other.run()
    assert (
        state.marker.read_bytes(),
        (state.final / "system/machine-id").read_bytes(),
    ) == before
    assert (population.extractions, population.populations) == (1, 1)


def test_other_release_refuses_without_relabeling_or_populating(
    files: ApplianceFiles, population: PopulationBoundary
) -> None:
    """A44 build cannot reuse an owned43.1 home even with matching account IDs."""
    old = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    old.run()
    before = old.marker.read_bytes(), old.marker.stat().st_ino
    new = runtime.StateInitializer(
        os.getuid(),
        os.getgid(),
        files.home,
        selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    with pytest.raises(RuntimeError, match="state release/identity mismatch"):
        new.run()
    assert (old.marker.read_bytes(), old.marker.stat().st_ino) == before
    assert (population.extractions, population.populations) == (1, 1)
