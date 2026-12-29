"""Publish real foreground artifacts for retained-reader and retirement cases."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import override

from batocera_gow.common.records import record
from tests.integration.local.native.session.session_fixtures import (
    SessionWorld,
    native_receiver_config,
)
from tests.integration.local.native.validation.audio.fixtures import (
    FIXTURE_PULSE_SERVER,
    fixture_rows,
    observe,
    pulse_response,
)
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_world import World

Producer = Callable[[Path, tuple[str, ...]], tuple[Path, World]]


def produced(
    root: Path,
    selectors: tuple[str, ...],
    *,
    missing_resolution: bool = False,
    pulse_cleanup_measurements: bool = False,
) -> tuple[Path, World]:
    """Publish modeled observations through the real foreground producer."""

    class SavedProducerWorld(SessionWorld):
        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            if missing_resolution and value["action"] == "collect":
                contents = record(result["files"])
                contents.pop("resolution-contract.json", None)
                result["files"] = contents
            if (
                pulse_cleanup_measurements
                and value["action"] == "snapshot"
                and self.current is not None
                and self.current.leased
                and not result["lobbies"]
                and not result["containers"]
            ):
                response = pulse_response(FIXTURE_PULSE_SERVER)
                fixture_rows(response, "sinks")[0]["latency"] = {
                    "actual": 5,
                    "configured": 7000,
                }
                fixture_rows(response, "modules")[1]["usage_counter"] = "8"
                health = record(result["health"])
                health["pulse_audio"] = observe(response)
                result["health"] = health
            return result

    world = SavedProducerWorld(native=True, build_id="f" * 32)
    coordinator, _report = execute(
        root,
        world,
        native_config=replace(
            native_receiver_config(), selectors=selectors, build_id="f" * 32
        ),
    )
    return coordinator.artifacts.path / "report.json", world


def original_bytes(root: Path) -> dict[Path, bytes]:
    """Detect any consumer write to original artifacts, including mutable context."""
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


class FailedFrontendWorld(World):
    """Fail a real producer predicate in one case without poisoning its sibling."""

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        if value["action"] == "allocate":
            self.bad_report = str(value["case_id"]).endswith("-frontend")
        return super().request(value, timeout)
