"""Validate retained SDL identity, frames, focus and event continuity."""

from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.validation.transport_contracts import (
    CHANNEL_MAX,
    COMPLETE,
    CONSUMER_EXIT_NS,
    FOCUS_STAGES,
    FRAME_COLORS,
    HOLD_FINAL,
    HOLD_SOURCE,
    REMOVE_FINAL,
    REMOVE_SOURCE,
    RGB_CHANNELS,
    RGB_TOLERANCE,
    RGBA_CHANNELS,
    integer,
    legacy_transport,
    transport_roles,
    validate_process_identity,
)


def _consumer_frame(state: Mapping[str, object], role: str) -> None:
    """Require the original one-readback proof and actual submitted frame count."""
    pixel = sequence(state.get("readback_rgba"))
    color = FRAME_COLORS[{"foreground": "wayland", "cover": "x11"}.get(role, role)]
    observed_color = sequence(state.get("color_rgba"))
    if (
        observed_color != color
        or any(type(value) is not int for value in observed_color)
        or type(state.get("readback_gl_error")) is not int
        or state.get("readback_gl_error") != 0
        or type(state.get("frames_submitted")) is not int
        or integer(state.get("frames_submitted")) <= 0
        or len(pixel) != RGBA_CHANNELS
        or any(
            type(value) is not int or not 0 <= integer(value) <= CHANNEL_MAX
            for value in pixel
        )
        or any(
            abs(integer(pixel[index]) - color[index]) > RGB_TOLERANCE
            for index in range(RGB_CHANNELS)
        )
    ):
        message = (
            "Native transport actual frame, GL error or original center-pixel "
            "readback differs"
        )
        raise NativeError(message)


def validate_consumer_identity(
    state: Mapping[str, object],
    expected: Mapping[str, object],
    role: str,
) -> None:
    """Bind SDL identity and actual hardware geometry to the receiver."""
    credentials = record(state.get("credentials"))
    process, identity = record(state.get("process")), record(state.get("identity"))
    validate_process_identity(identity)
    _consumer_frame(state, role)
    producer = record(state.get("producer"))
    gpu, gl = record(state.get("gpu")), record(state.get("gl"))
    dimensions = [
        record(expected.get("producer")).get(key) for key in ("width", "height")
    ]
    if (
        type(state.get("pid")) is not int
        or integer(state.get("pid")) <= 1
        or type(state.get("start")) is not int
        or integer(state.get("start")) <= 0
        or type(state.get("window_id")) is not int
        or integer(state.get("window_id")) <= 0
        or state.get("backend_actual")
        != ("x11" if legacy_transport(expected) else role)
        or (
            legacy_transport(expected)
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
        or integer(gpu.get("devt")) <= 0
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
        if index < HOLD_SOURCE
        else ["press"]
        if index in (HOLD_SOURCE, HOLD_FINAL)
        else ["release"]
        if index in (REMOVE_SOURCE, REMOVE_FINAL)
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
        is not (focused and index in (HOLD_SOURCE, HOLD_FINAL))
        or type(start) is not int
        or integer(start) < 0
        or type(end) is not int
        or integer(end) != integer(start) + len(events)
        or type(sampled) is not int
        or not (
            integer(boundary.get("before_ns"))
            <= integer(sampled)
            <= integer(boundary.get("after_ns"))
        )
        or (
            index != COMPLETE
            and integer(sampled) < integer(root.get("end_monotonic_ns"))
        )
        or [event.get("action") for event in events] != expected_actions
        or [event.get("index") for event in events]
        != list(range(integer(start), integer(end)))
        or any(
            event.get("kind") != "key"
            or event.get("key") != "SPACE"
            or event.get("repeat") is not False
            or event.get("focused") is not True
            or event.get("window_id") != state.get("window_id")
            or type(event.get("monotonic_ns")) is not int
            or not (
                integer(root.get("begin_monotonic_ns"))
                <= integer(event.get("monotonic_ns"))
                <= integer(sampled)
            )
            for event in events
        )
    ):
        message = (
            "Native transport consumer focus, exact SPACE transitions or held "
            "state differs"
        )
        raise NativeError(message)


def validate_consumer_exit(value: object, identity: Mapping[str, object]) -> None:
    """Require independently observed normal exit within the original bound."""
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
        or not 0 < integer(begin) <= integer(end) <= integer(begin) + CONSUMER_EXIT_NS
    ):
        message = (
            "Native transport normal consumer exit was not independently "
            "observed within its bound"
        )
        raise NativeError(message)


def validate_consumer_continuity(
    state: Mapping[str, object],
    prior: Mapping[str, object] | None,
) -> None:
    """Require unchanged process/window identity and monotonic event history."""
    if (prior is None and state.get("sequence_start") != 0) or (
        prior is not None
        and (
            any(
                state.get(key) != prior.get(key)
                for key in ("pid", "start", "window_id")
            )
            or state.get("sequence_start") != prior.get("sequence_end")
            or integer(state.get("frames_submitted"))
            < integer(prior.get("frames_submitted"))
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
    validate_consumer_identity(state=state, expected=expected, role=role)
    begin, end = integer(stage.get("before_ns")), integer(stage.get("after_ns"))
    sampled = integer(state.get("sampled_ns"))
    if (
        stage.get("backend") != ("x11" if legacy_transport(expected) else role)
        or (legacy_transport(expected) and stage.get("role") != role)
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
    validate_consumer_continuity(state, seen.get(role))
    seen[role] = state
    return end


def validate_phase_focus(
    consumer: Mapping[str, object],
    index: int,
    expected: Mapping[str, object],
    seen: dict[str, dict[str, object]],
    previous_end: int,
) -> None:
    """Require the original ordered focus stages and acquisition deadlines."""
    stages = sequence(consumer.get("focus"))
    shapes = FOCUS_STAGES[index] if index < len(FOCUS_STAGES) else ()
    if legacy_transport(expected):
        foreground, cover = transport_roles(expected)
        shapes = (
            (
                ((foreground, True, 10_000_000_000),),
                ((cover, True, 10_000_000_000), (foreground, False, 3_000_000_000)),
                ((foreground, True, 5_000_000_000),),
            )[index]
            if index < len(FOCUS_STAGES)
            else ()
        )
    if len(stages) != len(shapes):
        message = "Native transport original focus stages are incomplete or reordered"
        raise NativeError(message)
    upper = integer(record(consumer.get("phase_boundary")).get("before_ns"))
    lower = max(1, previous_end)
    for value, shape in zip(stages, shapes, strict=True):
        lower = _focus_stage(
            value=value,
            shape=shape,
            expected=expected,
            seen=seen,
            bounds=(lower, upper),
        )


def validate_phase_consumers(
    consumer: Mapping[str, object],
    index: int,
    expected: Mapping[str, object],
    seen: dict[str, dict[str, object]],
) -> None:
    """Require exact independent consumer roles and phase event ownership."""
    states = record(consumer.get("consumers"))
    foreground, cover = transport_roles(expected)
    if set(states) != ({foreground, cover} if index == 1 else {foreground}):
        message = "Native transport focus ownership is missing or duplicated"
        raise NativeError(message)
    for role, value in states.items():
        state = record(value)
        validate_consumer_identity(state=state, expected=expected, role=role)
        _consumer_events(state=state, phase=consumer, index=index, role=role)
        validate_consumer_continuity(state, seen.get(role))
        seen[role] = state
    if (
        legacy_transport(expected)
        and index == 1
        and (record(states[foreground]).get("pid") == record(states[cover]).get("pid"))
    ):
        message = "Legacy focus roles alias the same consumer process"
        raise NativeError(message)
