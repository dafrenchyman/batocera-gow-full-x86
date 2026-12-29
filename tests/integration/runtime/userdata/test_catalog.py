"""Packaged catalog installation, publication and launcher consumption."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import pytest

from batocera_gow import runtime as runtime_package
from tests.integration.runtime.fixture_files import fixture_executable

from .fixture_state import ASSETS, FIXTURES, MountedState, command, snapshot

pytestmark = pytest.mark.runtime


class TestState:
    """Exercise the production state initializer with one owned mount fixture."""

    fixture: MountedState  # pyright: ignore[reportUninitializedInstanceVariable]

    @pytest.fixture(autouse=True)
    def state(self, mounted_state: MountedState) -> None:
        """Borrow the concrete state without copying its mutable fields."""
        self.fixture = mounted_state

    def test_startup_installs_partial_psx_command_and_repeated_start_is_noop(
        self,
    ) -> None:
        """Install both scoped commands once without rewriting persistent files."""
        self.fixture.initializer().run()
        directory = self.fixture.final / "system/configs/emulationstation"
        destinations = [
            directory / name
            for name in ("es_systems_gow_duckstation.cfg", "es_systems_gow_xenia.cfg")
        ]
        identities = [
            (path.stat().st_ino, path.stat().st_mtime_ns) for path in destinations
        ]
        for path in destinations:
            assert (path.stat().st_uid, path.stat().st_gid) == (
                self.fixture.uid,
                self.fixture.gid,
            )
        self.fixture.initializer().run()
        assert [
            (path.stat().st_ino, path.stat().st_mtime_ns) for path in destinations
        ] == identities
        self.fixture.unchanged_external()

    def test_startup_preserves_user_psx_commands_instead_of_choosing_overlay_order(
        self,
    ) -> None:
        """Startup preserves user psx commands instead of choosing overlay order."""
        self.fixture.initializer().run()
        directory = self.fixture.final / "system/configs/emulationstation"
        destination = directory / "es_systems_gow_duckstation.cfg"
        destination.unlink()
        custom = directory / "es_systems_user.cfg"
        custom.write_text(
            "<systemList><system><name>psx</name><command>custom</command></system></systemList>",
            encoding="utf-8",
        )
        os.chown(custom, self.fixture.uid, self.fixture.gid)
        before = custom.read_bytes()
        self.fixture.initializer().run()
        assert not destination.exists()
        assert custom.read_bytes() == before
        custom.unlink()
        destination.write_bytes(b"user modified")
        os.chown(destination, self.fixture.uid, self.fixture.gid)
        self.fixture.initializer().run()
        assert destination.read_bytes() == b"user modified"
        self.fixture.unchanged_external()

    def test_override_directory_substitution_never_chowns_or_writes_foreign_target(
        self,
    ) -> None:
        """Override directory substitution never chowns or writes foreign target."""
        self.fixture.initializer().run()
        directory = self.fixture.final / "system/configs/emulationstation"
        shutil.rmtree(directory)
        outside = self.fixture.base / "foreign"
        outside.mkdir()
        (outside / "sentinel").write_bytes(b"foreign")
        before = snapshot(outside)
        chown = os.fchown
        displaced: list[Path] = []

        def substitute(descriptor: int, uid: int, gid: int) -> None:
            info = os.fstat(descriptor)
            if (
                not displaced
                and directory.exists()
                and info.st_ino == directory.stat().st_ino
            ):
                displaced.append(
                    self.fixture.replace_directory_as_app(directory, outside)
                )
            chown(descriptor, uid, gid)

        with (
            patch.object(os, "fchown", side_effect=substitute),
            pytest.raises(NotADirectoryError),
        ):
            self.fixture.initializer().install_emulator_overrides()
        assert displaced
        assert snapshot(outside) == before
        assert directory.is_symlink()
        assert list(displaced[0].iterdir()) == []
        self.fixture.unchanged_external()

    def test_catalog_publication_source_cannot_be_substituted_by_the_app(self) -> None:
        """Catalog publication source cannot be substituted by the app."""
        self.fixture.initializer().run()
        directory = self.fixture.final / "system/configs/emulationstation"
        destination = directory / "es_systems_gow_duckstation.cfg"
        destination.unlink()
        link = os.link
        attempted: list[Path] = []

        def attack(
            source: str,
            target: str,
            *,
            src_dir_fd: int | None = None,
            dst_dir_fd: int | None = None,
            follow_symlinks: bool = True,
        ) -> None:
            staging = Path(str(Path(f"/proc/self/fd/{src_dir_fd}").readlink()))
            attempted.append(staging)
            command(
                "setpriv",
                f"--reuid={self.fixture.uid}",
                f"--regid={self.fixture.gid}",
                "--clear-groups",
                sys.executable,
                str(FIXTURES / "unlink_publication.py"),
                str(staging / source),
            )
            link(
                source,
                target,
                src_dir_fd=src_dir_fd,
                dst_dir_fd=dst_dir_fd,
                follow_symlinks=follow_symlinks,
            )

        with patch.object(os, "link", side_effect=attack):
            self.fixture.initializer().install_emulator_overrides()
        assert len(attempted) == 1
        assert not attempted[0].exists()
        assert (
            destination.read_bytes()
            == (ASSETS / "es_systems_gow_duckstation.cfg").read_bytes()
        )
        assert destination.stat().st_nlink == 1
        self.fixture.unchanged_external()

    def test_installed_catalog_uses_packaged_wrapper_after_final_config_is_generated(
        self,
    ) -> None:
        """Execute installed catalog assets across launcher and consumer seams."""
        self.fixture.initializer().run()
        packaged = Path("/opt/gow-full-x86")
        launcher = Path("/usr/bin/emulatorlauncher")
        consumer = Path("/usr/bin/duckstation-qt")
        for path in (packaged, launcher, consumer):
            assert not path.exists(), "Fixture must never replace installed stock paths"
        packaged.mkdir()
        self.fixture.stack.callback(shutil.rmtree, packaged)
        shutil.copyfile(
            ASSETS / "duckstation_launcher.py", packaged / "duckstation_launcher.py"
        )
        package = packaged / "batocera_gow"
        package.mkdir()
        installed = Path(runtime_package.__file__).parent
        shutil.copyfile(installed.parent / "__init__.py", package / "__init__.py")
        shutil.copytree(installed, package / "runtime")
        wrappers = packaged / "emulator-wrappers"
        wrappers.mkdir()
        shutil.copyfile(
            ASSETS / "emulator-wrappers/duckstation-qt",
            wrappers / "duckstation-qt",
        )
        (wrappers / "duckstation-qt").chmod(0o755)
        fixture_executable(launcher, FIXTURES / "catalog_launcher.py")
        self.fixture.stack.callback(launcher.unlink)
        fixture_executable(consumer, FIXTURES / "catalog_consumer.py")
        self.fixture.stack.callback(consumer.unlink)
        destination = (
            self.fixture.final
            / "system/configs/emulationstation/es_systems_gow_duckstation.cfg"
        )
        # The initializer copied this repository-owned XML asset into fixture state.
        command_text = ET.fromstring(destination.read_bytes()).findtext(  # noqa: S314
            "system/command"
        )
        assert command_text is not None
        for placeholder, value in {
            "CONTROLLERSCONFIG": "",
            "SYSTEM": "psx",
            "ROM": shlex.quote("fixture disc.chd"),
            "GAMEINFOXML": "fixture.xml",
            "SYSTEMNAME": "PlayStation",
        }.items():
            command_text = command_text.replace("%" + placeholder + "%", value)
        witness = self.fixture.final / "wrapper-witness.json"
        for renderer in ("Vulkan", "OpenGL"):
            # Execute only the repository catalog's substituted fixture command.
            completed = subprocess.run(  # noqa: S603
                [
                    "/usr/bin/setpriv",
                    f"--reuid={self.fixture.uid}",
                    f"--regid={self.fixture.gid}",
                    "--clear-groups",
                    "/bin/sh",
                    "-c",
                    command_text,
                ],
                env={
                    **os.environ,
                    "PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin",
                    "DISPLAY": ":65535",
                    "GOW_FIXTURE_RENDERER": renderer,
                    "GOW_FIXTURE_WITNESS": str(witness),
                },
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            if renderer == "Vulkan":
                assert completed.returncode == 0, completed.stderr
                assert json.loads(witness.read_text(encoding="utf-8")) == [
                    "-batch",
                    "-nogui",
                    "--",
                    "fixture disc.chd",
                ]
                witness.unlink()
            else:
                assert completed.returncode != 0
                assert "OpenGL launch refused" in completed.stderr
                assert not witness.exists(), (
                    "Failed discovery must not exec uncorrected"
                )
        self.fixture.unchanged_external()
