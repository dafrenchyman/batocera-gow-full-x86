"""Observed legacy required-daemon fault and pre-stop release."""

import signal
import time
from types import FrameType
from typing import TYPE_CHECKING

from . import control
from .control import integer
from .evidence import object_record, object_rows, require

if TYPE_CHECKING:
    from .consumer_scenario_contract import ConsumerScenarioOwner


def observe_legacy_terminal_release(  # noqa: PLR0913 - borrowed scenario plus independently retained release and shutdown operands.
    self: "ConsumerScenarioOwner",
    *,
    row: dict[str, object],
    root: dict[str, object],
    foreground: str,
    deadline: int,
    timing: dict[str, object],
) -> int | None:
    """Observe release only while the application has not received SIGTERM."""
    while timing["parent_stopped_ns"] is None:
        snapshots: dict[str, dict[str, object]] = {}
        row["consumers"] = snapshots
        for role, consumer in self.consumers.items():
            if timing["parent_stopped_ns"] is not None:
                return None
            remaining = deadline - time.monotonic_ns()
            require(remaining > 0, "Legacy terminal release deadline expired")
            try:
                state = consumer.snapshot(
                    timeout=min(1.0, remaining / 1_000_000_000),
                    deadline_ns=deadline,
                )
            except (OSError, RuntimeError):
                if timing["parent_stopped_ns"] is not None:
                    return None
                raise
            # A reply received after shutdown cannot establish pre-stop
            # delivery, even if the child's event timestamp is earlier.
            if timing["parent_stopped_ns"] is not None:
                return None
            snapshots[role] = state
            observed = time.monotonic_ns()
            require(
                observed <= deadline,
                "Legacy terminal release exceeded original absolute deadline",
            )
            require(
                integer(root["end_monotonic_ns"])
                <= integer(state["sampled_ns"])
                <= observed,
                "Legacy terminal sample lies outside its root phase",
            )
        if all(
            [event["action"] for event in object_rows(state["events"])]
            == (["release"] if role == foreground else [])
            and state["space_held"] is False
            and state["focused"] is (role == foreground)
            and all(
                event["repeat"] is False
                and event["focused"] is True
                and integer(root["begin_monotonic_ns"])
                <= integer(event["monotonic_ns"])
                <= integer(state["sampled_ns"])
                for event in object_rows(state["events"])
            )
            for role, state in snapshots.items()
        ):
            observed = time.monotonic_ns()
            if timing["parent_stopped_ns"] is not None:
                return None
            require(
                observed <= deadline,
                "Legacy terminal release exceeded original absolute deadline",
            )
            return observed
        remaining = deadline - time.monotonic_ns()
        require(remaining > 0, "Legacy terminal release deadline expired")
        time.sleep(min(0.025, remaining / 1_000_000_000))
    return None


def legacy_terminal_request(
    self: "ConsumerScenarioOwner", row: dict[str, object], timing: dict[str, object]
) -> dict[str, object] | None:
    """Retain a reply or its loss; only the HOST can qualify independent death."""
    try:
        response = control.request(
            {"command": "transport-diagnostic", "operation": "remove-final"}
        )
    except (OSError, RuntimeError, ValueError) as error:
        if timing["parent_stopped_ns"] is None:
            raise
        row["root_reply_error"] = str(error)
        return None
    root = object_record(response.get("record"))
    row["root_phase"] = root
    prepared = object_record(self.consumer_result["prepare"])
    final = object_record(prepared["final"])
    creator = object_record(final["creator"])
    removal = object_record(root.get("removal"))
    require(
        response.get("status") == "terminal-fault"
        and root.get("name") == "remove-final"
        and root.get("status") == "terminal-fault"
        and root.get("final") == final
        and root.get("worker") == prepared["worker"]
        and integer(creator["pid"]) > 0
        and integer(creator["start"]) > 0
        and removal.get("creator") == creator
        and removal.get("signal") == signal.SIGKILL
        and removal.get("lifecycle") == "required-daemon-terminal-fault",
        "Legacy required-daemon fault was not acknowledged",
    )
    return root


def legacy_terminal_phase(self: "ConsumerScenarioOwner") -> None:
    """Fault the real required daemon; retain release only if actually seen."""
    started = time.monotonic_ns()
    deadline = started + 2_000_000_000
    observation: dict[str, object] = {
        "before_ns": started,
        "deadline_ns": deadline,
        "release_observed_ns": None,
        "parent_stopped_ns": None,
    }
    row: dict[str, object] = {
        "name": "remove-final",
        "status": "failed",
        "lifecycle": "required-daemon-terminal-fault",
        "held_release": "unobserved",
        "consumers": {},
        "terminal_observation": observation,
        "focus": [],
        "phase_boundary": {"before_ns": started},
    }
    self.consumer_cases.append(row)
    # Even interruption during the request must not send an abort/complete
    # to a session whose required process has deliberately been destroyed.
    self.diagnostic_finished = True
    stopped: int | None = None
    previous_handler = signal.getsignal(signal.SIGTERM)

    def parent_stopped(_signum: int, _frame: FrameType | None) -> None:
        nonlocal stopped
        if stopped is None:
            stopped = time.monotonic_ns()
            observation["parent_stopped_ns"] = stopped

    signal.signal(signal.SIGTERM, parent_stopped)
    try:
        root = self.legacy_terminal_request(row, observation)
        foreground, _cover = self.consumer_roles()
        require(
            foreground in self.consumers,
            "Legacy terminal foreground consumer is not registered",
        )
        require(
            time.monotonic_ns() <= deadline,
            "Legacy terminal request exceeded original absolute deadline",
        )
        if root is not None:
            require(
                started
                <= integer(root["begin_monotonic_ns"])
                <= integer(root["end_monotonic_ns"])
                <= time.monotonic_ns(),
                "Legacy terminal root phase is outside consumer observation",
            )
            released = self.observe_legacy_terminal_release(
                row=row,
                root=root,
                foreground=foreground,
                deadline=deadline,
                timing=observation,
            )
            if released is not None and (stopped is None or released <= stopped):
                observation["release_observed_ns"] = released
                row["held_release"] = "observed"
        while stopped is None:
            remaining = deadline - time.monotonic_ns()
            require(remaining > 0, "Legacy terminal parent-stop deadline expired")
            time.sleep(min(0.025, remaining / 1_000_000_000))
        require(
            started <= stopped <= deadline,
            "Legacy terminal parent stop exceeded original absolute deadline",
        )
        row["status"] = "terminal-fault"
        self.consumer_result["status"] = "terminal-fault"
    finally:
        signal.signal(signal.SIGTERM, previous_handler)
        row["phase_boundary"] = {
            **object_record(row["phase_boundary"]),
            "after_ns": time.monotonic_ns(),
        }
