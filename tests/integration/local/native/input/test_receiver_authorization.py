"""Test receiver authorization."""

from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import sequence
from tests.integration.local.native.input.receiver_fixtures import (
    LegacyReceiverGroupsWorld,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
)
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.evidence_fixtures import (
    MISSING_OBSERVATION,
    alter_observations,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize("groups", [[26, 1000], [303, 1000]])
@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "missing-credential",
        "malformed-groups",
        "empty-groups",
        "ambiguous-credential",
        "missing-association",
        "malformed-association",
        "worker-association",
        "unrelated-association",
        "credential-mismatch",
        "missing-actor",
        "actor-start",
        "ambiguous-actor",
        "peer-start",
        "consumer-start",
    ],
)
def test_legacy_receiver_authorization_uses_independent_receiver_not_worker_groups(
    tmp_path: Path, groups: list[int], fault: str
) -> None:
    """Only the inspected receiver can authorize its consumers' input outcomes."""
    world = LegacyReceiverGroupsWorld(groups, fault)
    _coordinator, result = execute(tmp_path, world)
    passed = fault == "none"
    assert result["status"] == ("visual review pending" if passed else "failed")
    assert result["full_frontend_receiver_gate"] is passed
    assert result["cleanup_complete"] is True
    assert world.container is False
    assert world.lobby is False
    receiver = fixture_record(sequence(result["cases"])[1])
    assert receiver["status"] == ("passed" if passed else "failed")
    if passed:
        assert [
            fixture_record(row)["status"]
            for row in sequence(result["native_transport_checks"])
        ] == ["passed"] * 8
        assert result["acceptance_complete"] is False
    else:
        assert result["acceptance_complete"] is False
        assert receiver["errors"]


@pytest.mark.parametrize(
    "damage",
    [
        None,
        ("legacy_required_hotkeys",),
        ("legacy_required_hotkeys", "creator", "start"),
        ("legacy_required_hotkeys", "creator", "parent"),
        ("legacy_required_hotkeys", "session", "start"),
        ("legacy_required_hotkeys", "session", "pid"),
        ("legacy_required_hotkeys", "session", "pid_namespace_inode"),
        ("legacy_required_hotkeys", "creator_role"),
        ("legacy_required_hotkeys", "init"),
    ],
)
def test_public_legacy_terminal_requires_independent_live_role_and_actor_association(
    tmp_path: Path, damage: tuple[str, ...] | None
) -> None:
    """Absence and complete input alone cannot authenticate the required role."""

    class RoleWorld(World):
        @override
        def _prerequisites(self, action: str) -> dict[str, object]:
            result = super()._prerequisites(action)
            if damage is not None and "legacy_required_hotkeys" in result:
                alter_observations(result, {damage: MISSING_OBSERVATION})
            return result

    world = RoleWorld(FakeClock())
    _coordinator, result = execute(tmp_path, world)
    passed = damage is None
    assert result["status"] == ("visual review pending" if passed else "failed")
    assert result["full_frontend_receiver_gate"] is passed
    assert result["acceptance_complete"] is False
    assert result["cleanup_complete"] is True
    assert world.container is False
    assert world.lobby is False
