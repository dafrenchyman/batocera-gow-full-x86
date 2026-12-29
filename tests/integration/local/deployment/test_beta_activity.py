"""Current-beta activity observations remain mandatory with interruption authority."""

import pytest

from batocera_gow.host.remote_payload.deployment.activity import ActivityError
from batocera_gow.host.remote_payload.deployment.beta_observation import (
    BetaActivationError,
)
from batocera_gow.host.remote_payload.deployment.managed_wolf import ManagedServiceError
from batocera_gow.host.remote_payload.json_data import decode, record
from tests.integration.local.deployment.beta_fixtures import (
    CONFIG,
    CONTAINER_ID,
    BetaFixture,
)


@pytest.mark.parametrize("activity", ["session", "lobby", "paused-runner"])
@pytest.mark.parametrize("phase", ["preflight", "activation"])
def test_beta_busy_without_authorization_defers_without_effects(
    beta: BetaFixture, activity: str, phase: str
) -> None:
    """Both preflight and activation refuse busy Wolf without authorization."""
    if phase == "activation":
        beta.prepare()
    beta.busy()
    if activity != "session":
        beta.sessions = []
    if activity != "lobby":
        beta.lobbies = []
    if activity != "paused-runner":
        beta.container_ids = ""
    with pytest.raises(ActivityError, match="activation deferred"):
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_text(encoding="utf-8") == CONFIG
    assert not beta.root.exists()
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)


@pytest.mark.parametrize(
    "fault",
    [
        "api-failed",
        "api-invalid",
        "api-row-invalid",
        "id-invalid",
        "inspect-missing",
        "state-invalid",
    ],
)
@pytest.mark.parametrize("phase", ["preflight", "activation"])
def test_beta_interruption_authorization_does_not_waive_activity_observation(
    beta: BetaFixture, fault: str, phase: str
) -> None:
    """Valid busy data must not mask an unavailable or malformed observation."""
    beta.request["allow_session_interruption"] = True
    if phase == "activation":
        beta.prepare()
    beta.busy()
    if fault == "api-failed":
        beta.lobbies = {"success": False, "lobbies": []}
    elif fault == "api-invalid":
        beta.lobbies = {"success": "true", "lobbies": []}
    elif fault == "api-row-invalid":
        beta.lobbies = {"success": True, "lobbies": [None]}
    elif fault == "id-invalid":
        beta.container_ids = "not-a-container-id"
    elif fault == "inspect-missing":
        beta.containers = []
    else:
        beta.containers = [{"Id": CONTAINER_ID, "Name": "/Batocera_123456789"}]
    with pytest.raises((ActivityError, BetaActivationError), match=r"(?i)activity"):
        beta.deployment.dispatch(beta.request)
    assert beta.config.read_text(encoding="utf-8") == CONFIG
    assert not beta.root.exists()
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)


def test_beta_lost_activity_query_before_replace_preserves_original_error(
    beta: BetaFixture,
) -> None:
    """Even after admission, a failed activity query cannot be treated as busy."""
    beta.request["allow_session_interruption"] = True
    beta.busy()
    beta.prepare()
    beta.fail_lobby_query_before_replace = True
    with pytest.raises(ManagedServiceError) as caught:
        beta.deployment.dispatch(beta.request)
    assert caught.value.facts["status"] == 7
    assert beta.config.read_text(encoding="utf-8") == CONFIG
    assert not (beta.root / "config.toml.before").exists()
    journal = record(
        decode((beta.root / "activation-private.json").read_text(encoding="utf-8"))
    )
    assert journal["status"] == "failed"
    assert journal["config_replaced"] is False
    assert journal["restart"] == "not-entered"
    assert record(record(journal["original_failure"])["facts"])["status"] == 7
    assert not any(call[:2] == ["systemctl", "restart"] for call in beta.calls)
