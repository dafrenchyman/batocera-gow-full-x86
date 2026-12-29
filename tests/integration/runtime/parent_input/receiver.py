"""Observe only the real parent consumer and its bounded input snapshots."""

import json
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest


def object_record(raw: object) -> dict[str, object]:
    """Require a real JSON object at the consumer observation boundary."""
    assert isinstance(raw, dict)
    assert all(isinstance(key, str) for key in raw)
    return {str(key): value for key, value in raw.items()}


def events(state: dict[str, object], kind: int) -> list[dict[str, object]]:
    """Select receiver events without reconstructing them from requests."""
    raw = state.get("events", [])
    assert isinstance(raw, list)
    return [object_record(item) for item in raw if object_record(item)["type"] == kind]


@dataclass
class Receiver:
    """Borrow the real producer and observe only this owned consumer."""

    root: Path
    parent: subprocess.Popen[str]
    backend: str
    image: str = ""
    display: str = ""
    consumer: subprocess.Popen[str] | None = None

    def send(self, command: str) -> None:
        """Submit a native compositor command, not a final-device event."""
        assert self.parent.stdin is not None
        self.parent.stdin.write(command + "\n")
        self.parent.stdin.flush()

    def snapshot(self) -> dict[str, object]:
        """Read an atomically published snapshot of actual application input."""
        path = self.root / "receiver.json"
        if not path.exists():
            return {}
        return object_record(json.loads(path.read_text(encoding="utf-8")))

    def observed(
        self, predicate: Callable[[dict[str, object]], bool], *, seconds: float = 8
    ) -> dict[str, object]:
        """Bound a real outcome; missing observations fail instead of skipping."""
        deadline = time.monotonic() + seconds
        state: dict[str, object] = {}
        while time.monotonic() < deadline:
            if self.consumer is not None and self.consumer.poll() is not None:
                pytest.fail(f"actual consumer exited with {self.consumer.returncode}")
            state = self.snapshot()
            if predicate(state):
                return state
            time.sleep(0.02)
        pytest.fail("actual consumer input outcome missing: " + json.dumps(state))

    def quiet(self, state: dict[str, object]) -> None:
        """Reject repeated delivery after the requested transitions have settled."""
        time.sleep(0.2)
        assert self.snapshot()["events"] == state["events"]

    def position(self) -> None:
        """Establish parent pointer focus before testing an ordinary movement.

        The parent's first motion may establish wl_pointer.enter. The second
        identical absolute command has zero delta and establishes a numeric
        baseline independently of relative motion or initial cursor placement.
        """
        kind = 0x404 if self.backend == "wayland" else 0x400
        prefix = len(events(self.snapshot(), kind))
        self.send("absolute 240 200")
        self.observed(lambda state: len(events(state, kind)) > prefix)
        self.send("absolute 240 200")
        self.observed(lambda state: state.get("pointer") == [240, 200])
