"""Real owned socket/filesystem controls for the fixed43 metadata extension."""

import json
import os
import socket
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.emulators.legacy import (
    metadata as legacy_hotkey_metadata,
)
from batocera_gow.runtime.diagnostics.emulators.legacy import (
    reader as diagnostic_legacy_reader,
)
from batocera_gow.runtime.input.process_pins import process_stat

NETLINK_CASES = (
    "zero",
    "group-zero",
    "group-two",
    "multiple",
    "overflow",
    "reuse",
    "group-change",
)
OPERAND_CASES = (
    "defaults",
    "user-device",
    "system-device",
    "user-default",
    "unsafe-leaf",
    "unsafe-parent",
    "overflow",
    "mapping-change",
    "wrong-name",
    "wrong-device",
    "wrong-menu",
    "sysfs-symlink",
    "sysfs-parent-symlink",
)


def owned_netlink_table(directory: Path, sockets: list[socket.socket]) -> Path:
    """Build bounded consumer rows from these real sockets' kernel identities."""
    path = directory / "owned-netlink-table"
    rows = ["sk Eth Pid Groups Rmem Wmem Dump Locks Drops Inode"]
    for owned in sockets:
        port, groups = owned.getsockname()
        inode = os.fstat(owned.fileno()).st_ino
        rows.append(f"0 15 {port} {groups:x} 0 0 0 2 0 {inode}")
    path.write_text("\n".join(rows) + "\n")
    return path


def _assert_netlink(
    observed: dict[str, object], mode: str, sockets: list[socket.socket]
) -> None:
    netlink = observed["netlink"]
    assert isinstance(netlink, dict)
    assert observed["status"] == "complete"
    assert observed["readable_helper_descriptor"] is True
    expected = mode in ("group-zero", "group-two")
    assert netlink["status"] == ("observed" if expected else "unknown")
    if expected:
        assert netlink["groups"] == (2 if mode == "group-two" else 0)
        assert netlink["protocol"] == 15
        assert netlink["socket_inode"] == os.fstat(sockets[0].fileno()).st_ino
        assert netlink["constructor_state_known"] is False
    else:
        assert "groups" not in netlink


def _bind_netlink_sockets(sockets: list[socket.socket], mode: str) -> None:
    """Transfer each newly opened socket to the caller before binding can fail."""
    for group in {"zero": [], "multiple": [0, 2], "group-two": [2]}.get(mode, [0]):
        owned = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 15)
        sockets.append(owned)
        owned.bind((0, group))


def netlink_case(
    directory: Path, mode: str, *, fixture_table: bool = False
) -> dict[str, object]:
    """Observe actual owned sockets; mutate only this fixture's read boundary."""
    helper = directory / "helper"
    helper.write_bytes(b"private helper input must not be consumed")
    table = directory / "netlink-overflow"
    table.write_bytes(b"private-overflow" * 4096)
    descriptor = os.open(helper, os.O_RDONLY)
    pidfd = os.pidfd_open(os.getpid())
    sockets: list[socket.socket] = []
    changed = False
    reads = 0
    original_path = Path
    try:
        _bind_netlink_sockets(sockets, mode)
        bounded_table = (
            owned_netlink_table(directory, sockets) if fixture_table else None
        )
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as unrelated:

            def boundary(value: str) -> Path:
                nonlocal changed, reads
                if value == f"/proc/{os.getpid()}/net/netlink":
                    reads += 1
                    if mode == "overflow":
                        return table
                    if mode == "reuse":
                        os.dup2(unrelated.fileno(), sockets[0].fileno())
                        changed = True
                    if mode == "group-change" and reads == 2:
                        sockets[0].setsockopt(270, 1, 2)
                        changed = True
                        if fixture_table:
                            owned_netlink_table(directory, sockets)
                    if bounded_table is not None:
                        return bounded_table
                return original_path(value)

            with patch.object(legacy_hotkey_metadata, "Path", boundary):
                observed = diagnostic_legacy_reader.observe_legacy_daemon_reader(
                    os.getpid(), process_stat(os.getpid())[1], pidfd, helper
                )
            _assert_netlink(observed, mode, sockets)
            netlink = observed["netlink"]
            assert changed is (mode in ("reuse", "group-change"))
            assert str(os.fstat(unrelated.fileno()).st_ino) not in json.dumps(netlink)
            assert "private" not in json.dumps(observed)
            assert os.lseek(descriptor, 0, os.SEEK_CUR) == 0
            return observed
    finally:
        for owned in sockets:
            owned.close()
        for value in (descriptor, pidfd):
            os.close(value)


def _mapping_files(directory: Path, mode: str) -> tuple[Path, Path]:
    root = directory / "root"
    system = root / "etc/hotkeygen/default_mapping.conf"
    user_dir = root / "home/retro/userdata/system/configs/hotkeygen"
    system_dir = root / "usr/share/hotkeygen"
    system.parent.mkdir(parents=True)
    user_dir.mkdir(parents=True)
    system_dir.mkdir(parents=True)
    (root / "userdata").symlink_to("home/retro/userdata", target_is_directory=True)
    system.write_text(
        json.dumps({"KEY_MENU": "menu", "KEY_A": "private unrelated action"})
    )
    selected = user_dir / "virtual_keyboard-01-01.mapping"
    if mode in (
        "user-device",
        "system-device",
        "unsafe-leaf",
        "unsafe-parent",
        "overflow",
        "mapping-change",
    ):
        target = system_dir / selected.name if mode == "system-device" else selected
        target.write_text(
            "x" * 4097 if mode == "overflow" else '{"KEY_MENU":"private override"}'
        )
    if mode == "user-default":
        (user_dir / "default_mapping.conf").write_text(
            '{"KEY_MENU":"private override"}'
        )
    if mode == "unsafe-leaf":
        selected.unlink()
        selected.symlink_to(system)
    if mode == "unsafe-parent":
        parked = user_dir.with_name("private-real-mappings")
        user_dir.rename(parked)
        user_dir.symlink_to(parked, target_is_directory=True)
    return root, selected


def _sysfs_files(directory: Path, mode: str) -> tuple[Path, Path]:
    sysfs = directory / "sysfs"
    source = sysfs / "input7"
    node = directory / "event7"
    node.write_bytes(b"private input bytes must not be read")
    files = {
        "name": "foreign private title" if mode == "wrong-name" else "virtual keyboard",
        "id/vendor": "0001",
        "id/product": "0001",
        "capabilities/ev": "3",
        "capabilities/key": "0" if mode == "wrong-menu" else "800 0 0",
        "event7/dev": "1:7" if mode == "wrong-device" else "0:0",
    }
    for relative, text in files.items():
        path = source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    if mode == "sysfs-symlink":
        private = directory / "private-sysfs"
        private.write_text("private symlink target")
        vendor = source / "id/vendor"
        vendor.unlink()
        vendor.symlink_to(private)
    if mode == "sysfs-parent-symlink":
        original = source / "id"
        parked = source / "private-id"
        original.rename(parked)
        original.symlink_to(parked, target_is_directory=True)
    return sysfs, node


def _assert_operand(observed: dict[str, object], mode: str) -> None:
    if mode in ("wrong-name", "wrong-device", "sysfs-symlink", "sysfs-parent-symlink"):
        assert observed["status"] == "unknown"
        return
    assert observed["status"] == "observed"
    assert observed["vendor"] == observed["product"] == 1
    assert observed["ev_key"] is True
    assert observed["key_menu"] is (mode != "wrong-menu")
    mappings = observed["mappings"]
    assert isinstance(mappings, dict)
    selected_mapping = mappings["selected_key_menu"]
    assert isinstance(selected_mapping, dict)
    if mode in ("unsafe-leaf", "unsafe-parent", "overflow", "mapping-change"):
        assert selected_mapping["status"] == "unknown"
        assert mappings["selected_role"] == "user-device"
    else:
        assert selected_mapping["status"] == "observed"
        assert selected_mapping["key_menu_action"] == (
            "other"
            if mode in ("user-device", "system-device", "user-default")
            else "menu"
        )
        assert mappings["selected_role"] == (
            mode if mode in ("user-device", "system-device") else "merged-defaults"
        )
    assert mappings["raw_mapping_bytes_retained"] is False
    assert mappings["in_memory_daemon_mapping_known"] is False


def operand_case(directory: Path, mode: str) -> dict[str, object]:
    """Supply real fixed files at only the proc-root/sysfs external boundaries."""
    root, selected = _mapping_files(directory, mode)
    sysfs, node = _sysfs_files(directory, mode)
    original_path, original_open, original_stat = Path, os.open, os.stat
    opened_node = False
    changed = False

    def path_boundary(value: str) -> Path:
        return sysfs if value == "/sys/devices/virtual/input" else original_path(value)

    def open_boundary(
        value: str | Path, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        nonlocal opened_node
        if value == f"/proc/{os.getpid()}/root":
            value = root
        if value == node:
            opened_node = True
        return original_open(value, flags, mode, dir_fd=dir_fd)

    def stat_boundary(
        value: str | Path, *, dir_fd: int | None = None, follow_symlinks: bool = True
    ) -> os.stat_result:
        nonlocal changed
        if (
            mode == "mapping-change"
            and str(value) == selected.name
            and dir_fd is not None
        ):
            selected.write_text('{"KEY_MENU":"menu","KEY_A":"private changed bytes"}')
            changed = True
        return original_stat(value, dir_fd=dir_fd, follow_symlinks=follow_symlinks)

    with (
        patch.object(legacy_hotkey_metadata, "Path", path_boundary),
        patch.object(os, "open", open_boundary),
        patch.object(os, "stat", stat_boundary),
    ):
        observed = legacy_hotkey_metadata.helper(os.getpid(), node, "input7")
    assert not opened_node
    assert changed is (mode == "mapping-change")
    assert "private" not in json.dumps(observed)
    _assert_operand(observed, mode)
    assert node.read_bytes() == b"private input bytes must not be read"
    return observed


def main() -> None:
    """Run bounded real controls without pytest, displays or any input creation."""
    cgroup = Path("/sys/fs/cgroup")
    assert (cgroup / "memory.max").read_text().strip() == "4294967296"
    assert (cgroup / "memory.swap.max").read_text().strip() == "0"
    assert (cgroup / "cpu.max").read_text().split() == ["200000", "100000"]
    assert (cgroup / "pids.max").read_text().strip() == "512"
    os.setgroups([])
    os.setgid(1000)
    os.setuid(1000)
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        for mode in NETLINK_CASES:
            directory = root / mode
            directory.mkdir(mode=0o700)
            netlink_case(directory, mode)
        for mode in OPERAND_CASES:
            directory = root / ("operand-" + mode)
            directory.mkdir(mode=0o700)
            operand_case(directory, mode)
    sys.stdout.write(
        json.dumps(
            {
                "python": sys.version.split()[0],
                "uid": os.getuid(),
                "netlink_cases": NETLINK_CASES,
                "operand_cases": OPERAND_CASES,
                "real_proc_netlink_consumer": True,
                "kernel_caps_verified": True,
                "native_acceptance": False,
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
