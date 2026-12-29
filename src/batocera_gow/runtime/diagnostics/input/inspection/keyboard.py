"""Locked keyboard receipt and live-resource snapshots."""

import contextlib
import json
import os
import re
import stat
import sys
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.inspection.credentials import (
    CREDENTIAL_KEYS,
    confined_credentials,
)
from batocera_gow.runtime.diagnostics.input.inspection.devices import (
    keyboard_absent,
    keyboard_device,
)
from batocera_gow.runtime.diagnostics.input.inspection.processes import (
    MAX_INIT_COMMAND_BYTES,
    check_native_init,
    keyboard_creators,
    keyboard_process,
    keyboard_process_identity,
    native_roots,
    pin_native_init,
)
from batocera_gow.runtime.diagnostics.input.inspection.publication import (
    KEYBOARD_ERROR,
    KEYBOARD_LIMIT,
    root_observation_bytes,
)
from batocera_gow.runtime.diagnostics.input.inspection.shortcut import (
    SHORTCUT_ERROR,
    SHORTCUT_STATE,
    shortcut_snapshot,
)
from batocera_gow.runtime.input.admission import (
    DiagnosticError,
    object_value,
    require_keyboard_observation,
    require_shortcut_observation,
)
from batocera_gow.runtime.input.inspection import (
    native_keyboard_inspection,
    stock_shortcut_inspection,
)
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import proc_fields
from batocera_gow.runtime.input.sources import (
    final_input_descriptors,
    node_identity,
    sysname,
)

_MAX_LEASE_BYTES = 4096

_KEYBOARD_RECEIPT = "/run/gow-full-x86-native/keyboard.json"

_KEYBOARD_REQUEST = "/home/retro/.native-control/keyboard-request.json"

_KEYBOARD_PRIVATE_MODE = 0o600

_KEYBOARD_HOLDER_ARGC = 5

_KEYBOARD_IDENTITY_FIELDS = 5

_KEYBOARD_CREATOR_COUNTS = (2, 3, 4)

_KEYBOARD_BINDING_KEYS = {
    "schema",
    "run_id",
    "image",
    "build_id",
    "container_id",
    "token",
    "home",
    "control",
    "init",
}


def keyboard_binding(value: object, expected_init: object) -> dict[str, object]:
    """Admit the exact host binding and its authenticated native init identity."""
    require_keyboard_observation(condition=isinstance(value, dict))
    binding = object_value(value)
    require_keyboard_observation(
        condition=set(binding) == _KEYBOARD_BINDING_KEYS
        and type(binding.get("schema")) is int
        and binding["schema"] == 1
        and binding.get("init") == expected_init
    )
    build_id = binding.get("build_id")
    require_keyboard_observation(
        condition=isinstance(build_id, str)
        and re.fullmatch(r"[0-9a-f]{32}", build_id) is not None
    )
    container = binding.get("container_id")
    require_keyboard_observation(
        condition=isinstance(container, str)
        and re.fullmatch(r"[0-9a-f]{64}", container) is not None
    )
    image = binding.get("image")
    require_keyboard_observation(
        condition=isinstance(image, str)
        and re.fullmatch(r"sha256:[0-9a-f]{64}", image) is not None
    )
    for key in ("run_id", "token"):
        item = binding.get(key)
        require_keyboard_observation(
            condition=isinstance(item, str)
            and re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", item) is not None
        )
    for key in ("home", "control"):
        identity = binding.get(key)
        require_keyboard_observation(
            condition=isinstance(identity, list)
            and len(identity) == _KEYBOARD_IDENTITY_FIELDS
            and all(type(item) is int and item >= 0 for item in identity)
        )
    return binding


def _keyboard_holder(
    receipt: dict[str, object],
    init: dict[str, int],
    handles: contextlib.ExitStack,
) -> tuple[OwnedProcess, dict[str, int], dict[str, object]]:
    holder_value = object_value(receipt.get("holder"))
    holder, identity = keyboard_process(holder_value, handles)
    require_keyboard_observation(condition=holder.pid > 1 and holder.parent == 1)
    require_keyboard_observation(
        condition=node_identity(Path(f"/proc/{holder.pid}/cwd").stat())
        == node_identity(Path("/opt/gow-full-x86").stat())
    )
    with Path(f"/proc/{holder.pid}/cmdline").open("rb") as stream:
        command = stream.read(MAX_INIT_COMMAND_BYTES + 1)
    argv = command.rstrip(b"\0").split(b"\0")
    require_keyboard_observation(
        condition=len(command) <= MAX_INIT_COMMAND_BYTES
        and len(argv) == _KEYBOARD_HOLDER_ARGC
        and argv[:4]
        == [
            sys.executable.encode(),
            b"-m",
            b"batocera_gow.runtime.diagnostics.input.keyboard.entrypoint",
            b"holder",
        ]
        and argv[4].isdigit()
        and holder_value.get("command") == [item.decode() for item in argv]
    )
    require_keyboard_observation(
        condition=identity["pid_namespace_device"] == init["pid_namespace_device"]
        and identity["pid_namespace_inode"] == init["pid_namespace_inode"]
        and identity["executable_device"] == init["executable_device"]
        and identity["executable_inode"] == init["executable_inode"]
    )
    credentials = proc_fields(Path(f"/proc/{holder.pid}/status"))
    confined_credentials(credentials, 0, 0)
    require_keyboard_observation(
        condition=credentials.get("CapBnd", "").strip() == "0000000000000000"
        and credentials.get("Groups", "").split() in ([], ["0"])
        and type(holder_value.get("dumpable")) is int
        and holder_value["dumpable"] == 0
        and holder_value.get("credentials")
        == {
            key: credentials.get(key, "").strip()
            for key in (*CREDENTIAL_KEYS, "CapBnd")
        }
    )
    return holder, identity, holder_value


def _keyboard_directory_pins(binding: dict[str, object]) -> None:
    for key, path in (
        ("home", Path("/home/retro")),
        ("control", Path("/home/retro/.native-control")),
    ):
        info = path.lstat()
        require_keyboard_observation(
            condition=stat.S_ISDIR(info.st_mode)
            and binding.get(key)
            == [
                info.st_dev,
                info.st_ino,
                stat.S_IFMT(info.st_mode),
                info.st_uid,
                info.st_gid,
            ]
        )
        if key == "control":
            require_keyboard_observation(
                condition=info.st_uid == 0 and not info.st_mode & 0o022
            )


def _keyboard_final(
    receipt: dict[str, object],
    status: dict[str, object],
    phase: str,
    handles: contextlib.ExitStack,
) -> tuple[dict[str, object], OwnedProcess, OwnedProcess]:
    final = keyboard_device(
        receipt.get("final"), raw=False, phase=phase, name="batocera hotkeys"
    )
    gid = status.get("app_gid")
    require_keyboard_observation(condition=type(gid) is int and gid > 0)
    if not isinstance(gid, int):
        raise DiagnosticError(KEYBOARD_ERROR)
    roots, published_final = native_roots(status, gid)
    daemon = OwnedProcess(roots[0])
    handles.callback(daemon.close)
    compositor = OwnedProcess(roots[1])
    handles.callback(compositor.close)
    require_keyboard_observation(
        condition=final.get("source_pid") == daemon.pid
        and final.get("start") == daemon.start == status.get("final_source_start")
        and all(
            final.get(key) == published_final.get(key)
            for key in ("sysname", "node", "name")
        )
        and final.get("compositor_pid") == compositor.pid
        and final.get("compositor_start")
        == compositor.start
        == status.get("compositor_start")
    )
    final_node = Path(str(final["node"])).stat()
    descriptors = final_input_descriptors(compositor.pid, final_node)
    require_keyboard_observation(
        condition=len(descriptors) == 1
        and descriptors == final.get("input_fds") == status.get("input_fds")
    )
    return final, daemon, compositor


def _keyboard_creator_observations(
    expected: list[tuple[OwnedProcess, object, object]],
    uinput: os.stat_result,
) -> list[tuple[int, int]]:
    expected_fds: list[tuple[int, int]] = []
    for actor, number, _kernel_name in expected:
        require_keyboard_observation(condition=type(number) is int and number >= 0)
        if not isinstance(number, int):
            raise DiagnosticError(KEYBOARD_ERROR)
        expected_fds.append((actor.pid, number))
    require_keyboard_observation(
        condition=len(expected_fds) in _KEYBOARD_CREATOR_COUNTS
        and len(set(expected_fds)) == len(expected_fds)
        and keyboard_creators(uinput) == sorted(expected_fds)
    )
    # Close the exact role set before any duplicate, with at most four entries.
    for actor, number, kernel_name in expected:
        if not isinstance(number, int):
            raise DiagnosticError(KEYBOARD_ERROR)
        duplicate = actor.duplicate(number)
        try:
            info = os.fstat(duplicate)
            require_keyboard_observation(
                condition=stat.S_ISCHR(info.st_mode)
                and info.st_rdev == uinput.st_rdev
                and sysname(duplicate) == kernel_name
            )
        finally:
            os.close(duplicate)
    require_keyboard_observation(
        condition=keyboard_creators(uinput) == sorted(expected_fds)
    )
    return sorted(expected_fds)


def native_keyboard_observation(
    status: dict[str, object],
    uinput: os.stat_result,
    expected_init: object,
    binding: object,
) -> dict[str, object]:
    """Inspect the root keyboard receipt only with an explicit exact host binding.

    Pins init, supervisor, holder and final daemon, independently reads kernel
    device/metadata state, and closes every temporary creator duplicate before
    the second all-process enumeration. App-provided receipt copies are ignored.
    This observes current state, not historical input delivery or rendered UI.

    Raises:
        DiagnosticError: If any expected authority, lifetime or state differs.
        OSError: If a required real kernel or filesystem observation is unavailable.
    """
    expected_binding = keyboard_binding(binding, expected_init)
    with stock_shortcut_inspection(), native_keyboard_inspection():
        return locked_keyboard_observation(
            status=status,
            uinput=uinput,
            expected_init=expected_init,
            expected_binding=expected_binding,
        )


def _keyboard_pending_request(
    receipt: dict[str, object], expected_binding: dict[str, object]
) -> tuple[bytes, list[int]] | None:
    if receipt.get("binding") is not None:
        require_keyboard_observation(condition=receipt["binding"] == expected_binding)
        return None
    require_keyboard_observation(
        condition="binding" in receipt
        and receipt.get("phase") == "absent"
        and all(
            key in receipt and receipt[key] is None
            for key in ("holder", "source", "client")
        )
    )
    path = Path(_KEYBOARD_REQUEST)
    payload, identity = root_observation_bytes(
        path=path, limit=_MAX_LEASE_BYTES, parent_identity=expected_binding["control"]
    )
    info = path.lstat()
    require_keyboard_observation(
        condition=stat.S_IMODE(info.st_mode) == _KEYBOARD_PRIVATE_MODE
        and info.st_uid == info.st_gid == 0
        and object_value(json.loads(payload)) == expected_binding
    )
    return payload, identity


def locked_keyboard_observation(  # noqa: PLR0915 - the locked receipt and live resource observations form one indivisible snapshot.
    status: dict[str, object],
    uinput: os.stat_result,
    expected_init: object,
    expected_binding: dict[str, object],
) -> dict[str, object]:
    """Observe one snapshot while the caller retains both inspection locks."""
    path = Path(_KEYBOARD_RECEIPT)
    payload, receipt_identity = root_observation_bytes(path, KEYBOARD_LIMIT)
    receipt = object_value(json.loads(payload))
    phase = receipt.get("phase")
    require_keyboard_observation(
        condition=type(receipt.get("schema")) is int
        and receipt["schema"] == 1
        and "binding" in receipt
        and phase in ("absent", "live", "down", "up", "neutral", "withdrawn")
    )
    if not isinstance(phase, str):
        raise DiagnosticError(KEYBOARD_ERROR)
    pending_request = _keyboard_pending_request(receipt, expected_binding)
    with contextlib.ExitStack() as handles:
        init, init_fd = pin_native_init(expected_init, handles)
        shortcut: dict[str, object] = {}
        if os.path.lexists(Path(SHORTCUT_STATE)):
            uid, gid = status.get("app_uid"), status.get("app_gid")
            require_shortcut_observation(
                condition=type(uid) is int and type(gid) is int
            )
            if not isinstance(uid, int) or not isinstance(gid, int):
                raise DiagnosticError(SHORTCUT_ERROR)
            shortcut = handles.enter_context(
                shortcut_snapshot(
                    uid=uid, gid=gid, uinput=uinput, expected_init=expected_init
                )
            )
        _keyboard_directory_pins(expected_binding)
        supervisor, supervisor_identity = keyboard_process(
            receipt.get("supervisor"), handles
        )
        require_keyboard_observation(condition=supervisor.pid == 1)
        final, daemon, compositor = _keyboard_final(
            receipt=receipt, status=status, phase=phase, handles=handles
        )
        expected_creators: list[tuple[OwnedProcess, object, object]] = [
            (daemon, final.get("creator_fd"), final.get("sysname")),
            (supervisor, final.get("supervisor_creator_fd"), final.get("sysname")),
        ]
        if shortcut.get("phase") == "running" and shortcut.get("creator") is not None:
            shortcut_actor, _identity = keyboard_process(shortcut["child"], handles)
            expected_creators.append(
                (shortcut_actor, shortcut["creator"], shortcut["sysname"])
            )
        holder_identity: dict[str, int] | None = None
        holder: OwnedProcess | None = None
        live_source = phase in ("live", "down", "up", "neutral")
        if live_source:
            holder, holder_identity, holder_value = _keyboard_holder(
                receipt=receipt, init=init, handles=handles
            )
            source = keyboard_device(
                receipt.get("source"),
                raw=True,
                phase=phase,
                name="gow-key-menu-" + str(expected_binding["run_id"]),
            )
            expected_creators.append(
                (holder, holder_value.get("creator_fd"), source["sysname"])
            )
        else:
            require_keyboard_observation(
                condition=phase != "absent"
                or (receipt.get("holder") is None and receipt.get("source") is None)
            )
            require_keyboard_observation(
                condition=phase != "withdrawn"
                or (
                    receipt.get("holder") is not None
                    and receipt.get("source") is not None
                )
            )
            keyboard_absent(receipt.get("holder"), receipt.get("source"))
        expected_fds = _keyboard_creator_observations(expected_creators, uinput)
        require_keyboard_observation(
            condition=supervisor.valid()
            and daemon.valid()
            and compositor.valid()
            and keyboard_process_identity(1) == supervisor_identity
        )
        if holder is not None:
            require_keyboard_observation(
                condition=holder_identity is not None
                and holder.valid()
                and keyboard_process_identity(holder.pid) == holder_identity
            )
        keyboard_device(final, raw=False, phase=phase, name="batocera hotkeys")
        require_keyboard_observation(
            condition=final_input_descriptors(
                compositor.pid, Path(str(final["node"])).stat()
            )
            == final.get("input_fds")
        )
        if live_source:
            keyboard_device(
                receipt.get("source"),
                raw=True,
                phase=phase,
                name="gow-key-menu-" + str(expected_binding["run_id"]),
            )
        else:
            keyboard_absent(receipt.get("holder"), receipt.get("source"))
        check_native_init(init, init_fd)
        final_payload, final_identity = root_observation_bytes(path, KEYBOARD_LIMIT)
        require_keyboard_observation(
            condition=final_payload == payload and final_identity == receipt_identity
        )
        if pending_request is not None:
            require_keyboard_observation(
                condition=_keyboard_pending_request(receipt, expected_binding)
                == pending_request
            )
        require_keyboard_observation(
            condition=all(actor.valid() for actor, _fd, _name in expected_creators)
        )
        require_keyboard_observation(condition=compositor.valid())
        return {
            "schema": 1,
            "binding": expected_binding,
            "phase": phase,
            "pending_admission": pending_request is not None,
            "source_live": live_source,
            "holder": holder_identity,
            "source": receipt.get("source"),
            "final": final,
            "shortcut_input": shortcut,
            "creators": [
                {"pid": pid, "fd": number} for pid, number in sorted(expected_fds)
            ],
            "receipt_identity": receipt_identity,
            "receipt": receipt,
        }
