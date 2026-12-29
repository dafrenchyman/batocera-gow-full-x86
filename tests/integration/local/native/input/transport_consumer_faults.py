"""Transport consumer faults."""

from batocera_gow.common.records import record, sequence
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    transport_integer,
)


def damage_transport_render(
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Damage frame facts without replacing the actual public reducer."""
    faults: dict[str, dict[str, object]] = {
        "render-error": {"readback_gl_error": 1280},
        "frame-zero": {"frames_submitted": 0},
        "frame-bool": {"frames_submitted": True},
        "frame-history": {"frames_submitted": 15},
        "readback": {"readback_rgba": [30, 179, 51, 0]},
        "color": {"color_rgba": [179, 26, 153, 255]},
        "color-float": {"color_rgba": [26.0, 179, 51, 255]},
        "geometry": {"window_dimensions": [2, 1]},
        "drawable": {"drawable_dimensions": [2, 1]},
        "geometry-bool": {"window_dimensions": [True, 1]},
        "producer-bool": {"producer": {"width": True, "height": 720, "refresh": 60}},
        "software": {
            "gl": {
                "vendor": "fixture vendor",
                "renderer": "Google SwiftShader",
                "version": "4.6 fixture",
            }
        },
    }
    patch = faults.get(fault)
    if patch is None:
        return
    index = 1 if fault == "frame-history" else 0
    states = record(app_rows[index]["consumers"])
    state = record(states["wayland"])
    state.update(patch)
    states["wayland"] = state
    app_rows[index]["consumers"] = states


def damage_transport_consumer(
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Damage actual-snapshot fields while leaving independent root facts intact."""
    if fault not in (
        "repeat",
        "stuck",
        "leak",
        "bad-gpu",
        "bad-uid",
        "replay-sequence",
    ):
        return
    index = 1 if fault == "leak" else 0
    states = record(app_rows[index]["consumers"])
    state = record(states["wayland"])
    if fault == "stuck":
        state["space_held"] = True
    elif fault == "leak":
        state["focused"] = True
    elif fault == "bad-gpu":
        state["gpu"] = dict(record(state["gpu"]), opened=[])
    elif fault == "bad-uid":
        state["credentials"] = dict(record(state["credentials"]), uid=[0, 0, 0])
    elif fault == "replay-sequence":
        state["sequence_start"], state["sequence_end"] = 1, 3
        state["events"] = [
            dict(record(event), index=offset + 1)
            for offset, event in enumerate(sequence(state["events"]))
        ]
    else:
        events = [record(value) for value in sequence(state["events"])]
        events[0]["repeat"] = True
        state["events"] = events
    states["wayland"] = state
    app_rows[index]["consumers"] = states


def damage_transport_focus(
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Keep raw focus timing, process and event faults independent from root proof."""
    locations = {
        "late-focus-acquire": (0, 0),
        "late-focus-loss": (1, 1),
        "late-focus-return": (2, 0),
    }
    if fault in locations:
        phase, offset = locations[fault]
        stages = sequence(app_rows[phase]["focus"])
        stage = record(stages[offset])
        stage["before_ns"] = transport_integer(stage["before_ns"]) - 1
        stages[offset] = stage
        app_rows[phase]["focus"] = stages
        return
    if fault == "missing-focus":
        app_rows[1]["focus"] = sequence(app_rows[1]["focus"])[:1]
        return
    if fault == "reordered-focus":
        app_rows[1]["focus"] = list(reversed(sequence(app_rows[1]["focus"])))
        return
    if fault not in (
        "stale-focus",
        "wrong-focus",
        "wrong-focus-window",
        "focus-repeat",
        "unready-focus",
        "wrong-focus-schema",
    ):
        return
    stages = sequence(app_rows[0]["focus"])
    stage = record(stages[0])
    snapshot = record(stage["snapshot"])
    if fault == "stale-focus":
        snapshot["sampled_ns"] = transport_integer(stage["before_ns"]) - 1
    elif fault == "wrong-focus":
        snapshot["focused"] = False
    elif fault == "wrong-focus-window":
        snapshot["window_id"] = 999
    elif fault == "unready-focus":
        snapshot["status"] = "failed"
    elif fault == "wrong-focus-schema":
        snapshot["schema"] = True
    else:
        initial = record(record(app_rows[0]["consumers"])["wayland"])
        snapshot["events"] = [dict(record(sequence(initial["events"])[0]), repeat=True)]
    stage["snapshot"] = snapshot
    stages[0] = stage
    app_rows[0]["focus"] = stages
