"""Test receiver evidence."""

import base64
import dataclasses
import json
from pathlib import Path
from typing import override

from batocera_gow.common.records import record, sequence, text
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.frontend.receiver_fixtures import (
    NativeReceiversWithoutDiagnosticsWorld,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)


def test_native_full_gate_rejects_five_receivers_without_eight_input_diagnostics(
    tmp_path: Path,
) -> None:
    """A frontend/menu challenge and five receiver passes cannot supply eight cases."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(
        tmp_path, NativeReceiversWithoutDiagnosticsWorld(), native_config=settings
    )
    rows = [record(value) for value in sequence(report["cases"])]
    receiver = record(rows[1]["report"])
    assert rows[0]["status"] == "visual review pending"
    assert [
        (record(value)["name"], record(value)["status"])
        for value in sequence(receiver["cases"])
    ] == [
        ("stock_combo_exit_held_and_pointer_reset", "passed"),
        ("stock_context_pointer_button", "passed"),
        ("context_switch_without_shortcut_leakage", "passed"),
        ("held_graceful_source_removal_and_recreation", "passed"),
        ("stock_command_once_per_stock_release", "passed"),
    ]
    assert receiver["not_run_cases"] == []
    assert report["cleanup_complete"] is True
    assert report["status"] == "failed"
    assert report["full_frontend_receiver_gate"] is False
    assert report["acceptance_complete"] is False


def test_failed_selected_pointer_report_retains_its_pre_release_evidence(
    tmp_path: Path,
) -> None:
    """A verified earlier hop survives through private collection of a failed case."""
    name = "stock_context_pointer_button"
    reason = "timeout waiting for receiver stock context button press"
    trace = {
        "schema": 1,
        "status": "finish-unavailable",
        "preparation": {
            "route": "private-labwc-virtual-pointer",
            "status": "owned-receiver-motion",
            "expected_position": [853, 360],
            "motion": {
                "kind": "motion",
                "x": 853,
                "y": 360,
                "at_us": 18,
                "server_time_ms": 196,
            },
        },
        "x11_after_motion": {
            "route": "owned-x11-core-query-pointer",
            "status": "owned-receiver",
            "observed_ns": 1100,
        },
        "before_release": {
            "pad": {
                "coverage": "drained",
                "frames": [{"keys": [[316, 1], [304, 1]], "syn_us": 5}],
            }
        },
    }

    class PointerTimeoutWorld(NativeReceiversWithoutDiagnosticsWorld):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            result = super().evidence(request)
            files = record(result["files"])
            if "transport-probe.json" in files:
                producer = fixture_record(
                    json.loads(base64.b64decode(text(files["transport-probe.json"])))
                )
                producer.update(
                    status="failed",
                    selected_case=name,
                    cases=[
                        {
                            "name": name,
                            "status": "failed",
                            "error": reason,
                            "pointer_observation": trace,
                            "events": [],
                        }
                    ],
                    not_run_cases=[case for case in RECEIVER_CASES if case != name],
                )
                files["transport-probe.json"] = base64.b64encode(
                    json.dumps(producer).encode()
                ).decode()
                result["files"] = files
            return result

    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("receivers/" + name,)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    coordinator, report = execute(
        tmp_path, PointerTimeoutWorld(), native_config=settings
    )
    assert report["status"] == "failed"
    case = record(sequence(report["cases"])[0])
    row = record(sequence(record(case["report"])["cases"])[0])
    retained = (
        coordinator.artifacts.path
        / text(case["artifact_directory"])
        / "receivers-transport-probe.json"
    )
    assert row["error"] == reason
    assert row["pointer_observation"] == trace
    assert retained.stat().st_mode & 0o077 == 0
    assert json.loads(retained.read_bytes())["cases"] == [row]
