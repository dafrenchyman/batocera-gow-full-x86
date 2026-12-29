"""Complete native application and all-process creator audit."""

import contextlib
import json
import os
import select
import stat
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.input.inspection.credentials import (
    application_snapshot,
)
from batocera_gow.runtime.diagnostics.input.inspection.processes import (
    check_native_init,
    keyboard_creators,
    native_ancestry,
    native_creator,
    native_final_admission,
    native_roots,
    pin_native_init,
)
from batocera_gow.runtime.diagnostics.input.inspection.publication import (
    KEYBOARD_LIMIT,
    root_observation_bytes,
)
from batocera_gow.runtime.diagnostics.input.inspection.shortcut import (
    PAIR_SIZE,
    SHORTCUT_ERROR,
    SHORTCUT_STATE,
    shortcut_snapshot,
)
from batocera_gow.runtime.input.admission import (
    DiagnosticError,
    object_value,
    require_shortcut_observation,
)
from batocera_gow.runtime.input.inspection import stock_shortcut_inspection
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_identity
from batocera_gow.runtime.input.sources import device_identity, node_identity, sysname
from batocera_gow.runtime.resources import RUNTIME_ROOT

if TYPE_CHECKING:
    from collections.abc import Callable


_ROOT_PUBLICATION_MODE = 0o644

_FINAL_CREATOR_COUNT = 2


def _suite_creator_pairs(uinput: os.stat_result) -> list[tuple[int, int]]:
    """Independently admit only the fixed root-owned suite pad creator pair."""
    path = Path("/run/gow-full-x86-native/suite-pad.json")
    if not os.path.lexists(path):
        return []
    payload, publication = root_observation_bytes(path, KEYBOARD_LIMIT)
    info = path.lstat()
    require_shortcut_observation(
        condition=info.st_uid == info.st_gid == 0
        and stat.S_IMODE(info.st_mode) == _ROOT_PUBLICATION_MODE
        and [info.st_dev, info.st_ino] == publication
    )
    state = object_value(json.loads(payload))
    if state.get("phase") == "stopped":
        require_shortcut_observation(condition=set(state) == {"phase"})
        return []
    require_shortcut_observation(
        condition=state.get("phase") == "running"
        and state.get("creator") == 1
        and state.get("definition")
        == json.loads((RUNTIME_ROOT / "suite-gamepad.json").read_bytes())
    )
    source = object_value(state["source"])
    node_path = source.get("node")
    require_shortcut_observation(
        condition=isinstance(node_path, str)
        and node_path.startswith("/dev/input/event")
    )
    if not isinstance(node_path, str):
        raise DiagnosticError(SHORTCUT_ERROR)
    node = Path(node_path)
    node_info = node.stat(follow_symlinks=False)
    require_shortcut_observation(
        condition=stat.S_ISCHR(node_info.st_mode)
        and list(node_identity(node_info)) == state.get("node_identity")
        and source.get("source_pid") == 1
        and source.get("name") == "GoW native regression gamepad"
    )
    descriptors = state.get("creator_fds")
    require_shortcut_observation(
        condition=isinstance(descriptors, list)
        and len(descriptors) == PAIR_SIZE
        and all(type(number) is int for number in descriptors)
        and len(set(descriptors)) == PAIR_SIZE
    )
    if not isinstance(descriptors, list):
        raise DiagnosticError(SHORTCUT_ERROR)
    pairs: list[tuple[int, int]] = []
    actor = OwnedProcess(1)
    try:
        require_shortcut_observation(
            condition=actor.start == state.get("creator_start")
        )
        for number in descriptors:
            if not isinstance(number, int):
                raise DiagnosticError(SHORTCUT_ERROR)
            duplicate = actor.duplicate(number)
            try:
                require_shortcut_observation(
                    condition=node_identity(os.fstat(duplicate))
                    == node_identity(uinput)
                    and sysname(duplicate) == source.get("sysname")
                )
            finally:
                os.close(duplicate)
            pairs.append((1, number))
        require_shortcut_observation(
            condition=device_identity(str(source["sysname"]))
            == (node.name, node_info.st_rdev)
        )
    finally:
        actor.close()
    final_payload, final_publication = root_observation_bytes(path, KEYBOARD_LIMIT)
    require_shortcut_observation(
        condition=(final_payload, final_publication) == (payload, publication)
    )
    return pairs


def _native_creator_audit(  # noqa: PLR0913 - explicit identities and the owning stack delimit this all-process audit.
    *,
    uinput: os.stat_result,
    daemon: int,
    final: dict[str, object],
    shortcut: dict[str, object],
    observed_creators: list[tuple[int, int]] | None,
    handles: contextlib.ExitStack,
) -> None:
    """Close the all-process set before duplicating either fixed final creator."""
    observed = keyboard_creators(uinput)
    expected = list(observed_creators or [])
    suite_pairs = _suite_creator_pairs(uinput)
    for pair in suite_pairs:
        if pair not in expected:
            expected.append(pair)
    shortcut_pair: tuple[int, int] | None = None
    if shortcut.get("phase") == "running" and type(shortcut.get("creator")) is int:
        child = object_value(shortcut["child"])
        pid, number = child.get("pid"), shortcut["creator"]
        if not isinstance(pid, int) or not isinstance(number, int):
            raise DiagnosticError(SHORTCUT_ERROR)
        shortcut_pair = pid, number
    if observed_creators is None:
        final_pairs = [
            pair
            for pair in observed
            if pair[0] in (1, daemon) and pair not in suite_pairs
        ]
        require_shortcut_observation(
            condition=len(final_pairs) == _FINAL_CREATOR_COUNT
            and {pid for pid, _number in final_pairs} == {1, daemon}
        )
        expected.extend(final_pairs)
    else:
        final_pairs = [
            pair
            for pair in expected
            if pair[0] in (1, daemon) and pair not in suite_pairs
        ]
    if shortcut_pair is not None and shortcut_pair not in expected:
        expected.append(shortcut_pair)
    require_shortcut_observation(
        condition=observed == sorted(expected) and len(set(expected)) == len(expected)
    )
    for pid, number in final_pairs:
        try:
            actor = OwnedProcess(pid)
        except ProcessLookupError as error:
            message = "Native app identity changed during inspection"
            raise DiagnosticError(message) from error
        handles.callback(actor.close)
        original = Path(f"/proc/{pid}/fd/{number}").stat()
        require_shortcut_observation(
            condition=node_identity(original) == node_identity(uinput)
        )
        duplicate = actor.duplicate(number)
        try:
            require_shortcut_observation(
                condition=sysname(duplicate) == final.get("sysname")
            )
        finally:
            os.close(duplicate)
    require_shortcut_observation(condition=keyboard_creators(uinput) == observed)


def _native_exited_applications(
    identities: dict[int, tuple[int, int, int]],
    roots: tuple[int, int],
    shortcut_pid: object,
) -> set[int]:
    """Revalidate pinned lifetimes, omitting only positively exited optional apps.

    The caller keeps every descriptor open through this check and the init audit.
    Missing proc metadata alone never proves that the pinned process exited.
    """
    exited_pids: set[int] = set()
    for pid, (parent, start, descriptor) in identities.items():
        exited = bool(select.select([descriptor], [], [], 0)[0])
        if exited and pid not in roots and pid != shortcut_pid:
            exited_pids.add(pid)
            continue
        try:
            current_identity = None if exited else process_identity(pid)
        except FileNotFoundError:
            if (
                pid not in roots
                and pid != shortcut_pid
                and select.select([descriptor], [], [], 0)[0]
            ):
                exited_pids.add(pid)
                continue
            raise
        if exited or current_identity != (parent, start):
            message = "Native app identity changed during inspection"
            raise DiagnosticError(message)
    return exited_pids


def native_application_credentials(  # noqa: C901, PLR0913 - keep app/init gates and the final creator audit in one pinned lifetime.
    status: dict[str, object],
    uid: int,
    gid: int,
    uinput: os.stat_result,
    expected_init: object,
    *,
    shortcut: dict[str, object] | None = None,
    observe_creators: "Callable[[], list[tuple[int, int]]] | None" = None,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Pin confined native actors and the sole final evdev creator."""
    if shortcut is None:
        with stock_shortcut_inspection():
            if os.path.lexists(Path(SHORTCUT_STATE)):
                with shortcut_snapshot(
                    uid=uid, gid=gid, uinput=uinput, expected_init=expected_init
                ) as observed:
                    return native_application_credentials(
                        status=status,
                        uid=uid,
                        gid=gid,
                        uinput=uinput,
                        expected_init=expected_init,
                        shortcut=observed,
                        observe_creators=observe_creators,
                    )
            return native_application_credentials(
                status=status,
                uid=uid,
                gid=gid,
                uinput=uinput,
                expected_init=expected_init,
                shortcut={},
                observe_creators=observe_creators,
            )
    shortcut_child = (
        object_value(shortcut["child"]) if shortcut.get("phase") == "running" else {}
    )
    shortcut_pid = shortcut_child.get("pid")
    shortcut_creator = shortcut.get("creator")
    roots, final = native_roots(status, gid)
    daemon, _compositor = roots
    with contextlib.ExitStack() as handles:
        init_identity, init_descriptor = pin_native_init(expected_init, handles)
        credentials, identities, _legacy_roots = application_snapshot(
            set(roots),
            uid,
            gid,
            handles,
            selection="native-live",
        )
        if not set(roots).issubset(identities):
            message = "Native display/input roots are no longer live"
            raise DiagnosticError(message)
        actors: list[dict[str, object]] = []
        for credential in credentials:
            pid = credential["pid"]
            if not isinstance(pid, int) or pid not in identities:
                message = "Native application identity was not pinned"
                raise DiagnosticError(message)
            native_ancestry(pid, (*roots, 1), identities)
            try:
                retained = native_creator(credential, uinput=uinput)
            except FileNotFoundError:
                descriptor = identities[pid][2]
                if (
                    pid not in roots
                    and pid != shortcut_pid
                    and select.select([descriptor], [], [], 0)[0]
                ):
                    continue
                raise
            if pid == daemon:
                if len(retained) != 1:
                    message = "Stock service lacks its sole retained creator"
                    raise DiagnosticError(message)
                actors.append(
                    {
                        "pid": pid,
                        "parent_pid": identities[pid][0],
                        "start_time_ticks": identities[pid][1],
                        "retained_creator": True,
                        "raw_node_authority": False,
                    }
                )
            elif pid == shortcut_pid:
                expected = [] if shortcut_creator is None else [shortcut_creator]
                require_shortcut_observation(condition=retained == expected)
            elif retained:
                message = "Non-service native process retained UInput"
                raise DiagnosticError(message)
        native_final_admission(status, roots, final, identities)
        observed_creators = observe_creators() if observe_creators is not None else None
        _native_creator_audit(
            uinput=uinput,
            daemon=daemon,
            final=final,
            shortcut=shortcut,
            observed_creators=observed_creators,
            handles=handles,
        )
        exited_pids = _native_exited_applications(
            identities=identities, roots=roots, shortcut_pid=shortcut_pid
        )
        check_native_init(init_identity, init_descriptor)
        return (
            [
                credential
                for credential in credentials
                if credential["pid"] not in exited_pids
            ]
            if exited_pids
            else credentials,
            actors,
        )
