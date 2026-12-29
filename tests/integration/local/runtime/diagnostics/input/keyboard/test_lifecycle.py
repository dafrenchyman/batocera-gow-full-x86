"""Keyboard diagnostic lifetime, actual holder settlement and guarded withdrawal."""

import json
import shutil
import subprocess
import sys

import pytest

from tests.integration.local.processes.privileged_coverage import fixture_command


def keyboard_lifecycle(fault: str) -> dict[str, object]:
    """Run the actual diagnostic owner with real resources, not real input."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("actual root keyboard owner requires sudo")
    completed = subprocess.run(  # noqa: S603 - fixed maintained fixture, ordinary resources only.
        fixture_command(
            sudo,
            sys.executable,
            "-m",
            "tests.integration.local.runtime.diagnostics.input.keyboard.executable_fixtures.lifecycle",
            fault,
            application_uid=0,
        ),
        capture_output=True,
        text=True,
        timeout=35,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    observed: object = json.loads(completed.stdout)
    assert isinstance(observed, dict)
    assert observed["descriptor_delta"] == 0
    assert observed["holder_reaped"] is True
    assert observed["final_exists"] is True
    if fault in ("cycle", "renewed-lease"):
        assert observed["holder_stderr"] == ""
    assert observed["observation_descriptors_closed"] is True
    return {str(key): item for key, item in observed.items()}


@pytest.mark.parametrize("fault", ["cycle", "renewed-lease"])
def test_diagnostic_owner_keeps_source_live_in_app_home_and_same_final(
    fault: str,
) -> None:
    """An app-owned 0750 home allows a complete cycle without granting holder caps."""
    observed = keyboard_lifecycle(fault)
    assert observed["holder_lease_observed"] is True
    assert "refused" not in observed
    phases = observed["phase_receipts"]
    assert isinstance(phases, list)
    assert [phase["phase"] for phase in phases] == ["live", "down", "up", "withdrawn"]
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    observations = receipt["observations"]
    assert isinstance(observations, dict)
    assert [edge[1:] for edge in observations["raw"]] == [[139, 1], [139, 0]]
    assert [edge[1:] for edge in observations["final"]] == [[57, 1], [57, 0]]
    raw, final = observations["raw"], observations["final"]
    assert raw[0][0] <= final[0][0] <= raw[1][0] <= final[1][0]
    assert observations["neutral"] is True
    assert observed["final_unchanged"] is True
    assert observed["owned_source_absent"] is True
    assert observed["owned_metadata_absent"] is True
    assert receipt["cleanup"]["same_final"] is True
    assert receipt["cleanup"]["errors"] == []
    if fault == "renewed-lease":
        replacement = observed["lease_replacement"]
        assert isinstance(replacement, dict)
        assert replacement["previous"] != replacement["current"]
        assert replacement["previous_contents"] == {"expires": 0}
        assert observed["lease_observations"] == [
            {"stage": "validated", "identity": replacement["previous"]},
            {"stage": "validated", "identity": replacement["current"]},
        ]


def test_lease_open_notification_does_not_prove_completed_validation() -> None:
    """Poisoning an already-open old inode refuses even after atomic renewal."""
    observed = keyboard_lifecycle("renewed-lease-before-read")
    replacement = observed["lease_replacement"]
    assert isinstance(replacement, dict)
    assert replacement["previous"] != replacement["current"]
    assert replacement["previous_contents"] == {"expires": 0}
    assert observed["lease_observations"] == [
        {"stage": "opened", "identity": replacement["previous"]},
        {
            "stage": "refused",
            "identity": replacement["previous"],
            "error": "InterruptedError",
            "reason": "Native input permission expired or was revoked",
        },
    ]
    assert observed["holder_lease_observed"] is False
    assert observed["holder_exit"] == 0
    assert observed["holder_stderr"] == ""
    assert observed["refused"] == "InterruptedError"
    assert observed["owned_source_absent"] is True
    assert observed["owned_metadata_absent"] is True
    assert observed["final_unchanged"] is True
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    assert receipt["phase"] == "withdrawn"
    assert receipt["observations"]["neutral"] is True
    assert receipt["observations"]["raw"] == []
    assert receipt["observations"]["final"] == []
    assert receipt["cleanup"]["same_final"] is True
    assert receipt["cleanup"]["errors"] == []


@pytest.mark.parametrize(
    "fault",
    [
        "abort",
        "close",
        "cancel",
        "lease",
        "lease-revoked",
        "focus",
        "frontend-death",
        "client-death",
        "holder-death",
        "request",
    ],
)
def test_diagnostic_held_loss_neutralizes_before_remove_and_reaps(fault: str) -> None:
    """A live owner must release even after permission, focus or a process is lost."""
    observed = keyboard_lifecycle(fault)
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    assert receipt["phase"] == "withdrawn"
    assert receipt["observations"]["neutral"] is True
    assert receipt["cleanup"]["errors"] == []
    assert receipt["cleanup"]["same_final"] is True
    trace = observed["trace"]
    assert isinstance(trace, list)
    assert [entry["edge"] for entry in trace if "edge" in entry] == [[139, 1], [139, 0]]
    removals = [entry for entry in trace if entry.get("notification") == "remove"]
    assert removals
    assert removals[0]["final_active"] == []
    assert removals[0]["holder_live"] is (
        fault not in ("holder-death", "lease-revoked")
    )
    assert observed["owned_source_absent"] is True
    assert observed["owned_metadata_absent"] is True
    assert observed["final_unchanged"] is True
    if fault not in ("abort", "close", "client-death"):
        assert "refused" in observed


def test_diagnostic_partial_allocation_refuses_without_leaking_holder_or_readers() -> (
    None
):
    """Unexpected source capabilities fail after allocation, before any source edge."""
    observed = keyboard_lifecycle("capabilities")
    assert observed["refused"] == "DiagnosticError"
    assert observed["owned_source_absent"] is True
    assert observed["owned_metadata_absent"] is True
    trace = observed["trace"]
    assert isinstance(trace, list)
    assert not [entry for entry in trace if "edge" in entry]
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    assert receipt["phase"] == "withdrawn"


@pytest.mark.parametrize(
    "fault", ["foreign-node", "foreign-socket", "foreign-metadata", "final-replaced"]
)
def test_diagnostic_cleanup_preserves_replacements_and_refuses_false_absence(
    fault: str,
) -> None:
    """Foreign ordinary files survive cleanup; changed final cannot claim continuity."""
    observed = keyboard_lifecycle(fault)
    assert observed["foreign_preserved"] is True
    receipt = observed["receipt"]
    assert isinstance(receipt, dict)
    if fault == "foreign-socket":
        assert "refused" not in observed
        assert receipt["phase"] == "withdrawn"
    else:
        assert "refused" in observed
        assert receipt["phase"] != "withdrawn"
        assert receipt["cleanup"]["errors"]
        if fault == "final-replaced":
            assert receipt["cleanup"].get("same_final") is not True
        else:
            missing = "node_absent" if fault == "foreign-node" else "metadata_absent"
            assert receipt["cleanup"][missing] is False
