"""Own stock userdata initialization and its marker-last reentry transaction."""

import filecmp
import json
import os
import stat
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.runtime.emulators.duckstation.install import command_asset
from batocera_gow.runtime.emulators.overrides import install_override
from batocera_gow.runtime.emulators.xenia.install import (
    command_asset as xenia_command_asset,
)
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

from .configuration import executable, fail
from .identity import HOME

HERE = RUNTIME_ROOT


def real_directory(path: Path) -> None:
    """Require a real directory, never a symlink at the supplied path."""
    if path.is_symlink() or not path.is_dir():
        fail("expected real directory: " + str(path))


def safe_link(path: Path, target: Path, allowed: Sequence[Path] = ()) -> None:
    """Replace only an empty directory or recognized link with the target."""
    if path.is_symlink():
        if os.readlink(path) == str(target):  # noqa: PTH115
            return
        # Path.readlink normalizes text; link recognition must compare exact bytes.
        if os.readlink(path) not in (str(target), *map(str, allowed)):  # noqa: PTH115
            fail("unrecognized symlink: " + str(path))
        path.unlink()
    elif path.exists():
        if not path.is_dir() or any(path.iterdir()):
            fail("conflicting path: " + str(path))
        path.rmdir()
    path.symlink_to(target)


def chown_tree(path: Path, uid: int, gid: int) -> None:
    """Set ownership recursively without following any symlink."""
    os.chown(path, uid, gid, follow_symlinks=False)
    if path.is_symlink():
        return
    for directory, dirs, files in os.walk(path, followlinks=False):
        for name in dirs + files:
            os.chown(Path(directory) / name, uid, gid, follow_symlinks=False)


class StateInitializer:
    """Populate owned userdata once while retaining interrupted-state refusals."""

    def __init__(
        self, uid: int, gid: int, home: Path = HOME, *, selection: ImageSelection
    ) -> None:
        """Configure the mounted home and identities without changing state."""
        self.uid: int
        self.gid: int
        self.home: Path
        self.uid, self.gid, self.home = uid, gid, home
        self.selection: ImageSelection = selection
        self.final: Path = home / "userdata"
        self.work: Path = home / ".gow-full-x86-init"
        self.stage: Path = self.work / "userdata"
        self.seed: Path = home / ".gow-full-x86-stock-seed"
        self.marker: Path = home / ".gow-full-x86-state.json"

    def validate_outputs(self) -> None:
        """Require the populated release and nonempty stock identity outputs."""
        for relative in (
            "system/data.version",
            "system/batocera.conf",
            "system/machine-id",
        ):
            path = self.final / relative
            if not path.resolve().is_relative_to(self.final):
                fail("initialized path escapes userdata: " + str(path))
            if not path.is_file() or path.is_symlink() or not path.stat().st_size:
                fail("missing initialized output: " + str(path))
        if (self.final / "system/data.version").read_text(
            encoding="utf-8"
        ).strip() != Path("/usr/share/batocera/batocera.version").read_text(
            encoding="utf-8"
        ).strip():
            fail("initialized data.version differs from packaged release")

    def validate_identity_destinations(self) -> None:
        """Refuse redirected identity destinations before population or relabeling."""
        destination = Path("/userdata")
        if destination.is_symlink():
            if os.readlink(destination) not in (str(self.final), str(self.stage)):  # noqa: PTH115
                fail("unrecognized symlink: " + str(destination))
        elif destination.exists() and (
            not destination.is_dir() or any(destination.iterdir())
        ):
            fail("conflicting path: " + str(destination))
        for path in (Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id")):
            if path.is_symlink():
                if os.readlink(path) != "/userdata/system/machine-id":  # noqa: PTH115
                    fail("unrecognized machine-id link: " + str(path))
            elif path.exists() and not path.is_file():
                fail("invalid machine-id destination")

    def links(self) -> None:
        """Expose userdata and stock machine identity through recognized links."""
        safe_link(Path("/userdata"), self.final)
        for path in (Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id")):
            if path.is_symlink():
                # Preserve exact stock target spelling, not Path normalization.
                if os.readlink(path) != "/userdata/system/machine-id":  # noqa: PTH115
                    fail("unrecognized machine-id link: " + str(path))
                continue
            if path.exists():
                if not path.is_file():
                    fail("invalid machine-id destination")
                path.unlink()
            path.symlink_to("/userdata/system/machine-id")

    # Keep the no-follow descriptor walk and publication checks in one audited
    # transaction so descriptor ownership remains visible through publication.
    def prepare_generated_controller_db(self) -> None:  # noqa: C901, PLR0912, PLR0915
        """Expose one absent stock output backed by owned userdata.

        Root operations use no-follow directory descriptors, never a checked
        pathname whose ancestors the app can replace. Existing files and
        unexpected links are refused. The caller still owns the userdata lease;
        descriptor traversal does not reserve names against concurrent renames.
        """
        destination = Path("/usr/share/duckstation/resources/gamecontrollerdb.txt")
        target = (
            self.final
            / "system/.gow-full-x86-generated/duckstation/gamecontrollerdb.txt"
        )
        if (
            not self.home.is_absolute()
            or self.home == Path("/")
            or ".." in self.home.parts
        ):
            fail("unsafe generated controller database home")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            with ExitStack() as descriptors:
                root = os.open("/", flags)
                descriptors.callback(os.close, root)
                directories: list[tuple[int, str, int]] = []

                def open_directory(parent: int, name: str) -> int:
                    descriptor = os.open(name, flags, dir_fd=parent)
                    descriptors.callback(os.close, descriptor)
                    directories.append((parent, name, descriptor))
                    return descriptor

                stock = root
                for name in (None, "usr", "share", "duckstation", "resources"):
                    if name is not None:
                        stock = open_directory(stock, name)
                    info = os.fstat(stock)
                    if (info.st_uid, info.st_gid) != (0, 0) or info.st_mode & 0o022:
                        fail("unsafe stock controller database directory")
                try:
                    link = os.stat(
                        destination.name, dir_fd=stock, follow_symlinks=False
                    )
                except FileNotFoundError:
                    link = None
                if link is not None and (
                    not stat.S_ISLNK(link.st_mode)
                    or (link.st_uid, link.st_gid) != (0, 0)
                    or os.readlink(destination.name, dir_fd=stock) != str(target)
                ):
                    fail("unexpected stock controller database destination")

                data = root
                for name in self.home.parts[1:-1]:
                    data = open_directory(data, name)
                    info = os.fstat(data)
                    if (info.st_uid, info.st_gid) != (0, 0) or info.st_mode & 0o022:
                        fail("unsafe generated controller database ancestor")
                for name, create in (
                    (self.home.name, False),
                    ("userdata", False),
                    ("system", False),
                    (".gow-full-x86-generated", True),
                    ("duckstation", True),
                ):
                    created = False
                    parent_info = os.fstat(data)
                    created_gid = (
                        parent_info.st_gid
                        if parent_info.st_mode & stat.S_ISGID
                        else os.getegid()
                    )
                    if create:
                        try:
                            os.mkdir(name, mode=0o700, dir_fd=data)
                        except FileExistsError:
                            pass
                        else:
                            created = True
                    data = open_directory(data, name)
                    info = os.fstat(data)
                    expected_owner = (
                        (0, created_gid) if created else (self.uid, self.gid)
                    )
                    if (info.st_uid, info.st_gid) != expected_owner:
                        fail("unsafe generated controller database directory")
                    if created:
                        os.fchown(data, self.uid, self.gid)
                        info = os.fstat(data)
                        if (info.st_uid, info.st_gid) != (self.uid, self.gid):
                            fail(
                                "generated controller database directory owner changed"
                            )

                created = False
                try:
                    descriptor = os.open(
                        target.name,
                        os.O_WRONLY
                        | os.O_CREAT
                        | os.O_EXCL
                        | os.O_NOFOLLOW
                        | os.O_CLOEXEC,
                        0o600,
                        dir_fd=data,
                    )
                except FileExistsError:
                    # O_PATH inspects even a FIFO or device without opening it
                    # for I/O, and O_NOFOLLOW leaves a symlink itself inspectable.
                    descriptor = os.open(
                        target.name,
                        os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC,
                        dir_fd=data,
                    )
                else:
                    created = True
                descriptors.callback(os.close, descriptor)
                info = os.fstat(descriptor)
                parent_info = os.fstat(data)
                created_gid = (
                    parent_info.st_gid
                    if parent_info.st_mode & stat.S_ISGID
                    else os.getegid()
                )
                expected_owner = (0, created_gid) if created else (self.uid, self.gid)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_nlink != 1
                    or (info.st_uid, info.st_gid) != expected_owner
                ):
                    fail("unsafe generated controller database file")
                if created:
                    os.fchown(descriptor, self.uid, self.gid)
                info = os.fstat(descriptor)
                if info.st_nlink != 1 or (info.st_uid, info.st_gid) != (
                    self.uid,
                    self.gid,
                ):
                    fail("generated controller database file owner or links changed")
                current = os.stat(target.name, dir_fd=data, follow_symlinks=False)
                if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
                    fail("generated controller database file was replaced")
                # Refuse observed substitutions before publishing the fixed
                # link. This check is not an atomic concurrent-rename barrier.
                for parent, name, descriptor in directories:
                    current = os.stat(name, dir_fd=parent, follow_symlinks=False)
                    opened = os.fstat(descriptor)
                    if (current.st_dev, current.st_ino) != (
                        opened.st_dev,
                        opened.st_ino,
                    ):
                        fail("generated controller database ancestor was replaced")
                if link is None:
                    os.symlink(str(target), destination.name, dir_fd=stock)
        except OSError as error:
            message = "cannot safely prepare generated controller database"
            raise RuntimeError(message) from error

    def install_emulator_overrides(self) -> None:
        """Install absent project catalog additions before ES reads its systems."""
        overrides = [
            (
                "psx",
                "es_systems_gow_duckstation.cfg",
                "DuckStation PSX",
                command_asset(HERE, self.selection),
            ),
            (
                "xbox360",
                "es_systems_gow_xenia.cfg",
                "Xenia Xbox360",
                xenia_command_asset(HERE, self.selection),
            ),
        ]
        for system, filename, label, asset in overrides:
            disposition = install_override(
                self.home,
                self.uid,
                self.gid,
                asset,
                system_name=system,
                override_name=filename,
            )
            sys.stderr.write(label + " override: " + disposition + "\n")

    def populate(self) -> None:
        """Run stock SHARE population and check newly seeded ROM tree bytes."""
        # The stock script tolerates absent optional defaults, including ES's
        # first-run settings file. Do not impose errexit on its control flow.
        # Still verify the ROM trees it must copy into previously absent roots.
        sources = []
        for source in Path("/usr/share/batocera/datainit/roms").iterdir():
            destination = self.stage / "roms" / source.name
            if (
                source.is_dir()
                and not source.is_symlink()
                and not destination.exists()
                and not destination.is_symlink()
            ):
                sources.append((source, destination))
        # Execute the unchanged stock population script using the selected PATH.
        subprocess.run(  # noqa: S603
            [executable("bash"), "/etc/init.d/S12populateshare", "start"], check=True
        )
        for source, destination in sources:
            real_directory(destination)
            for directory, dirs, files in os.walk(source, followlinks=False):
                for name in dirs + files:
                    original = Path(directory) / name
                    copied = destination / original.relative_to(source)
                    if original.is_symlink():
                        # Stock seed links must retain their exact target text.
                        if not copied.is_symlink() or os.readlink(  # noqa: PTH115
                            copied
                        ) != os.readlink(original):  # noqa: PTH115
                            fail(
                                "stock ROM seed link missing or changed: " + str(copied)
                            )
                    elif original.is_dir():
                        real_directory(copied)
                    elif (
                        copied.is_symlink()
                        or not copied.is_file()
                        or not filecmp.cmp(original, copied, shallow=False)
                    ):
                        fail("stock ROM seed file missing or changed: " + str(copied))

    def run(self) -> None:
        """Initialize or validate state, publishing the marker only on success.

        Failed population deliberately leaves its interrupted-state evidence.
        It must not be retried over a partially installed tree.
        """
        real_directory(self.home)
        if self.home.resolve() != self.home:
            fail("home has a symlinked ancestor")
        self.validate_identity_destinations()
        partial = self.home / ".gow-full-x86-state.json.partial"
        if partial.exists() or partial.is_symlink():
            fail("interrupted marker publication")
        if not self.final.exists():
            self.final.mkdir()
        real_directory(self.final)
        Path("/var/lib/dbus").mkdir(parents=True, exist_ok=True)
        expected: dict[str, str | int] = {
            "release": self.selection.release,
            "puid": self.uid,
            "pgid": self.gid,
        }
        if self.marker.exists() or self.marker.is_symlink():
            self._validate_marker(expected)
            self.validate_outputs()
            self.links()
            self.prepare_generated_controller_db()
            self.install_emulator_overrides()
            return
        self._require_uninitialized()
        self._seed_new()
        self._install_populated_tree()
        self.validate_outputs()
        self.links()
        self.prepare_generated_controller_db()
        self.install_emulator_overrides()
        self._publish_marker(expected)

    def _validate_marker(self, expected: Mapping[str, str | int]) -> None:
        """Refuse another release, account identity or unexpected state owner."""
        if (
            self.marker.is_symlink()
            or json.loads(self.marker.read_text(encoding="utf-8")) != expected
        ):
            fail("state release/identity mismatch")
        for path in (self.home, self.final, self.final / "system", self.marker):
            info = path.stat()
            if info.st_uid != self.uid or info.st_gid != self.gid:
                fail("state ownership mismatch: " + str(path))

    def _require_uninitialized(self) -> None:
        """Refuse interrupted initialization and unrelated userdata content."""
        if (
            self.work.exists()
            or self.work.is_symlink()
            or self.seed.exists()
            or self.seed.is_symlink()
        ):
            fail("interrupted or unrelated initialization directory")
        if {p.name for p in self.final.iterdir()} - {"roms", "bios"}:
            fail("unrecognized contents in uninitialized userdata")
        if (
            Path("/boot/postshare.sh").exists()
            or Path("/boot/postshare.sh").is_symlink()
        ):
            fail("unexpected /boot/postshare.sh")

    def _seed_new(self) -> None:
        """Extract and populate the complete stock seed away from library binds."""
        self.work.mkdir(mode=0o700)
        self.stage.mkdir()
        # Only the immutable staged SHARE archive and owned staging path are argv.
        subprocess.run(  # noqa: S603
            [
                executable("tar"),
                "--numeric-owner",
                "--acls",
                "--xattrs",
                "--xattrs-include=*",
                "-xpf",
                str(HERE / "stock-share.tar"),
                "-C",
                str(self.stage),
            ],
            check=True,
        )
        for directory, dirs, files in os.walk(self.stage, followlinks=False):
            for name in dirs + files:
                path = Path(directory) / name
                if path.is_symlink() and not path.resolve().is_relative_to(self.stage):
                    fail("SHARE seed symlink escapes staging: " + str(path))
        system = self.stage / "system"
        system.mkdir(exist_ok=True)
        real_directory(system)
        version = system / "data.version"
        if version.is_symlink():
            fail("seed data.version is a symlink")
        if not version.exists():
            version.touch()
        safe_link(Path("/userdata"), self.stage, allowed=(self.final,))
        self.populate()

    def _install_populated_tree(self) -> None:
        """Install absent roots without writing into existing operator libraries."""
        for child in self.stage.iterdir():
            destination = self.final / child.name
            if child.name in ("roms", "bios") and (
                destination.exists() or destination.is_symlink()
            ):
                continue
            if destination.exists() or destination.is_symlink():
                fail("userdata collision: " + str(destination))
            child.rename(destination)
            chown_tree(destination, self.uid, self.gid)
        self.stage.rename(self.seed)
        self.work.rmdir()
        chown_tree(self.seed, self.uid, self.gid)
        os.chown(self.final, self.uid, self.gid)
        os.chown(self.home, self.uid, self.gid)
        safe_link(Path("/userdata"), self.final, allowed=(self.stage,))

    def _publish_marker(self, expected: Mapping[str, str | int]) -> None:
        """Publish successful population last, after every stock output check."""
        # Atomic marker publication is the final operation. Failed initialization
        # is deliberately not retried over a partially installed tree.
        temporary = self.home / ".gow-full-x86-state.json.partial"
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(expected, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(temporary, self.uid, self.gid)
        temporary.replace(self.marker)
