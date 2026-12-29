"""Saved reached-stage evidence and process settlement remain independent proof."""

import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.reports.case_reduction import reduce_case
from batocera_gow.host.native.reports.session_summary import aggregate_status
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import ImageSelection

V44 = ImageSelection("44", "v3", "stock-labwc")


def test_lost_reached_capture_and_unsettled_helper_cannot_pass(tmp_path: Path) -> None:
    """Saved success JSON is neither retained screenshot proof nor child settlement."""
    definition = get_case("nes/fceumm")
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        artifacts.put("selected.log", b"original startup\n")
        artifacts.put("emulator-probe.json", b'{"status":"passed"}\n')
        row = {
            "case_id": definition.id,
            "image": "sha256:" + "a" * 64,
            "build_id": "b" * 32,
            "selection": V44.record(),
            "debug": "1",
            "contract_version": definition.contract_version,
            "declaration": definition.record(V44),
            "behavior": "passed",
            "reached_stages": ["startup", "scenario", "rendered"],
            "cleanup": {"status": "passed"},
            "evidence": {
                "files": {
                    "selected.log": "selected.log",
                    "emulator-probe.json": "emulator-probe.json",
                }
            },
        }
        reduced = reduce_case(definition, row, selection=V44, directory=artifacts.path)
        assert reduced["behavior"] == "passed"
        assert reduced["status"] == "failed"
        failures = sequence(reduced["diagnostic_failures"])
        assert any(
            record(failure).get("evidence") == "emulator-before-exit.png"
            for failure in failures
        )
        assert any(
            record(failure)["operation"] == "admit-process-settlement"
            for failure in failures
        )
        early = {
            **row,
            "reached_stages": [],
            "behavior": "failed",
            "original_failure": {"class": "MediaError", "operation": "select"},
        }
        retained = reduce_case(
            definition, early, selection=V44, directory=artifacts.path
        )
        assert retained["original_failure"] == early["original_failure"]
        assert retained["diagnostic_failures"] == []
        helper = {
            **row,
            "reached_stages": [],
            "process_settlement": {
                "payload_received": True,
                "exit_observed": False,
                "stdout_eof": False,
                "stderr_eof": False,
                "settled": False,
            },
        }
        assert (
            reduce_case(definition, helper, selection=V44, directory=artifacts.path)[
                "status"
            ]
            == "failed"
        )
        forgotten = {**row, "reached_stages": [], "evidence": {"files": {}}}
        forgotten.pop("process_settlement", None)
        rejected = reduce_case(
            definition, forgotten, selection=V44, directory=artifacts.path
        )
        assert rejected["status"] == "failed"
        assert {
            record(failure)["operation"]
            for failure in sequence(rejected["diagnostic_failures"])
        } >= {
            "admit-case-stages",
            "admit-process-settlement",
        }
        unbound = {**forgotten, "image": None, "build_id": None}
        assert any(
            record(failure)["operation"] == "admit-case-contract"
            for failure in sequence(
                reduce_case(
                    definition, unbound, selection=V44, directory=artifacts.path
                )["diagnostic_failures"]
            )
        )
        assert (
            aggregate_status(
                [{"status": "blocked"}, {"status": "visual review pending"}]
            )
            == "incomplete"
        )


@pytest.mark.parametrize("scope", ["display", "full"])
def test_native_frontend_refuses_missing_review_captures(
    tmp_path: Path, scope: str
) -> None:
    """A startup screenshot alone cannot make the native frontend reviewable."""
    definition = get_case("frontend/" + scope)
    artifact_root = tmp_path / "evidence"
    with Artifacts(artifact_root, uuid.uuid4().hex) as artifacts:
        row = {
            "case_id": definition.id,
            "image": "sha256:" + "a" * 64,
            "build_id": "b" * 32,
            "selection": V44.record(),
            "debug": "1",
            "contract_version": definition.contract_version,
            "declaration": definition.record(V44),
            "behavior": "passed",
            "reached_stages": ["startup", "scenario", "rendered"],
            "cleanup": {"status": "passed"},
            "visual_acceptance": "not-required",
            "evidence": {"files": {}},
        }
        reduced = reduce_case(definition, row, selection=V44, directory=artifacts.path)
        assert reduced["visual_acceptance"] == "unreviewed"
        assert reduced["status"] == "failed"
        missing = {
            record(failure).get("evidence")
            for failure in sequence(reduced["diagnostic_failures"])
        }
        assert missing >= {
            "retroarch-wayland.png",
            "retroarch-x11.png",
            "frontend-returned.png",
        }
        keyboard = {
            "frontend-keyboard-before.png",
            "frontend-keyboard-after-1.png",
            "frontend-keyboard-after-2.png",
        }
        assert missing & keyboard == (keyboard if scope == "full" else set())
