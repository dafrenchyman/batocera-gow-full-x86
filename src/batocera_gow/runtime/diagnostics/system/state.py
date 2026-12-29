"""Installed stock population, preservation and named startup refusal controls."""

import json
import os
import shutil
import tarfile
from collections.abc import Callable
from functools import partial
from pathlib import Path

from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session.identity import HOME
from batocera_gow.runtime.session.state import StateInitializer, chown_tree

from .observations import (
    file_record,
    observe_state_refusal,
    records,
    require_unchanged,
)
from .setup import SystemSetup

FIXTURES = Path("/home/gow-system-fixtures")
DATABASE = Path("/usr/share/duckstation/resources/gamecontrollerdb.txt")
IDENTITIES = (Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id"))
USER_FILES = (
    "system/batocera.conf",
    "system/configs/system-probe-user.cfg",
    "saves/system-probe/save.bin",
    "system/.gow-full-x86-generated/duckstation/gamecontrollerdb.txt",
    "system/configs/emulationstation/es_systems_gow_duckstation.cfg",
    "system/configs/emulationstation/es_systems_gow_xenia.cfg",
)
REFUSALS = (
    "foreign-release",
    "marker-uid",
    "marker-gid",
    "filesystem-owner",
    "marker-symlink",
    "home-symlink",
    "ancestor-symlink",
    "generated-file-symlink",
    "generated-parent-symlink",
    "partial-unmarked",
    "partial-marker",
    "identity-link",
    "identity-directory",
)
CONFIGURATION = (
    "missing-selection",
    "malformed-selection",
    "nonobject-selection",
    "unsupported-selection",
    "wrong-stock-selection",
    "missing-prerequisite",
)


def protected_paths(state: StateInitializer) -> tuple[Path, ...]:
    """Declare representative user/identity/library/seed records explicitly."""
    return (
        state.home,
        state.marker,
        state.home / ".gow-full-x86-state.json.partial",
        state.work,
        state.seed,
        state.final / "system/machine-id",
        state.final / "system/data.version",
        *(state.final / relative for relative in USER_FILES),
        state.final / "roms",
        state.final / "bios",
        state.final / "roms/system-probe-user.rom",
        state.final / "bios/system-probe-user.bin",
    )


def add_user_content(state: StateInitializer) -> None:
    """Write owned representative content before the repeat/refusal boundary."""
    for index, relative in enumerate(USER_FILES):
        path = state.final / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if relative == "system/batocera.conf":
            path.write_bytes(
                path.read_bytes()
                + b"\n# system-probe user policy\nsystem.language=fr_FR\n"
            )
        elif "es_systems" in relative:
            original = path.read_bytes()
            path.write_bytes(
                original.replace(
                    b"</systemList>", b"<!-- user catalog note -->\n</systemList>"
                )
            )
        elif "gamecontrollerdb" in relative:
            path.write_bytes(
                b"03000000000000000000000000000000,Owned system probe,"
                b"a:b0,b:b1,leftx:a0,lefty:a1,platform:Linux,\n"
            )
        elif relative.endswith(".cfg"):
            path.write_bytes(b"system_probe.user=preserved\n")
        else:
            path.write_bytes(b"owned user save bytes\x00\xff\n" + str(index).encode())
        path.chmod(0o600)
        os.utime(
            path, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000 + index)
        )
    chown_tree(state.final, state.uid, state.gid)


class ObservedInitializer(StateInitializer):
    """Observe production public operations without replacing their behavior."""

    def __init__(self, setup: SystemSetup, home: Path) -> None:
        """Keep marker observations at actual production phase entry/completion."""
        super().__init__(
            uid=setup.uid, gid=setup.gid, home=home, selection=setup.selection
        )
        self.phases: list[dict[str, object]] = []
        self.populations = 0

    def populate(self) -> None:
        """Observe the actual SHARE script and require the marker still absent."""
        self.phases.append(
            {"operation": "populate", "marker_exists": self.marker.exists()}
        )
        self.populations += 1
        super().populate()

    def install_emulator_overrides(self) -> None:
        """Observe the final production installation before marker publication."""
        self.phases.append(
            {
                "operation": "catalog-install-entered",
                "marker_exists": self.marker.exists(),
            }
        )
        super().install_emulator_overrides()
        self.phases.append(
            {
                "operation": "catalog-install-completed",
                "marker_exists": self.marker.exists(),
            }
        )


def detach_owned_links(state: StateInitializer | None = None) -> None:
    """Reset only fixed fixture links between independent disposable baselines."""
    for path in (Path("/userdata"), DATABASE):
        if path.is_symlink():
            target = os.readlink(path)  # noqa: PTH115 - preserve exact lexical link text.
            if not target.startswith((str(HOME) + "/", str(FIXTURES) + "/")):
                message = "System fixture link is not owned"
                raise RuntimeError(message)
            path.unlink()
        elif path.exists():
            if path == Path("/userdata") and path.is_dir() and not any(path.iterdir()):
                path.rmdir()
            else:
                message = "System fixture refuses nonowned link destination"
                raise RuntimeError(message)
    for path in IDENTITIES:
        if path.is_symlink() and os.readlink(path) == "/userdata/system/machine-id":  # noqa: PTH115 - preserve exact lexical link text.
            continue
        if path.exists() or path.is_symlink():
            message = "System fixture refuses changed identity destination"
            raise RuntimeError(message)
        path.symlink_to("/userdata/system/machine-id")
    if state is not None:
        Path("/userdata").symlink_to(state.final)
        DATABASE.symlink_to(
            state.final
            / "system/.gow-full-x86-generated/duckstation/gamecontrollerdb.txt"
        )


def initialize(setup: SystemSetup, home: Path = HOME) -> ObservedInitializer:
    """Populate an absent private home through the actual selected stock API."""
    home.mkdir(parents=True, exist_ok=True)
    state = ObservedInitializer(setup, home)
    state.run()
    state.validate_outputs()
    if state.populations != 1 or any(phase["marker_exists"] for phase in state.phases):
        message = "Fresh state was not committed strictly after population/install"
        raise RuntimeError(message)
    expected = {
        "release": setup.selection.release,
        "puid": setup.uid,
        "pgid": setup.gid,
    }
    if json.loads(state.marker.read_bytes()) != expected or state.work.exists():
        message = "Fresh state marker or interrupted residue differs"
        raise RuntimeError(message)
    # Bind later app checks to this successful initializer, not the canonical
    # /userdata link which independent lifecycle controls deliberately replace.
    setup.active_home = (state.final / "system").resolve(strict=True)
    return state


def seeded_libraries(state: StateInitializer) -> dict[str, object]:  # noqa: C901 - compare each actual archive type without extracting it.
    """Compare installed library bytes/links against the actual SHARE archive."""
    links: dict[str, object] = {}
    compared = 0
    with tarfile.open(RUNTIME_ROOT / "stock-share.tar") as archive:
        for member in archive:
            relative = Path(member.name)
            if not relative.parts or relative.parts[0] not in ("roms", "bios"):
                continue
            destination = state.final / relative
            if member.issym():
                if (
                    not destination.is_symlink()
                    or os.readlink(destination) != member.linkname  # noqa: PTH115 - exact link text.
                ):
                    message = "Selected SHARE library symlink text differs"
                    raise RuntimeError(message)
                links[str(relative)] = member.linkname
                compared += 1
            elif member.isfile():
                if destination.is_symlink() or not destination.is_file():
                    message = "Selected SHARE library file absent"
                    raise RuntimeError(message)
                source = archive.extractfile(member)
                if source is None:
                    message = "Selected SHARE member unreadable"
                    raise RuntimeError(message)
                with source, destination.open("rb") as installed:
                    while True:
                        chunk = source.read(65536)
                        if installed.read(65536) != chunk:
                            message = "Selected SHARE library content differs"
                            raise RuntimeError(message)
                        if not chunk:
                            break
                compared += 1
    return {
        "archive_entries_compared": compared,
        "exact_seed_links": links,
        "roms": file_record(state.final / "roms"),
        "bios": file_record(state.final / "bios"),
        "datainit_roms": "validated-by-production-populate-full-byte-and-link-walk",
    }


def lifecycle(
    setup: SystemSetup, step: Callable[[str, Callable[[], dict[str, object]]], None]
) -> None:
    """Exercise real fresh/repeated state and independently preexisting libraries."""
    state = setup.evidence.run("fresh-stock-population", lambda: initialize(setup))
    step(
        "fresh-stock-population",
        lambda: {
            "marker": file_record(state.marker),
            "phases": state.phases.copy(),
            "seed": seeded_libraries(state),
        },
    )
    add_user_content(state)
    links = (Path("/userdata"), *IDENTITIES, DATABASE)
    paths = (*protected_paths(state), *links)
    before = records(paths)

    def repeat() -> dict[str, object]:
        state.run()
        if state.populations != 1:
            message = "Marked userdata was populated again"
            raise RuntimeError(message)
        return {
            **require_unchanged(before, paths),
            "populations": state.populations,
            "generated_maintenance": (
                "absent-controller-db-and-catalogs-only; existing-user-bytes-preserved"
            ),
        }

    step("repeat-user-preservation", repeat)
    FIXTURES.mkdir(mode=0o755)
    home = FIXTURES / "preexisting"
    home.mkdir()
    existing = StateInitializer(
        uid=setup.uid, gid=setup.gid, home=home, selection=setup.selection
    )
    retained: list[Path] = []
    for name in ("roms", "bios"):
        root = existing.final / name
        root.mkdir(parents=True)
        content = root / (
            "system-probe-user.rom" if name == "roms" else "system-probe-user.bin"
        )
        content.write_bytes(b"preexisting owned library\x00\xff\n")
        retained.extend((root, content))
    chown_tree(home, setup.uid, setup.gid)
    before_libraries = records(retained)
    detach_owned_links()

    def preexisting() -> dict[str, object]:
        initialized = initialize(setup, home)
        initialized.run()
        if any(
            set((initialized.final / name).iterdir()) != {retained[index + 1]}
            for index, name in ((0, "roms"), (2, "bios"))
        ):
            message = "Existing library was seeded over"
            raise RuntimeError(message)
        return require_unchanged(before_libraries, retained)

    step("preexisting-libraries", preexisting)


def userdata_refusals(  # noqa: C901, PLR0912, PLR0915 - keep fixed independent faults with their restoration.
    setup: SystemSetup, step: Callable[[str, Callable[[], dict[str, object]]], None]
) -> None:
    """Damage independently copied settled baselines and require named refusals."""
    baseline = setup.evidence.run("refusal-baseline", lambda: initialize(setup))
    add_user_content(baseline)
    FIXTURES.mkdir(mode=0o755)
    outside = FIXTURES / "outside"
    outside.mkdir()
    (outside / "keep").write_bytes(b"outside protected bytes\x00\xff\n")
    for name in REFUSALS:
        home = FIXTURES / "home"
        fresh = name.startswith("identity-") or name == "partial-marker"
        if fresh:
            home.mkdir()
        else:
            shutil.copytree(
                HOME,
                home,
                symlinks=True,
                ignore=shutil.ignore_patterns(
                    ".native-evidence", ".native-owner", ".native-control"
                ),
            )
        chown_tree(home, setup.uid, setup.gid)
        state = StateInitializer(
            uid=setup.uid, gid=setup.gid, home=home, selection=setup.selection
        )
        detach_owned_links(state)
        expected = "state release/identity mismatch"
        extra: list[Path] = [
            outside,
            outside / "keep",
            *IDENTITIES,
            DATABASE,
            Path("/userdata"),
        ]
        if name in ("foreign-release", "marker-uid", "marker-gid"):
            marker = json.loads(state.marker.read_bytes())
            key = (
                "release"
                if name == "foreign-release"
                else "puid"
                if name == "marker-uid"
                else "pgid"
            )
            marker[key] = (
                ("44" if setup.selection.release == "43.1" else "43.1")
                if key == "release"
                else int(marker[key]) + 1
            )
            state.marker.write_text(json.dumps(marker), encoding="utf-8")
        elif name == "filesystem-owner":
            os.chown(state.final / "system", setup.uid + 1, setup.gid)
            expected = "state ownership mismatch"
            extra.append(state.final / "system")
        elif name == "marker-symlink":
            state.marker.unlink()
            state.marker.symlink_to(outside / "keep")
        elif name in ("home-symlink", "ancestor-symlink"):
            home.rename(FIXTURES / "displaced")
            home.symlink_to(FIXTURES / "displaced", target_is_directory=True)
            if name == "ancestor-symlink":
                alias = FIXTURES / "alias"
                alias.symlink_to(FIXTURES, target_is_directory=True)
                state = StateInitializer(
                    uid=setup.uid,
                    gid=setup.gid,
                    home=alias / "displaced",
                    selection=setup.selection,
                )
                expected = "home has a symlinked ancestor"
            else:
                expected = "expected real directory"
        elif name.startswith("generated-"):
            generated = state.final / "system/.gow-full-x86-generated"
            if name == "generated-parent-symlink":
                generated.rename(state.final / "system/displaced-generated")
                generated.symlink_to(outside, target_is_directory=True)
                expected = "cannot safely prepare generated controller database"
            else:
                target = generated / "duckstation/gamecontrollerdb.txt"
                target.unlink()
                target.symlink_to(outside / "keep")
                expected = "unsafe generated controller database file"
            extra.append(generated)
        elif name in ("partial-unmarked", "partial-marker"):
            if state.marker.exists():
                state.marker.unlink()
            if name == "partial-marker":
                (home / ".gow-full-x86-state.json.partial").write_bytes(
                    b"interrupted marker bytes"
                )
                expected = "interrupted marker publication"
            else:
                expected = "interrupted or unrelated initialization directory"
        elif name.startswith("identity-"):
            destination = IDENTITIES[0]
            destination.unlink()
            if name == "identity-link":
                destination.symlink_to(outside / "keep")
                expected = "unrecognized machine-id link"
            else:
                destination.mkdir()
                (destination / "keep").write_bytes(b"identity destination user content")
                extra.append(destination / "keep")
                expected = "invalid machine-id destination"
        paths = (*protected_paths(state), *extra)
        step(
            name,
            partial(
                observe_state_refusal, run=state.run, expected=expected, paths=paths
            ),
        )
        # Remove only the fixed deliberately made identity fault, not its target.
        if name.startswith("identity-"):
            if IDENTITIES[0].is_symlink():
                IDENTITIES[0].unlink()
            else:
                (IDENTITIES[0] / "keep").unlink()
                IDENTITIES[0].rmdir()
            IDENTITIES[0].symlink_to("/userdata/system/machine-id")
        if home.is_symlink():
            home.unlink()
            shutil.rmtree(FIXTURES / "displaced")
        else:
            shutil.rmtree(home)
        alias = FIXTURES / "alias"
        if alias.is_symlink():
            alias.unlink()
    detach_owned_links(baseline)


def configuration_refusals(
    setup: SystemSetup, step: Callable[[str, Callable[[], dict[str, object]]], None]
) -> None:
    """Reach actual installed CLI selection/prerequisite/backend refusals."""
    state = setup.evidence.run("configuration-baseline", lambda: initialize(setup))
    add_user_content(state)
    paths = (*protected_paths(state), Path("/userdata"), *IDENTITIES, DATABASE)
    before = records(paths)
    config = RUNTIME_ROOT / "image-selection.json"
    original = config.read_bytes()
    metadata = config.stat()
    other = (
        ImageSelection("44", "v3", "stock-labwc")
        if setup.selection.release == "43.1"
        else ImageSelection("43.1", "generic", "xwayland-openbox")
    )
    variants = (
        ("missing-selection", None, b"No such file or directory"),
        ("malformed-selection", b"{", b"Expecting property name"),
        ("nonobject-selection", b"[]", b"Invalid packaged image configuration"),
        (
            "unsupported-selection",
            b'{"release":"44","cpu_variant":"generic","display_backend":"stock-labwc"}',
            b"Unsupported packaged release/CPU/display selection",
        ),
        (
            "wrong-stock-selection",
            json.dumps(other.record()).encode(),
            b"Packaged selection disagrees with stock release/interpreter",
        ),
    )
    for name, value, diagnostic in variants:

        def control(
            value: bytes | None = value, diagnostic: bytes = diagnostic
        ) -> dict[str, object]:
            try:
                config.unlink()
                if value is not None:
                    config.write_bytes(value)
                    config.chmod(0o644)
                checked = setup.command(
                    [sys_executable(), str(RUNTIME_ROOT / "runtime.py"), "init-state"]
                )
                if checked.returncode != 1 or diagnostic not in checked.stderr:
                    message = "Selection fault did not reach named production refusal"
                    raise RuntimeError(message)
                return {
                    "returncode": checked.returncode,
                    "diagnostic": diagnostic.decode(),
                    **require_unchanged(before, paths),
                }
            finally:
                config.write_bytes(original)
                config.chmod(metadata.st_mode & 0o7777)
                os.chown(config, metadata.st_uid, metadata.st_gid)
                os.utime(config, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))

        step(name, control)

    def command_refusal(
        action: str, diagnostic: bytes, environment: dict[str, str]
    ) -> dict[str, object]:
        checked = setup.command(
            argv=[sys_executable(), str(RUNTIME_ROOT / "runtime.py"), action],
            app=True,
            environment=environment,
        )
        if checked.returncode != 1 or diagnostic not in checked.stderr:
            message = "Command fault did not reach named production refusal"
            raise RuntimeError(message)
        return {
            "returncode": checked.returncode,
            "diagnostic": diagnostic.decode(),
            **require_unchanged(before, paths),
        }

    step(
        "missing-prerequisite",
        lambda: command_refusal(
            "check",
            b"missing runtime executable: python3",
            {**setup.environment, "PATH": "/nonexistent"},
        ),
    )
    if setup.selection.release == "44":
        step(
            "legacy-session-backend",
            lambda: command_refusal(
                "session",
                b"Configured stock LabWC cannot use the Xwayland/Openbox session path",
                setup.environment,
            ),
        )


def sys_executable() -> str:
    """Use the selected image's stock interpreter, never a host executable."""
    return "/usr/bin/python3"
