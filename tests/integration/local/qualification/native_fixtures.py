"""Finite native case inventories and owned qualification worlds."""

import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.native.reports.saved_origins import (
    bound_case_row,
    read_bound_case_report,
)
from batocera_gow.runtime import integration_cases
from tests.integration.local.native.session.session_fixtures import SessionWorld
from tests.integration.local.qualification.build_fixtures import ReviewTarget

REVIEW_PARENT = "test_parent_and_stock_gamepad_menu_exit_without_reflection[wayland]"
MAINTAINED_CASES = integration_cases.CASES
REVIEW_CASE_IDS = ("transport/lifecycle",)


class InterruptedWorld(SessionWorld):
    """Raise one interruption at the remote collection boundary after allocation."""

    def __init__(self) -> None:
        """Keep later cleanup observations available after the first interruption."""
        super().__init__()
        self.interrupted: bool = False

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Interrupt actual coordinator execution, not a mocked session result."""
        if value["action"] == "collect" and not self.interrupted:
            self.interrupted = True
            message = "private interruption detail"
            raise InterruptedError(message)
        return super().request(value, timeout)


def finite_case_inventory(
    monkeypatch: pytest.MonkeyPatch,
    *identifiers: str,
) -> None:
    """Bound workflow tests to unchanged maintained recipes, never passing rows."""
    definitions = tuple(
        next(case for case in MAINTAINED_CASES if case.id == name)
        for name in identifiers
    )
    monkeypatch.setattr(integration_cases, "CASES", definitions)


def assert_partial_native_inventory(
    native_phase: dict[str, object], qualification_root: Path
) -> None:
    """Read blocked cases and original no-media evidence without qualifying them."""
    assert native_phase["status"] == "failed"
    assert native_phase["full_regression_gate"] is False
    session_path = qualification_root / text(native_phase["evidence"])
    retained = record(json.loads(session_path.read_bytes()))
    rows = [record(row) for row in sequence(retained["cases"])]
    assert {
        row["case_id"]: row["behavior"] for row in rows if row["status"] == "blocked"
    } == dict.fromkeys(
        (
            "nes/fceumm",
            "snes/snes9x",
            "megadrive/genesisplusgx",
            "atari2600/stella",
            "duckstation/opengl",
            "duckstation/vulkan",
            "xemu/stock",
        ),
        "blocked",
    )
    assert retained["full_regression_gate"] is False
    assert retained["acceptance_complete"] is False
    bindings = record(retained["report_evidence"])
    identifier = "nes/fceumm"
    _, original = read_bound_case_report(
        root=session_path.parent,
        binding=record(bindings[identifier]),
        case_id=identifier,
        read_current=validate_saved_run,
    )
    probe = record(bound_case_row(original, identifier)["report"])
    assert probe["status"] == "skipped-no-media"


class ReviewWorld(SessionWorld):
    """Use the maintained family producers in a finite selected44 workflow."""

    def __init__(self, inventory: dict[str, object], build_id: str) -> None:
        """Bind the selected build's inventory to the maintained case producers."""
        super().__init__(native=True, build_id=build_id)
        self.inventory = inventory
        self.reservation_target = ReviewTarget(present=True)

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        if value["action"] == "integrity":
            if self.current is None:
                message = "Integrity requires the already allocated case producer"
                raise AssertionError(message)
            result = self.current.request(value, timeout)
            result["inventory"] = self.inventory
            return result
        return super().request(value, timeout)
