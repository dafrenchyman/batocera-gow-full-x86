"""Confined application credential and approved legacy ancestry snapshots."""

import contextlib
import os
import select
from pathlib import Path
from typing import Literal

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.processes import proc_fields, process_identity

_ANCESTRY_ERROR = "Capability-free non-root app ancestry not observed"

APP_IDENTITY_ERROR = "App real/effective/saved identity differs"

CREDENTIAL_KEYS = (
    "Uid",
    "Gid",
    "Groups",
    "CapInh",
    "CapEff",
    "CapPrm",
    "CapAmb",
    "NoNewPrivs",
)

_ID_SLOTS = 4

OWNER_PERMISSION_SHIFT = 6

GROUP_PERMISSION_SHIFT = 3

READ_WRITE_PERMISSION = 0o6

_SESSION_ARGUMENTS = [b"/opt/gow-full-x86/runtime.py", b"session"]

_SESSION_ARGUMENT_COUNT = len(_SESSION_ARGUMENTS)


def confined_credentials(fields: dict[str, str], uid: int, gid: int) -> None:
    """Require all four identities, zero inheritable/effective grants and NNP."""
    if (
        fields.get("Uid", "").split() != [str(uid)] * _ID_SLOTS
        or fields.get("Gid", "").split() != [str(gid)] * _ID_SLOTS
    ):
        raise DiagnosticError(APP_IDENTITY_ERROR)
    if (
        any(
            fields.get(key, "").strip() != "0000000000000000"
            for key in ("CapInh", "CapEff", "CapPrm", "CapAmb")
        )
        or fields.get("NoNewPrivs", "").strip() != "1"
    ):
        raise DiagnosticError(_ANCESTRY_ERROR)


def approved_process_ids(status: dict[str, object]) -> set[int]:
    """Reject absent, duplicate, boolean or non-live-range approval identities."""
    approved = status.get("approved_process_ids")
    if not isinstance(approved, list) or not approved:
        raise DiagnosticError(_ANCESTRY_ERROR)
    approved_ids: set[int] = set()
    for pid in approved:
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 1:
            raise DiagnosticError(_ANCESTRY_ERROR)
        approved_ids.add(pid)
    if len(approved_ids) != len(approved):
        raise DiagnosticError(_ANCESTRY_ERROR)
    return approved_ids


def _session_command(command: list[bytes]) -> bool:
    """Match the stable installed session launcher, never a process-name guess."""
    return command[1 : 1 + _SESSION_ARGUMENT_COUNT] == _SESSION_ARGUMENTS


def _is_application_process(
    pid: int,
    uid: int,
    approved_ids: set[int],
    fields: dict[str, str],
    command: list[bytes],
) -> bool:
    """Include every app-UID, approved or non-inspector packaged process."""
    return (
        pid in approved_ids
        or str(uid) in fields.get("Uid", "").split()
        or (
            pid not in (1, os.getpid())
            and any(argument.startswith(b"/opt/gow-full-x86/") for argument in command)
        )
    )


def _uinput_actor(
    credential: dict[str, object],
    identities: dict[int, tuple[int, int, int]],
    root: int,
    identity: tuple[int, int],
    uinput: os.stat_result,
) -> dict[str, object]:
    """Revalidate a pinned actor's ancestry, credentials and uinput permissions."""
    uid, gid = identity
    pid = credential["pid"]
    if not isinstance(pid, int):
        raise DiagnosticError(_ANCESTRY_ERROR)
    ancestor = pid
    visited: set[int] = set()
    while ancestor != root:
        if ancestor in visited or ancestor not in identities:
            raise DiagnosticError(_ANCESTRY_ERROR)
        visited.add(ancestor)
        ancestor = identities[ancestor][0]
    current = proc_fields(Path(f"/proc/{pid}/status"))
    if any(
        current.get(key, "").strip() != value
        for key, value in credential.items()
        if key != "pid"
    ):
        raise DiagnosticError(_ANCESTRY_ERROR)
    groups = [*str(credential["Groups"]).split(), str(gid)]
    if uinput.st_uid == uid:
        shift = OWNER_PERMISSION_SHIFT
    elif str(uinput.st_gid) in groups:
        shift = GROUP_PERMISSION_SHIFT
    else:
        shift = 0
    if (uinput.st_mode >> shift) & READ_WRITE_PERMISSION != READ_WRITE_PERMISSION:
        message = "Native app cannot read/write uinput"
        raise DiagnosticError(message)
    parent, start, _ = identities[pid]
    return {
        "pid": pid,
        "parent_pid": parent,
        "start_time_ticks": start,
        "application_root_pid": root,
        "read_write": True,
    }


def application_credential(
    fields: dict[str, str],
    pid: int,
    uid: int,
    gid: int,
    *,
    selection: Literal["legacy-approved", "native-live"],
) -> dict[str, object]:
    """Validate one observed app identity under the selected diagnostic contract.

    Legacy-approved actors retain their bounding ceiling, but cannot hold active,
    inheritable or ambient grants and must have no-new-privileges set. Native-live
    actors must additionally have an empty bounding set.

    Args:
        fields: Kernel proc status fields for the observed process.
        pid: Process identity retained in the receipt.
        uid: Required real, effective, saved and filesystem user identity.
        gid: Required real, effective, saved and filesystem group identity.
        selection: Approved legacy or strict native application contract.

    Returns:
        Observed credentials, including the bounding set for native actors.

    Raises:
        DiagnosticError: If any required identity or privilege operand differs.
    """
    confined_credentials(fields, uid, gid)
    credential: dict[str, object] = {
        "pid": pid,
        **{key: fields.get(key, "").strip() for key in CREDENTIAL_KEYS},
    }
    if selection == "native-live":
        bounding = fields.get("CapBnd")
        if bounding is None or bounding.strip() != "0000000000000000":
            raise DiagnosticError(_ANCESTRY_ERROR)
        credential["CapBnd"] = bounding.strip()
    return credential


def application_snapshot(
    approved_ids: set[int],
    uid: int,
    gid: int,
    handles: contextlib.ExitStack,
    *,
    selection: Literal["legacy-approved", "native-live"],
) -> tuple[list[dict[str, object]], dict[int, tuple[int, int, int]], list[int]]:
    """Observe confined candidates and pin them within one selection pass.

    Legacy credentials include historical or unapproved observations; only
    approved live actors are pinned. Native credentials are published only after
    a successful live pin. Native roots and every published lifetime are checked
    by the caller, so an exited required actor never becomes optional.
    Every acquired pidfd transfers immediately to the borrowed cleanup stack.
    """
    credentials: list[dict[str, object]] = []
    identities: dict[int, tuple[int, int, int]] = {}
    roots: list[int] = []
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        pid = int(path.name)
        try:
            fields = proc_fields(path / "status")
            command = (path / "cmdline").read_bytes().split(b"\0")
            if not _is_application_process(pid, uid, approved_ids, fields, command):
                continue
            credential = application_credential(
                fields=fields, pid=pid, uid=uid, gid=gid, selection=selection
            )
            if selection == "legacy-approved":
                credentials.append(credential)
                if pid not in approved_ids:
                    continue
            descriptor = os.pidfd_open(pid)
            handles.callback(os.close, descriptor)
            if select.select([descriptor], [], [], 0)[0]:
                continue
            parent, start = process_identity(pid)
            identities[pid] = parent, start, descriptor
            if selection == "native-live":
                credentials.append(credential)
            if parent == 1 and _session_command(command):
                roots.append(pid)
        except (FileNotFoundError, ProcessLookupError):
            continue
    return credentials, identities, roots


def application_credentials(
    status: dict[str, object], uid: int, gid: int, uinput: os.stat_result
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Qualify live approved actors, never authority from names or shared UID.

    The root-controlled status supplies ProcessTree approval. Every observed
    app-UID process must be confined, including the separate XTEST worker, but
    only approved live descendants of the single PID1 session may be actors.
    Borrowed proc observations and uinput metadata are never modified. All
    pidfds opened here close before return, including after partial failure.

    Returns:
        All app credentials and approved actors' numeric uinput evidence.

    Raises:
        DiagnosticError: If approval, live ancestry, credentials or actor device
            permission is missing or inconsistent.
    """
    approved_ids = approved_process_ids(status)
    with contextlib.ExitStack() as handles:
        credentials, identities, roots = application_snapshot(
            approved_ids, uid, gid, handles, selection="legacy-approved"
        )
        if len(roots) != 1:
            raise DiagnosticError(_ANCESTRY_ERROR)
        root = roots[0]
        actors = [
            _uinput_actor(credential, identities, root, (uid, gid), uinput)
            for credential in credentials
            if credential["pid"] in identities
        ]
        for pid, (parent, start, descriptor) in identities.items():
            if select.select([descriptor], [], [], 0)[0] or process_identity(pid) != (
                parent,
                start,
            ):
                raise DiagnosticError(_ANCESTRY_ERROR)
        if not _session_command(
            Path(f"/proc/{root}/cmdline").read_bytes().split(b"\0")
        ):
            raise DiagnosticError(_ANCESTRY_ERROR)
        return credentials, actors
