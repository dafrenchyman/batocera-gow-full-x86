"""Retain partial kernel evidence and independent failure cleanup."""

import json

import pytest

from tests.integration.local.native.transport.admission_fixtures import (
    assert_independent_cleanup,
    fixture_process,
    lifecycle_result,
    retained_receipt,
)


@pytest.mark.parametrize(
    ("mode", "last_phase", "error"),
    [
        ("early-complete", None, "repeated or out of order"),
        ("replay", "normal-native-initial", "repeated or out of order"),
        ("duplicate-normal", "normal-native-initial", "exact held state differ"),
        ("duplicate-source-release", "remove-source", "exact held state differ"),
        ("missing-enodev", "remove-source", "did not report ENODEV"),
        ("retained-creator", "remove-source", "did not disappear within2s"),
        ("retained-final-creator", "remove-final", "did not disappear within2s"),
        ("stuck-source", "remove-source", "cleanup failed"),
        ("extra-final-fd", "remove-final", "input FDs"),
        ("late-final-observation", "remove-final", "observation exceeded2s"),
    ],
)
def test_public_finite_fault_retains_partial_raw_evidence_and_independent_cleanup(
    mode: str,
    last_phase: str | None,
    error: str,
) -> None:
    """Real lost releases/retained creators/extra compositor FDs cannot pass."""
    result = lifecycle_result(mode)
    receipt = retained_receipt(result)
    assert receipt["status"] == "failed"
    refusal = receipt["error"]
    assert isinstance(refusal, str)
    assert error in refusal
    cases = receipt["cases"]
    assert isinstance(cases, list)
    assert (cases[-1]["name"] if cases else None) == last_phase
    if last_phase in ("remove-source", "remove-final"):
        partial = cases[-1]["removal"]
        assert partial["creator_descriptors_before"]
        assert partial["signal"] == 9
        assert partial["kernel_before"]["sysfs"]["identity"] is not None
        assert cases[-1]["status"] == "failed"
        if mode == "stuck-source":
            assert partial["final_active_keys"] == [57]
            assert partial["cleanup"]["final_neutral"] is False
        if last_phase == "remove-final":
            observed_ns = partial["observation_completed_monotonic_ns"]
            if mode == "late-final-observation":
                assert isinstance(observed_ns, int)
                assert observed_ns - cases[-1]["begin_monotonic_ns"] > 2_000_000_000
                assert observed_ns <= cases[-1]["end_monotonic_ns"]
                assert partial["disappeared_monotonic_ns"] <= observed_ns
                assert partial["input_fds_after"] == []
                assert partial["log_lines"] == ["event92 batocera hotkeys removed"]
                assert all(
                    row["identity"] is None for row in partial["kernel_after"].values()
                )
            else:
                assert observed_ns is None
            if mode in ("late-final-observation", "extra-final-fd"):
                assert isinstance(partial["observation_attempt_monotonic_ns"], int)
            else:
                assert partial["observation_attempt_monotonic_ns"] is None
    if mode.startswith("retained"):
        assert result["retainer_survived_refusal"] is True
    assert_independent_cleanup(result)
    assert result["compositor_returncode"] == 0


@pytest.mark.parametrize(
    ("mode", "status"),
    [("completed-nonzero", 7), ("completed-signal", -15)],
)
def test_completed_phase_evidence_never_qualifies_nonzero_or_signal_session_exit(
    mode: str,
    status: int,
) -> None:
    """Actual numeric failure remains distinct from prior phase-time root proof."""
    result = lifecycle_result(mode)
    receipt = retained_receipt(result)
    assert receipt["status"] == "passed"
    exited = result["completed_exit"]
    assert isinstance(exited, dict)
    assert exited["returncode"] == status
    assert exited["compositor_live"] is False
    assert exited["loop_poll"] is None
    assert exited["settled_live"] is False
    assert exited["completion_refusal"] is None
    assert exited["wait_status"] == status
    assert f"LabWC exited with status {status}" in exited["wait_stderr"]
    assert exited["stale_refusal"] == "Owned compositor identity changed"
    assert exited["replacement_refusal"] == "Owned compositor identity changed"
    assert exited["receipt_unchanged"] is True
    assert result["compositor_returncode"] == status
    assert_independent_cleanup(result)


@pytest.mark.parametrize("mode", ["primary-failure", "dual-failure"])
def test_lifecycle_preserves_primary_filesystem_error_and_independent_close_failure(
    mode: str,
) -> None:
    """Real missing owned files produce both failures without masking either."""
    completed = fixture_process(
        mode,
        fixture="tests.integration.local.runtime.diagnostics.input.transport.executable_fixtures.transport_lifecycle",
    )
    assert completed.returncode != 0
    stderr = completed.stderr.decode("utf-8", "replace")
    assert "primary-missing" in stderr
    message = "Lifecycle fixture and independent cleanup failures"
    if mode == "primary-failure":
        assert message not in stderr
    else:
        assert message + " (2 sub-exceptions)" in stderr
        assert "shortcut-control" in stderr
        prefix = "Observed lifecycle cleanup: "
        observations = [
            json.loads(line.partition(prefix)[2])
            for line in stderr.splitlines()
            if prefix in line
        ]
        assert len(observations) == 1
        cleanup = observations[0]
        for name in (
            "pad_absent",
            "control_absent",
            "ordinary_absent",
            "source_node_absent",
            "final_node_absent",
            "metadata_absent",
            "children_reaped",
            "grant_absent",
            "socket_absent",
            "owned_input_fds_closed",
            "foreign_input_unchanged",
        ):
            assert cleanup[name] is True, (name, cleanup)
