"""Test full matrix."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.inventory import load_integrity
from batocera_gow.host.native.reports.regression import aggregate_regression
from batocera_gow.host.qualification.admission import stock_inspection_scope
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA, PRESERVATION_SCHEMA
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.native.emulators.matrix_fixtures import (
    LEGACY_CASES,
    MatrixWorld,
    matrix_config,
)
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import fixture_inventory


def test_full_matrix_keeps_absent_media_separate_from_failed_run_evidence() -> None:
    """A media skip contributes to neither a passing gate nor exit coverage."""
    rows: list[dict[str, object]] = [
        {"name": "frontend", "status": "passed"},
        {"name": "receivers", "status": "passed"},
    ]
    rows.extend(
        {
            "name": name,
            "status": "skipped-no-media",
            "reason": "Skipped: no compatible mounted media",
        }
        for name in (
            "nes-fceumm",
            "snes-snes9x",
            "megadrive-genesisplusgx",
            "atari2600-stella",
            "psx-duckstation",
            "psx-duckstation-vulkan",
            "xbox-xemu",
        )
    )
    receivers: list[dict[str, object]] = [
        {"name": name, "status": "passed"} for name in RECEIVER_CASES
    ]
    result = aggregate_regression(
        rows, receivers, evidence_complete=False, cleanup_complete=True
    )
    assert result["status"] == "failed"
    assert result["emulator_exit_coverage"] == "No emulator exit coverage"
    # The two DuckStation variants share one backend row.
    assert {
        status: count
        for status, count in record(result["backend_counts"]).items()
        if count
    } == {"skipped-no-media": 6, "not-run": 2}
    assert len(sequence(result["regression_matrix"])) == 8
    assert record(result["counts"])["passed"] == 2


def test_full_regression_runs_all_owners_and_honest_zero_media_coverage(
    tmp_path: Path,
) -> None:
    """Private-media absences cannot qualify shipped-ROM or unrun required owners."""
    world = MatrixWorld(absent=True)
    _, report = execute(tmp_path, world, native_config=matrix_config())
    assert report["status"] == "failed"
    assert report["full_regression_gate"] is False
    rows = {record(row)["case_id"]: record(row) for row in sequence(report["cases"])}
    assert rows["frontend/full"]["status"] == "visual review pending"
    assert rows["transport/lifecycle"]["status"] == "passed"
    assert report["full_frontend_receiver_gate"] is False
    assert all(
        rows[identifier]["status"] == "blocked"
        for identifier in (
            "nes/fceumm",
            "snes/snes9x",
            "megadrive/genesisplusgx",
            "atari2600/stella",
            "duckstation/opengl",
            "duckstation/vulkan",
            "xemu/stock",
        )
    )
    assert rows["mrboom/x11"]["status"] != "blocked"
    assert rows["xenia/canary"]["status"] != "passed"
    for identifier in ("duckstation/opengl", "duckstation/vulkan"):
        assert rows[identifier]["report"] is None
        assert rows[identifier]["child_action_attempted"] is False
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert (
        world.allocations
        == world.removals
        == [
            "frontend",
            "receivers",
            *(
                case.identifier
                for case in LEGACY_CASES
                if case.system not in ("psx", "xbox360")
            ),
        ]
    )
    assert len(sequence(report["receiver_checks"])) == 5


def test_full_regression_cleanup_barrier_preserves_all_unrun_rows(
    tmp_path: Path,
) -> None:
    """A failed owned stop prevents the next allocation and cannot produce a gate."""
    world = MatrixWorld(absent=True, unsafe_cleanup=True)
    _, report = execute(tmp_path, world, native_config=matrix_config())
    assert report["status"] == "failed"
    assert report["full_regression_gate"] is False
    assert report["cleanup_complete"] is False
    assert world.allocations == ["frontend"]
    assert record(report["counts"])["not-run"] == 10
    cases = [record(row) for row in sequence(report["cases"])]
    assert [(row["case_id"], row["status"]) for row in cases[1:]] == [
        (selector, "not-run") for selector in matrix_config().selectors[1:]
    ]


def test_explicit_non_emulator_selectors_refuse_unknown_rpcs3_without_allocation(
    tmp_path: Path,
) -> None:
    """Explicit non-emulator selection allocates no emulator and rejects RPCS3."""
    configuration = matrix_config(("frontend/full", "transport/lifecycle"))
    with pytest.raises(ValueError, match="Unknown integration selector"):
        dataclasses.replace(configuration, selectors=("ps3/rpcs3",))
    world = MatrixWorld()
    _, report = execute(tmp_path, world, native_config=configuration)
    assert report["status"] == "visual review pending"
    assert report["full_regression_gate"] is False
    assert world.allocations == ["frontend", "receivers"]
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"


def test_full_regression_failed_eligible_case_is_not_an_absence_skip(
    tmp_path: Path,
) -> None:
    """Wrong pinned processes veto the gate even when later rows clean up safely."""
    world = MatrixWorld(absent=True, fail_case="nes-fceumm")
    _, report = execute(tmp_path, world, native_config=matrix_config())
    assert report["status"] == "failed"
    assert report["full_regression_gate"] is False
    rows = {record(row)["case_id"]: record(row) for row in sequence(report["cases"])}
    nes = rows["nes/fceumm"]
    assert nes["status"] == "failed"
    assert record(nes["report"])["status"] == "passed"
    assert record(record(nes["report"])["transition"])["emulator"] == {
        "pid": -1,
        "start": 3100,
    }
    assert record(nes["cleanup"])["status"] == "passed"
    for identifier in (
        "snes/snes9x",
        "megadrive/genesisplusgx",
        "atari2600/stella",
        "xemu/stock",
    ):
        row = rows[identifier]
        assert row["status"] == "blocked"
        assert record(row["report"])["status"] == "skipped-no-media"
    for identifier in ("duckstation/opengl", "duckstation/vulkan"):
        row = rows[identifier]
        assert row["status"] == "blocked"
        assert row["report"] is None
        assert row["cleanup"] == {"status": "passed", "allocation": "not-started"}
    assert rows["mrboom/x11"]["status"] == "failed"
    assert rows["xenia/canary"]["status"] == "not-run"
    assert (
        world.allocations
        == world.removals
        == [
            "frontend",
            "receivers",
            "nes-fceumm",
            "snes-snes9x",
            "megadrive-genesisplusgx",
            "atari2600-stella",
            "xbox-xemu",
            "mrboom-mrboom",
        ]
    )
    assert report["cleanup_complete"] is True
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"


def test_partial_matrix_exit_evidence_does_not_qualify_an_interrupted_run(
    tmp_path: Path,
) -> None:
    """Keep observed exits without publishing proof after the isolation stop."""
    world = MatrixWorld()
    coordinator, report = execute(tmp_path, world, native_config=matrix_config())
    assert report["status"] == "failed"
    assert report["full_regression_gate"] is False
    rows = {record(row)["case_id"]: record(row) for row in sequence(report["cases"])}
    assert {identifier: row["status"] for identifier, row in rows.items()} == {
        "frontend/full": "visual review pending",
        "transport/lifecycle": "passed",
        "nes/fceumm": "passed",
        "snes/snes9x": "passed",
        "megadrive/genesisplusgx": "passed",
        "atari2600/stella": "passed",
        "duckstation/opengl": "blocked",
        "duckstation/vulkan": "blocked",
        "xemu/stock": "passed",
        "mrboom/x11": "failed",
        "xenia/canary": "not-run",
    }
    assert report["emulator_exit_cases"] == [
        "nes-fceumm",
        "snes-snes9x",
        "megadrive-genesisplusgx",
        "atari2600-stella",
        "xbox-xemu",
    ]
    assert record(rows["mrboom/x11"]["original_failure"])["message"] == (
        "Shipped MrBoom content is shadowed by an external mount"
    )
    assert report["interruption"] == (
        "Original Pulse Docker inspection or owned absence is unavailable"
    )
    for case in LEGACY_CASES:
        path = coordinator.artifacts.path / (case.identifier + "-qualification.json")
        assert not path.exists()
    assert report["cleanup_complete"] is True
    assert world.allocations == world.removals


def test_matrix_inventory_missing_backend_refuses_before_allocation(
    tmp_path: Path,
) -> None:
    """Reject incomplete installed inventory at the manifest admission boundary."""
    complete = matrix_config()
    selection = complete.image_selection
    build = tmp_path / "build.json"
    stock = tmp_path / "stock.json"
    build.write_text(
        json.dumps(
            {
                **selection.record(),
                "schema": BUILD_MANIFEST_SCHEMA,
                "status": "success",
                "inventory_verified": True,
                "image_id": complete.image,
                "adapter_revision": complete.source,
                "input_sha256": complete.stock_sha256,
                "build_id": complete.build_id,
                "preservation": {
                    "schema": PRESERVATION_SCHEMA,
                    "image": complete.image,
                    "build_id": complete.build_id,
                },
            }
        ),
        encoding="utf-8",
    )
    shared_paths, _ = stock_inspection_scope(selection, ("frontend/full",))
    evmapy_module = StockContract(selection).package_root + "/evmapy/controller.py"
    entries = {**complete.inventory, **fixture_inventory(*shared_paths, evmapy_module)}
    stock.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    _, _, _, admitted = load_integrity(build, stock, ("all",))

    # Both DuckStation renderers require the same executable.
    backend_paths = {
        case.core_path if case.backend == "libretro" else case.executable
        for case in LEGACY_CASES
    }
    assert backend_paths <= admitted.keys()
    for missing in sorted(backend_paths):
        inventory = dict(entries)
        del inventory[missing]
        stock.write_text(json.dumps({"entries": inventory}), encoding="utf-8")
        with pytest.raises(NativeError, match="inventory is incomplete"):
            load_integrity(build, stock, ("all",))
