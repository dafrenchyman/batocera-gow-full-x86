"""Xemu mount fixtures."""

import os
from dataclasses import (
    dataclass,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.emulators.media.models import (
    MediaSelection,
)

from .consumption_observers import local_input_view
from .global_patches import patch_original_global
from .xemu_consumption_files import write_xbox_settings


def owned_xbox_disc_probe(root: Path, entry: str) -> diagnostic_probe.EmulatorProbe:
    """Configure a selected owned file without allocating native resources."""
    probe = diagnostic_probe.EmulatorProbe(root, case="xbox-xemu")
    probe.selection = MediaSelection("xbox", entry, (), "selected-disc-identity")
    return probe


@dataclass(frozen=True)
class XboxSquashfsFiles:
    """Own archive, extracted stand-in and observations, with no actual mounts."""

    archive: Path
    disc: Path
    mount: Path
    backing: Path
    mountinfo: Path
    config: Path


def write_xbox_squashfs_files(root: Path, fault: str) -> XboxSquashfsFiles:
    """Materialize a synthetic mount boundary over real independently owned files."""
    roms = root / "roms"
    roms.mkdir()
    mount = root / "mounted images" / "private-archive"
    mount.mkdir(parents=True)
    archive = roms / (
        "private-archive.zip" if fault == "unsupported" else "private-archive.squashfs"
    )
    archive.write_bytes(b"private selected archive")
    disc = mount / "private-disc.iso"
    disc.write_bytes(b"private disc in modeled mount")
    if fault == "escape":
        outside = root / "private-outside.iso"
        disc.rename(outside)
        disc.symlink_to(outside)
    elif fault == "not-regular":
        disc.unlink()
        disc.mkdir()
    alias = root / "private-backing-alias"
    if fault == "different-backing":
        alias.write_bytes(archive.read_bytes())
    else:
        alias.hardlink_to(archive)
    backing = root / "sys" / "loop7" / "loop" / "backing_file"
    backing.parent.mkdir(parents=True)
    backing.write_text(str(alias).lstrip("/") + "\n", encoding="utf-8")
    escaped_mount = str(mount).replace(" ", r"\040")
    device = "/dev/sda" if fault == "non-loop" else "/dev/loop7"
    filesystem = "ext4" if fault == "wrong-filesystem" else "squashfs"
    row = f"30 20 7:7 / {escaped_mount} ro - {filesystem} {device} ro\n"
    mountinfo = root / "mountinfo"
    mountinfo.write_text(
        row * (2 if fault == "ambiguous-mount" else 1), encoding="utf-8"
    )
    config = root / "xemu.toml"
    write_xbox_settings(config, disc, "none")
    return XboxSquashfsFiles(archive, disc, mount, backing, mountinfo, config)


def install_xbox_mount_observations(
    monkeypatch: pytest.MonkeyPatch, files: XboxSquashfsFiles, fault: str
) -> None:
    """Supply synthetic mountinfo/statvfs, not privileged or stock mount acceptance."""
    patch_original_global(
        monkeypatch=monkeypatch, name="XEMU_CONFIG", value=files.config
    )
    patch_original_global(
        monkeypatch=monkeypatch,
        name="Path",
        value=local_input_view(
            {
                "/userdata/roms": files.archive.parent,
                "/var/run/squashfs": files.mount.parent,
                "/proc/self/mountinfo": files.mountinfo,
                "/sys/class/block": files.backing.parents[2],
            },
            {},
            files.archive.parent / "unused-status",
        ),
    )
    original = os.statvfs

    def observed_statvfs(path: str | os.PathLike[str]) -> os.statvfs_result:
        if os.fspath(path) == str(files.disc):
            flags = 0 if fault == "writable" else os.ST_RDONLY
            return os.statvfs_result((4096, 4096, 1, 1, 1, 1, 1, 1, flags, 255))
        return original(path)

    monkeypatch.setattr(os, "statvfs", observed_statvfs)
