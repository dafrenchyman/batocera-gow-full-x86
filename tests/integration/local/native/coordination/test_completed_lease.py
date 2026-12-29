"""Completed leases require final proof and exact owned withdrawal."""

import dataclasses
from pathlib import Path

import pytest

from tests.integration.local.native.coordination.completion_fixtures import (
    CompletedLeaseWorld,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)


def test_completed_owned_child_during_lease_collects_final_report_without_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Natural exact-owner loss needs final evidence, not a failed renewal."""
    world = CompletedLeaseWorld(tmp_path, monkeypatch)
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "visual review pending"
    assert world.completed
    assert world.exit_code == 0
    assert world.child_pid is not None
    assert world.child_start is not None
    assert world.child_reaped
    assert world.lease_count == 2
    assert world.effects.count("input") == 1
    assert world.effects.count("release") == 1
    assert report["cleanup_complete"] is True
    assert world.completed_renewal == {"confirmed": False, "completed": True}


@pytest.mark.parametrize(
    "fault",
    [
        "lease-missing-report",
        "lease-bad-report",
        "lease-daemon-error",
        "lease-foreign-id",
        "lease-extra-error",
        "lease-exit-two",
        "lease-malformed-output",
        "lease-failed-report",
        "lease-startup-unresolved",
        "lease-changed-pin",
        "lease-still-present",
        "lease-integer-completion",
        "lease-ambiguous-authority",
        "query-failed",
        "query-prefix",
        "query-foreign",
        "query-duplicate",
    ],
)
def test_completed_lease_never_hides_missing_proof_or_docker_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Exact natural withdrawal cannot waive reports or unknown/auth failures."""
    world = CompletedLeaseWorld(tmp_path, monkeypatch)
    world.fault = fault
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "failed"
    assert world.completed
    assert world.exit_code == 0
    assert world.effects.count("input") == 1
    assert world.effects.count("release") == 1
    assert report["cleanup_complete"] is (not fault.startswith("query-"))
