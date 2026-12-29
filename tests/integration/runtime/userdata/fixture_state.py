"""Own disposable userdata mounts, stock seeds and external-state witnesses."""

import shutil
import stat
import subprocess
import sys
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session import state

SOURCE = Path("/project")
ASSETS = SOURCE / "build-assets/runtime"
FIXTURES = Path(__file__).with_name("executable_fixtures")


def command(*args: str) -> None:
    """Run a fixture command and fail on unsuccessful completion."""
    # Only fixed argv from the isolated fixture reaches this helper.
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)  # noqa: S603


def snapshot(root: Path) -> dict[str, tuple[int, int, int, bytes | None]]:
    """Record ownership, permissions and file contents beneath a fixture root."""
    result = {}
    for path in [root, *root.rglob("*")]:
        info = path.lstat()
        result[str(path.relative_to(root))] = (
            info.st_uid,
            info.st_gid,
            stat.S_IMODE(info.st_mode),
            path.read_bytes() if path.is_file() else None,
        )
    return result


@dataclass
class ReplacementState:
    """Retain a race callback's displaced directory for assertions and restoration."""

    displaced: Path | None = None


class MountedState:
    """Keep one case's mount registrations and mutable selected app identity."""

    home: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    final: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    roms: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    before: dict[  # pyright: ignore[reportUninitializedInstanceVariable]
        str, tuple[int, int, int, bytes | None]
    ]
    udev_before: dict[  # pyright: ignore[reportUninitializedInstanceVariable]
        str, tuple[int, int, int, bytes | None]
    ]
    data: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    uid: int  # pyright: ignore[reportUninitializedInstanceVariable]
    gid: int  # pyright: ignore[reportUninitializedInstanceVariable]
    resources: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    resource_source: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    database: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    resource_before: dict[  # pyright: ignore[reportUninitializedInstanceVariable]
        str, tuple[int, int, int, bytes | None]
    ]

    def __init__(self, stack: ExitStack, base: Path) -> None:
        """Borrow the fixture's cleanup scope before preparing any mounts."""
        self.stack = stack
        self.base = base

    def prepare_library_mounts(self) -> None:
        """Mount private home and readonly libraries, registering each unmount."""
        self.home = Path("/home/retro")
        self.home.mkdir(parents=True, exist_ok=True)
        command("mount", "-t", "tmpfs", "tmpfs", str(self.home))
        self.stack.callback(command, "umount", str(self.home))
        self.stack.callback(self.remove_userdata_link)
        self.final = self.home / "userdata"
        self.final.mkdir()
        (self.home / "udev").mkdir()
        (self.home / "udev/untouched").write_text(
            "Wolf-owned fake database", encoding="utf-8"
        )
        self.roms = self.base / "ROMs"
        (self.roms / "bioses").mkdir(parents=True)
        (self.roms / "game.rom").write_text("legal fixture", encoding="utf-8")
        (self.roms / "bioses/bios.bin").write_text("BIOS fixture", encoding="utf-8")
        for name, source in (("roms", self.roms), ("bios", self.roms / "bioses")):
            target = self.final / name
            target.mkdir()
            command("mount", "--bind", str(source), str(target))
            self.stack.callback(command, "umount", str(target))
            command("mount", "-o", "remount,bind,ro", str(target))
        self.before = snapshot(self.roms)
        self.udev_before = snapshot(self.home / "udev")

    def prepare_stock_seed(self) -> None:
        """Create untouched stock population inputs and a SHARE seed archive."""
        init = Path("/etc/init.d/S12populateshare")
        init.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(
            SOURCE / "tests/integration/runtime/userdata/stock-S12populateshare", init
        )
        self.data = Path("/usr/share/batocera/datainit")
        if self.data.exists():
            shutil.rmtree(self.data)
        for directory in (
            "roms/mame/mame2003",
            "roms/fixture-system",
            "bios",
            "decorations",
            "system/configs/emulationstation",
        ):
            (self.data / directory).mkdir(parents=True, exist_ok=True)
        (self.data / "roms/fixture-system/_info.txt").write_text(
            "stock game defaults", encoding="utf-8"
        )
        (self.data / "bios/stock-bios.txt").write_text(
            "stock BIOS defaults", encoding="utf-8"
        )
        (self.data / "decorations/readme.txt").write_text(
            "stock decorations", encoding="utf-8"
        )
        (self.data / "system/batocera.conf").write_text(
            "system.language=en_US\n", encoding="utf-8"
        )
        Path("/usr/share/batocera/batocera.version").write_text(
            "43.1 2026/05/29\n", encoding="utf-8"
        )
        Path("/boot").mkdir(exist_ok=True)
        seed = self.base / "share"
        (seed / "roms").mkdir(parents=True)
        (seed / "bios").mkdir()
        (seed / "roms/share-only.rom").write_text("stock SHARE ROM", encoding="utf-8")
        (seed / "bios/share-only.bios").write_text("stock SHARE BIOS", encoding="utf-8")
        (seed / "share-only.txt").write_text("preserve me", encoding="utf-8")
        command(
            "tar",
            "--numeric-owner",
            "--acls",
            "--xattrs",
            "-cpf",
            str(self.base / "stock-share.tar"),
            "-C",
            str(seed),
            ".",
        )

    def prepare_resource_mount(self) -> None:
        """Mount a private stock resource tree with root-owned original files."""
        for name in ("es_systems_gow_duckstation.cfg", "es_systems_gow_xenia.cfg"):
            shutil.copyfile(ASSETS / name, self.base / name)
        self.uid, self.gid = 1234, 1235
        self.resources = Path("/usr/share/duckstation/resources")
        self.resources.mkdir(parents=True, exist_ok=True)
        self.resource_source = self.base / "resources"
        self.resource_source.mkdir(mode=0o755)
        (self.resource_source / "stock-resource").write_bytes(b"unchanged stock")
        command("mount", "--bind", str(self.resource_source), str(self.resources))
        self.stack.callback(command, "umount", str(self.resources))
        self.database = self.resources / "gamecontrollerdb.txt"
        assert not self.database.exists()
        assert not self.database.is_symlink()
        self.resource_before = snapshot(self.resources)

    @staticmethod
    def remove_userdata_link() -> None:
        """Remove only the userdata symlink created inside the fixture container."""
        userdata = Path("/userdata")
        if userdata.is_symlink():
            userdata.unlink()

    def initializer(self) -> state.StateInitializer:
        """Create the initializer for the fixture's selected app identity."""
        return state.StateInitializer(
            self.uid,
            self.gid,
            selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
        )

    def unchanged_external(self) -> None:
        """Verify external library and Wolf-owned udev state remain untouched."""
        assert snapshot(self.roms) == self.before
        assert snapshot(self.home / "udev") == self.udev_before

    def replace_directory_as_app(self, directory: Path, outside: Path) -> Path:
        """Substitute an ancestor using only the initialized app's privileges."""
        # Moving a root-owned 0700 directory across parents requires write
        # access to it; renaming within its app-owned parent does not.
        displaced = directory.with_name(directory.name + "-displaced")
        command(
            "setpriv",
            f"--reuid={self.uid}",
            f"--regid={self.gid}",
            "--clear-groups",
            sys.executable,
            str(FIXTURES / "replace_directory.py"),
            str(directory),
            str(displaced),
            str(outside),
        )
        return displaced
