"""Transport kernel fixtures."""

import os
import stat

from batocera_gow.common.records import record, sequence, text


def fixture_record(value: object) -> dict[str, object]:
    """Keep external fixture mutation on the retained observation, not a copy."""
    assert isinstance(value, dict)
    assert all(isinstance(key, str) for key in value)
    return value


def fixture_rows(value: object) -> list[dict[str, object]]:
    """Borrow the retained rows so each fault reaches the public reducer."""
    assert isinstance(value, list)
    return [fixture_record(row) for row in value]


def transport_integer(value: object) -> int:
    """Reject accidental noninteger fixture construction rather than coercing it."""
    assert type(value) is int
    return value


def transport_pin(pid: int, start: int, *, parent: int = 1) -> dict[str, object]:
    """Model literal proc identities at the external observation boundary."""
    return {
        "pid": pid,
        "start": start,
        "parent": parent,
        "pid_namespace_device": 17,
        "pid_namespace_inode": 18,
        "executable_device": 19,
        "executable_inode": pid + 100,
    }


def transport_removal_fixture(
    begin: int,
    target: dict[str, object],
    admission: list[dict[str, object]],
) -> dict[str, object]:
    """Supply independent before/after kernel facts, not a production response."""
    creator = record(target["creator"])
    paths = {
        "node": text(target["event"]),
        "sysfs": "/sys/devices/virtual/input/" + text(target["sysname"]),
        "metadata": (
            f"/run/udev/data/c{os.major(transport_integer(target['devt']))}:"
            f"{os.minor(transport_integer(target['devt']))}"
        ),
        "publication": text(target["publication"]),
    }
    return {
        "creator": creator,
        "signal": 9,
        "returncode": -9,
        "creator_descriptors_before": [
            {
                "pid": 1,
                "start": 100,
                "fd": 100,
                "identity": [7, 8, 2783],
                "sysname": target["sysname"],
            },
            {
                "pid": creator["pid"],
                "start": creator["start"],
                "fd": 15,
                "identity": [7, 8, 2783],
                "sysname": target["sysname"],
            },
        ],
        "creator_descriptors_after": [],
        "creator_duplicates_closed": [100],
        "enodev": True,
        "reader_result": {"descriptor": 90, "errno": 19, "name": "ENODEV"},
        "disappeared_monotonic_ns": begin + 1_000_000,
        "disappearance_seconds": 0.001,
        "kernel_before": {
            name: {
                "path": path,
                "identity": [
                    *sequence(target["node_identity"]),
                    stat.S_IFCHR,
                    0,
                    0,
                ]
                if name == "node"
                else [1, 100 + index, 0, stat.S_IFREG, 0, 0],
            }
            for index, (name, path) in enumerate(paths.items())
        },
        "kernel_after": {
            name: {"path": path, "identity": None} for name, path in paths.items()
        },
        "input_fds_before": admission,
        "input_fds_after": [] if target["sysname"] == "input103" else admission,
        "log_lines": ["removed batocera hotkeys event77 from libinput"],
    }


def transport_root_fixture(
    binding: dict[str, object],
    source: dict[str, object],
) -> dict[str, object]:
    """Describe the original literal eight observations independently of reducers."""
    final = {
        "source": source,
        "creator": transport_pin(23, 2300),
        "creator_fd": 15,
        "node_identity": [1, 77, os.makedev(13, 77)],
        "devt": os.makedev(13, 77),
        "metadata_identity": [1, 700],
    }
    compositor = transport_pin(24, 2400)
    admission: list[dict[str, object]] = [
        {"fd": 7, "node_identity": final["node_identity"]}
    ]
    shortcut = {
        "schema": 1,
        "generation": 1,
        "phase": "running",
        "uid": 1000,
        "gid": 1000,
        "child": transport_pin(30, 3000),
        "creator": 18,
        "sysname": "input104",
        "event": "/dev/input/event78",
        "events": {"1": [139, 174, 148], "2": [0, 1]},
        "devt": os.makedev(13, 78),
        "node_identity": [1, 78, os.makedev(13, 78)],
    }
    prepared = {
        "phase": "prepared",
        "binding": binding,
        "final": final,
        "admission": admission,
        "compositor": compositor,
        "context": ["ES", {"menu": [57]}],
        "context_file": None,
        "shortcut": shortcut,
    }
    observations = [
        ("normal-native-initial", [1, 0], [1, 0], [], [], False, False),
        ("normal-x11-active", [1, 0], [1, 0], [], [], False, False),
        ("normal-native-return", [1, 0], [1, 0], [], [], False, False),
        ("hold-source", [1], [1], [139], [57], False, False),
        ("remove-source", [], [0], [], [], True, False),
        ("hold-final", [], [1], [], [57], True, False),
        ("remove-final", [], [], [], [], True, True),
        ("complete", [], [], [], [], True, True),
    ]
    rows: list[dict[str, object]] = []
    for index, (
        name,
        menu,
        space,
        held_menu,
        held_space,
        sem_removed,
        final_removed,
    ) in enumerate(observations):
        begin = (20, 40, 50, 52, 54, 56, 58, 62)[index] * 1_000_000_000
        row: dict[str, object] = {
            "name": name,
            "status": "passed",
            "begin_monotonic_ns": begin,
            "end_monotonic_ns": begin + 10_000_000,
            "final": final,
            "compositor": compositor,
            "admission": admission,
            "events": {
                "shortcut": [[1, 139, value] for value in menu],
                "final": [[1, 57, value] for value in space],
            },
            "pending_events": {"shortcut": [], "final": []},
            "active_keys": {"shortcut": held_menu, "final": held_space},
            "device_removed": {"shortcut": sem_removed, "final": final_removed},
        }
        if name in ("remove-source", "remove-final"):
            target: dict[str, object] = (
                {
                    "creator": shortcut["child"],
                    "sysname": "input104",
                    "event": "/dev/input/event78",
                    "devt": shortcut["devt"],
                    "node_identity": shortcut["node_identity"],
                    "publication": "/run/gow-full-x86-native/shortcut-ordinary.json",
                }
                if name == "remove-source"
                else {
                    "creator": final["creator"],
                    "sysname": "input103",
                    "event": source["node"],
                    "devt": final["devt"],
                    "node_identity": final["node_identity"],
                    "publication": "/run/udev/data/c13:77",
                }
            )
            removal = transport_removal_fixture(begin, target, admission)
            if name == "remove-final":
                removal["observation_completed_monotonic_ns"] = begin + 2_000_000
            row["removal"] = removal
        rows.append(row)
    return {
        "schema": 1,
        "status": "passed",
        "binding": binding,
        "peer": transport_pin(22, 2200, parent=24),
        "preparation": prepared,
        "cases": rows,
    }
