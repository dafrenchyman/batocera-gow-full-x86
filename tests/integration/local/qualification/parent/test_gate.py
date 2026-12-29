"""Observe required parent gate outcomes through actual pytest children."""

import json
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.runtime import integration_cases
from batocera_gow.runtime.integration_cases import manifest_record
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.native.validation.coordination_fixtures import (
    config as native_config,
)
from tests.integration.local.qualification.parent_fixtures import (
    ParentProcessTransport,
    completed_parent_gate,
    parent_gate_checks,
)


@pytest.mark.parametrize(
    "fault", ["none", "fail", "skip", "wrong-image", "wrong-build"]
)
def test_parent_gate_consumes_real_pytest_outcomes_and_observed_candidate(
    tmp_path: Path,
    fault: str,
) -> None:
    """A zero exit cannot hide skips or a separately observed wrong candidate."""
    result, report = completed_parent_gate(tmp_path, fault=fault)
    assert result["status"] == ("passed" if fault == "none" else "failed")
    assert result["normal_candidate"] is (fault not in ("wrong-image", "wrong-build"))
    assert result["experimental_overlay"] is False
    assert result["cleanup_complete"] is True
    assert result["exit_code"] == (1 if fault == "fail" else 0)
    cases = result["cases"]
    assert isinstance(cases, list)
    assert len(cases) == 12
    assert {record(row)["status"] for row in cases} == {
        "failed" if fault == "fail" else "skipped" if fault == "skip" else "passed"
    }
    assert report.is_file()
    assert all(
        path.stat().st_mode & 0o777 == 0o600
        for path in report.parent.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize(
    "fault",
    [
        "combined-missing",
        "combined-source-withdrawal",
        "combined-terminal",
        "combined-hook",
        "combined-menu",
        "combined-reflection",
        "combined-release",
        "combined-owner-loss",
        "combined-held-parent",
        "combined-forced-withdrawal",
    ],
)
def test_parent_gate_refuses_incomplete_actual_combined_process_receipts(
    tmp_path: Path,
    fault: str,
) -> None:
    """A successful test process cannot replace required combined raw proof."""
    result, report = completed_parent_gate(tmp_path, fault=fault)
    assert (report.parent / "parent-input.xml").is_file()
    assert result["status"] == "failed"


@pytest.mark.parametrize(
    "fault",
    ["missing-resource-proof", "kernel-resource-drift", "unreleased-resource-gate"],
)
def test_parent_gate_requires_effective_resources_despite_passing_cases(
    tmp_path: Path, fault: str
) -> None:
    """Passing real pytest items cannot replace missing/refused input admission."""
    result, _ = completed_parent_gate(tmp_path, fault=fault)
    assert result["status"] == "failed"
    assert result["normal_candidate"] is True
    assert result["evidence_complete"] is False
    assert result["cleanup_complete"] is True


@pytest.mark.parametrize("remote", [False, True])
@pytest.mark.parametrize("fault", ["none", "fail"])
def test_selected_parent_leaf_produces_installed_manifest_and_real_driver_outcome(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    remote: bool,
    fault: str,
) -> None:
    """Finite selection reaches a real pytest body without inventing installed proof."""
    leaf = "test_parent_and_stock_gamepad_menu_exit_without_reflection[wayland]"
    identifier = "parent-input/" + leaf
    selection = profile_selection("batocera-v44-v3")
    definition = integration_cases.get_case(identifier)
    monkeypatch.setattr(integration_cases, "CASES", (definition,))
    manifest = manifest_record(selection)
    checks = parent_gate_checks(
        directory=tmp_path,
        required_cases=(leaf,),
        fault=fault,
        manifest=manifest,
    )
    if remote:
        checks.remote = ParentProcessTransport(
            root=tmp_path, fault=fault, manifest=manifest
        )
        checks.native = native_config((identifier,))
    artifacts = Artifacts(tmp_path / "selected-parent", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == ("passed" if fault == "none" else "failed")
        assert result["exit_code"] == (0 if fault == "none" else 1)
        assert result["cleanup_complete"] is True
        rows = result["cases"]
        assert isinstance(rows, list)
        assert [record(row)["name"] for row in rows] == [leaf]
        assert [record(row)["status"] for row in rows] == [
            "passed" if fault == "none" else "failed",
        ]
        candidate = next((artifacts.path / "cases").rglob("candidate.json"))
        assert record(json.loads(candidate.read_bytes()))["nodeid"] == (
            "tests/integration/runtime/parent_input/test_stock.py::" + leaf
        )
        installed = record(
            json.loads(
                (
                    candidate.parent / "stock-evidence/integration-manifest.json"
                ).read_bytes(),
            )
        )
        assert installed["selection"] == {
            "release": "44",
            "cpu_variant": "v3",
            "display_backend": "stock-labwc",
        }
        declared = installed["cases"]
        assert isinstance(declared, list)
        assert [record(row)["id"] for row in declared] == [identifier]
        integration_cases.admit_manifest_case(
            value=installed,
            definition=definition,
            selection=selection,
        )
        inner = record(
            json.loads(
                (artifacts.path / "parent-driver-settlement.json").read_bytes(),
            )
        )
        assert inner["exit_observed"] is True
        assert inner["returncode"] == (0 if fault == "none" else 1)
        assert inner["stdout_eof"] is True
        assert inner["stderr_eof"] is True
        assert inner["settled"] is True
        if remote:
            assert inner["source_role"] == "owned-parent-driver"
            assert inner["payload_received"] is True
            assert inner["selected_cases"] == [leaf]
            outer = record(
                json.loads(
                    (artifacts.path / "parent-transport-settlement.json").read_bytes(),
                )
            )
            assert outer["payload_received"] is True
            assert outer["returncode"] == 0
            assert outer["settled"] is True
            assert (
                artifacts.path / "pytest.stderr"
            ).read_bytes() == b"parent-case-private\x00\xff\n"
            assert (
                artifacts.path / "parent-transport.stderr"
            ).read_bytes() == b"parent-transport-private\x00\xff\n"
    finally:
        artifacts.close()
