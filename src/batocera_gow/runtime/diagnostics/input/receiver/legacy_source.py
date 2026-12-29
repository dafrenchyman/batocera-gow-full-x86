"""Borrowed legacy pad, mapping and stock evmapy operations."""

import importlib.util
import json
import os
import re
import socket
import stat
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from .evidence import (
    Gamepad,
    ProbeError,
    file_identity,
    object_record,
    object_rows,
    remove_owned,
    require,
    sources,
)
from .polling import wait_for

if TYPE_CHECKING:
    from .legacy_source_contract import SourceOwner


EVMAPY = Path("/var/run/evmapy")


def new_pad(self: "SourceOwner") -> None:
    """Create and pin only this session's stock-compatible synthetic pad."""
    if self.evdev is None:
        message = "stock evdev is not initialized"
        raise ProbeError(message)
    require(self.pad is None, "refusing to replace a live owned gamepad")
    # These are the Guide/start and face-button names used in stock hotkeys.keys.
    pad: object = self.evdev.UInput(
        name="gow input trial gamepad",
        vendor=0x1209,
        product=0x4301,
        phys="gow-input-trial",
        events={
            self.code("EV_KEY"): [
                self.code("BTN_MODE"),
                self.code("BTN_START"),
                self.code("BTN_SOUTH"),
                self.code("BTN_EAST"),
                self.code("BTN_NORTH"),
            ]
        },
    )
    if not isinstance(pad, Gamepad):
        message = "stock UInput does not provide the gamepad ownership API"
        raise ProbeError(message)
    self.pad = pad
    uinput = importlib.import_module("evdev._uinput")
    sysname: object = uinput.get_sysname(pad.fd)
    if not isinstance(sysname, str) or not re.fullmatch(r"input[0-9]+", sysname):
        message = "unexpected UI_GET_SYSNAME result"
        raise ProbeError(message)
    syspath = Path("/sys/devices/virtual/input") / sysname
    entries = [
        path for path in syspath.iterdir() if re.fullmatch(r"event[0-9]+", path.name)
    ]
    require(len(entries) == 1, "owned gamepad has no unique sysfs event identity")
    entry = entries[0]
    node = Path("/dev/input") / entry.name
    major, minor = map(
        int, (entry / "dev").read_text(encoding="utf-8").strip().split(":")
    )
    expected_devt = os.makedev(major, minor)

    def exposed() -> dict[str, object] | None:
        source = next(
            (
                source
                for source in sources(self.status())
                if source.get("sysname") == sysname
                and source.get("source_pid") == os.getpid()
            ),
            None,
        )
        if source is None or not node.exists():
            return None
        info = node.stat()
        require(
            stat.S_ISCHR(info.st_mode) and info.st_rdev == expected_devt,
            "forwarded gamepad dev_t differs from owned sysfs identity",
        )
        return source

    record = wait_for("owned gamepad forwarding", exposed)
    self.source_records.append(
        {
            key: record.get(key)
            for key in ("role", "name", "sysname", "node", "source_pid")
        }
    )
    self.pad_node = str(node)
    self.write_pad_configuration(entry.name)


def write_pad_configuration(self: "SourceOwner", event_name: str) -> None:
    """Publish one exclusive controller mapping derived from stock actions."""
    require(
        re.fullmatch(r"event[0-9]+", event_name),
        "gamepad configuration requires a pinned event name",
    )
    config = EVMAPY / (event_name + ".json")
    stock_actions = object_record(
        json.loads(Path("/usr/share/evmapy/hotkeys.keys").read_text(encoding="utf-8"))
    )
    actions = object_rows(stock_actions.get("actions_player1"))
    wanted = [["hotkey", "start"], ["hotkey", "b"], ["hotkey", "y"]]
    selected: list[dict[str, object]] = []
    for trigger in wanted:
        matches = [action for action in actions if action.get("trigger") == trigger]
        require(
            len(matches) == 1 and matches[0].get("type") == "key",
            "packaged hotkeys.keys lacks required stock action " + repr(trigger),
        )
        selected.append(
            {key: value for key, value in matches[0].items() if key != "description"}
        )
    mapping = object_record(
        json.loads(
            Path("/etc/hotkeygen/default_mapping.conf").read_text(encoding="utf-8")
        )
    )
    require(
        mapping.get("KEY_EXIT") == "exit"
        and mapping.get("KEY_MENU") == "menu"
        and mapping.get("KEY_SAVE") == "save_state",
        "stock shortcut mapping prerequisite differs",
    )
    self.result["stock_controller_actions"] = selected
    with config.open("x", encoding="utf-8") as stream:
        self.remember(config)
        self.pad_config = config
        json.dump(
            {
                "grab": False,
                "axes": [],
                "buttons": [
                    {"name": "hotkey", "code": self.code("BTN_MODE")},
                    {"name": "start", "code": self.code("BTN_START")},
                    {"name": "b", "code": self.code("BTN_SOUTH")},
                    {"name": "a", "code": self.code("BTN_EAST")},
                    {"name": "y", "code": self.code("BTN_NORTH")},
                ],
                "actions": selected,
            },
            stream,
            sort_keys=True,
        )


def control_list(self: "SourceOwner") -> list[dict[str, object]] | None:
    """Query only the trial's stock evmapy through a private reply socket."""
    client = self.work_directory() / "control.socket"
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as connection:
        connection.settimeout(0.25)
        connection.bind(str(client))
        self.remember(client)
        identity = file_identity(client)
        try:
            connection.sendto(
                b'{"command":"list","wait":true}', str(EVMAPY / "evmapy.socket")
            )
            devices = object_rows(json.loads(connection.recv(65536)))
        except (TimeoutError, FileNotFoundError, ConnectionRefusedError):
            return None
        else:
            return devices
        finally:
            remove_owned(client, identity)
            del self.owned_files[client]


def start_evmapy(self: "SourceOwner") -> None:
    """Own one stock daemon and qualify its actual controller subscription."""
    require(self.evmapy is None, "refusing to replace a live evmapy child")
    require(
        not any(
            path.exists() or path.is_symlink()
            for path in (EVMAPY / "evmapy.socket", EVMAPY / "ready")
        ),
        "refusing to replace existing evmapy runtime state",
    )
    # This is a fixed stock executable; the probe owns and reaps the child.
    self.evmapy = subprocess.Popen(
        ["/usr/bin/evmapy"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    process = self.evmapy

    def ready() -> list[dict[str, object]] | None:
        self.remember_evmapy_entries()
        require(
            process.poll() is None,
            "probe-owned stock evmapy exited before readiness",
        )
        if not (EVMAPY / "ready").exists() or not (EVMAPY / "evmapy.socket").exists():
            return None
        devices = self.control_list()
        if devices is None:
            return None
        require(
            len(devices) == 1 and devices[0].get("path") == self.pad_node,
            "stock evmapy subscribed outside the owned controller "
            "or failed to load its configuration",
        )
        return devices

    wait_for("stock evmapy ready and subscribed to owned gamepad", ready)
    shortcut = wait_for(
        "owned evmapy shortcut device forwarding",
        lambda: next(
            (
                source
                for source in sources(self.status())
                if source.get("name") == "evmapy"
                and source.get("source_pid") == process.pid
            ),
            None,
        ),
    )
    self.source_records.append(
        {
            key: shortcut.get(key)
            for key in ("role", "name", "sysname", "node", "source_pid")
        }
    )
    sysname = shortcut.get("sysname")
    if not isinstance(sysname, str):
        message = "forwarded shortcut source lacks its sysfs name"
        raise ProbeError(message)
    self.shortcut_sysname = sysname
    # Public context changes signal the already-running stock daemon. The
    # receiver canary confirms both its reload and shortcut subscription.


def remember_evmapy_entries(self: "SourceOwner") -> None:
    """Pin residual child allocations, including after partial startup failure.

    Startup has already refused all existing entries. Only app-owned regular
    readiness files and Unix sockets are eligible, never symlinks or foreign
    replacements of an entry that was already recorded.
    """
    for name in ("ready", "evmapy.socket"):
        path = EVMAPY / name
        if path in self.owned_files:
            continue
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        expected_type = stat.S_ISREG if name == "ready" else stat.S_ISSOCK
        require(
            expected_type(info.st_mode) and info.st_uid == os.getuid(),
            "evmapy left an unsafe or foreign runtime entry",
        )
        self.owned_files[path] = (
            info.st_dev,
            info.st_ino,
            stat.S_IFMT(info.st_mode),
            info.st_rdev,
        )


def stop_evmapy(self: "SourceOwner", *, graceful: bool = False) -> None:
    """Reap only the owned child and remove its still-matching runtime entries."""
    forced_kill = False
    returncode = None
    if self.evmapy is not None:
        process = self.evmapy
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                forced_kill = True
                process.kill()
                process.wait(timeout=3)
        returncode = process.returncode
        self.process_records.append(
            {
                "pid": process.pid,
                "returncode": returncode,
                "forced_kill": forced_kill,
            }
        )
        self.evmapy = None
        self.remember_evmapy_entries()
    for name in ("evmapy.socket", "ready"):
        path = EVMAPY / name
        identity = self.owned_files.get(path)
        if identity is not None:
            remove_owned(path, identity)
            del self.owned_files[path]
    if graceful:
        require(
            not forced_kill and returncode == 0,
            "stock evmapy did not complete graceful SIGTERM cleanup",
        )


def release_pad_configuration(self: "SourceOwner") -> None:
    """Remove only the still-owned mapping after the pad has disappeared."""
    if self.pad_config is None:
        message = "owned gamepad configuration is missing"
        raise ProbeError(message)
    remove_owned(self.pad_config, self.owned_files[self.pad_config])
    del self.owned_files[self.pad_config]
    self.pad_config = None
