"""Exact per-phase root and SDL evidence comparison."""

import time
from typing import TYPE_CHECKING

from . import control
from .control import integer
from .evidence import object_record, object_rows, require
from .polling import wait_for

if TYPE_CHECKING:
    from .consumer_scenario_contract import ConsumerScenarioOwner


def consumer_phase(self: "ConsumerScenarioOwner", name: str) -> None:
    """Compare exact event deltas and SDL held/focus state around root action."""
    row: dict[str, object] = {"name": name, "status": "failed", "focus": []}
    self.consumer_cases.append(row)
    self.prepare_consumer_focus(name, row)
    before = time.monotonic_ns()
    row["phase_boundary"] = {"before_ns": before}
    foreground, cover = self.consumer_roles()
    focused = cover if name == "normal-x11-active" else foreground
    initial = {key: consumer.checkpoint() for key, consumer in self.consumers.items()}
    row["consumers"] = initial
    require(
        all(not value["events"] for value in initial.values()),
        "Unconsumed events before diagnostic phase",
    )
    if name == "complete":
        require(
            all(value["space_held"] is False for value in initial.values()),
            "SDL held state at completion",
        )
        self.stop_consumer(foreground)
    response = control.request({"command": "transport-diagnostic", "operation": name})
    root = object_record(response.get("record"))
    row["root_phase"] = root
    require(
        root.get("name") == name
        and root.get("status") == "passed"
        and integer(root.get("begin_monotonic_ns")) >= before,
        "Root diagnostic phase failed or mismatched",
    )
    prepared = object_record(self.consumer_result.get("prepare"))
    self.wait_removed_legacy_source(name=name, row=row, prepared=prepared)
    require(
        root.get("final") == prepared.get("final")
        and root.get("compositor") == prepared.get("compositor")
        and root.get("worker") == prepared.get("worker")
        and root.get("admission") == prepared.get("admission"),
        "Root phase changed SAME final/compositor/admission identity",
    )
    events = object_record(root.get("events"))
    normal = name.startswith("normal-")
    shortcut_expected = [
        [1, 139, value]
        for value in ((1, 0) if normal else (1,) if name == "hold-source" else ())
    ]
    final_expected = [
        [1, 57, value]
        for value in (
            (1, 0)
            if normal
            else (1,)
            if name in ("hold-source", "hold-final")
            else (0,)
            if name == "remove-source"
            else ()
        )
    ]
    require(
        (
            events.get("shortcut") in ([], [[1, 139, 0]])
            if name == "remove-source"
            else events.get("shortcut") == shortcut_expected
        )
        and (
            events.get("final") in ([], [[1, 57, 0]])
            if name == "remove-final"
            else events.get("final") == final_expected
        )
        and root.get("active_keys")
        == {
            "shortcut": [139] if name == "hold-source" else [],
            "final": [57] if name in ("hold-source", "hold-final") else [],
        }
        and root.get("device_removed")
        == {
            "shortcut": name
            in ("remove-source", "hold-final", "remove-final", "complete"),
            "final": name in ("remove-final", "complete"),
        },
        "Root kernel events, held state or removal differ from the diagnostic",
    )
    expected = (
        ["press", "release"]
        if name.startswith("normal-")
        else ["press"]
        if name in ("hold-source", "hold-final")
        else ["release"]
        if name in ("remove-source", "remove-final")
        else []
    )
    held = name in ("hold-source", "hold-final")
    snapshots: dict[str, dict[str, object]] = initial if name == "complete" else {}
    if name != "complete":

        def observed() -> bool:
            snapshots.update(
                {key: consumer.snapshot() for key, consumer in self.consumers.items()}
            )
            row["consumers"] = dict(snapshots)
            return all(
                len(object_rows(state["events"]))
                >= (len(expected) if key == focused else 0)
                and state["space_held"] is (held if key == focused else False)
                for key, state in snapshots.items()
            )

        wait_for("SDL diagnostic consumer events and held state", observed, 2)
        # Preserve a quiet interval inside the original consumer deadline.
        time.sleep(0.08)
        snapshots = {
            key: consumer.checkpoint() for key, consumer in self.consumers.items()
        }
    row["consumers"] = snapshots
    for backend, state in snapshots.items():
        consumer_events = object_rows(state["events"])
        require(
            [event["action"] for event in consumer_events]
            == (expected if backend == focused else [])
            and all(
                event["repeat"] is False and event["focused"] is True
                for event in consumer_events
            )
            and all(
                integer(root["begin_monotonic_ns"])
                <= integer(event["monotonic_ns"])
                <= integer(state["sampled_ns"])
                for event in consumer_events
            )
            and state["focused"] is (backend == focused)
            and state["space_held"] is (held if backend == focused else False),
            "SDL exact-once/focus/nonrepeat/held-state assertion failed",
        )
    after = time.monotonic_ns()
    require(
        integer(root.get("end_monotonic_ns")) <= after,
        "Root phase boundary is outside consumer observation",
    )
    row["phase_boundary"] = {"before_ns": before, "after_ns": after}
    row["status"] = "passed"
    if name == "complete":
        self.diagnostic_finished = True
        self.result["status"] = "passed"
