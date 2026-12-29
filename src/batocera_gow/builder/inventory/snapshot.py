"""Capture no-follow stock metadata and compare original archive payloads."""

import base64
import os
import stat
import tarfile
from pathlib import Path, PurePosixPath
from typing import IO

from batocera_gow.builder.inventory.records import INVENTORY_SCHEMA, Entry, Snapshot


def _compare_streams(
    original: IO[bytes], candidate: IO[bytes], *, message: str
) -> None:
    """Compare file streams in bounded chunks, including trailing candidate bytes."""
    while True:
        block = original.read(4 * 1024 * 1024)
        if candidate.read(len(block) if block else 1) != block:
            raise ValueError(message)
        if not block:
            return


def compare_file(reference: Path, candidate: Path) -> None:
    """Compare original stock file bytes in bounded memory without following links."""
    if (
        not stat.S_ISREG(reference.lstat().st_mode)
        or not stat.S_ISREG(candidate.lstat().st_mode)
        or reference.stat().st_size != candidate.stat().st_size
    ):
        message = "changed stock content or file type"
        raise ValueError(message)
    with reference.open("rb") as original, candidate.open("rb") as actual:
        _compare_streams(original, actual, message="changed stock content")


def _metadata(path: Path, info: os.stat_result, name: str) -> Entry:
    """Capture common lstat metadata and reject unarchivable live sockets."""
    if stat.S_ISSOCK(info.st_mode):
        message = f"cannot archive a live socket: {name}"
        raise ValueError(message)
    return {
        "type": stat.S_IFMT(info.st_mode),
        "mode": stat.S_IMODE(info.st_mode),
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mtime_ns": info.st_mtime_ns,
        "xattrs": {
            key: base64.b64encode(os.getxattr(path, key, follow_symlinks=False)).decode(
                "ascii"
            )
            for key in sorted(os.listxattr(path, follow_symlinks=False))
        },
    }


class Inventory:
    """Read a caller-selected root without following its symlinks."""

    def __init__(self, root: Path) -> None:
        """Borrow a root path; capture never changes its bytes or metadata."""
        self.root: Path = root

    def capture(self) -> Snapshot:
        """Capture ownership, nanosecond times, xattrs and link relationships."""
        entries: dict[str, Entry] = {}
        groups: dict[tuple[int, int], list[str]] = {}
        pending = [(self.root, "/")]
        while pending:
            path, name = pending.pop()
            info = path.lstat()
            entry = _metadata(path, info, name)
            if stat.S_ISREG(info.st_mode):
                inode = (info.st_dev, info.st_ino)
                entry["size"] = info.st_size
                groups.setdefault(inode, []).append(name)
            elif stat.S_ISLNK(info.st_mode):
                # Path.readlink normalizes spelling; stock target text is exact.
                entry["target"] = os.readlink(path)  # noqa: PTH115
            elif stat.S_ISDIR(info.st_mode):
                with os.scandir(path) as children:
                    names = sorted(child.name for child in children)
                pending.extend(
                    (path / child, name.rstrip("/") + "/" + child)
                    for child in reversed(names)
                )
            elif stat.S_ISCHR(info.st_mode) or stat.S_ISBLK(info.st_mode):
                entry["device"] = [os.major(info.st_rdev), os.minor(info.st_rdev)]
            entries[name] = entry
        for paths in groups.values():
            if len(paths) > 1:
                for name in paths:
                    entries[name]["hardlinks"] = sorted(paths)
        return {"schema": INVENTORY_SCHEMA, "entries": dict(sorted(entries.items()))}

    @staticmethod
    def compare(reference: Snapshot, candidate: Snapshot) -> dict[str, int]:
        """Refuse stock changes or additions outside isolated integration roots."""
        if (
            reference["schema"] != INVENTORY_SCHEMA
            or candidate["schema"] != INVENTORY_SCHEMA
        ):
            message = "unsupported inventory schema"
            raise ValueError(message)
        old, new = reference["entries"], candidate["entries"]
        errors = []
        for name, entry in old.items():
            if name not in new:
                errors.append(f"removed stock path: {name}")
            elif new[name] != entry:
                fields = sorted(
                    key
                    for key in entry.keys() | new[name].keys()
                    if entry.get(key) != new[name].get(key)
                )
                errors.append(f"changed stock path: {name}: {', '.join(fields)}")
        for name in new.keys() - old.keys():
            allowed = name in (
                "/opt",
                "/nix",
                "/nix/store",
                "/opt/gow-full-x86",
            ) or name.startswith(("/opt/gow-full-x86/", "/nix/store/"))
            if not allowed:
                errors.append(f"unapproved addition: {name}")
            elif (
                name in ("/opt", "/nix", "/nix/store", "/opt/gow-full-x86")
                and new[name]["type"] != stat.S_IFDIR
            ):
                errors.append(f"addition parent is not a directory: {name}")
        if errors:
            raise ValueError("\n".join(errors))
        return {"verified_stock_paths": len(old), "added_paths": len(new) - len(old)}

    @staticmethod
    def compare_archive(
        archive: Path, reference: Snapshot, root: Path
    ) -> dict[str, int]:
        """Compare all stock metadata and stream original file bytes directly.

        The assembly's original stock archive is the read-only reference until
        saved-image verification finishes. No duplicate reference tree is needed.
        Added project files are checked for allowed placement, not fingerprinted.
        """
        result = Inventory.compare(reference, Inventory(root).capture())
        seen: set[str] = set()
        with tarfile.open(archive, "r|*") as stock:
            for member in stock:
                name = "/" + str(PurePosixPath(member.name)).removeprefix("./")
                if name == "/.":
                    name = "/"
                if name not in reference["entries"]:
                    message = f"unexpected original archive path: {name}"
                    raise ValueError(message)
                if not member.isfile():
                    continue
                seen.add(name)
                original = stock.extractfile(member)
                if original is None:
                    message = f"original stock bytes missing: {name}"
                    raise ValueError(message)
                with original, (root / name.lstrip("/")).open("rb") as candidate:
                    _compare_streams(
                        original,
                        candidate,
                        message=f"changed stock content: {name}",
                    )
        regular = {
            name
            for name, entry in reference["entries"].items()
            if entry["type"] == stat.S_IFREG
        }
        # Hardlink records carry no payload; their canonical sibling does.
        for name in regular - seen:
            links = reference["entries"][name].get("hardlinks", [])
            if not any(link in seen for link in links):
                message = f"original stock bytes missing: {name}"
                raise ValueError(message)
        return result
