"""Reduce independent root/kernel and application/SDL transport observations."""

from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.validation.transport_consumers import (
    validate_consumer_exit,
    validate_phase_consumers,
    validate_phase_focus,
)
from batocera_gow.host.native.validation.transport_contracts import (
    COMPLETE,
    NATIVE_RETURN,
    REMOVE_FINAL,
    REMOVE_SOURCE,
    integer,
    legacy_transport,
    transport_roles,
)
from batocera_gow.host.native.validation.transport_kernel import (
    validate_phase_removal,
    validate_root_phase,
)
from batocera_gow.host.native.validation.transport_preparation import (
    validate_phase_identity,
    validate_transport_preparation,
)
from batocera_gow.host.native.validation.transport_terminal import (
    validate_legacy_terminal,
)
from batocera_gow.runtime.diagnostics.input.transport.contracts import TRANSPORT_CASES


def validate_native_transport(
    evidence: Mapping[str, object],
    *,
    expected: Mapping[str, object],
) -> list[dict[str, object]]:
    """Require all eight independent kernel, focus, hold and destruction proofs."""
    if (expected.get("release"), expected.get("backend")) not in (
        ("43.1", "x11"),
        ("44", "wayland"),
    ):
        message = "Transport release/backend discriminator differs"
        raise NativeError(message)
    if legacy_transport(expected):
        return validate_legacy_terminal(evidence, expected)
    receipt, app, prepared = validate_transport_preparation(evidence, expected)
    consumer_expected = dict(
        expected,
        receiver_pid=record(app.get("receiver")).get("pid"),
        namespace=record(record(evidence.get("binding")).get("init")),
    )
    rows = [record(value) for value in sequence(receipt.get("cases"))]
    consumers = [record(value) for value in sequence(app.get("cases"))]
    seen: dict[str, dict[str, object]] = {}
    previous_end = 0
    for index, (root, consumer) in enumerate(zip(rows, consumers, strict=True)):
        phase_end = validate_phase_identity(
            root=root, consumer=consumer, prepared=prepared, previous_end=previous_end
        )
        validate_phase_focus(
            consumer=consumer,
            index=index,
            expected=consumer_expected,
            seen=seen,
            previous_end=previous_end,
        )
        validate_root_phase(root, index)
        if index in (REMOVE_SOURCE, REMOVE_FINAL):
            validate_phase_removal(root=root, prepared=prepared, index=index)
        validate_phase_consumers(
            consumer=consumer, index=index, expected=consumer_expected, seen=seen
        )
        previous_end = phase_end
    exits = record(app.get("exits"))
    foreground, cover = transport_roles(expected)
    if set(exits) != {foreground, cover}:
        message = "Native transport consumer exit set incomplete"
        raise NativeError(message)
    for role, state in seen.items():
        validate_consumer_exit(exits[role], state)
    if (
        integer(record(exits[cover]).get("end_ns"))
        > integer(rows[NATIVE_RETURN].get("begin_monotonic_ns"))
        or integer(record(exits[cover]).get("end_ns"))
        > integer(
            record(sequence(consumers[NATIVE_RETURN].get("focus"))[0]).get("before_ns")
        )
        or integer(record(exits[foreground]).get("end_ns"))
        > integer(rows[COMPLETE].get("begin_monotonic_ns"))
    ):
        message = (
            "Native transport returned focus or completed before its consumer "
            "was reaped"
        )
        raise NativeError(message)
    return [{"name": name, "status": "passed"} for name in TRANSPORT_CASES]
