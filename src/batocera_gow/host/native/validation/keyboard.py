"""Effect-free keyboard evidence validation shared by live and retained readers."""

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.case import NativeCase

STOCK_DBUS_PAIR_FIELDS = 2

KEYBOARD_EVENT_FIELDS = 3

KEYBOARD_LIVE_PHASES = 3

KEYBOARD_AFTER_CAPTURES = 2

KEYBOARD_FINAL_CREATORS = 2

KEY_SPACE = 57


def validate_keyboard_mapping(
    details: dict[str, object], node: str, final_pid: object, *, present: bool
) -> None:
    """Require actual unchanged stock default-context admission or revocation."""
    context = sequence(details.get("context"))
    mappings = [sequence(item) for item in sequence(details.get("mappings"))]
    if (
        details.get("pid") != final_pid
        or len(context) != STOCK_DBUS_PAIR_FIELDS
        or context[0] != "emulationstation"
        or record(context[1]).get("menu") != KEY_SPACE
        or any(
            len(item) != STOCK_DBUS_PAIR_FIELDS or not sequence(item[0])
            for item in mappings
        )
    ):
        msg = "Native keyboard stock default context differs"
        raise NativeError(msg)
    selected = [item for item in mappings if sequence(item[0])[0] == node]
    if not present and not selected:
        return
    if present and len(selected) == 1:
        association = sequence(selected[0][1])
        if len(association) == STOCK_DBUS_PAIR_FIELDS and record(association[1]) == {
            "139": "menu"
        }:
            return
    msg = "Native keyboard stock admission or revocation differs"
    raise NativeError(msg)


def validate_keyboard_edges(observations: dict[str, object], node: str) -> None:
    """Admit exactly the raw139 and same-final57 ordered down/up observations."""
    raw = [sequence(item) for item in sequence(observations.get("raw"))]
    final = [sequence(item) for item in sequence(observations.get("final"))]
    if (
        [item[1:] for item in raw] != [[139, 1], [139, 0]]
        or [item[1:] for item in final] != [[57, 1], [57, 0]]
        or any(
            len(item) != KEYBOARD_EVENT_FIELDS
            or type(item[0]) is not int
            or number(item[0]) <= 0
            for item in (*raw, *final)
        )
        or observations.get("neutral") is not True
    ):
        msg = "Native keyboard raw or same-final edges are incomplete"
        raise NativeError(msg)
    if not (
        number(raw[0][0])
        <= number(final[0][0])
        <= number(raw[1][0])
        <= number(final[1][0])
    ):
        msg = "Native keyboard raw and final edge ordering differs"
        raise NativeError(msg)
    added, removed = (
        record(observations.get("add")),
        record(observations.get("remove")),
    )
    if (
        added.get("action") != "add"
        or removed.get("action") != "remove"
        or added.get("node") != node
        or removed.get("node") != node
        or number(added.get("monotonic_ns")) >= number(removed.get("monotonic_ns"))
    ):
        msg = "Native keyboard matching ADD and REMOVE observations differ"
        raise NativeError(msg)


def validate_native_keyboard(case: NativeCase, report: dict[str, object]) -> None:
    """Join root-authenticated phase evidence to pending, immutable UI samples."""
    challenge = record(report.get("keyboard_source"))
    root = record(case.keyboard_observation)
    receipt = record(root.get("receipt"))
    history = [record(value) for value in sequence(receipt.get("root_phases"))]
    phases = [record(value) for value in sequence(challenge.get("phases"))]
    expected_phases = ["live", "down", "up", "withdrawn"]
    source, final = record(root.get("source")), record(root.get("final"))
    configuration = record(challenge.get("configuration"))
    cleanup = record(receipt.get("cleanup"))
    if (
        case.keyboard_binding is None
        or root.get("binding") != case.keyboard_binding
        or receipt.get("binding") != case.keyboard_binding
        or root.get("phase") != "withdrawn"
        or root.get("source_live") is not False
        or root.get("pending_admission") is True
        or challenge.get("status") != "observed"
        or challenge.get("visual_review") != "pending"
        or challenge.get("shortcut_transition") != "pending-visual-review"
        or challenge.get("expected_transition") != "no MAIN MENU to MAIN MENU"
        or configuration != record(record(receipt.get("focus")).get("configuration"))
        or configuration.get("start") != {"type": "key", "id": 32, "value": 1}
        or [item.get("phase") for item in history] != expected_phases
        or [item.get("phase") for item in phases] != expected_phases
        or cleanup.get("errors") != []
        or any(
            cleanup.get(key) is not True
            for key in (
                "holder_reaped",
                "creator_absent",
                "node_absent",
                "metadata_absent",
                "sysname_absent",
                "mapping_absent",
                "final_neutral",
                "same_final",
            )
        )
    ):
        msg = (
            "Native keyboard authenticated source, cleanup "
            "or pending UI evidence differs"
        )
        raise NativeError(msg)
    for index, (snapshot, phase) in enumerate(zip(history, phases, strict=True)):
        if (
            snapshot.get("source") != source
            or snapshot.get("final") != final
            or phase.get("final") != final
            or phase.get("binding") != case.keyboard_binding
            or record(phase.get("root_observation")).get("phase")
            != expected_phases[index]
            or snapshot.get("source_live") is not (index < KEYBOARD_LIVE_PHASES)
            or snapshot.get("pending_admission") is True
            or len(sequence(snapshot.get("creators")))
            != KEYBOARD_FINAL_CREATORS + (index < KEYBOARD_LIVE_PHASES)
        ):
            msg = "Native keyboard phase identity or final evdev preservation differs"
            raise NativeError(msg)
    observations = record(receipt.get("observations"))
    node = text(source.get("node"))
    validate_keyboard_edges(observations, node)
    for key, present in (("details_admitted", True), ("details_withdrawn", False)):
        validate_keyboard_mapping(
            details=record(observations.get(key)),
            node=node,
            final_pid=final.get("source_pid"),
            present=present,
        )
    before = record(challenge.get("before"))
    after = [record(value) for value in sequence(challenge.get("after"))]
    captures = [record(value) for value in sequence(report.get("captures"))]
    if (
        len(after) != KEYBOARD_AFTER_CAPTURES
        or any(captures.count(item) != 1 for item in (before, *after))
        or not (
            captures.index(before) < captures.index(after[0]) < captures.index(after[1])
        )
        or any(item.get("visual_review") != "pending" for item in (before, *after))
        or not (
            number(before.get("captured_monotonic_ns"))
            < number(history[1].get("monotonic_ns"))
            <= number(history[2].get("monotonic_ns"))
            < number(after[0].get("captured_monotonic_ns"))
            < number(after[1].get("captured_monotonic_ns"))
            < number(history[3].get("monotonic_ns"))
        )
    ):
        msg = "Native keyboard baseline and after snapshots are not fresh and ordered"
        raise NativeError(msg)
