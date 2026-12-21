"""Reduce independent root/kernel and application/SDL diagnostic observations.

These checks consume retained facts. They neither create input nor promote local
modeled observations to real native qualification.
"""

import errno
import os
import signal
from collections.abc import Mapping

from batocera_gow.host.native_remote import NativeError, record, sequence, text
from batocera_gow.runtime.diagnostics.renderer_provider_contract import (
    ProviderError,
    validate_provider_evidence,
)
from batocera_gow.runtime.input_transport import INPUT_DEVICE_MAJOR
from batocera_gow.runtime.native_ordinary import ROOT as SHORTCUT_ROOT
from batocera_gow.runtime.native_ordinary import ROUTE_NAME
from batocera_gow.runtime.native_transport_diagnostic import TRANSPORT_CASES

_MENU = 139
_SPACE = 57
_EVENT_FIELDS = 3
_MAX_PHASE_EVENTS = 16
_REMOVAL_NS = 2_000_000_000
_CONSUMER_EXIT_NS = 3_000_000_000
_CONSUMER_STDERR_BYTES = 65536
_KERNEL_ID_FIELDS = 6
_CONTEXT_FIELDS = 2
_RETAINED_READERS = 3
_NATIVE_RETURN = 2
_HOLD_SOURCE = 3
_REMOVE_SOURCE = 4
_HOLD_FINAL = 5
_REMOVE_FINAL = 6
_COMPLETE = 7
_DEV_T_LIMIT = 1 << 64
_FOCUS_STAGES: tuple[tuple[tuple[str, bool, int], ...], ...] = (
    (("wayland", True, 10_000_000_000),),
    (("x11", True, 10_000_000_000), ("wayland", False, 3_000_000_000)),
    (("wayland", True, 5_000_000_000),),
)
_FRAME_COLORS = {
    "wayland": [26, 179, 51, 255],
    "x11": [179, 26, 153, 255],
}
_RGBA_CHANNELS = 4
_RGB_CHANNELS = 3
_RGB_TOLERANCE = 3
_CHANNEL_MAX = 255
_LEGACY_SUBFACTS = {
    "wayland": "not-applicable",
    "labwc_admission": "not-applicable",
    "labwc_removal_log": "not-applicable",
}


def _legacy(expected: Mapping[str, object]) -> bool:
    return expected.get("release") == "43.1" and expected.get("backend") == "x11"


def _roles(expected: Mapping[str, object]) -> tuple[str, str]:
    return ("foreground", "cover") if _legacy(expected) else ("wayland", "x11")


def _integer(value: object) -> int:
    if type(value) is not int:
        message = "Native transport proof requires an exact integer"
        raise NativeError(message)
    return value


def _process_identity(value: object) -> None:
    """Require complete numeric proc identity, not matching missing keys."""
    process = record(value)
    if any(
        type(process.get(key)) is not int or _integer(process.get(key)) <= 0
        for key in (
            "pid",
            "start",
            "pid_namespace_device",
            "pid_namespace_inode",
            "executable_device",
            "executable_inode",
        )
    ):
        message = "Native transport pinned process identity is incomplete"
        raise NativeError(message)


def _input_identity(value: Mapping[str, object]) -> None:
    """Bind a Linux input dev_t to its complete numeric event-node identity."""
    devt = _integer(value.get("devt"))
    identity = sequence(value.get("node_identity"))
    if (
        not 0 < devt < _DEV_T_LIMIT
        or os.major(devt) != INPUT_DEVICE_MAJOR
        or len(identity) != _EVENT_FIELDS
        or any(type(item) is not int or _integer(item) <= 0 for item in identity)
        or identity[2] != devt
    ):
        message = "Native transport event-node identity is incomplete or foreign"
        raise NativeError(message)


def _keys(value: object, code: int) -> list[int]:
    rows = [sequence(row) for row in sequence(value)]
    if len(rows) > _MAX_PHASE_EVENTS or any(
        len(row) != _EVENT_FIELDS
        or any(type(item) is not int for item in row)
        or not (
            row == [0, 0, 0] or (row[0] == 1 and row[1] == code and row[2] in (0, 1))
        )
        for row in rows
    ):
        message = "Native transport has foreign, repeated or malformed kernel events"
        raise NativeError(message)
    return [_integer(row[2]) for row in rows if row[0] == 1]


def _root_phase(row: Mapping[str, object], index: int) -> None:
    events, active = record(row.get("events")), record(row.get("active_keys"))
    final = _keys(events.get("final"), _SPACE)
    shortcut = _keys(events.get("shortcut"), _MENU)
    expected_final = (
        [1, 0]
        if index < _HOLD_SOURCE
        else [1]
        if index in (_HOLD_SOURCE, _HOLD_FINAL)
        else [0]
        if index == _REMOVE_SOURCE
        else []
    )
    expected_shortcut = (
        [1, 0] if index < _HOLD_SOURCE else [1] if index == _HOLD_SOURCE else []
    )
    if index == _REMOVE_SOURCE and shortcut in ([], [0]):
        expected_shortcut = shortcut
    if index == _REMOVE_FINAL and final in ([], [0]):
        expected_final = final
    removed = record(row.get("device_removed"))
    if (
        final != expected_final
        or shortcut != expected_shortcut
        or row.get("pending_events") != {"shortcut": [], "final": []}
        or active.get("final")
        != ([_SPACE] if index in (_HOLD_SOURCE, _HOLD_FINAL) else [])
        or active.get("shortcut") != ([_MENU] if index == _HOLD_SOURCE else [])
        or removed.get("shortcut") is not (index >= _REMOVE_SOURCE)
        or removed.get("final") is not (index >= _REMOVE_FINAL)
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
    devt = _integer(target.get("devt"))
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
            or len(identity) != _KERNEL_ID_FIELDS
            or any(type(item) is not int for item in identity)
            or _integer(identity[1]) <= 0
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
    if sequence(record(before["node"]).get("identity"))[:_EVENT_FIELDS] != target.get(
        "node_identity"
    ):
        message = "Native transport removal observed a different kernel input node"
        raise NativeError(message)


def _withdrawal(
    row: Mapping[str, object],
    target: Mapping[str, object],
    *,
    legacy: bool = False,
    terminal: bool = False,
) -> None:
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
        or _integer(reader.get("descriptor")) < 0
        or not before
        or any(type(fd) is not int or _integer(fd) < 0 for fd in closed)
        or len(set(closed)) != len(closed)
        or removal.get("creator_descriptors_after") != []
        or type(disappeared) is not int
        or not _integer(row.get("begin_monotonic_ns"))
        <= _integer(disappeared)
        <= _integer(row.get("begin_monotonic_ns")) + _REMOVAL_NS
        or _integer(disappeared) > _integer(row.get("end_monotonic_ns"))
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
            or _integer(item.get("fd")) < 0
            or len(sequence(item.get("identity"))) != _EVENT_FIELDS
            or any(type(value) is not int for value in sequence(item.get("identity")))
            for item in before
        )
        or sorted(_integer(item["fd"]) for item in before if item.get("pid") == 1)
        != sorted(_integer(fd) for fd in closed)
    ):
        message = (
            "Native transport retained creators are not the pinned target "
            "and root copies"
        )
        raise NativeError(message)
    _kernel_removal(removal, target, terminal=legacy and terminal)


def _consumer_frame(state: Mapping[str, object], role: str) -> None:
    """Require the original one-readback proof and actual submitted frame count."""
    pixel = sequence(state.get("readback_rgba"))
    color = _FRAME_COLORS[{"foreground": "wayland", "cover": "x11"}.get(role, role)]
    observed_color = sequence(state.get("color_rgba"))
    if (
        observed_color != color
        or any(type(value) is not int for value in observed_color)
        or type(state.get("readback_gl_error")) is not int
        or state.get("readback_gl_error") != 0
        or type(state.get("frames_submitted")) is not int
        or _integer(state.get("frames_submitted")) <= 0
        or len(pixel) != _RGBA_CHANNELS
        or any(
            type(value) is not int or not 0 <= _integer(value) <= _CHANNEL_MAX
            for value in pixel
        )
        or any(
            abs(_integer(pixel[index]) - color[index]) > _RGB_TOLERANCE
            for index in range(_RGB_CHANNELS)
        )
    ):
        message = (
            "Native transport actual frame, GL error or original center-pixel "
            "readback differs"
        )
        raise NativeError(message)


def _consumer_identity(
    state: Mapping[str, object],
    expected: Mapping[str, object],
    role: str,
) -> None:
    credentials = record(state.get("credentials"))
    process, identity = record(state.get("process")), record(state.get("identity"))
    _process_identity(identity)
    _consumer_frame(state, role)
    producer = record(state.get("producer"))
    gpu, gl = record(state.get("gpu")), record(state.get("gl"))
    dimensions = [
        record(expected.get("producer")).get(key) for key in ("width", "height")
    ]
    if (
        type(state.get("pid")) is not int
        or _integer(state.get("pid")) <= 1
        or type(state.get("start")) is not int
        or _integer(state.get("start")) <= 0
        or type(state.get("window_id")) is not int
        or _integer(state.get("window_id")) <= 0
        or state.get("backend_actual") != ("x11" if _legacy(expected) else role)
        or (
            _legacy(expected)
            and (
                state.get("role") != role
                or state.get("producer_source") != "gamescope-environment"
                or state.get("display") != expected.get("display")
            )
        )
        or credentials.get("uid") != [expected.get("uid")] * 3
        or credentials.get("gid") != [expected.get("gid")] * 3
        or credentials.get("groups") != expected.get("groups")
        or any(process.get(key) != state.get(key) for key in ("pid", "start"))
        or any(identity.get(key) != state.get(key) for key in ("pid", "start"))
        or any(
            identity.get(key) != record(expected.get("namespace")).get(key)
            for key in ("pid_namespace_device", "pid_namespace_inode")
        )
        or process.get("ancestor") != expected.get("receiver_pid")
        or process.get("uid") != expected.get("uid")
        or process.get("gid") != expected.get("gid")
        or process.get("groups") != expected.get("groups")
        or process.get("capability_free") is not True
        or process.get("no_new_privileges") is not True
        or producer != expected.get("producer")
        or any(type(value) is not int for value in producer.values())
        or any(
            state.get(field) != dimensions
            or any(type(value) is not int for value in sequence(state.get(field)))
            for field in ("window_dimensions", "drawable_dimensions")
        )
        or gpu.get("render") != expected.get("render_node")
        or type(gpu.get("devt")) is not int
        or _integer(gpu.get("devt")) <= 0
        or gpu.get("devt") not in sequence(gpu.get("opened"))
        or any(
            not isinstance(gl.get(key), str) or not gl[key]
            for key in ("vendor", "renderer", "version")
        )
        or any(
            word in text(gl.get("renderer")).lower()
            for word in (
                "llvmpipe",
                "softpipe",
                "swrast",
                "software rasterizer",
                "swiftshader",
            )
        )
    ):
        message = (
            "Native transport consumer identity, native backend or configured "
            "hardware producer differs"
        )
        raise NativeError(message)


def _consumer_events(
    state: Mapping[str, object],
    phase: Mapping[str, object],
    index: int,
    role: str,
) -> None:
    focused = role in (("x11", "cover") if index == 1 else ("wayland", "foreground"))
    actions = (
        ["press", "release"]
        if index < _HOLD_SOURCE
        else ["press"]
        if index in (_HOLD_SOURCE, _HOLD_FINAL)
        else ["release"]
        if index in (_REMOVE_SOURCE, _REMOVE_FINAL)
        else []
    )
    expected_actions = actions if focused else []
    events = [record(value) for value in sequence(state.get("events"))]
    start, end = state.get("sequence_start"), state.get("sequence_end")
    sampled = state.get("sampled_ns")
    root = record(phase.get("root_phase"))
    boundary = record(phase.get("phase_boundary"))
    if (
        state.get("status") != "ready"
        or state.get("focused") is not focused
        or state.get("space_held")
        is not (focused and index in (_HOLD_SOURCE, _HOLD_FINAL))
        or type(start) is not int
        or _integer(start) < 0
        or type(end) is not int
        or _integer(end) != _integer(start) + len(events)
        or type(sampled) is not int
        or not (
            _integer(boundary.get("before_ns"))
            <= _integer(sampled)
            <= _integer(boundary.get("after_ns"))
        )
        or (
            index != _COMPLETE
            and _integer(sampled) < _integer(root.get("end_monotonic_ns"))
        )
        or [event.get("action") for event in events] != expected_actions
        or [event.get("index") for event in events]
        != list(range(_integer(start), _integer(end)))
        or any(
            event.get("kind") != "key"
            or event.get("key") != "SPACE"
            or event.get("repeat") is not False
            or event.get("focused") is not True
            or event.get("window_id") != state.get("window_id")
            or type(event.get("monotonic_ns")) is not int
            or not (
                _integer(root.get("begin_monotonic_ns"))
                <= _integer(event.get("monotonic_ns"))
                <= _integer(sampled)
            )
            for event in events
        )
    ):
        message = (
            "Native transport consumer focus, exact SPACE transitions or held "
            "state differs"
        )
        raise NativeError(message)


def _consumer_exit(value: object, identity: Mapping[str, object]) -> None:
    exit_row = record(value)
    begin, end = exit_row.get("begin_ns"), exit_row.get("end_ns")
    if (
        exit_row.get("pid") != identity.get("pid")
        or exit_row.get("start") != identity.get("start")
        or type(exit_row.get("returncode")) is not int
        or exit_row.get("returncode") != 0
        or exit_row.get("forced_kill") is not False
        or type(begin) is not int
        or type(end) is not int
        or not 0
        < _integer(begin)
        <= _integer(end)
        <= _integer(begin) + _CONSUMER_EXIT_NS
    ):
        message = (
            "Native transport normal consumer exit was not independently "
            "observed within its bound"
        )
        raise NativeError(message)


def _preparation(
    evidence: Mapping[str, object],
    expected: Mapping[str, object],
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    """Join independent owner identities before considering phase observations."""
    binding = record(evidence.get("binding"))
    observation, app = record(evidence.get("root")), record(evidence.get("consumers"))
    receipt = record(observation.get("receipt"))
    prepared = record(receipt.get("preparation"))
    legacy = _legacy(expected)
    observer_key = "worker" if legacy else "compositor"
    final, compositor = (
        record(prepared.get("final")),
        record(prepared.get(observer_key)),
    )
    shortcut = record(prepared.get("shortcut"))
    _input_identity(final)
    _input_identity(shortcut)
    source = record(final.get("source"))
    receiver, peer = record(app.get("receiver")), record(receipt.get("peer"))
    for process in (peer, compositor, final.get("creator"), shortcut.get("child")):
        _process_identity(process)
    if (
        type(receiver.get("pid")) is not int
        or _integer(receiver.get("pid")) <= 1
        or type(receiver.get("start")) is not int
        or _integer(receiver.get("start")) <= 0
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
        or len(context) != _CONTEXT_FIELDS
        or record(context[1]).get("menu") not in (_SPACE, [_SPACE])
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
        _legacy_observer(value, worker)
    readers = record(prepared.get("readers"))
    if not isinstance(expected.get("display"), str) or not expected.get("display"):
        message = "Legacy authenticated X11 display identity missing"
        raise NativeError(message)
    producer_observation = record(app.get("producer_observation"))
    if (
        set(readers) != {"shortcut", "final", "broker_final"}
        or any(type(fd) is not int or _integer(fd) < 0 for fd in readers.values())
        or len(set(readers.values())) != _RETAINED_READERS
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


def _legacy_observer(value: Mapping[str, object], worker: Mapping[str, object]) -> None:
    if (
        value.get("release") != "43.1"
        or value.get("backend") != "x11"
        or value.get("observer_kind") != "worker-xtest"
        or value.get("admission_observation") != "prepare-retained"
        or value.get("worker") != worker
        or value.get("native_subfacts") != _LEGACY_SUBFACTS
        or "compositor" in value
        or "log_lines" in value
    ):
        message = (
            "Legacy transport requires actual Worker facts and "
            "inapplicable native facts"
        )
        raise NativeError(message)


def _phase_identity(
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
        or not previous_end < _integer(begin) <= _integer(end)
        or type(boundary.get("before_ns")) is not int
        or type(boundary.get("after_ns")) is not int
        or not (
            _integer(boundary.get("before_ns"))
            <= _integer(begin)
            <= _integer(end)
            <= _integer(boundary.get("after_ns"))
        )
    ):
        message = (
            "Native transport phase order, clocks, final or independent root "
            "join differs"
        )
        raise NativeError(message)
    return _integer(end)


def _phase_removal(
    root: Mapping[str, object],
    prepared: Mapping[str, object],
    index: int,
    *,
    legacy: bool = False,
) -> None:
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
        if index == _REMOVE_SOURCE
        else {
            "creator": final.get("creator"),
            "sysname": source.get("sysname"),
            "node": source.get("node"),
            "devt": final.get("devt"),
            "node_identity": final.get("node_identity"),
            "publication": (
                f"/run/udev/data/c{os.major(_integer(final.get('devt')))}:"
                f"{os.minor(_integer(final.get('devt')))}"
            ),
        }
    )
    target["init_start"] = record(record(prepared.get("binding")).get("init")).get(
        "start_time_ticks"
    )
    _withdrawal(root, target, legacy=legacy)
    removal = record(root.get("removal"))
    if removal.get("input_fds_before") != prepared.get("admission") or removal.get(
        "input_fds_after"
    ) != ([] if index == _REMOVE_FINAL else prepared.get("admission")):
        message = "Native transport compositor retained or admitted a foreign input FD"
        raise NativeError(message)
    completed = removal.get("observation_completed_monotonic_ns")
    if legacy:
        _legacy_observer(root, record(prepared.get("worker")))
        if (
            removal.get("worker") != prepared.get("worker")
            or "log_lines" in removal
            or record(removal.get("reader_result")).get("descriptor")
            != record(prepared.get("readers")).get(
                "shortcut" if index == _REMOVE_SOURCE else "final"
            )
            or (
                index == _REMOVE_SOURCE
                and (
                    removal.get("app_wait_required") is not True
                    or removal.get("admission_observation") != "prepare-retained"
                )
            )
            or (
                index == _REMOVE_FINAL
                and (
                    removal.get("worker_reader_closed") is not True
                    or removal.get("broker_reader_closed") is not True
                )
            )
        ):
            message = "Legacy final reader closure or Worker identity differs"
            raise NativeError(message)
    if index == _REMOVE_FINAL and (
        type(completed) is not int
        or not _integer(removal.get("disappeared_monotonic_ns"))
        <= _integer(completed)
        <= _integer(root.get("end_monotonic_ns"))
        or _integer(completed) > _integer(root.get("begin_monotonic_ns")) + _REMOVAL_NS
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


def _consumer_continuity(
    state: Mapping[str, object],
    prior: Mapping[str, object] | None,
) -> None:
    if (prior is None and state.get("sequence_start") != 0) or (
        prior is not None
        and (
            any(
                state.get(key) != prior.get(key)
                for key in ("pid", "start", "window_id")
            )
            or state.get("sequence_start") != prior.get("sequence_end")
            or _integer(state.get("frames_submitted"))
            < _integer(prior.get("frames_submitted"))
        )
    ):
        message = "Native transport consumer changed identity, frame or event history"
        raise NativeError(message)


def _focus_stage(
    value: object,
    shape: tuple[str, bool, int],
    expected: Mapping[str, object],
    seen: dict[str, dict[str, object]],
    bounds: tuple[int, int],
) -> int:
    """Reduce actual pinned neutral snapshots within the original absolute limit."""
    stage = record(value)
    role, focused, budget = shape
    state = record(stage.get("snapshot"))
    _consumer_identity(state, expected, role)
    begin, end = _integer(stage.get("before_ns")), _integer(stage.get("after_ns"))
    sampled = _integer(state.get("sampled_ns"))
    if (
        stage.get("backend") != ("x11" if _legacy(expected) else role)
        or (_legacy(expected) and stage.get("role") != role)
        or stage.get("focused") is not focused
        or stage.get("status") != "passed"
        or type(state.get("schema")) is not int
        or state.get("schema") != 1
        or state.get("status") != "ready"
        or not 0 < bounds[0] <= begin <= sampled <= end <= bounds[1]
        or end - begin > budget
        or state.get("focused") is not focused
        or state.get("space_held") is not False
        or state.get("events") != []
        or type(state.get("sequence_start")) is not int
        or type(state.get("sequence_end")) is not int
        or state.get("sequence_start") != state.get("sequence_end")
    ):
        message = (
            "Native transport original focus timing, identity or neutral "
            "observation differs"
        )
        raise NativeError(message)
    _consumer_continuity(state, seen.get(role))
    seen[role] = state
    return end


def _phase_focus(
    consumer: Mapping[str, object],
    index: int,
    expected: Mapping[str, object],
    seen: dict[str, dict[str, object]],
    previous_end: int,
) -> None:
    stages = sequence(consumer.get("focus"))
    shapes = _FOCUS_STAGES[index] if index < len(_FOCUS_STAGES) else ()
    if _legacy(expected):
        foreground, cover = _roles(expected)
        shapes = (
            (
                ((foreground, True, 10_000_000_000),),
                ((cover, True, 10_000_000_000), (foreground, False, 3_000_000_000)),
                ((foreground, True, 5_000_000_000),),
            )[index]
            if index < len(_FOCUS_STAGES)
            else ()
        )
    if len(stages) != len(shapes):
        message = "Native transport original focus stages are incomplete or reordered"
        raise NativeError(message)
    upper = _integer(record(consumer.get("phase_boundary")).get("before_ns"))
    lower = max(1, previous_end)
    for value, shape in zip(stages, shapes, strict=True):
        lower = _focus_stage(value, shape, expected, seen, (lower, upper))


def _phase_consumers(
    consumer: Mapping[str, object],
    index: int,
    expected: Mapping[str, object],
    seen: dict[str, dict[str, object]],
) -> None:
    states = record(consumer.get("consumers"))
    foreground, cover = _roles(expected)
    if set(states) != ({foreground, cover} if index == 1 else {foreground}):
        message = "Native transport focus ownership is missing or duplicated"
        raise NativeError(message)
    for role, value in states.items():
        state = record(value)
        _consumer_identity(state, expected, role)
        _consumer_events(state, consumer, index, role)
        _consumer_continuity(state, seen.get(role))
        seen[role] = state
    if (
        _legacy(expected)
        and index == 1
        and (record(states[foreground]).get("pid") == record(states[cover]).get("pid"))
    ):
        message = "Legacy focus roles alias the same consumer process"
        raise NativeError(message)


def _legacy_phase(
    root: Mapping[str, object],
    consumer: Mapping[str, object],
    prepared: Mapping[str, object],
    index: int,
) -> None:
    """Require legacy withdrawal origin, helper identity and creator reap proof."""
    _legacy_observer(root, record(prepared.get("worker")))
    if index == _REMOVE_FINAL and root.get("release_origin") != (
        "kernel-evdev-release-before-disconnect"
        if _keys(record(root.get("events")).get("final"), _SPACE)
        else "consumer-observation-required"
    ):
        message = "Legacy final withdrawal claimed a native compositor release"
        raise NativeError(message)
    if index == _HOLD_FINAL:
        api = record(root.get("api"))
        helper = record(api.get("helper_source"))
        _input_identity(helper)
        _process_identity(helper.get("creator"))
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
    if index == _REMOVE_SOURCE:
        waited = record(consumer.get("source_wait"))
        child = record(record(prepared.get("shortcut")).get("child"))
        if (
            any(waited.get(key) != child.get(key) for key in ("pid", "start"))
            or waited.get("returncode") != -signal.SIGKILL
            or waited.get("forced_kill") is not False
        ):
            message = "Legacy source creator was not independently reaped"
            raise NativeError(message)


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
    started = _integer(timing["before_ns"])
    deadline = _integer(timing["deadline_ns"])
    released = timing["release_observed_ns"]
    stopped = _integer(timing["parent_stopped_ns"])
    states = record(consumer.get("consumers"))
    boundary = record(consumer.get("phase_boundary"))
    if (
        not set(states) <= set(registered)
        or deadline - started != _REMOVAL_NS
        or started != _integer(boundary.get("before_ns"))
        or not (
            started
            <= _integer(root.get("begin_monotonic_ns"))
            <= stopped
            <= _integer(boundary.get("after_ns"))
            <= deadline
        )
        or _integer(root.get("end_monotonic_ns")) > _integer(boundary.get("after_ns"))
        or (
            consumer.get("held_release") == "observed"
            and (
                set(states) != set(registered)
                or not _integer(root.get("end_monotonic_ns"))
                <= _integer(released)
                <= stopped
                or any(
                    not _integer(root.get("end_monotonic_ns"))
                    <= _integer(record(state).get("sampled_ns"))
                    <= _integer(released)
                    for state in states.values()
                )
            )
        )
        or (
            consumer.get("held_release") == "unobserved"
            and (
                released is not None
                or any(
                    not _integer(root.get("end_monotonic_ns"))
                    <= _integer(record(state).get("sampled_ns"))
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
        _consumer_identity(state, expected, role)
        _consumer_continuity(state, seen.get(role))
        events = [record(event) for event in sequence(state.get("events"))]
        foreground = role == _roles(expected)[0]
        actions = [event.get("action") for event in events]
        start, end = (
            _integer(state.get("sequence_start")),
            _integer(state.get("sequence_end")),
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
                or not _integer(root.get("begin_monotonic_ns"))
                <= _integer(event.get("monotonic_ns"))
                <= _integer(state.get("sampled_ns"))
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
        _consumer_exit(exit_row, identity)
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
        or not _integer(terminal.get("parent_stopped_ns"))
        <= _integer(begin)
        <= _integer(end)
        <= _integer(begin) + _CONSUMER_EXIT_NS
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
        or not 0 < _integer(stderr.get("retained_bytes")) <= _CONSUMER_STDERR_BYTES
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


def _validate_legacy_terminal(
    evidence: Mapping[str, object], expected: Mapping[str, object]
) -> list[dict[str, object]]:
    """Join six live phases and a real required-daemon fault, never continuation."""
    receipt, app, prepared = _preparation(evidence, expected)
    _legacy_required_hotkeys(evidence, expected, prepared)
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
        terminal = index == _REMOVE_FINAL
        phase_end = _phase_identity(
            root=root,
            consumer=consumer,
            prepared=prepared,
            previous_end=previous_end,
            terminal=terminal,
        )
        _legacy_phase(root=root, consumer=consumer, prepared=prepared, index=index)
        _phase_focus(consumer, index, consumer_expected, seen, previous_end)
        _root_phase(root, index)
        if terminal and consumer.get("held_release") == "unobserved":
            _legacy_partial_consumers(consumer, consumer_expected, seen)
        else:
            _phase_consumers(consumer, index, consumer_expected, seen)
        if index == _REMOVE_SOURCE:
            _phase_removal(root, prepared, index, legacy=True)
        previous_end = phase_end
    root, consumer = rows[-1], consumers[-1]
    _legacy_terminal_observation(consumer, record(consumers[-2].get("consumers")), root)
    removal = record(root.get("removal"))
    final = record(prepared.get("final"))
    source = record(final.get("source"))
    devt = _integer(final.get("devt"))
    _withdrawal(
        root,
        {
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
    cover = _roles(expected)[1]
    _consumer_exit(record(app.get("exits"))[cover], seen[cover])
    foreground = _roles(expected)[0]
    _legacy_terminal_consumer_exit(
        record(app.get("exits")).get(foreground),
        seen[foreground],
        record(consumer.get("terminal_observation")),
        expected.get("display"),
    )
    helper_cleanup = record(record(receipt.get("removals")).get("helper"))
    helper = record(record(rows[_HOLD_FINAL].get("api")).get("helper_source"))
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
    if _legacy(expected):
        return _validate_legacy_terminal(evidence, expected)
    receipt, app, prepared = _preparation(evidence, expected)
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
        phase_end = _phase_identity(root, consumer, prepared, previous_end)
        _phase_focus(consumer, index, consumer_expected, seen, previous_end)
        _root_phase(root, index)
        if index in (_REMOVE_SOURCE, _REMOVE_FINAL):
            _phase_removal(root, prepared, index)
        _phase_consumers(consumer, index, consumer_expected, seen)
        previous_end = phase_end
    exits = record(app.get("exits"))
    foreground, cover = _roles(expected)
    if set(exits) != {foreground, cover}:
        message = "Native transport consumer exit set incomplete"
        raise NativeError(message)
    for role, state in seen.items():
        _consumer_exit(exits[role], state)
    if (
        _integer(record(exits[cover]).get("end_ns"))
        > _integer(rows[_NATIVE_RETURN].get("begin_monotonic_ns"))
        or _integer(record(exits[cover]).get("end_ns"))
        > _integer(
            record(sequence(consumers[_NATIVE_RETURN].get("focus"))[0]).get("before_ns")
        )
        or _integer(record(exits[foreground]).get("end_ns"))
        > _integer(rows[_COMPLETE].get("begin_monotonic_ns"))
    ):
        message = (
            "Native transport returned focus or completed before its consumer "
            "was reaped"
        )
        raise NativeError(message)
    return [{"name": name, "status": "passed"} for name in TRANSPORT_CASES]


def validate_duckstation_provider(
    evidence: object,
    report: Mapping[str, object],
) -> None:
    """Require retained same-actor provider brackets in either stock release."""
    try:
        validate_provider_evidence(evidence, report)
    except ProviderError as error:
        raise NativeError(str(error)) from error
