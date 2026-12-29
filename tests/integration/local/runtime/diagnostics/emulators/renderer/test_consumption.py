"""Original selected actor must actually open unchanged media members."""

import json
from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.emulators.renderer.contract import record
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.media.models import MediaMember, MediaSelection

from .process_fixtures import child_files


def test_observed_media_requires_original_actor_open_member(tmp_path: Path) -> None:
    """Prepared media/argv cannot manufacture a consumed-selection artifact."""
    media = tmp_path / "selected.chd"
    media.write_bytes(b"disposable selected member")
    wrong = tmp_path / "unselected.chd"
    wrong.write_bytes(b"another member")
    info = media.stat()
    selection = MediaSelection(
        system="psx",
        entry=media.name,
        members=(
            MediaMember(
                relative_path=media.name,
                identity=(info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns),
                size=info.st_size,
            ),
        ),
        identity="b" * 32,
    )
    probe = EmulatorProbe(tmp_path, case="psx-duckstation", roms_view=tmp_path)
    probe.selection = selection
    with child_files([wrong]) as (_wrong_child, wrong_pin):
        probe.emulator_identity = ProcessIdentity(wrong_pin.pid, wrong_pin.start)
        assert probe.media.selected_disc_access({}) is False
        assert not (tmp_path / "observed-selection.json").exists()
    with child_files([media]) as (_selected_child, selected_pin):
        wrong.replace(media)
        with child_files([media]) as (_replacement, replacement_pin):
            probe.emulator_identity = ProcessIdentity(
                replacement_pin.pid, replacement_pin.start
            )
            assert probe.media.selected_disc_access({}) is False
            assert not (tmp_path / "observed-selection.json").exists()
        probe.emulator_identity = ProcessIdentity(selected_pin.pid, selected_pin.start)
        assert probe.media.selected_disc_access({}) is True
        assert probe.media.selected_disc_access({}) is True
        observed = json.loads((tmp_path / "observed-selection.json").read_bytes())
        assert observed["identity"] == selection.identity
        assert record(probe.result["media_consumption"])["actor"] == {
            "pid": selected_pin.pid,
            "start": selected_pin.start,
        }
