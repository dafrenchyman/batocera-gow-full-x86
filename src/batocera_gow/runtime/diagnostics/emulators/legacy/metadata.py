"""Bounded fixed operands for the existing43 same-daemon descriptor snapshots.

These observations neither read input/netlink events nor identify constructor
state, in-memory mappings, Python signal handling or all-time FD ownership.
"""

import contextlib
import json
import os
import re
import stat
from collections.abc import Mapping
from pathlib import Path

LIMIT = 4096
NETLINK_KOBJECT_UEVENT = 15
# Native admission already requires this real home, not the intentional /userdata alias.
_USER_MAPPING_PARTS = ("home", "retro", "userdata", "system", "configs", "hotkeygen")


def _failure(error: Exception) -> dict[str, object]:
    return {
        "status": "unknown",
        "failure": type(error).__name__,
        "errno": error.errno if isinstance(error, OSError) else None,
    }


def _identity(value: os.stat_result) -> tuple[int, ...]:
    return (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_uid,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )


def _read(path: Path, *, directory: int | None = None) -> bytes:
    """Read no-follow regular fixed metadata with unchanged FD and path identity."""
    descriptor = os.open(
        path,
        os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK,
        dir_fd=directory,
    )
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError
        data = stream.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise OverflowError
        if _identity(before) != _identity(os.fstat(stream.fileno())) or _identity(
            before
        ) != _identity(os.stat(path, dir_fd=directory, follow_symlinks=False)):
            raise ProcessLookupError
        return data


def _control(pid: int) -> dict[str, object]:
    path = Path(f"/proc/{pid}/root/run/udev/control")
    before = path.lstat()
    result: dict[str, object] = {
        "status": "observed",
        "kind": "socket" if stat.S_ISSOCK(before.st_mode) else "other",
        "device": before.st_dev,
        "inode": before.st_ino,
        "mode": before.st_mode,
        "uid": before.st_uid,
        "constructor_state_known": False,
    }
    if _identity(before) != _identity(path.lstat()):
        raise ProcessLookupError
    return result


def control(pid: int) -> dict[str, object]:
    """Describe the fixed daemon-mount-view control operand, never its payload."""
    try:
        result = _control(pid)
    except FileNotFoundError:
        return {"status": "missing", "constructor_state_known": False}
    except OSError as error:
        return _failure(error)
    else:
        return result


def _netlink_matches(data: bytes, owned: set[int]) -> list[tuple[int, int]]:
    rows = [line.split() for line in data.splitlines()]
    if not rows or rows[0][-1] != b"Inode":
        raise ValueError
    matches: list[tuple[int, int]] = []
    for row in rows[1:]:
        if len(row) != len(rows[0]):
            raise ValueError
        inode = int(row[-1])
        if inode in owned and int(row[1]) == NETLINK_KOBJECT_UEVENT:
            matches.append((inode, int(row[3], 16)))
    return sorted(matches)


def _netlink(
    pid: int, sockets: Mapping[int, tuple[int, int, int]]
) -> dict[str, object]:
    owned = {identity[1] for identity in sockets.values()}
    matches = _netlink_matches(_read(Path(f"/proc/{pid}/net/netlink")), owned)
    if len(matches) != 1:
        return {"status": "unknown", "matching_uevent_sockets": len(matches)}
    inode, groups = matches[0]
    after = _netlink_matches(_read(Path(f"/proc/{pid}/net/netlink")), owned)
    if matches != after:
        raise ProcessLookupError
    for descriptor, identity in sockets.items():
        value = Path(f"/proc/{pid}/fd/{descriptor}").stat()
        if (value.st_dev, value.st_ino, value.st_rdev) != identity:
            raise ProcessLookupError
    return {
        "status": "observed",
        "protocol": NETLINK_KOBJECT_UEVENT,
        "groups": groups,
        "socket_inode": inode,
        "constructor_state_known": False,
    }


def netlink(pid: int, sockets: Mapping[int, tuple[int, int, int]]) -> dict[str, object]:
    """Join only already-scanned owned socket inodes to the pinned netns table."""
    try:
        result = _netlink(pid, sockets)
    except (OSError, ValueError, OverflowError) as error:
        return _failure(error)
    else:
        return result


def _mapping_value(pid: int, parts: tuple[str, ...]) -> dict[str, object]:
    with contextlib.ExitStack() as handles:
        parent = os.open(f"/proc/{pid}/root", os.O_RDONLY | os.O_DIRECTORY)
        handles.callback(os.close, parent)
        for part in parts[:-1]:
            parent = os.open(
                part,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=parent,
            )
            handles.callback(os.close, parent)
        value = json.loads(_read(Path(parts[-1]), directory=parent))
    if not isinstance(value, dict) or not all(
        isinstance(key, str) and isinstance(action, str)
        for key, action in value.items()
    ):
        raise ValueError
    return {
        "status": "observed",
        "key_menu_present": "KEY_MENU" in value,
        "key_menu_action": ("menu" if value["KEY_MENU"] == "menu" else "other")
        if "KEY_MENU" in value
        else "absent",
    }


def _mapping(pid: int, parts: tuple[str, ...]) -> dict[str, object]:
    """Keep only KEY_MENU's presence and fixed menu association, not other actions."""
    try:
        result = _mapping_value(pid, parts)
    except FileNotFoundError:
        return {"status": "missing"}
    except (OSError, ValueError, OverflowError) as error:
        return _failure(error)
    else:
        return result


def _mappings(pid: int, filename: str) -> dict[str, object]:
    defaults = {
        "system": _mapping(pid, ("etc", "hotkeygen", "default_mapping.conf")),
        "user": _mapping(pid, (*_USER_MAPPING_PARTS, "default_mapping.conf")),
    }
    selected: dict[str, object] = {"status": "unknown"}
    selection = "unknown"
    for role, parts in (
        ("user-device", (*_USER_MAPPING_PARTS, filename)),
        ("system-device", ("usr", "share", "hotkeygen", filename)),
    ):
        candidate = _mapping(pid, parts)
        if candidate["status"] != "missing":
            selected, selection = candidate, role
            break
    else:
        selection = "merged-defaults"
        if all(row["status"] in ("observed", "missing") for row in defaults.values()):
            selected = {"status": "observed", "key_menu_action": "absent"}
            for row in defaults.values():
                if row.get("key_menu_present") is True:
                    selected["key_menu_action"] = row["key_menu_action"]
    return {
        "defaults": defaults,
        "selected_role": selection,
        "selected_key_menu": selected,
        "raw_mapping_bytes_retained": False,
        "in_memory_daemon_mapping_known": False,
    }


def _capabilities(raw: str) -> int:
    """Decode x86_64 sysfs high-to-low native-word bitmaps without joining words."""
    words = raw.split()
    if not words or any(
        re.fullmatch(r"[0-9a-fA-F]{1,16}", word) is None for word in words
    ):
        raise ValueError
    return sum(
        int(word, 16) << (64 * index) for index, word in enumerate(reversed(words))
    )


def _helper(pid: int, node: Path, sysname: str | None) -> dict[str, object]:
    if (
        sysname is None
        or re.fullmatch(r"input[0-9]+", sysname) is None
        or re.fullmatch(r"event[0-9]+", node.name) is None
    ):
        raise ValueError
    before = node.lstat()
    if stat.S_ISLNK(before.st_mode):
        raise ValueError
    root = Path("/sys/devices/virtual/input") / sysname
    if root.resolve(strict=True) != root:
        raise ValueError
    root_identity = _identity(root.lstat())
    if _read(root / "name").decode("ascii").strip() != "virtual keyboard":
        raise ValueError
    for name in ("id", "capabilities", node.name):
        parent = root / name
        if parent.resolve(strict=True) != parent:
            raise ValueError
    fields = {
        name: _read(root / name).decode("ascii").strip()
        for name in ("id/vendor", "id/product")
    }
    device = _read(root / node.name / "dev").decode("ascii").strip()
    if device != f"{os.major(before.st_rdev)}:{os.minor(before.st_rdev)}" or any(
        re.fullmatch(r"[0-9a-fA-F]{1,4}", fields[key]) is None
        for key in ("id/vendor", "id/product")
    ):
        raise ValueError
    bits = {
        name: _capabilities(_read(root / "capabilities" / name).decode("ascii").strip())
        for name in ("ev", "key")
    }
    vendor, product = (int(fields[name], 16) for name in ("id/vendor", "id/product"))
    mappings = _mappings(pid, f"virtual_keyboard-{vendor:02x}-{product:02x}.mapping")
    if _identity(before) != _identity(node.lstat()) or root_identity != _identity(
        root.lstat()
    ):
        raise ProcessLookupError
    return {
        "status": "observed",
        "name": "virtual keyboard",
        "vendor": vendor,
        "product": product,
        "ev_key": bool(bits["ev"] & 2),
        "key_menu": bool(bits["key"] & (1 << 139)),
        "character_node": stat.S_ISCHR(before.st_mode),
        "mappings": mappings,
    }


def helper(pid: int, node: Path, sysname: str | None) -> dict[str, object]:
    """Read only an already-admitted helper's fixed sysfs and mapping operands."""
    try:
        result = _helper(pid, node, sysname)
    except (OSError, ValueError, OverflowError) as error:
        return _failure(error)
    else:
        return result
