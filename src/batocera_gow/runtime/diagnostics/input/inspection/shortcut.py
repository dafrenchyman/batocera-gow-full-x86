"""Locked shortcut generation snapshots and independent stock admission."""

import contextlib
import fcntl
import json
import os
import re
import stat
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.inspection.credentials import (
    confined_credentials,
)
from batocera_gow.runtime.diagnostics.input.inspection.devices import keyboard_bits
from batocera_gow.runtime.diagnostics.input.inspection.processes import (
    MAX_INIT_COMMAND_BYTES,
    check_native_init,
    keyboard_creators,
    keyboard_process,
    keyboard_process_identity,
    pin_native_init,
)
from batocera_gow.runtime.diagnostics.input.inspection.publication import (
    KEYBOARD_LIMIT,
    root_observation_bytes,
)
from batocera_gow.runtime.input.admission import (
    DiagnosticError,
    object_value,
    require_shortcut_observation,
)
from batocera_gow.runtime.input.inspection import stock_shortcut_inspection
from batocera_gow.runtime.input.ordinary import (
    ROOT as ORDINARY_ROOT,
)
from batocera_gow.runtime.input.ordinary import (
    ROUTE_NAME,
    load_route,
)
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import proc_fields
from batocera_gow.runtime.input.sources import device_identity, node_identity, sysname
from batocera_gow.runtime.input.worker import stock
from batocera_gow.runtime.resources import RUNTIME_ROOT

PAIR_SIZE = 2

SHORTCUT_STATE = "/run/gow-full-x86-native/shortcut-state.json"

SHORTCUT_ERROR = "Native shortcut creator observation refused"

_SHORTCUT_BASE_KEYS = {"schema", "generation", "phase", "uid", "gid"}

_SHORTCUT_RUNNING_KEYS = {
    "child",
    "creator",
    "grant_identity",
    "grant_path",
    "sysname",
    "event",
    "devt",
    "node_identity",
    "events",
    "output",
}

_SHORTCUT_ARGC = 10

_SHORTCUT_PUBLIC_MODE = 0o644

_SHORTCUT_NODE_IDENTITY_FIELDS = 3

_STANDARD_ERROR_DESCRIPTOR = 2


def _shortcut_state_bytes() -> tuple[bytes, list[int]]:
    path = Path(SHORTCUT_STATE)
    try:
        payload, identity = root_observation_bytes(path, KEYBOARD_LIMIT)
    except DiagnosticError as error:
        raise DiagnosticError(SHORTCUT_ERROR) from error
    info = path.lstat()
    require_shortcut_observation(
        condition=info.st_uid == info.st_gid == 0
        and stat.S_IMODE(info.st_mode) == _SHORTCUT_PUBLIC_MODE
        and [info.st_dev, info.st_ino] == identity
    )
    return payload, identity


def _shortcut_events(value: object) -> dict[str, list[int]]:
    require_shortcut_observation(
        condition=isinstance(value, dict) and set(value) == {"1", "2"}
    )
    events = object_value(value)
    observed: dict[str, list[int]] = {}
    for key, maximum in (("1", 767), ("2", 15)):
        codes = events[key]
        require_shortcut_observation(condition=isinstance(codes, list))
        if not isinstance(codes, list):
            raise DiagnosticError(SHORTCUT_ERROR)
        checked: list[int] = []
        for code in codes:
            require_shortcut_observation(
                condition=type(code) is int and 0 <= code <= maximum
            )
            if isinstance(code, int):
                checked.append(code)
        require_shortcut_observation(condition=checked == sorted(set(checked)))
        observed[key] = checked
    return observed


def _shortcut_child(
    state: dict[str, object], init: dict[str, int], handles: contextlib.ExitStack
) -> tuple[OwnedProcess, dict[str, int]]:
    expected = object_value(state["child"])
    child, identity = keyboard_process(expected, handles)
    require_shortcut_observation(
        condition=set(expected) == set(identity)
        and child.pid > 1
        and identity["parent"] == 1
        and all(
            identity[key] == init[key]
            for key in (
                "pid_namespace_device",
                "pid_namespace_inode",
                "executable_device",
                "executable_inode",
            )
        )
    )
    with Path(f"/proc/{child.pid}/cmdline").open("rb") as stream:
        command = stream.read(MAX_INIT_COMMAND_BYTES + 1)
    argv = command.rstrip(b"\0").split(b"\0")
    require_shortcut_observation(
        condition=len(command) <= MAX_INIT_COMMAND_BYTES
        and len(argv) == _SHORTCUT_ARGC
        and argv[:5]
        == [
            sys.executable.encode(),
            b"-E",
            b"-s",
            b"-B",
            b"/opt/gow-full-x86/stock_shortcut_worker.py",
        ]
        and all(item.isdigit() for item in argv[5:9])
        and argv[7] == str(state["uid"]).encode()
        and argv[8] == str(state["gid"]).encode()
    )
    fields = proc_fields(Path(f"/proc/{child.pid}/status"))
    uid, gid = state["uid"], state["gid"]
    if not isinstance(uid, int) or not isinstance(gid, int):
        raise DiagnosticError(SHORTCUT_ERROR)
    confined_credentials(fields, uid, gid)
    require_shortcut_observation(
        condition=fields.get("CapBnd", "").strip() == "0000000000000000"
        and "0" not in fields.get("Groups", "").split()
        and re.fullmatch(rb"(?:[1-9][0-9]*(?:,[1-9][0-9]*)*)?", argv[9]) is not None
        and set(argv[9].decode().split(",")) - {""}
        == set(fields.get("Groups", "").split())
        # Linux changes proc ownership to root for a nondumpable app process.
        and Path(f"/proc/{child.pid}/fd").stat().st_uid == 0
    )
    root_observation_bytes(Path(stock.__file__), 1024 * 1024)
    root_observation_bytes(Path("/opt/gow-full-x86/stock_shortcut_worker.py"), 4096)
    return child, identity


def _shortcut_target(state: dict[str, object]) -> None:
    events = _shortcut_events(state["events"])
    kernel_name = state["sysname"]
    require_shortcut_observation(
        condition=isinstance(kernel_name, str)
        and re.fullmatch(r"input[0-9]+", kernel_name) is not None
    )
    if not isinstance(kernel_name, str):
        raise DiagnosticError(SHORTCUT_ERROR)
    event, devt = device_identity(kernel_name)
    node = Path("/dev/input") / event
    info = node.lstat()
    require_shortcut_observation(
        condition=state["event"] == str(node)
        and type(state["devt"]) is int
        and state["devt"] == devt
        and stat.S_ISCHR(info.st_mode)
        and info.st_rdev == devt
        and info.st_uid == 0
        and not info.st_mode & 0o002
        and state["node_identity"] == list(node_identity(info))
    )
    descriptor = os.open(
        node, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
    )
    try:
        require_shortcut_observation(
            condition=node_identity(os.fstat(descriptor)) == node_identity(info)
        )
        name = bytearray(256)
        fcntl.ioctl(descriptor, 0x81004506, name, True)  # noqa: FBT003
        require_shortcut_observation(condition=name.split(b"\0", 1)[0] == b"evmapy")
        expected_types = [0, *(int(key) for key, codes in events.items() if codes)]
        require_shortcut_observation(
            condition=keyboard_bits(descriptor, 0x80084520, 8) == expected_types
            and keyboard_bits(descriptor, 0x80604521, 96) == events["1"]
            and keyboard_bits(descriptor, 0x80084522, 8) == events["2"]
        )
    finally:
        os.close(descriptor)
    require_shortcut_observation(
        condition=node_identity(node.lstat()) == node_identity(info)
    )


def _shortcut_owned_admission(state: dict[str, object]) -> None:  # noqa: PLR0915 - independently reobserve root publication, actual kernel caps and unchanged stock admission.
    """Reobserve the root route, final kernel union and actual stock loop membership."""
    events = _shortcut_events(state["events"])
    if not any(events.values()):
        require_shortcut_observation(
            condition=not os.path.lexists(ORDINARY_ROOT / ROUTE_NAME)
        )
        return
    path = ORDINARY_ROOT / ROUTE_NAME
    payload, identity = root_observation_bytes(path, KEYBOARD_LIMIT)
    route = load_route(str(state["event"]))
    require_shortcut_observation(condition=route is not None)
    if route is None:
        raise DiagnosticError(SHORTCUT_ERROR)
    require_shortcut_observation(
        condition=route.get("schema") == 1
        and route.get("generation") == state["generation"]
        and route.get("child") == state["child"]
        and route.get("uid") == state["uid"]
        and route.get("node_identity") == state["node_identity"]
        and route.get("sysname") == state["sysname"]
        and route.get("events") == events
    )
    final = object_value(route.get("final"))
    final_path = Path(str(final.get("node")))
    info = final_path.stat(follow_symlinks=False)
    require_shortcut_observation(
        condition=stat.S_ISCHR(info.st_mode)
        and info.st_uid == 0
        and final.get("node_identity") == list(node_identity(info))
    )
    descriptor = os.open(
        final_path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
    )
    try:
        actual = {
            "1": keyboard_bits(descriptor, 0x80604521, 96),
            "2": keyboard_bits(descriptor, 0x80084522, 8),
        }
        require_shortcut_observation(
            condition=node_identity(os.fstat(descriptor)) == node_identity(info)
            and actual == final.get("events")
            and actual["2"] == [0, 1, 8]
            and all(set(codes) <= set(actual[kind]) for kind, codes in events.items())
        )
    finally:
        os.close(descriptor)
    with contextlib.ExitStack() as handles:
        daemon, _identity = keyboard_process(final.get("process"), handles)
        number = final.get("creator_fd")
        require_shortcut_observation(condition=type(number) is int)
        if not isinstance(number, int):
            raise DiagnosticError(SHORTCUT_ERROR)
        duplicate = daemon.duplicate(number)
        try:
            require_shortcut_observation(
                condition=sysname(duplicate) == final.get("sysname")
            )
        finally:
            os.close(duplicate)
        address = route.get("bus_address")
        require_shortcut_observation(condition=isinstance(address, str))
        result = subprocess.run(
            [
                sys.executable,
                "-E",
                "-s",
                "-B",
                "-m",
                "batocera_gow.runtime.input.bus",
                "details",
            ],
            env={"PATH": os.defpath, "DBUS_SYSTEM_BUS_ADDRESS": str(address)},
            cwd=RUNTIME_ROOT,
            capture_output=True,
            check=True,
            timeout=3,
        )
        details = object_value(json.loads(result.stdout))
        require_shortcut_observation(
            condition=len(result.stdout) <= KEYBOARD_LIMIT
            and details.get("pid") == daemon.pid
            and details.get("uid") == state["uid"]
        )
        mappings = details.get("mappings")
        context = details.get("context")
        require_shortcut_observation(
            condition=isinstance(mappings, list)
            and isinstance(context, list)
            and len(context) == PAIR_SIZE
            and isinstance(context[0], str)
            and isinstance(context[1], dict)
        )
        if not isinstance(mappings, list):
            raise DiagnosticError(SHORTCUT_ERROR)
        matching = [
            item
            for item in mappings
            if isinstance(item, list)
            and len(item) == PAIR_SIZE
            and isinstance(item[0], list)
            and item[0]
            and item[0][0] == state["event"]
        ]
        require_shortcut_observation(condition=len(matching) == 1)
        associations = matching[0][1]
        require_shortcut_observation(
            condition=isinstance(associations, list)
            and len(associations) == PAIR_SIZE
            and isinstance(associations[0], dict)
            and isinstance(associations[1], dict)
        )
        if (
            not isinstance(associations, list)
            or not isinstance(associations[0], dict)
            or not isinstance(associations[1], dict)
        ):
            raise DiagnosticError(SHORTCUT_ERROR)
        expected = {
            str(key): value
            for key, value in associations[0].items()
            if str(key).isdigit() and int(str(key)) in events["1"]
        }
        require_shortcut_observation(
            condition=associations[1] == expected
            and all(isinstance(value, str) for value in expected.values())
            and daemon.valid()
        )
    require_shortcut_observation(
        condition=root_observation_bytes(path, KEYBOARD_LIMIT) == (payload, identity)
    )


@contextlib.contextmanager
def shortcut_snapshot(  # noqa: PLR0915 - one pinned generation must remain live through the complete before/after audit.
    *, uid: int, gid: int, uinput: os.stat_result, expected_init: object
) -> Iterator[dict[str, object]]:
    """Hold real process pins and reread root publication around the whole audit."""
    path = Path(SHORTCUT_STATE)
    payload, publication = _shortcut_state_bytes()
    state = object_value(json.loads(payload))
    phase = state.get("phase")
    generation = state.get("generation")
    require_shortcut_observation(
        condition=type(state.get("schema")) is int
        and state["schema"] == 1
        and type(generation) is int
        and 0 <= generation < (1 << 64)
        and type(state.get("uid")) is int
        and state["uid"] == uid
        and type(state.get("gid")) is int
        and state["gid"] == gid
        and uid > 0
        and gid > 0
        and phase in ("inactive", "running", "stopped")
        and set(state)
        == (
            _SHORTCUT_BASE_KEYS | _SHORTCUT_RUNNING_KEYS
            if phase == "running"
            else _SHORTCUT_BASE_KEYS
        )
    )
    with contextlib.ExitStack() as handles:
        init, init_fd = pin_native_init(expected_init, handles)
        child: OwnedProcess | None = None
        identity: dict[str, int] | None = None
        if phase == "running":
            child, identity = _shortcut_child(state, init, handles)
            events = _shortcut_events(state["events"])
            creator = state["creator"]
            output = state["output"]
            require_shortcut_observation(
                condition=output in ("usable", "inactive-no-output", "action-only")
                and (output == "usable") == bool(events["1"] or events["2"])
            )
            grant = state["grant_path"]
            require_shortcut_observation(
                condition=isinstance(grant, str)
                and grant.startswith(str(path.parent) + "/")
                and Path(grant).name == "uinput"
                and ".." not in Path(grant).parts
                and not os.path.lexists(grant)
            )
            grant_identity = state["grant_identity"]
            require_shortcut_observation(
                condition=isinstance(grant_identity, list)
                and len(grant_identity) == _SHORTCUT_NODE_IDENTITY_FIELDS
                and all(type(item) is int and item >= 0 for item in grant_identity)
                and grant_identity[2] == os.makedev(10, 223)
            )
            numbers: list[int] = []
            for entry in Path(f"/proc/{child.pid}/fd").iterdir():
                number = int(entry.name)
                info = entry.stat()
                if number > _STANDARD_ERROR_DESCRIPTOR:
                    fdinfo = proc_fields(Path(f"/proc/{child.pid}/fdinfo/{number}"))
                    require_shortcut_observation(
                        condition=bool(int(fdinfo.get("flags", "0"), 8) & os.O_CLOEXEC)
                    )
                require_shortcut_observation(
                    condition=not (
                        stat.S_ISDIR(info.st_mode)
                        and str(entry.readlink()).removesuffix(" (deleted)")
                        == str(Path(str(grant)).parent)
                    )
                )
                if stat.S_ISCHR(info.st_mode) and info.st_rdev == uinput.st_rdev:
                    numbers.append(number)
                    require_shortcut_observation(
                        condition=type(creator) is int
                        and number == creator
                        and info.st_nlink == 0
                        and info.st_rdev == os.makedev(10, 223)
                        and list(node_identity(info)) == state["grant_identity"]
                        and str(entry.readlink()) == str(grant) + " (deleted)"
                    )
            if creator is None:
                require_shortcut_observation(
                    condition=not numbers
                    and output != "usable"
                    and all(
                        state[key] is None
                        for key in (
                            "sysname",
                            "event",
                            "devt",
                            "node_identity",
                        )
                    )
                )
            else:
                require_shortcut_observation(
                    condition=type(creator) is int and numbers == [creator]
                )
                if not isinstance(creator, int):
                    raise DiagnosticError(SHORTCUT_ERROR)
                before = keyboard_creators(uinput)
                duplicate = child.duplicate(creator)
                try:
                    require_shortcut_observation(
                        condition=list(node_identity(os.fstat(duplicate)))
                        == state["grant_identity"]
                    )
                    require_shortcut_observation(
                        condition=sysname(duplicate) == state["sysname"]
                    )
                    require_shortcut_observation(
                        condition=os.fstat(duplicate).st_nlink == 0
                    )
                finally:
                    os.close(duplicate)
                require_shortcut_observation(
                    condition=keyboard_creators(uinput) == before
                )
                _shortcut_target(state)
                _shortcut_owned_admission(state)
        yield dict(state)
        if child is not None:
            require_shortcut_observation(
                condition=child.valid()
                and keyboard_process_identity(child.pid) == identity
            )
            _shortcut_child(state, init, handles)
            if state["sysname"] is not None:
                _shortcut_target(state)
                _shortcut_owned_admission(state)
        check_native_init(init, init_fd)
        final_payload, final_publication = _shortcut_state_bytes()
        require_shortcut_observation(
            condition=(final_payload, final_publication) == (payload, publication)
        )


def stock_shortcut_service_observation(
    *, uid: int, gid: int, uinput: os.stat_result, expected_init: object
) -> dict[str, object]:
    """Observe one root-published generation without trusting application claims."""
    with (
        stock_shortcut_inspection(),
        shortcut_snapshot(
            uid=uid, gid=gid, uinput=uinput, expected_init=expected_init
        ) as observed,
    ):
        return observed
