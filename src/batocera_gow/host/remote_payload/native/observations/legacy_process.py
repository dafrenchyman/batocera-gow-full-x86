"""Bounded native legacy process observation."""

import os
import select
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.native.observations import (
    installed as observation_installed,
)
from batocera_gow.host.remote_payload.native.observations import (
    process_identity as observation_process_identity,
)
from batocera_gow.host.remote_payload.native.observations import (
    startup as observation_startup,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.observations.process_identity import (
    MAX_INIT_COMMAND_BYTES,
    PROC_START_FIELD,
)
from batocera_gow.host.remote_payload.native.observations.startup import (
    MAX_PROCESS_ID,
    PROCESS_TABLE_COLUMNS,
    STARTUP_PROCESS_LIMIT,
)


def _legacy_namespace_ids(host_pid: int) -> list[int]:
    """Read host-to-container PID mapping without repeating init authority."""
    process = Path("/proc") / str(host_pid)
    status = (process / "status").read_text(encoding="utf-8").splitlines()
    mappings = [line.split()[1:] for line in status if line.startswith("NSpid:")]
    msg = "Legacy required hotkeys process binding failed"
    if len(mappings) != 1 or len(mappings[0]) <= 1:
        raise NativeError(msg)
    pids = [int(value) for value in mappings[0]]
    if pids[0] != host_pid or any(pid <= 0 for pid in pids):
        raise NativeError(msg)
    return pids


def _legacy_role_process(host_pid: int) -> tuple[dict[str, int], bytes, int, list[int]]:
    """Read root proc authority, keeping raw argv local to this invocation."""
    process = Path("/proc") / str(host_pid)
    with (process / "cmdline").open("rb") as stream:
        arguments = stream.read(MAX_INIT_COMMAND_BYTES + 1)
    stat_value = (process / "stat").read_text(encoding="utf-8")
    fields = stat_value.rsplit(") ", 1)[1].split()
    pids = _legacy_namespace_ids(host_pid)
    if len(arguments) > MAX_INIT_COMMAND_BYTES or fields[0] in ("Z", "X", "x"):
        msg = "Legacy required hotkeys process binding failed"
        raise NativeError(msg)
    parent, start = int(fields[1]), int(fields[PROC_START_FIELD])
    if start <= 0:
        msg = "Legacy required hotkeys process binding failed"
        raise NativeError(msg)
    namespace, executable = (process / "ns/pid").stat(), (process / "exe").stat()
    return (
        {
            "pid": pids[-1],
            "parent": 0,
            "start": start,
            "pid_namespace_device": namespace.st_dev,
            "pid_namespace_inode": namespace.st_ino,
            "executable_device": executable.st_dev,
            "executable_inode": executable.st_ino,
            "host_pid": host_pid,
        },
        arguments,
        parent,
        pids,
    )


def _legacy_role_candidates(
    context: ObservationContext, container: dict[str, object]
) -> list[int]:
    """Resolve bounded host PID locators without trusting Docker role text."""
    output, status = observation_startup.bounded_startup_output(
        context,
        "top",
        text(container.get("Id")),
        "-eo",
        "pid,ppid,uid,args",
        max_lines=65,
    )
    lines = output.decode("utf-8", errors="strict").splitlines()
    msg = "Legacy required hotkeys process visibility failed"
    if (
        status != "complete"
        or not lines
        or lines[0].split() != ["PID", "PPID", "UID", "COMMAND"]
        or len(lines) > STARTUP_PROCESS_LIMIT + 1
    ):
        raise NativeError(msg)
    candidates: list[int] = []
    for line in lines[1:]:
        fields = line.split(None, 3)
        if len(fields) != PROCESS_TABLE_COLUMNS or not fields[0].isdigit():
            raise NativeError(msg)
        pid = int(fields[0])
        if not 1 < pid <= MAX_PROCESS_ID or pid in candidates:
            raise NativeError(msg)
        candidates.append(pid)
    return candidates


def _legacy_pin_roles(
    context: ObservationContext,
    container: dict[str, object],
    handles: ExitStack,
    descriptors: list[int],
) -> dict[str, tuple[dict[str, int], bytes, int, list[int]]]:
    """Authenticate exact installed commands and pin their actual processes."""
    prefix = ["/usr/bin/python3", "/opt/gow-full-x86/runtime.py"]
    command = sequence(record(container.get("Config")).get("Cmd"))
    commands = {
        "creator": [*prefix, "hotkeys"],
        "session": [*prefix, "session", *[text(value) for value in command]],
    }
    encoded_commands: dict[str, tuple[bytes, ...]] = {
        role: (b"\0".join(value.encode() for value in arguments) + b"\0",)
        for role, arguments in commands.items()
    }
    # session.sh execs the command word python3; hotkeys uses sys.executable.
    # Both session spellings still require the exact immutable command tail
    # and the independently observed installed Python executable identity.
    encoded_commands["session"] += (
        b"python3" + encoded_commands["session"][0][len(b"/usr/bin/python3") :],
    )
    roles: dict[str, tuple[dict[str, int], bytes, int, list[int]]] = {}
    for host_pid in _legacy_role_candidates(context, container):
        if host_pid == record(container.get("State")).get("Pid"):
            continue
        observed = _legacy_role_process(host_pid)
        for role, arguments in encoded_commands.items():
            if observed[1] not in arguments:
                continue
            if role in roles:
                msg = "Legacy required hotkeys process ambiguous"
                raise NativeError(msg)
            descriptor = os.pidfd_open(host_pid)
            handles.callback(os.close, descriptor)
            descriptors.append(descriptor)
            if _legacy_role_process(host_pid) != observed:
                msg = "Legacy required hotkeys process changed"
                raise NativeError(msg)
            roles[role] = observed
    if set(roles) != {"creator", "session"}:
        msg = "Legacy required hotkeys process binding failed"
        raise NativeError(msg)
    return roles


def _legacy_join_roles(
    *,
    roles: dict[str, tuple[dict[str, int], bytes, int, list[int]]],
    init: dict[str, int],
    init_pids: list[int],
    init_pid: int,
    python: os.stat_result,
) -> None:
    """Join role namespace/executable identities and real host parent chain."""
    msg = "Legacy required hotkeys process binding failed"
    for observed in roles.values():
        receipt = observed[0]
        if (
            len(observed[3]) != len(init_pids)
            or any(
                receipt[key] != init[key]
                for key in ("pid_namespace_device", "pid_namespace_inode")
            )
            or (receipt["executable_device"], receipt["executable_inode"])
            != (python.st_dev, python.st_ino)
        ):
            raise NativeError(msg)
    if (
        roles["creator"][2] != roles["session"][0]["host_pid"]
        or roles["session"][2] != init_pid
    ):
        raise NativeError(msg)


def _legacy_join_installed(
    result: dict[str, object], creator: dict[str, int], session: dict[str, int]
) -> None:
    """Join the installed final source and actual uinput application root."""
    legacy = record(result.get("legacy_input"))
    finals = [
        record(value)
        for value in sequence(legacy.get("sources"))
        if record(value).get("role") == "final"
    ]
    actors = [record(value) for value in sequence(result.get("uinput_actors"))]
    if (
        len(finals) != 1
        or type(finals[0].get("source_pid")) is not int
        or finals[0].get("source_pid") != creator["pid"]
        or type(legacy.get("final_source_start")) is not int
        or legacy.get("final_source_start") != creator["start"]
        or not actors
        or any(actor.get("application_root_pid") != session["pid"] for actor in actors)
        or not any(
            actor.get("pid") == creator["pid"]
            and actor.get("parent_pid") == session["pid"]
            and actor.get("start_time_ticks") == creator["start"]
            for actor in actors
        )
    ):
        msg = "Legacy required hotkeys installed binding failed"
        raise NativeError(msg)


def legacy_required_hotkeys(context: ObservationContext) -> dict[str, object]:
    """Bind installed legacy source to the maintained required child role.

    Docker top supplies bounded locators only. Root proc and live pidfds
    authenticate the exact runtime commands and parent relation. LegacySession
    spawns hotkeys and checks that same child throughout its frontend loop.
    """
    with ExitStack() as handles:
        container = context.owned_container()
        init_pid = record(container.get("State")).get("Pid")
        if type(init_pid) is not int or init_pid <= 1:
            msg = "Native owned container init binding failed"
            raise NativeError(msg)
        init_handle = os.pidfd_open(init_pid)
        handles.callback(os.close, init_handle)
        init = observation_process_identity.native_init_snapshot(context, container)
        init_pids = _legacy_namespace_ids(init_pid)
        if init_pids[-1] != 1:
            msg = "Legacy required hotkeys process binding failed"
            raise NativeError(msg)
        python = (Path("/proc") / str(init_pid) / "root/usr/bin/python3").stat()
        descriptors = [init_handle]
        roles = _legacy_pin_roles(
            context=context,
            container=container,
            handles=handles,
            descriptors=descriptors,
        )
        _legacy_join_roles(
            roles=roles,
            init=init,
            init_pids=init_pids,
            init_pid=init_pid,
            python=python,
        )
        creator, session = roles["creator"][0], roles["session"][0]
        if select.select(descriptors, [], [], 0)[0]:
            msg = "Legacy required hotkeys process changed"
            raise NativeError(msg)
        result = observation_installed.inspect_installed(
            context, {"transport_diagnostic": True}
        )
        _legacy_join_installed(result=result, creator=creator, session=session)
        current = context.owned_container()
        if (
            record(current.get("State")).get("Pid") != init_pid
            or observation_process_identity.native_init_snapshot(context, current)
            != init
            or _legacy_namespace_ids(init_pid) != init_pids
            or any(
                _legacy_role_process(observed[0]["host_pid"]) != observed
                for observed in roles.values()
            )
            or select.select(descriptors, [], [], 0)[0]
        ):
            msg = "Legacy required hotkeys process changed"
            raise NativeError(msg)
        creator["parent"], session["parent"] = session["pid"], 1
        result["legacy_required_hotkeys"] = {
            "source": "root-host-proc-inspection",
            "init": init,
            "creator": creator,
            "session": session,
            "creator_role": "runtime-hotkeys",
            "session_role": "runtime-session",
            "required_relation": "LegacySession-required-hotkeys",
        }
        return result
