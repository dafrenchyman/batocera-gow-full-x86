"""Validate legacy required-daemon failure and bounded terminal shutdown."""

import os
from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.validation.transport_consumers import (
    validate_consumer_continuity,
    validate_consumer_exit,
    validate_consumer_identity,
    validate_phase_consumers,
    validate_phase_focus,
)
from batocera_gow.host.native.validation.transport_contracts import (
    CONSUMER_EXIT_NS,
    CONSUMER_STDERR_BYTES,
    HOLD_FINAL,
    REMOVAL_NS,
    REMOVE_FINAL,
    REMOVE_SOURCE,
    integer,
    transport_roles,
)
from batocera_gow.host.native.validation.transport_kernel import (
    validate_legacy_phase,
    validate_phase_removal,
    validate_root_phase,
    validate_withdrawal,
)
from batocera_gow.host.native.validation.transport_preparation import (
    validate_phase_identity,
    validate_transport_preparation,
)
from batocera_gow.runtime.diagnostics.input.transport.contracts import TRANSPORT_CASES


def _legacy_terminal_observation(
    consumer: Mapping[str, object],
    registered: Mapping[str, object],
    root: Mapping[str, object],
) -> None:
    """Keep every registered consumer and parent stop inside one original budget."""
    timing = record(consumer.get("terminal_observation"))
    if set(timing) != {
        "before_ns",
        "deadline_ns",
        "release_observed_ns",
        "parent_stopped_ns",
    }:
        message = "Legacy terminal absolute observation budget is incomplete"
        raise NativeError(message)
    started = integer(timing["before_ns"])
    deadline = integer(timing["deadline_ns"])
    released = timing["release_observed_ns"]
    stopped = integer(timing["parent_stopped_ns"])
    states = record(consumer.get("consumers"))
    boundary = record(consumer.get("phase_boundary"))
    if (
        not set(states) <= set(registered)
        or deadline - started != REMOVAL_NS
        or started != integer(boundary.get("before_ns"))
        or not (
            started
            <= integer(root.get("begin_monotonic_ns"))
            <= stopped
            <= integer(boundary.get("after_ns"))
            <= deadline
        )
        or integer(root.get("end_monotonic_ns")) > integer(boundary.get("after_ns"))
        or (
            consumer.get("held_release") == "observed"
            and (
                set(states) != set(registered)
                or not integer(root.get("end_monotonic_ns"))
                <= integer(released)
                <= stopped
                or any(
                    not integer(root.get("end_monotonic_ns"))
                    <= integer(record(state).get("sampled_ns"))
                    <= integer(released)
                    for state in states.values()
                )
            )
        )
        or (
            consumer.get("held_release") == "unobserved"
            and (
                released is not None
                or any(
                    not integer(root.get("end_monotonic_ns"))
                    <= integer(record(state).get("sampled_ns"))
                    <= stopped
                    for state in states.values()
                )
            )
        )
        or consumer.get("held_release") not in ("observed", "unobserved")
    ):
        message = "Legacy terminal consumer registration or absolute deadline differs"
        raise NativeError(message)


def _legacy_partial_consumers(
    consumer: Mapping[str, object],
    expected: Mapping[str, object],
    seen: dict[str, dict[str, object]],
) -> None:
    """Validate retained pre-stop samples without claiming terminal delivery."""
    for role, value in record(consumer.get("consumers")).items():
        state = record(value)
        validate_consumer_identity(state=state, expected=expected, role=role)
        validate_consumer_continuity(state, seen.get(role))
        events = [record(event) for event in sequence(state.get("events"))]
        foreground = role == transport_roles(expected)[0]
        actions = [event.get("action") for event in events]
        start, end = (
            integer(state.get("sequence_start")),
            integer(state.get("sequence_end")),
        )
        root = record(consumer.get("root_phase"))
        if (
            state.get("status") != "ready"
            or state.get("focused") is not foreground
            or type(state.get("space_held")) is not bool
            or (not foreground and state.get("space_held") is not False)
            or actions not in ([[], ["release"]] if foreground else [[]])
            or (actions and state.get("space_held") is not False)
            or end != start + len(events)
            or any(
                event.get("kind") != "key"
                or event.get("key") != "SPACE"
                or event.get("index") != start + index
                or event.get("repeat") is not False
                or event.get("focused") is not True
                or event.get("window_id") != state.get("window_id")
                or not integer(root.get("begin_monotonic_ns"))
                <= integer(event.get("monotonic_ns"))
                <= integer(state.get("sampled_ns"))
                for index, event in enumerate(events)
            )
        ):
            message = "Legacy partial terminal sample changed input or focus ownership"
            raise NativeError(message)
        seen[role] = state


def _legacy_terminal_consumer_exit(
    value: object,
    identity: Mapping[str, object],
    terminal: Mapping[str, object],
    display: object,
) -> None:
    """Require normal exit or one exact typed terminal child loss, never arbitrary1."""
    exit_row = record(value)
    if exit_row.get("returncode") == 0:
        validate_consumer_exit(exit_row, identity)
        return
    stderr = record(exit_row.get("stderr"))
    begin, end = exit_row.get("begin_ns"), exit_row.get("end_ns")
    if (
        exit_row.get("lifecycle") != "required-daemon-terminal-display-loss"
        or type(exit_row.get("returncode")) is not int
        or exit_row.get("returncode") != 1
        or exit_row.get("forced_kill") is not False
        or exit_row.get("pid") != identity.get("pid")
        or exit_row.get("start") != identity.get("start")
        or type(begin) is not int
        or type(end) is not int
        or not integer(terminal.get("parent_stopped_ns"))
        <= integer(begin)
        <= integer(end)
        <= integer(begin) + CONSUMER_EXIT_NS
        or stderr.get("source") != "owned-child-stderr"
        or stderr.get("pid") != exit_row.get("pid")
        or stderr.get("start") != exit_row.get("start")
        or stderr.get("kind") != "xlib-fatal-io"
        or stderr.get("display") != display
        or stderr.get("complete") is not True
        or stderr.get("eof") is not True
        or stderr.get("overflow") is not False
        or stderr.get("read_failed") is not False
        or stderr.get("cancelled") is not False
        or stderr.get("draining") is not False
        or type(stderr.get("retained_bytes")) is not int
        or not 0 < integer(stderr.get("retained_bytes")) <= CONSUMER_STDERR_BYTES
    ):
        message = "Legacy terminal consumer lacks pinned bounded display-loss exit"
        raise NativeError(message)


def _legacy_required_hotkeys(
    evidence: Mapping[str, object],
    expected: Mapping[str, object],
    prepared: Mapping[str, object],
) -> None:
    """Bind the killed creator to the host-authenticated required session child."""
    proof = record(expected.get("required_hotkeys"))
    init = record(proof.get("init"))
    creator, session = record(proof.get("creator")), record(proof.get("session"))
    process_keys = {
        "pid",
        "parent",
        "start",
        "pid_namespace_device",
        "pid_namespace_inode",
        "executable_device",
        "executable_inode",
        "host_pid",
    }
    init_keys = {
        "start_time_ticks",
        "pid_namespace_device",
        "pid_namespace_inode",
        "executable_device",
        "executable_inode",
    }
    if (
        set(proof)
        != {
            "source",
            "init",
            "creator",
            "session",
            "creator_role",
            "session_role",
            "required_relation",
        }
        or proof.get("source") != "root-host-proc-inspection"
        or proof.get("creator_role") != "runtime-hotkeys"
        or proof.get("session_role") != "runtime-session"
        or proof.get("required_relation") != "LegacySession-required-hotkeys"
        or set(init) != init_keys
        or any(type(value) is not int or value <= 0 for value in init.values())
        or init != record(evidence.get("binding")).get("init")
        or any(
            set(process) != process_keys
            or any(type(value) is not int or value <= 0 for value in process.values())
            for process in (creator, session)
        )
        or {key: value for key, value in creator.items() if key != "host_pid"}
        != record(prepared.get("final")).get("creator")
        or creator.get("parent") != session.get("pid")
        or session.get("parent") != 1
        or creator.get("pid") == session.get("pid")
        or creator.get("pid") == 1
        or session.get("pid") == 1
        or creator.get("host_pid") == session.get("host_pid")
        or creator.get("host_pid") == 1
        or session.get("host_pid") == 1
        or any(
            process.get(key) != init.get(key)
            for process in (creator, session)
            for key in ("pid_namespace_device", "pid_namespace_inode")
        )
        or any(
            creator.get(key) != session.get(key)
            for key in ("executable_device", "executable_inode")
        )
    ):
        message = "Legacy terminal required-hotkeys host role proof differs"
        raise NativeError(message)


def validate_legacy_terminal(
    evidence: Mapping[str, object], expected: Mapping[str, object]
) -> list[dict[str, object]]:
    """Join six live phases and a real required-daemon fault, never continuation."""
    receipt, app, prepared = validate_transport_preparation(evidence, expected)
    _legacy_required_hotkeys(evidence=evidence, expected=expected, prepared=prepared)
    rows = [record(value) for value in sequence(receipt.get("cases"))]
    consumers = [record(value) for value in sequence(app.get("cases"))]
    consumer_expected = dict(
        expected,
        receiver_pid=record(app.get("receiver")).get("pid"),
        namespace=record(record(evidence.get("binding")).get("init")),
    )
    seen: dict[str, dict[str, object]] = {}
    previous_end = 0
    for index, (root, consumer) in enumerate(zip(rows, consumers, strict=True)):
        terminal = index == REMOVE_FINAL
        phase_end = validate_phase_identity(
            root=root,
            consumer=consumer,
            prepared=prepared,
            previous_end=previous_end,
            terminal=terminal,
        )
        validate_legacy_phase(
            root=root, consumer=consumer, prepared=prepared, index=index
        )
        validate_phase_focus(
            consumer=consumer,
            index=index,
            expected=consumer_expected,
            seen=seen,
            previous_end=previous_end,
        )
        validate_root_phase(root, index)
        if terminal and consumer.get("held_release") == "unobserved":
            _legacy_partial_consumers(
                consumer=consumer, expected=consumer_expected, seen=seen
            )
        else:
            validate_phase_consumers(
                consumer=consumer, index=index, expected=consumer_expected, seen=seen
            )
        if index == REMOVE_SOURCE:
            validate_phase_removal(
                root=root, prepared=prepared, index=index, legacy=True
            )
        previous_end = phase_end
    root, consumer = rows[-1], consumers[-1]
    _legacy_terminal_observation(
        consumer=consumer, registered=record(consumers[-2].get("consumers")), root=root
    )
    removal = record(root.get("removal"))
    final = record(prepared.get("final"))
    source = record(final.get("source"))
    devt = integer(final.get("devt"))
    validate_withdrawal(
        row=root,
        target={
            "creator": final.get("creator"),
            "sysname": source.get("sysname"),
            "node": source.get("node"),
            "devt": devt,
            "node_identity": final.get("node_identity"),
            "publication": f"/run/udev/data/c{os.major(devt)}:{os.minor(devt)}",
            "init_start": record(record(prepared.get("binding")).get("init")).get(
                "start_time_ticks"
            ),
        },
        legacy=True,
        terminal=True,
    )
    observation = record(evidence.get("root"))
    lifecycle = record(observation.get("terminal_lifecycle"))
    state = record(lifecycle.get("state", {}))
    kernel = record(observation.get("terminal_kernel", {}))
    if (
        root.get("lifecycle") != "required-daemon-terminal-fault"
        or removal.get("lifecycle") != "required-daemon-terminal-fault"
        or removal.get("worker") != prepared.get("worker")
        or removal.get("input_fds_before") != prepared.get("admission")
        or "input_fds_after" in removal
        or root.get("terminal_observation_error") is not None
        or kernel
        != {
            "sysname": source.get("sysname"),
            "devt": devt,
            "sysfs_absent": True,
            "metadata_absent": True,
        }
        or not (
            lifecycle.get("container") == "absent"
            or (
                lifecycle.get("container") == "present"
                and state.get("running") is False
                and state.get("paused") is False
                and state.get("restarting") is False
                and state.get("oom_killed") is False
                and state.get("exit_code") == 1
                and state.get("pid") == 0
            )
        )
    ):
        message = (
            "Legacy terminal fault lacks required-process failure "
            "or independent ordinary session shutdown"
        )
        raise NativeError(message)
    cover = transport_roles(expected)[1]
    validate_consumer_exit(record(app.get("exits"))[cover], seen[cover])
    foreground = transport_roles(expected)[0]
    _legacy_terminal_consumer_exit(
        value=record(app.get("exits")).get(foreground),
        identity=seen[foreground],
        terminal=record(consumer.get("terminal_observation")),
        display=expected.get("display"),
    )
    helper_cleanup = record(record(receipt.get("removals")).get("helper"))
    helper = record(record(rows[HOLD_FINAL].get("api")).get("helper_source"))
    creator = record(helper.get("creator"))
    if (
        type(helper_cleanup.get("returncode")) is not int
        or helper_cleanup.get("root_reaped") is not True
        or helper_cleanup.get("creator_absent") is not True
        or helper_cleanup.get("broker_reader_closed") is not True
        or helper_cleanup.get("creator")
        != {key: creator.get(key) for key in ("pid", "start")}
        or helper_cleanup.get("sysname") != helper.get("sysname")
        or helper_cleanup.get("devt") != helper.get("devt")
    ):
        message = "Legacy send helper cleanup was not independently completed"
        raise NativeError(message)
    return [
        {
            "name": name,
            "status": "passed",
            "lifecycle": "required-daemon-terminal-fault",
            **(
                {"held_release": consumer.get("held_release")}
                if name in ("remove-final", "complete")
                else {}
            ),
        }
        for name in TRANSPORT_CASES
    ]
