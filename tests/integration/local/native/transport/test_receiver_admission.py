"""Require registered receiver routes and original authority before allocation."""

import base64
import json

import pytest

from batocera_gow.common.records import record
from tests.integration.local.native.transport.admission_fixtures import result_for


@pytest.mark.parametrize("profile", ["43", "43-inherited", "receiver"])
def test_receiver_starts_before_seed_and_rechecks_each_real_grant(profile: str) -> None:
    """Cross startup and real legacy peers, including inherited ceiling/groups."""
    result = result_for(
        profile,
        fixture="tests.integration.local.runtime.diagnostics.input.transport.executable_fixtures.transport_startup",
    )
    assert result["ready_before_seed"] is True
    status = result["app_status"]
    assert isinstance(status, dict)
    assert status["Uid"].split() == ["1000"] * 4
    assert status["Gid"].split() == ["1000"] * 4
    assert status["NoNewPrivs"] == "1"
    assert all(
        int(status[name], 16) == 0 for name in ("CapInh", "CapPrm", "CapEff", "CapAmb")
    )
    assert (int(status["CapBnd"], 16) != 0) is (profile == "43-inherited")
    assert ("0" in status["Groups"].split()) is (profile == "43-inherited")
    assert result["app_alive_at_readiness"] is True
    assert result["returncode"] == 0
    replies = record(result["replies"])
    for state in ("unseeded", "unsafe", "expired", "changed"):
        assert record(replies[state])["ok"] is False
    valid = record(replies["valid"])
    # A valid live grant and admitted pidfd-backed receiver still cannot prepare
    # a diagnostic without actual owned input devices.
    assert valid["ok"] is False
    assert "exact owned pad/source/final" in str(valid["error"])
    assert result["valid_grant"] is True
    assert result["receiver_pinned"] is True
    assert result["worker_pinned"] is True
    assert result["diagnostic_owner_absent"] is True
    assert result["legacy_listener"] is True
    assert result["transport_absent"] is True
    assert result["sources_absent"] is True
    assert result["children_reaped"] is True
    assert result["broker_socket_absent"] is True
    assert result["root_fds_closed"] is True


@pytest.mark.parametrize("mode", ["invalid-mode", "invalid-selection"])
def test_diagnostic_startup_still_refuses_invalid_configuration_before_app(
    mode: str,
) -> None:
    """Deferring seed consumption does not admit an unsupported mode or profile."""
    result = result_for(
        mode,
        fixture="tests.integration.local.runtime.diagnostics.input.transport.executable_fixtures.transport_startup",
    )
    assert result["application_not_started"] is True
    assert result["children_reaped"] is True
    assert result["socket_absent"] is True


@pytest.mark.parametrize(
    "mode",
    [
        "legacy-frontend-dispatch",
        "legacy-unknown-receiver",
        "legacy-old-manifest",
        "legacy-raw-command",
    ],
)
def test_legacy_dispatcher_opens_control_only_for_registered_receiver_routes(
    mode: str,
) -> None:
    """Non-receiver commands and obsolete commands never expose the endpoint."""
    result = result_for(mode)
    assert result == {"listener_absent": True, "socket_absent": True}


def test_bound_installed_receiver_owns_real_pad_across_credentialed_requests() -> None:
    """The actual admitted PID, not an asserted UID, creates/edges/closes the pad."""
    result = result_for("valid")
    replies = result["responses"]
    assert isinstance(replies, list)
    assert len(replies) == 3
    assert all(reply["ok"] is True for reply in replies)
    assert replies[0]["size"] == 0
    assert replies[1]["size"] > 0
    assert replies[2]["phase"] == "stopped"
    assert result["receiver_pid"] == result["actual_peer_pid"]
    assert result["pad_absent"] is True
    assert result["same_final"] is True


@pytest.mark.parametrize(
    "mode",
    [
        "unbound",
        "unsafe-mode",
        "expired",
        "wrong-command",
        "wrong-ancestor",
    ],
)
def test_receiver_refusal_precedes_kernel_allocation_and_preserves_same_final(
    mode: str,
) -> None:
    """A real app-UID peer cannot bypass binding, lease, installed role or ancestry."""
    result = result_for(mode)
    replies = result["responses"]
    assert isinstance(replies, list)
    assert len(replies) == 1
    assert replies[0]["ok"] is False
    assert result["pad_absent"] is True
    assert result["same_final"] is True
    assert result["receiver_pid"] is None


@pytest.mark.parametrize(
    ("mode", "reason"),
    [
        ("legacy-missing-sources", "exact owned pad/source/final"),
        ("legacy-wrong-command", "owned installed receiver"),
        ("legacy-extra-argv", "owned installed receiver"),
        ("legacy-early-complete", "Unknown legacy diagnostic request"),
        ("legacy-arbitrary-target", "Unknown legacy diagnostic request"),
    ],
)
def test_legacy_bound_socket_refuses_unowned_resources_before_destruction(
    mode: str, reason: str
) -> None:
    """Use actual confined Unix credentials, pidfds and socket teardown."""
    result = result_for(mode)
    replies = result["responses"]
    assert isinstance(replies, list)
    assert len(replies) == 1
    assert set(replies[0]) == {"ok", "error"}
    assert replies[0]["ok"] is False
    assert reason in replies[0]["error"]
    assert result["transport_absent"] is True
    assert result["sources_absent"] is True
    assert result["socket_absent"] is True
    assert result["listener_closed"] is True
    assert result["root_fds_closed"] is True


def test_legacy_socket_rejects_actual_root_peer_without_reply_or_authority() -> None:
    """A credentialed root client is not the bound capability-free app actor."""
    result = result_for("legacy-wrong-credentials")
    assert result["responses"] == []
    assert result["child_returncode"] != 0
    assert result["transport_absent"] is True
    assert result["sources_absent"] is True
    assert result["socket_absent"] is True
    assert result["listener_closed"] is True
    assert result["root_fds_closed"] is True


def test_failed_prepare_publishes_owned_durable_raw_receipt_and_closes_pad() -> None:
    """A public refused phase retains root evidence and reclaims real resources."""
    result = result_for("prepare-refusal")
    assert result["pad_absent"] is True
    assert result["same_final"] is True
    assert result["owner"] == [0, 0]
    assert result["mode"] == 0o600
    assert result["nlink"] == 1
    assert result["durable"] == result["runtime"]
    encoded = result["durable"]
    assert isinstance(encoded, str)
    receipt = json.loads(base64.b64decode(encoded, validate=True))
    assert receipt["status"] == "failed"
    assert receipt["cases"] == []
    assert receipt["preparation"] is None
    assert "requires restored stock default" in receipt["error"]


def test_failed_prepare_never_adopts_or_replaces_an_existing_root_result() -> None:
    """Root-owned but foreign output is not permission to overwrite prior proof."""
    result = result_for("prepare-foreign")
    encoded = result["durable"]
    assert isinstance(encoded, str)
    assert base64.b64decode(encoded, validate=True) == b"foreign root receipt\n"
    assert result["pad_absent"] is True
    assert result["same_final"] is True
