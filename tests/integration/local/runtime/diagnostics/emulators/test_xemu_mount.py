"""Test xemu mount."""

import json
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
)

from .xemu_mount_fixtures import (
    install_xbox_mount_observations,
    owned_xbox_disc_probe,
    write_xbox_squashfs_files,
)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "writable",
        "escape",
        "different-backing",
        "non-loop",
        "wrong-filesystem",
        "ambiguous-mount",
        "unsupported",
        "not-regular",
    ],
)
def test_xbox_squashfs_disc_requires_unique_readonly_selected_archive_backing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Bind the disc to the selected inode, rejecting writable or unrelated views."""
    files = write_xbox_squashfs_files(tmp_path, fault)
    before = (files.archive.read_bytes(), files.config.read_bytes())
    install_xbox_mount_observations(monkeypatch, files, fault)
    probe = owned_xbox_disc_probe(tmp_path, files.archive.name)
    if fault == "none":
        assert probe.xemu.xemu_disc() == files.disc
        assert files.disc.read_bytes() == b"private disc in modeled mount"
    else:
        with pytest.raises(ProbeError):
            probe.xemu.xemu_disc()
    assert (files.archive.read_bytes(), files.config.read_bytes()) == before
    assert "private" not in json.dumps(probe.result)
    assert probe.result["native_device_consumption"] == {"status": "untested"}
