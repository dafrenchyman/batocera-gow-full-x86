"""Packaged userdata seeding and repeated startup preservation."""

import json
from pathlib import Path

import pytest

from .fixture_state import MountedState

pytestmark = pytest.mark.runtime


class TestState:
    """Exercise the production state initializer with one owned mount fixture."""

    fixture: MountedState  # pyright: ignore[reportUninitializedInstanceVariable]

    @pytest.fixture(autouse=True)
    def state(self, mounted_state: MountedState) -> None:
        """Borrow the concrete state without copying its mutable fields."""
        self.fixture = mounted_state

    def test_stock_initializer_stages_and_preserves_every_seed(self) -> None:
        """Stock initializer stages and preserves every seed."""
        self.fixture.initializer().run()
        marker = json.loads(
            (self.fixture.home / ".gow-full-x86-state.json").read_text(encoding="utf-8")
        )
        assert marker == {
            "release": "43.1",
            "puid": self.fixture.uid,
            "pgid": self.fixture.gid,
        }
        assert (self.fixture.final / "share-only.txt").read_text(
            encoding="utf-8"
        ) == "preserve me"
        assert (
            self.fixture.home / ".gow-full-x86-stock-seed/roms/share-only.rom"
        ).read_text(encoding="utf-8") == "stock SHARE ROM"
        assert (
            self.fixture.home / ".gow-full-x86-stock-seed/bios/share-only.bios"
        ).read_text(encoding="utf-8") == "stock SHARE BIOS"
        assert (
            self.fixture.home / ".gow-full-x86-stock-seed/roms/fixture-system/_info.txt"
        ).exists()
        assert str(Path("/userdata").readlink()) == str(self.fixture.final)
        assert (
            (self.fixture.final / "system/machine-id")
            .read_text(encoding="utf-8")
            .strip()
        )
        assert (self.fixture.final / "system").stat().st_uid == self.fixture.uid
        self.fixture.unchanged_external()
        settings = (
            self.fixture.final / "system/configs/emulationstation/es_settings.cfg"
        )
        settings.write_text("changed preference", encoding="utf-8")
        original_stat = (settings.stat().st_ino, settings.stat().st_mtime_ns)
        self.fixture.initializer().run()
        assert settings.read_text(encoding="utf-8") == "changed preference"
        assert (settings.stat().st_ino, settings.stat().st_mtime_ns) == original_stat
        self.fixture.unchanged_external()

    def test_explicit_zero_identity_is_not_defaulted(self) -> None:
        """Explicit zero identity is not defaulted."""
        self.fixture.uid = self.fixture.gid = 0
        self.fixture.initializer().run()
        assert (
            json.loads(
                (self.fixture.home / ".gow-full-x86-state.json").read_text(
                    encoding="utf-8"
                )
            )["puid"]
            == 0
        )
        self.fixture.initializer().run()
        self.fixture.unchanged_external()

    def test_absent_optional_es_defaults_do_not_prevent_first_run(self) -> None:
        """Absent optional es defaults do not prevent first run."""
        self.fixture.initializer().run()
        assert not (
            self.fixture.final / "system/configs/emulationstation/es_settings.cfg"
        ).exists()
        assert (self.fixture.final / "system/batocera.conf").read_text(
            encoding="utf-8"
        ) == "system.language=en_US\n"
        assert (self.fixture.home / ".gow-full-x86-state.json").is_file()
        self.fixture.initializer().run()
        self.fixture.unchanged_external()
