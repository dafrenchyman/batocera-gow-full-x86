"""Validate retained kernel edges, creator withdrawal and device removal."""

import errno
import os
import signal
from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.validation.transport_contracts import (
    EVENT_FIELDS,
    HOLD_FINAL,
    HOLD_SOURCE,
    KERNEL_ID_FIELDS,
    MAX_PHASE_EVENTS,
    MENU,
    REMOVAL_NS,
    REMOVE_FINAL,
    REMOVE_SOURCE,
    SPACE,
    integer,
    validate_input_identity,
    validate_process_identity,
)
from batocera_gow.host.native.validation.transport_preparation import (
    validate_legacy_observer,
)
from batocera_gow.runtime.input.ordinary import ROOT as SHORTCUT_ROOT
from batocera_gow.runtime.input.ordinary import ROUTE_NAME


def _keys(value: object, code: int) -> list[int]:
    rows = [sequence(row) for row in sequence(value)]
    if len(rows) > MAX_PHASE_EVENTS or any(
        len(row) != EVENT_FIELDS
        or any(type(item) is not int for item in row)
        or not (
            row == [0, 0, 0] or (row[0] == 1 and row[1] == code and row[2] in (0, 1))
        )
        for row in rows
    ):
        message = "Native transport has foreign, repeated or malformed kernel events"
        raise NativeError(message)
    return [integer(row[2]) for row in rows if row[0] == 1]


def validate_root_phase(row: Mapping[str, object], index: int) -> None:
    """Require the exact phase kernel edges, held keys and removal state."""
    events, active = record(row.get("events")), record(row.get("active_keys"))
    final = _keys(events.get("final"), SPACE)
    shortcut = _keys(events.get("shortcut"), MENU)
    expected_final = (
        [1, 0]
        if index < HOLD_SOURCE
        else [1]
        if index in (HOLD_SOURCE, HOLD_FINAL)
        else [0]
        if index == REMOVE_SOURCE
        else []
    )
    expected_shortcut = (
        [1, 0] if index < HOLD_SOURCE else [1] if index == HOLD_SOURCE else []
    )
    if index == REMOVE_SOURCE and shortcut in ([], [0]):
        expected_shortcut = shortcut
    if index == REMOVE_FINAL and final in ([], [0]):
        expected_final = final
    removed = record(row.get("device_removed"))
    if (
        final != expected_final
        or shortcut != expected_shortcut
        or row.get("pending_events") != {"shortcut": [], "final": []}
        or active.get("final")
        != ([SPACE] if index in (HOLD_SOURCE, HOLD_FINAL) else [])
        or active.get("shortcut") != ([MENU] if index == HOLD_SOURCE else [])
        or removed.get("shortcut") is not (index >= REMOVE_SOURCE)
        or removed.get("final") is not (index >= REMOVE_FINAL)
    ):
        message = "Native transport kernel pair, hold, cancellation or removal differs"
        raise NativeError(message)


def _kernel_removal(
    removal: Mapping[str, object],
    target: Mapping[str, object],
    *,
    terminal: bool = False,
) -> None:
    before, after = (
        record(removal.get("kernel_before")),
        record(removal.get("kernel_after")),
    )
    devt = integer(target.get("devt"))
    metadata = f"/run/udev/data/c{os.major(devt)}:{os.minor(devt)}"
    paths = {
        "node": target.get("node"),
        "sysfs": "/sys/devices/virtual/input/" + text(target.get("sysname")),
        "metadata": metadata,
        "publication": target.get("publication"),
    }
    kinds = {"node", "sysfs", "metadata", "publication"}
    if set(before) != kinds or set(after) != kinds:
        message = "Native transport kernel removal observations are incomplete"
        raise NativeError(message)
    for kind in kinds:
        if kind == "publication" and paths[kind] is None:
            if before[kind] is not None or after[kind] is not None:
                message = "Legacy shortcut has no native route publication"
                raise NativeError(message)
            continue
        initial, gone = record(before[kind]), record(after[kind])
        identity = sequence(initial.get("identity"))
        # Legacy shutdown can leave this inode linked after kernel withdrawal.
        # Kernel death and independent session absence remain separate gates.
        stale_terminal_node = (
            terminal
            and kind == "node"
            and "identity" in gone
            and gone["identity"] == identity
            and all(type(item) is int for item in sequence(gone["identity"]))
        )
        if (
            initial.get("path") != paths[kind]
            or gone.get("path") != initial["path"]
            or len(identity) != KERNEL_ID_FIELDS
            or any(type(item) is not int for item in identity)
            or integer(identity[1]) <= 0
            or (
                gone.get("identity", False) is not None
                and not (terminal and kind in {"metadata", "publication"})
                and not stale_terminal_node
            )
        ):
            message = (
                "Native transport removal lacks pinned before and actual absent "
                "after facts"
            )
            raise NativeError(message)
    if sequence(record(before["node"]).get("identity"))[:EVENT_FIELDS] != target.get(
        "node_identity"
    ):
        message = "Native transport removal observed a different kernel input node"
        raise NativeError(message)


def validate_withdrawal(
    row: Mapping[str, object],
    target: Mapping[str, object],
    *,
    legacy: bool = False,
    terminal: bool = False,
) -> None:
    """Require pinned fatal creator, descriptor closure and kernel death facts."""
    removal = record(row.get("removal"))
    creator = record(removal.get("creator"))
    before = [
        record(value) for value in sequence(removal.get("creator_descriptors_before"))
    ]
    closed = sequence(removal.get("creator_duplicates_closed"))
    reader = record(removal.get("reader_result"))
    disappeared = removal.get("disappeared_monotonic_ns")
    if (
        creator != record(target.get("creator"))
        or removal.get("signal") != signal.SIGKILL
        or (
            (
                removal.get("creator_absent") is not True
                or removal.get("root_wait") != "not-child"
                or removal.get("root_reaped") is not False
                or "returncode" in removal
            )
            if legacy
            else removal.get("returncode") != -signal.SIGKILL
        )
        or removal.get("enodev") is not True
        or reader.get("errno") != errno.ENODEV
        or reader.get("name") != "ENODEV"
        or type(reader.get("descriptor")) is not int
        or integer(reader.get("descriptor")) < 0
        or not before
        or any(type(fd) is not int or integer(fd) < 0 for fd in closed)
        or len(set(closed)) != len(closed)
        or removal.get("creator_descriptors_after") != []
        or type(disappeared) is not int
        or not integer(row.get("begin_monotonic_ns"))
        <= integer(disappeared)
        <= integer(row.get("begin_monotonic_ns")) + REMOVAL_NS
        or integer(disappeared) > integer(row.get("end_monotonic_ns"))
    ):
        message = (
            "Native transport fatal creator, duplicate closure or ENODEV proof differs"
        )
        raise NativeError(message)
    owner = creator.get("pid"), creator.get("start")
    if (
        not any((item.get("pid"), item.get("start")) == owner for item in before)
        or any(
            item.get("sysname") != target.get("sysname")
            or type(item.get("pid")) is not int
            or item.get("pid") not in (1, creator.get("pid"))
            or item.get("start")
            != (
                target.get("init_start")
                if item.get("pid") == 1
                else creator.get("start")
            )
            or type(item.get("fd")) is not int
            or integer(item.get("fd")) < 0
            or len(sequence(item.get("identity"))) != EVENT_FIELDS
            or any(type(value) is not int for value in sequence(item.get("identity")))
            for item in before
        )
        or sorted(integer(item["fd"]) for item in before if item.get("pid") == 1)
        != sorted(integer(fd) for fd in closed)
    ):
        message = (
            "Native transport retained creators are not the pinned target "
            "and root copies"
        )
        raise NativeError(message)
    _kernel_removal(removal=removal, target=target, terminal=legacy and terminal)


def validate_phase_removal(
    root: Mapping[str, object],
    prepared: Mapping[str, object],
    index: int,
    *,
    legacy: bool = False,
) -> None:
    """Bind creator withdrawal and independent reader removal to preparation."""
    final = record(prepared.get("final"))
    shortcut = record(prepared.get("shortcut"))
    source = record(final.get("source"))
    target = (
        {
            "creator": shortcut.get("child"),
            "sysname": shortcut.get("sysname"),
            "node": shortcut.get("event"),
            "devt": shortcut.get("devt"),
            "node_identity": shortcut.get("node_identity"),
            "publication": None if legacy else str(SHORTCUT_ROOT / ROUTE_NAME),
        }
        if index == REMOVE_SOURCE
        else {
            "creator": final.get("creator"),
            "sysname": source.get("sysname"),
            "node": source.get("node"),
            "devt": final.get("devt"),
            "node_identity": final.get("node_identity"),
            "publication": (
                f"/run/udev/data/c{os.major(integer(final.get('devt')))}:"
                f"{os.minor(integer(final.get('devt')))}"
            ),
        }
    )
    target["init_start"] = record(record(prepared.get("binding")).get("init")).get(
        "start_time_ticks"
    )
    validate_withdrawal(row=root, target=target, legacy=legacy)
    removal = record(root.get("removal"))
    if removal.get("input_fds_before") != prepared.get("admission") or removal.get(
        "input_fds_after"
    ) != ([] if index == REMOVE_FINAL else prepared.get("admission")):
        message = "Native transport compositor retained or admitted a foreign input FD"
        raise NativeError(message)
    completed = removal.get("observation_completed_monotonic_ns")
    if legacy:
        validate_legacy_observer(root, record(prepared.get("worker")))
        if (
            removal.get("worker") != prepared.get("worker")
            or "log_lines" in removal
            or record(removal.get("reader_result")).get("descriptor")
            != record(prepared.get("readers")).get(
                "shortcut" if index == REMOVE_SOURCE else "final"
            )
            or (
                index == REMOVE_SOURCE
                and (
                    removal.get("app_wait_required") is not True
                    or removal.get("admission_observation") != "prepare-retained"
                )
            )
            or (
                index == REMOVE_FINAL
                and (
                    removal.get("worker_reader_closed") is not True
                    or removal.get("broker_reader_closed") is not True
                )
            )
        ):
            message = "Legacy final reader closure or Worker identity differs"
            raise NativeError(message)
    if index == REMOVE_FINAL and (
        type(completed) is not int
        or not integer(removal.get("disappeared_monotonic_ns"))
        <= integer(completed)
        <= integer(root.get("end_monotonic_ns"))
        or integer(completed) > integer(root.get("begin_monotonic_ns")) + REMOVAL_NS
        or (not legacy and not sequence(removal.get("log_lines")))
        or (
            not legacy
            and not all(
                isinstance(line, str)
                and (
                    text(source.get("node")).rsplit("/", 1)[-1] in line
                    or text(source.get("name")) in line
                )
                for line in sequence(removal.get("log_lines"))
            )
        )
    ):
        message = "Native transport complete compositor removal proof or timing missing"
        raise NativeError(message)


def validate_legacy_phase(
    root: Mapping[str, object],
    consumer: Mapping[str, object],
    prepared: Mapping[str, object],
    index: int,
) -> None:
    """Require legacy withdrawal origin, helper identity and creator reap proof."""
    validate_legacy_observer(root, record(prepared.get("worker")))
    if index == REMOVE_FINAL and root.get("release_origin") != (
        "kernel-evdev-release-before-disconnect"
        if _keys(record(root.get("events")).get("final"), SPACE)
        else "consumer-observation-required"
    ):
        message = "Legacy final withdrawal claimed a native compositor release"
        raise NativeError(message)
    if index == HOLD_FINAL:
        api = record(root.get("api"))
        helper = record(api.get("helper_source"))
        validate_input_identity(helper)
        validate_process_identity(helper.get("creator"))
        if (
            api.get("injection_kind") != "stock43-send-helper-source"
            or api.get("argv")
            != ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"]
            or api.get("process") != helper.get("creator")
            or not text(helper.get("sysname")).startswith("input")
            or not text(helper.get("node")).startswith("/dev/input/event")
            or helper.get("node_identity")
            == record(prepared.get("final")).get("node_identity")
        ):
            message = "Legacy held-final helper source identity differs"
            raise NativeError(message)
    if index == REMOVE_SOURCE:
        waited = record(consumer.get("source_wait"))
        child = record(record(prepared.get("shortcut")).get("child"))
        if (
            any(waited.get(key) != child.get(key) for key in ("pid", "start"))
            or waited.get("returncode") != -signal.SIGKILL
            or waited.get("forced_kill") is not False
        ):
            message = "Legacy source creator was not independently reaped"
            raise NativeError(message)
