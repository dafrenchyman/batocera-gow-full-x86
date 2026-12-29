"""Original bounded SDL focus acquisition stages."""

import subprocess
import time
from typing import TYPE_CHECKING

from .control import integer
from .evidence import ProbeError, require

if TYPE_CHECKING:
    from .consumer_scenario_contract import ConsumerScenarioOwner


def wait_focus(  # noqa: PLR0913 - borrowed scenario plus the original focus and absolute-budget operands.
    self: "ConsumerScenarioOwner",
    row: dict[str, object],
    backend: str,
    *,
    focused: bool,
    budget_ns: int,
    before_ns: int | None = None,
) -> None:
    """Retain raw neutral focus observations inside one original absolute budget."""
    consumer = self.consumers[backend]
    started = time.monotonic_ns() if before_ns is None else before_ns
    deadline = started + budget_ns
    stage: dict[str, object] = {
        "backend": backend,
        "focused": focused,
        "status": "failed",
        "before_ns": started,
        "snapshot": None,
    }
    if self.consumer_backend == "x11":
        stage["role"] = backend
        stage["backend"] = "x11"
    stages = row["focus"]
    if not isinstance(stages, list):
        message = "SDL focus stage list missing"
        raise ProbeError(message)
    stages.append(stage)
    try:
        while True:
            remaining = deadline - time.monotonic_ns()
            require(remaining > 0, "SDL focus original absolute deadline expired")
            try:
                state = consumer.snapshot(timeout=min(5.0, remaining / 1_000_000_000))
            except TimeoutError:
                # Continue the same pending read. Never resend or restart
                # acquisition.
                if consumer.pending_snapshot_ns is None:
                    raise
                continue
            stage["snapshot"] = state
            observed = time.monotonic_ns()
            require(
                observed <= deadline,
                "SDL focus observation exceeded original absolute deadline",
            )
            require(
                started <= integer(state.get("sampled_ns")) <= observed,
                "SDL focus sample lies outside its stage",
            )
            require(
                state["space_held"] is False
                and not state["events"]
                and state["sequence_start"] == state["sequence_end"] == consumer.offset,
                "SDL focus wait observed held SPACE or unconsumed key events",
            )
            if state["focused"] is focused:
                stage["after_ns"] = time.monotonic_ns()
                require(
                    integer(stage["after_ns"]) <= deadline,
                    "SDL focus completion exceeded original absolute deadline",
                )
                stage["status"] = "passed"
                return
            remaining = deadline - time.monotonic_ns()
            if remaining > 0:
                time.sleep(min(0.02, remaining / 1_000_000_000))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        stage["error"] = str(error)
        raise
    finally:
        if stage["status"] != "passed":
            stage["after_ns"] = time.monotonic_ns()
            stage["snapshot"] = consumer.latest


def prepare_consumer_focus(
    self: "ConsumerScenarioOwner", name: str, row: dict[str, object]
) -> None:
    """Acquire initial and switched focus within the original stage budgets."""
    foreground, cover = self.consumer_roles()
    if name == "normal-native-initial":
        child = self.new_consumer(foreground)
        self.consumers[foreground] = child
        self.wait_focus(
            row=row,
            backend=foreground,
            focused=True,
            budget_ns=10_000_000_000,
            before_ns=child.launched_ns,
        )
    elif name == "normal-x11-active":
        child = self.new_consumer(cover)
        self.consumers[cover] = child
        self.wait_focus(
            row=row,
            backend=cover,
            focused=True,
            budget_ns=10_000_000_000,
            before_ns=child.launched_ns,
        )
        self.wait_focus(
            row=row, backend=foreground, focused=False, budget_ns=3_000_000_000
        )
    elif name == "normal-native-return":
        self.stop_consumer(cover)
        self.wait_focus(
            row=row, backend=foreground, focused=True, budget_ns=5_000_000_000
        )
