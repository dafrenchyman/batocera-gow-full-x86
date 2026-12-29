"""Descriptor-owned evidence and protected shared-state boundaries."""

import os
from pathlib import Path

import pytest

import batocera_gow.common.files as native_files
import batocera_gow.common.records as native_records
import batocera_gow.host.remote_payload.native.state as native_state


def test_shared_root_requires_matching_bind_identity_and_protected_separation(
    tmp_path: Path,
) -> None:
    """A plausible path alone cannot authorize allocating disposable native state."""
    root = tmp_path / "shared"
    root.mkdir(mode=0o700)
    info = root.stat()
    mounts: list[dict[str, object]] = [
        {
            "Destination": "/wolf-state",
            "Source": str(root),
            "Type": "bind",
            "RW": True,
        }
    ]
    pin = native_state.validate_shared_root(
        root,
        "/wolf-state",
        mounts,
        [info.st_dev, info.st_ino],
        [str(tmp_path / "production")],
    )
    assert pin[:2] == [info.st_dev, info.st_ino]
    with pytest.raises(native_records.NativeError, match="backing is not proven"):
        native_state.validate_shared_root(
            root, "/wolf-state", mounts, [info.st_dev, info.st_ino + 1], []
        )
    with pytest.raises(native_records.NativeError, match="overlaps protected"):
        native_state.validate_shared_root(
            root, "/wolf-state", mounts, pin[:2], [str(root)]
        )
    root.chmod(0o777)
    with pytest.raises(native_records.NativeError, match="unsafe ownership/mode"):
        native_state.validate_shared_root(root, "/wolf-state", mounts, pin[:2], [])
    assert list(root.iterdir()) == []


def test_private_evidence_rejects_hardlinks_permissions_and_oversize(
    tmp_path: Path,
) -> None:
    """Owned descriptor reads enforce exclusivity, privacy and bounded size."""
    descriptor = native_files.open_directory(tmp_path)
    owner = (os.geteuid(), os.getegid())
    try:
        native_files.write_at(descriptor, "evidence.json", b'{"passed":true}')
        assert (
            native_files.read_at(descriptor, "evidence.json", owner=owner)
            == b'{"passed":true}'
        )
        with pytest.raises(FileExistsError):
            native_files.write_at(descriptor, "evidence.json", b"replacement")
        with pytest.raises(native_records.NativeError, match="bounded regular"):
            native_files.read_at(descriptor, "evidence.json", 2, owner=owner)
        path = tmp_path / "evidence.json"
        path.chmod(0o644)
        with pytest.raises(
            native_records.NativeError, match="exclusively owned private"
        ):
            native_files.read_at(descriptor, "evidence.json", owner=owner)
        path.chmod(0o600)
        (tmp_path / "alias").hardlink_to(path)
        with pytest.raises(
            native_records.NativeError, match="exclusively owned private"
        ):
            native_files.read_at(descriptor, "evidence.json", owner=owner)
        assert path.read_bytes() == b'{"passed":true}'
    finally:
        os.close(descriptor)
