"""Packaged userdata initialization failure and admission refusals."""

import json
import os

import pytest

from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session import state
from tests.integration.runtime.fixture_files import executable

from .fixture_state import MountedState, command

pytestmark = pytest.mark.runtime


class TestState:
    """Exercise the production state initializer with one owned mount fixture."""

    fixture: MountedState  # pyright: ignore[reportUninitializedInstanceVariable]

    @pytest.fixture(autouse=True)
    def state(self, mounted_state: MountedState) -> None:
        """Borrow the concrete state without copying its mutable fields."""
        self.fixture = mounted_state

    def test_required_configuration_copy_failure_cannot_publish_marker(self) -> None:
        """Required configuration copy failure cannot publish marker."""
        bindir = self.fixture.base / "bin"
        bindir.mkdir()
        executable(
            bindir / "cp",
            """\
#!/bin/sh
for argument; do
    case "$argument" in
        */datainit/system/batocera.conf) exit 29 ;;
    esac
done
exec /usr/bin/cp "$@"
""",
        )
        old = os.environ["PATH"]
        os.environ["PATH"] = str(bindir) + ":" + old
        try:
            with pytest.raises(RuntimeError):
                self.fixture.initializer().run()
        finally:
            os.environ["PATH"] = old
        assert not (self.fixture.home / ".gow-full-x86-state.json").exists()
        self.fixture.unchanged_external()

    def test_pipeline_failure_cannot_publish_marker(self) -> None:
        """Pipeline failure cannot publish marker."""
        bindir = self.fixture.base / "bin"
        bindir.mkdir()
        executable(bindir / "find", "#!/bin/sh\nexit 29\n")
        old = os.environ["PATH"]
        os.environ["PATH"] = str(bindir) + ":" + old
        try:
            with pytest.raises(RuntimeError):
                self.fixture.initializer().run()
        finally:
            os.environ["PATH"] = old
        assert not (self.fixture.home / ".gow-full-x86-state.json").exists()
        self.fixture.unchanged_external()

    def test_unrelated_userdata_and_interrupted_initialization_refused(self) -> None:
        """Unrelated userdata and interrupted initialization refused."""
        extra = self.fixture.final / "unrelated"
        extra.write_text("do not overwrite", encoding="utf-8")
        with pytest.raises(RuntimeError):
            self.fixture.initializer().run()
        assert extra.read_text(encoding="utf-8") == "do not overwrite"
        extra.unlink()
        (self.fixture.home / ".gow-full-x86-init").mkdir()
        with pytest.raises(RuntimeError):
            self.fixture.initializer().run()
        self.fixture.unchanged_external()

    def test_marker_identity_change_refused_without_reseeding(self) -> None:
        """Marker identity change refused without reseeding."""
        self.fixture.initializer().run()
        with pytest.raises(RuntimeError):
            state.StateInitializer(
                self.fixture.uid + 1,
                self.fixture.gid,
                selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
            ).run()
        self.fixture.unchanged_external()

    def test_seed_symlink_escape_is_refused_before_stock_population(self) -> None:
        """Seed symlink escape is refused before stock population."""
        seed = self.fixture.base / "share"
        (seed / "system").symlink_to("/etc")
        command(
            "tar",
            "--numeric-owner",
            "-cpf",
            str(self.fixture.base / "stock-share.tar"),
            "-C",
            str(seed),
            ".",
        )
        with pytest.raises(RuntimeError):
            self.fixture.initializer().run()
        assert not (self.fixture.home / ".gow-full-x86-state.json").exists()
        self.fixture.unchanged_external()

    def test_changed_marker_release_and_ownership_are_refused(self) -> None:
        """Changed marker release and ownership are refused."""
        self.fixture.initializer().run()
        marker = self.fixture.home / ".gow-full-x86-state.json"
        data = json.loads(marker.read_text(encoding="utf-8"))
        data["release"] = "other"
        marker.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(RuntimeError):
            self.fixture.initializer().run()
        data["release"] = "43.1"
        marker.write_text(json.dumps(data), encoding="utf-8")
        os.chown(self.fixture.final / "system", self.fixture.uid + 1, self.fixture.gid)
        with pytest.raises(RuntimeError):
            self.fixture.initializer().run()
        self.fixture.unchanged_external()
