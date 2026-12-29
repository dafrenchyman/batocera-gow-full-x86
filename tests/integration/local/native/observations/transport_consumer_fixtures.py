"""Transport consumer fixtures."""

import copy
import os

from batocera_gow.common.records import record, sequence
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    transport_integer,
    transport_pin,
)


def transport_consumer_snapshot(
    role: str,
    index: int,
    root: dict[str, object],
    start: int,
) -> dict[str, object]:
    """Keep focused events and independently modeled held/focus observations apart."""
    focused = role == ("x11" if index == 1 else "wayland")
    actions = (
        (
            ["press", "release"]
            if index < 3
            else ["press"]
            if index in (3, 5)
            else ["release"]
            if index in (4, 6)
            else []
        )
        if focused
        else []
    )
    pid, began, window = (40, 4000, 701) if role == "wayland" else (41, 4100, 702)
    root_begin = transport_integer(root["begin_monotonic_ns"])
    sampled = (
        root_begin - 50
        if index == 7
        else transport_integer(root["end_monotonic_ns"]) + 10_000_000
    )
    identity = transport_pin(pid, began, parent=22)
    return {
        "schema": 1,
        "status": "ready",
        "pid": pid,
        "start": began,
        "backend_actual": role,
        "window_id": window,
        "focused": focused,
        "space_held": focused and index in (3, 5),
        "sampled_ns": sampled,
        "credentials": {"uid": [1000] * 3, "gid": [1000] * 3, "groups": [1000]},
        "process": {
            "pid": pid,
            "start": began,
            "parent": 22,
            "ancestor": 22,
            "uid": 1000,
            "gid": 1000,
            "groups": [1000],
            "capability_free": True,
            "no_new_privileges": True,
        },
        "identity": identity,
        "producer": {"width": 1280, "height": 720, "refresh": 60},
        "window_dimensions": [1280, 720],
        "drawable_dimensions": [1280, 720],
        "color_rgba": [26, 179, 51, 255] if role == "wayland" else [179, 26, 153, 255],
        "readback_rgba": [29, 176, 51, 0] if role == "wayland" else [182, 23, 153, 0],
        "readback_gl_error": 0,
        "frames_submitted": (index + 1) * 10,
        "gl": {
            "vendor": "fixture GPU vendor",
            "renderer": "fixture hardware renderer",
            "version": "4.6 fixture",
        },
        "gpu": {
            "render": "/dev/dri/renderD128",
            "devt": os.makedev(226, 128),
            "opened": [os.makedev(226, 128)],
        },
        "events": [
            {
                "kind": "key",
                "key": "SPACE",
                "window_id": window,
                "action": action,
                "repeat": False,
                "focused": True,
                "index": start + offset,
                "monotonic_ns": root_begin + 1_000_000 + offset,
            }
            for offset, action in enumerate(actions)
        ],
        "sequence_start": start,
        "sequence_end": start + len(actions),
    }


def transport_focus_fixture(
    index: int,
    root: dict[str, object],
    snapshots: dict[str, object],
) -> list[dict[str, object]]:
    """Exercise the exact original ten/three/five-second limits, not a looser flag."""
    shapes = (
        [("wayland", True, 10_000_000_000)]
        if index == 0
        else [("x11", True, 10_000_000_000), ("wayland", False, 3_000_000_000)]
        if index == 1
        else [("wayland", True, 5_000_000_000)]
        if index == 2
        else []
    )
    stages: list[dict[str, object]] = []
    for offset, (role, focused, budget) in enumerate(shapes):
        end = transport_integer(root["begin_monotonic_ns"]) - (
            4_000_000_000 if index == 1 and offset == 0 else 220
        )
        snapshot = copy.deepcopy(record(snapshots[role]))
        snapshot.update(
            focused=focused,
            space_held=False,
            events=[],
            sequence_end=snapshot["sequence_start"],
            sampled_ns=end - 40,
        )
        stages.append(
            {
                "backend": role,
                "focused": focused,
                "status": "passed",
                "before_ns": end - budget,
                "after_ns": end,
                "snapshot": snapshot,
            }
        )
    return stages


def transport_consumers_fixture(root: dict[str, object]) -> dict[str, object]:
    """Model complete native/X11/native focus returns and zero child reaping."""
    rows: list[dict[str, object]] = []
    sequences = {"wayland": 0, "x11": 0}
    for index, value in enumerate(sequence(root["cases"])):
        phase = record(value)
        snapshots: dict[str, object] = {}
        for role in ("wayland", "x11") if index == 1 else ("wayland",):
            snapshot = transport_consumer_snapshot(role, index, phase, sequences[role])
            snapshots[role] = snapshot
            sequences[role] = transport_integer(snapshot["sequence_end"])
        rows.append(
            {
                "name": phase["name"],
                "status": "passed",
                "root_phase": copy.deepcopy(phase),
                "consumers": snapshots,
                "focus": transport_focus_fixture(index, phase, snapshots),
                "phase_boundary": {
                    "before_ns": transport_integer(phase["begin_monotonic_ns"]) - 100,
                    "after_ns": transport_integer(phase["end_monotonic_ns"])
                    + 20_000_000,
                },
            }
        )
    x11_return = transport_integer(record(rows[2]["root_phase"])["begin_monotonic_ns"])
    completion = transport_integer(record(rows[7]["root_phase"])["begin_monotonic_ns"])
    return {
        "schema": 1,
        "status": "passed",
        "binding": root["binding"],
        "prepare": copy.deepcopy(root["preparation"]),
        "receiver": {
            "pid": 22,
            "start": 2200,
            "parent": 24,
            "ancestor": 24,
            "uid": 1000,
            "gid": 1000,
            "groups": [1000],
            "capability_free": True,
            "no_new_privileges": True,
        },
        "cases": rows,
        "not_run_cases": [],
        "errors": [],
        "cleanup": {"status": "passed"},
        "exits": {
            "x11": {
                "pid": 41,
                "start": 4100,
                "returncode": 0,
                "forced_kill": False,
                "begin_ns": x11_return - 6_001_000_000,
                "end_ns": x11_return - 6_000_000_000,
            },
            "wayland": {
                "pid": 40,
                "start": 4000,
                "returncode": 0,
                "forced_kill": False,
                "begin_ns": completion - 40,
                "end_ns": completion - 30,
            },
        },
    }
