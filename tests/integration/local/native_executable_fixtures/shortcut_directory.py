"""Exercise real shortcut working directories only inside one owned /run temp.

No stock executable, input device, mount, namespace or external service is used.
Numeric application ownership is fixture data, not stock-runtime qualification.
"""

import json
import os
import stat
import sys
import tempfile
from pathlib import Path

from batocera_gow.runtime.stock_shortcut_service import prepare_shortcut_directory


def descriptors() -> dict[str, str]:
    """Record live descriptor numbers and targets without retaining the scan FD."""
    entries = list(Path("/proc/self/fd").iterdir())
    result: dict[str, str] = {}
    for entry in entries:
        try:
            result[entry.name] = str(entry.readlink())
        except FileNotFoundError:
            # The directory enumeration's own descriptor is already closed.
            continue
    return result


def snapshot(root: Path) -> dict[str, object]:
    """Capture inode, ownership, modes and bytes without following any links."""
    result: dict[str, object] = {}

    def visit(path: Path) -> None:
        info = path.lstat()
        entry: dict[str, object] = {
            "device": info.st_dev,
            "inode": info.st_ino,
            "uid": info.st_uid,
            "gid": info.st_gid,
            "mode": info.st_mode,
            "links": info.st_nlink,
            "size": info.st_size,
            "mtime_ns": info.st_mtime_ns,
            "ctime_ns": info.st_ctime_ns,
        }
        if stat.S_ISLNK(info.st_mode):
            entry["target"] = str(path.readlink())
        elif stat.S_ISREG(info.st_mode):
            entry["bytes"] = path.read_bytes()
        result[str(path.relative_to(root))] = entry
        if stat.S_ISDIR(info.st_mode):
            for child in path.iterdir():
                visit(child)

    visit(root)
    return result


def populate(directory: Path) -> None:
    """Keep a nested payload and link available to detect clearing or adoption."""
    nested = directory / "contexts"
    nested.mkdir(mode=0o750)
    (nested / "mapping.json").write_bytes(b'{"keep":"original"}\n')
    (directory / "existing.sock.data").write_bytes(b"\x00retain\xff")
    (directory / "mapping-link").symlink_to("contexts/mapping.json")


def arrange(root: Path, mode: str) -> Path:
    """Build exactly one accepted or refused real-filesystem precondition."""
    run = root / "run"
    run.mkdir(mode=0o755)
    foreign = root / "foreign"
    foreign.mkdir(mode=0o755)
    populate(foreign)
    child = run / "evmapy"
    if mode == "create":
        return run
    if mode == "run-link":
        run.rmdir()
        run.symlink_to(foreign, target_is_directory=True)
    elif mode == "run-file":
        run.rmdir()
        run.write_bytes(b"keep run collision")
    elif mode == "run-owner":
        os.chown(path=run, uid=1001, gid=1000)
    elif mode == "run-group-write":
        run.chmod(0o775)
    elif mode == "run-other-write":
        run.chmod(0o757)
    else:
        arrange_child(root=root, child=child, foreign=foreign, mode=mode)
    return run


def arrange_child(*, root: Path, child: Path, foreign: Path, mode: str) -> None:
    """Create a child collision or an existing directory with explicit metadata."""
    if mode == "child-link":
        child.symlink_to(foreign, target_is_directory=True)
    elif mode == "child-dangling-link":
        child.symlink_to(root / "absent", target_is_directory=True)
    elif mode == "child-file":
        child.write_bytes(b"keep child collision")
    elif mode == "child-fifo":
        os.mkfifo(child, 0o600)
    else:
        child.mkdir(mode=0o750)
        os.chown(path=child, uid=1000, gid=1000)
        populate(child)
        if mode == "child-owner":
            os.chown(path=child, uid=1001, gid=1000)
        elif mode == "child-group":
            os.chown(path=child, uid=1000, gid=1001)
        elif mode == "child-group-write":
            child.chmod(0o770)
        elif mode == "child-other-write":
            child.chmod(0o752)
        elif mode != "reuse":
            message = f"Unknown shortcut directory fixture mode: {mode}"
            raise ValueError(message)


def exercise(root: Path, mode: str) -> dict[str, object]:
    """Call production preparation and observe refusal, preservation and FD closure."""
    run = arrange(root, mode)
    before = snapshot(root)
    open_before = descriptors()
    result: dict[str, object] = {"mode": mode, "scope": "real owned filesystem only"}
    try:
        prepare_shortcut_directory(uid=1000, gid=1000, run=run)
    except (RuntimeError, OSError) as error:
        result["error"] = type(error).__name__
        result["message"] = str(error)
    else:
        result["error"] = None
    result["descriptors_unchanged"] = descriptors() == open_before
    result["tree_unchanged"] = snapshot(root) == before
    if result["error"] is None:
        child = run / "evmapy"
        info = child.lstat()
        result["owner"] = [info.st_uid, info.st_gid]
        result["permissions"] = stat.S_IMODE(info.st_mode)
        result["is_directory"] = stat.S_ISDIR(info.st_mode)
        if mode == "create":
            result["initially_empty"] = not list(child.iterdir())
            populate(child)
            populated = snapshot(root)
            open_before = descriptors()
            prepare_shortcut_directory(uid=1000, gid=1000, run=run)
            result["reuse_descriptors_unchanged"] = descriptors() == open_before
            result["created_content_preserved"] = snapshot(root) == populated
    return result


def main() -> None:
    """Clean up the root-owned temporary tree before publishing the receipt."""
    previous = os.umask(0o022)
    try:
        with tempfile.TemporaryDirectory(
            prefix="shortcut-directory-", dir="/run"
        ) as name:
            root = Path(name)
            result = exercise(root, sys.argv[1])
        result["owned_absent"] = not root.exists()
    finally:
        os.umask(previous)
    sys.stdout.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
