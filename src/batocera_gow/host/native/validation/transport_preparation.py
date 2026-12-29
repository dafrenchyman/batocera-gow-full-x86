"""Join retained transport preparation and independent phase identities."""

from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.validation.transport_contracts import (
    CONTEXT_FIELDS,
    LEGACY_SUBFACTS,
    RETAINED_READERS,
    SPACE,
    integer,
    legacy_transport,
    validate_input_identity,
    validate_process_identity,
)
from batocera_gow.runtime.diagnostics.input.transport.contracts import TRANSPORT_CASES


def validate_transport_preparation(
    evidence: Mapping[str, object],
    expected: Mapping[str, object],
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    """Join independent owner identities before considering phase observations."""
    binding = record(evidence.get("binding"))
    observation, app = record(evidence.get("root")), record(evidence.get("consumers"))
    receipt = record(observation.get("receipt"))
    prepared = record(receipt.get("preparation"))
    legacy = legacy_transport(expected)
    observer_key = "worker" if legacy else "compositor"
    final, compositor = (
        record(prepared.get("final")),
        record(prepared.get(observer_key)),
    )
    shortcut = record(prepared.get("shortcut"))
    validate_input_identity(final)
    validate_input_identity(shortcut)
    source = record(final.get("source"))
    receiver, peer = record(app.get("receiver")), record(receipt.get("peer"))
    for process in (peer, compositor, final.get("creator"), shortcut.get("child")):
        validate_process_identity(process)
    if (
        type(receiver.get("pid")) is not int
        or integer(receiver.get("pid")) <= 1
        or type(receiver.get("start")) is not int
        or integer(receiver.get("start")) <= 0
    ):
        message = "Native transport receiver identity is incomplete"
        raise NativeError(message)
    context = sequence(prepared.get("context"))
    rows = [record(value) for value in sequence(receipt.get("cases"))]
    consumers = [record(value) for value in sequence(app.get("cases"))]
    if (
        type(receipt.get("schema")) is not int
        or receipt.get("schema") != 1
        or type(app.get("schema")) is not int
        or app.get("schema") != 1
        or receipt.get("status") != ("terminal-fault" if legacy else "passed")
        or app.get("status") != ("terminal-fault" if legacy else "passed")
        or any(
            value.get("binding") != binding
            for value in (observation, receipt, prepared, app)
        )
        or any(
            binding.get(key) != expected.get(key)
            for key in (
                "run_id",
                "image",
                "build_id",
                "container_id",
                "home",
                "control",
            )
        )
        or source != expected.get("final_source")
        or any(
            compositor.get(key) != record(expected.get(observer_key)).get(key)
            for key in ("pid", "start")
        )
        or record(final.get("creator")).get("start")
        != expected.get("final_creator_start")
        or record(final.get("creator")).get("pid") != source.get("source_pid")
        or len(sequence(prepared.get("admission"))) != 1
        or [record(value).get("fd") for value in sequence(prepared.get("admission"))]
        != expected.get("initial_input_fds")
        or any(
            record(value).get("node_identity") != final.get("node_identity")
            for value in sequence(prepared.get("admission"))
        )
        or any(
            compositor.get(key) != record(binding.get("init")).get(key)
            for key in ("pid_namespace_device", "pid_namespace_inode")
        )
        or any(
            peer.get(key) != record(binding.get("init")).get(key)
            for key in ("pid_namespace_device", "pid_namespace_inode")
        )
        or app.get("prepare") != prepared
        or app.get("not_run_cases") != (["complete"] if legacy else [])
        or app.get("errors") != []
        or record(app.get("cleanup")).get("status") != "passed"
        or receiver.get("pid") != peer.get("pid")
        or receiver.get("start") != peer.get("start")
        or receiver.get("uid") != expected.get("uid")
        or receiver.get("gid") != expected.get("gid")
        or receiver.get("groups") != expected.get("groups")
        or receiver.get("ancestor")
        != (expected.get("receiver_ancestor") if legacy else compositor.get("pid"))
        or receiver.get("capability_free") is not True
        or receiver.get("no_new_privileges") is not True
        or len(context) != CONTEXT_FIELDS
        or record(context[1]).get("menu") not in (SPACE, [SPACE])
        or shortcut.get("phase") != "running"
        or shortcut.get("uid") != expected.get("uid")
        or shortcut.get("gid") != expected.get("gid")
        or [row.get("name") for row in rows]
        != list(TRANSPORT_CASES[:-1] if legacy else TRANSPORT_CASES)
        or [row.get("name") for row in consumers]
        != list(TRANSPORT_CASES[:-1] if legacy else TRANSPORT_CASES)
        or record(observation.get("observation")).get("source")
        != "root-owned-durable-control"
        or record(observation.get("observation")).get("control")
        != binding.get("control")
    ):
        message = (
            "Eight native input diagnostics or exact independent owner/producer "
            "evidence incomplete"
        )
        raise NativeError(message)
    if legacy:
        _legacy_preparation(
            receipt=receipt, app=app, prepared=prepared, expected=expected
        )
    elif any(
        key in receipt or key in prepared for key in ("worker", "native_subfacts")
    ):
        message = "Native transport received legacy observer facts"
        raise NativeError(message)
    return receipt, app, prepared


def _legacy_preparation(
    receipt: Mapping[str, object],
    app: Mapping[str, object],
    prepared: Mapping[str, object],
    expected: Mapping[str, object],
) -> None:
    """Bind retained legacy readers and geometry to the actual Worker."""
    worker = record(prepared.get("worker"))
    for value in (receipt, prepared):
        validate_legacy_observer(value, worker)
    readers = record(prepared.get("readers"))
    if not isinstance(expected.get("display"), str) or not expected.get("display"):
        message = "Legacy authenticated X11 display identity missing"
        raise NativeError(message)
    producer_observation = record(app.get("producer_observation"))
    if (
        set(readers) != {"shortcut", "final", "broker_final"}
        or any(type(fd) is not int or integer(fd) < 0 for fd in readers.values())
        or len(set(readers.values())) != RETAINED_READERS
        or producer_observation
        != {
            "source": "gamescope-environment",
            "producer": expected.get("producer"),
            "display": expected.get("display"),
            "dimensions": [
                record(expected.get("producer")).get(key) for key in ("width", "height")
            ],
        }
    ):
        message = "Legacy retained readers or independent X11 geometry proof differs"
        raise NativeError(message)
    if worker != expected.get("worker"):
        message = "Legacy transport Worker process identity differs"
        raise NativeError(message)
    if (
        "compositor" in prepared
        or type(expected.get("receiver_ancestor")) is not int
        or expected.get("receiver_ancestor") == worker.get("pid")
    ):
        message = "Legacy transport copied a compositor observation"
        raise NativeError(message)


def validate_legacy_observer(
    value: Mapping[str, object], worker: Mapping[str, object]
) -> None:
    """Require Worker observations without copied native compositor facts."""
    if (
        value.get("release") != "43.1"
        or value.get("backend") != "x11"
        or value.get("observer_kind") != "worker-xtest"
        or value.get("admission_observation") != "prepare-retained"
        or value.get("worker") != worker
        or value.get("native_subfacts") != LEGACY_SUBFACTS
        or "compositor" in value
        or "log_lines" in value
    ):
        message = (
            "Legacy transport requires actual Worker facts and "
            "inapplicable native facts"
        )
        raise NativeError(message)


def validate_phase_identity(
    root: Mapping[str, object],
    consumer: Mapping[str, object],
    prepared: Mapping[str, object],
    previous_end: int,
    *,
    terminal: bool = False,
) -> int:
    """Require a monotonic same-session phase and exact independent root join."""
    begin, end = root.get("begin_monotonic_ns"), root.get("end_monotonic_ns")
    boundary = record(consumer.get("phase_boundary"))
    partial = (
        terminal
        and "root_phase" not in consumer
        and isinstance(consumer.get("root_reply_error"), str)
        and bool(consumer.get("root_reply_error"))
        and consumer.get("held_release") == "unobserved"
        and consumer.get("consumers") == {}
    )
    if (
        root.get("status") != ("terminal-fault" if terminal else "passed")
        or consumer.get("status") != ("terminal-fault" if terminal else "passed")
        or root.get("final") != prepared.get("final")
        or root.get("compositor") != prepared.get("compositor")
        or root.get("worker") != prepared.get("worker")
        or root.get("admission") != prepared.get("admission")
        or (not partial and consumer.get("root_phase") != root)
        or ("root_phase" in consumer and "root_reply_error" in consumer)
        or type(begin) is not int
        or type(end) is not int
        or not previous_end < integer(begin) <= integer(end)
        or type(boundary.get("before_ns")) is not int
        or type(boundary.get("after_ns")) is not int
        or not (
            integer(boundary.get("before_ns"))
            <= integer(begin)
            <= integer(end)
            <= integer(boundary.get("after_ns"))
        )
    ):
        message = (
            "Native transport phase order, clocks, final or independent root "
            "join differs"
        )
        raise NativeError(message)
    return integer(end)
