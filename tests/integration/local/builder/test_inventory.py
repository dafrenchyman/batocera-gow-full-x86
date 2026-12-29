"""Capture stock metadata and reject ambiguous inventories and archives."""

import json
import os
import socket
import stat
import sys
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder.inventory import archives, records, snapshot
from batocera_gow.builder.inventory import cli as inventory_cli


def test_inventory_capture_refuses_live_socket_without_following_it(
    tmp_path: Path,
) -> None:
    """Live IPC endpoints cannot silently disappear from complete stock archives."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as endpoint:
        endpoint.bind(str(tmp_path / "live.sock"))
        with pytest.raises(
            ValueError, match=r"cannot archive a live socket: /live\.sock"
        ):
            snapshot.Inventory(tmp_path).capture()
        assert stat.S_ISSOCK((tmp_path / "live.sock").lstat().st_mode)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("mode", True),
        ("uid", "0"),
        ("xattrs", {"user.bad": 7}),
        ("hardlinks", "/not-a-list"),
        ("device", "1:3"),
        ("extra", 1),
    ],
)
def test_inventory_serialization_refuses_ambiguous_metadata(
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    """Malformed metadata is refused before ownership, link or content comparison."""
    document: dict[str, object] = {
        "type": 32768,
        "mode": 420,
        "uid": 0,
        "gid": 0,
        "mtime_ns": 123,
        "xattrs": {},
        "size": 3,
    }
    document[field] = value
    reference = tmp_path / "reference.json"
    reference.write_text(
        json.dumps({"schema": 2, "entries": {"/file": document}}), encoding="utf-8"
    )
    with pytest.raises(
        ValueError,
        match=(
            r"expected an integer|expected a string|invalid hardlink|"
            r"invalid device|unsupported inventory fields"
        ),
    ):
        records.read_snapshot(reference)


@pytest.mark.parametrize("name", ["/opt", "/nix", "/nix/store", "/opt/gow-full-x86"])
def test_inventory_refuses_symlink_as_allowed_addition_parent(
    tmp_path: Path, name: str
) -> None:
    """An allowed namespace does not permit replacing its parent with a link."""
    reference = snapshot.Inventory(tmp_path).capture()
    candidate = snapshot.Inventory(tmp_path).capture()
    candidate["entries"][name] = {
        "type": stat.S_IFLNK,
        "mode": 0o777,
        "uid": os.getuid(),
        "gid": os.getgid(),
        "mtime_ns": 0,
        "xattrs": {},
        "target": "/foreign",
    }
    with pytest.raises(ValueError, match="addition parent is not a directory"):
        snapshot.Inventory.compare(reference, candidate)


def test_inventory_rejects_hardlink_to_directory_before_extraction(
    tmp_path: Path,
) -> None:
    """A syntactically contained link must still identify an archived file."""
    archive = tmp_path / "bad-link.tar"
    with tarfile.open(archive, "w") as stream:
        directory = tarfile.TarInfo("directory")
        directory.type = tarfile.DIRTYPE
        stream.addfile(directory)
        link = tarfile.TarInfo("link")
        link.type, link.linkname = tarfile.LNKTYPE, "directory"
        stream.addfile(link)
    with pytest.raises(ValueError, match="hardlink does not name a file"):
        archives.validate_tar(archive)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["bad-link.tar"]


def test_inventory_capture_command_serializes_real_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Capture produces a portable reference without changing its source tree."""
    root = tmp_path / "stock"
    root.mkdir()
    (root / "program").write_bytes(b"abc")
    (root / "program").chmod(0o751)
    (root / "alias").hardlink_to(root / "program")
    (root / "link").symlink_to("/program")
    output = tmp_path / "captured.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "inventory",
            "capture",
            "--root",
            str(root),
            "--output",
            str(output),
        ],
    )
    inventory_cli.main()
    snapshot = records.read_snapshot(output)
    assert snapshot["schema"] == 2
    assert snapshot["entries"]["/program"].get("size") == 3
    assert snapshot["entries"]["/program"]["mode"] == 0o751
    assert snapshot["entries"]["/program"].get("hardlinks") == ["/alias", "/program"]
    assert snapshot["entries"]["/link"].get("target") == "/program"
    assert (root / "alias").stat().st_ino == (root / "program").stat().st_ino
