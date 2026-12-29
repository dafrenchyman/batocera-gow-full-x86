"""Credentialed legacy request refusal and independently retained cleanup facts."""

import signal

import pytest

from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    object_record,
    object_rows,
)
from tests.integration.local.native.transport.admission_fixtures import (
    assert_independent_cleanup,
    lifecycle_result,
    result_for,
    retained_receipt,
)


@pytest.mark.parametrize(
    "mode",
    [
        "legacy-no-session",
        "legacy-stuck-source",
        "legacy-early-complete",
        "legacy-replay",
    ],
)
def test_legacy_bound_socket_preserves_live_phases_and_required_shutdown_refusal(
    mode: str,
) -> None:
    """Retain real legacy inputs without fabricating required-parent supervision."""
    result = lifecycle_result(mode)
    receipt = retained_receipt(result)
    assert receipt["release"] == "43.1"
    assert receipt["backend"] == "x11"
    assert receipt["observer_kind"] == "worker-xtest"
    assert receipt["native_subfacts"] == {
        "wayland": "not-applicable",
        "labwc_admission": "not-applicable",
        "labwc_removal_log": "not-applicable",
    }
    assert "compositor" not in receipt
    if mode == "legacy-no-session":
        assert_legacy_terminal_refusal(result, receipt)
    else:
        assert_legacy_failure(mode=mode, result=result, receipt=receipt)
    assert_independent_cleanup(result)


def assert_legacy_terminal_refusal(
    result: dict[str, object], receipt: dict[str, object]
) -> None:
    """Keep six live phases and terminal facts without claiming absent supervision."""
    assert receipt["status"] == "terminal-fault", {
        "root_error": receipt.get("error"),
        "root_cases": [
            {key: row.get(key) for key in ("name", "status", "error")}
            for row in object_rows(receipt["cases"])
        ],
        "consumer_errors": object_record(result["consumer_receipt"]).get("errors"),
    }
    cases = object_rows(receipt["cases"])
    assert [row["name"] for row in cases] == [
        "normal-native-initial",
        "normal-x11-active",
        "normal-native-return",
        "hold-source",
        "remove-source",
        "hold-final",
        "remove-final",
    ]
    assert all(row["status"] == "passed" for row in cases[:6])
    assert cases[-1]["status"] == "terminal-fault"
    assert cases[-1]["lifecycle"] == "required-daemon-terminal-fault"
    source_removal = object_record(cases[4]["removal"])
    final_removal = object_record(cases[6]["removal"])
    assert object_record(cases[4]["events"])["final"] == [[1, 57, 0]]
    assert source_removal["root_wait"] == "not-child"
    assert source_removal["root_reaped"] is False
    source_wait = object_record(result["source_wait"])
    assert source_wait["returncode"] == -9
    assert source_wait["forced_kill"] is False
    api = object_record(cases[5]["api"])
    assert api["injection_kind"] == "stock43-send-helper-source"
    helper_creator = object_record(object_record(api["helper_source"])["creator"])
    helper_process = object_record(api["process"])
    assert {key: helper_creator[key] for key in ("pid", "start")} == {
        key: helper_process[key] for key in ("pid", "start")
    }
    assert final_removal["signal"] == signal.SIGKILL
    assert final_removal["root_wait"] == "not-child"
    assert final_removal["root_reaped"] is False
    assert final_removal["creator_absent"] is True
    assert final_removal["creator_descriptors_after"] == []
    assert final_removal["shutdown_observation"] == "pending-independent-host"
    assert "worker_reader_closed" not in final_removal
    assert "input_fds_after" not in final_removal
    assert source_removal["enodev"] is True
    assert final_removal["enodev"] is True
    assert cases[-1]["active_keys"] == {"shortcut": [], "final": []}
    assert_legacy_terminal_consumers(result, receipt)


@pytest.mark.parametrize(
    ("damage", "error"),
    [
        ("missing-command", "Native input-service request refused: missing result"),
        ("wrong-command", "Native input-service request refused: missing result"),
        ("refused", "Native input-service request refused: fixture wire refusal"),
        ("malformed", "Shortcut control requires an object"),
    ],
)
def test_legacy_real_consumer_rejects_corrupt_preparation_before_any_phase(
    damage: str, error: str
) -> None:
    """Wire corruption cannot turn the real Broker's preparation into acceptance."""
    result = lifecycle_result("legacy-reply-" + damage)
    receipt = retained_receipt(result)
    consumers = object_record(result["consumer_receipt"])
    assert consumers["status"] == "failed"
    assert consumers["errors"] == [error]
    assert consumers["cases"] == []
    assert receipt["cases"] == []
    assert consumers["cleanup"] == {"status": "passed", "errors": []}
    assert_independent_cleanup(result)


@pytest.mark.parametrize(
    ("mode", "accepted", "error_type"),
    [
        ("valid", True, None),
        ("missing-command", False, "RuntimeError"),
        ("wrong-command", False, "RuntimeError"),
        ("refused", False, "RuntimeError"),
        ("malformed", False, "ValueError"),
        ("closed", False, "RuntimeError"),
        ("wrong-owner", False, "PermissionError"),
        ("wrong-uid", False, "PermissionError"),
        ("stale-owner", False, "PermissionError"),
    ],
)
def test_production_request_retains_reply_and_pinned_root_authentication(
    mode: str, *, accepted: bool, error_type: str | None
) -> None:
    """Real SO_PEERCRED must match the live root owner before PID1 mapping."""
    result = result_for(
        mode,
        fixture="tests.integration.local.runtime.diagnostics.input.transport.executable_fixtures.transport_request",
    )
    assert result["accepted"] is accepted
    if accepted:
        assert object_record(result["response"])["phase"] == "prepared"
    else:
        assert result["error_type"] == error_type
    assert result["server_reaped"] is True
    assert result["socket_absent"] is True


def assert_legacy_terminal_consumers(
    result: dict[str, object], receipt: dict[str, object]
) -> None:
    """Require honest missing-parent-stop refusal and independently closed children."""
    cases = object_rows(receipt["cases"])
    consumers = object_record(result["consumer_receipt"])
    assert consumers["status"] == "failed"
    assert consumers["errors"]
    app_cases = object_rows(consumers["cases"])
    assert all(row["status"] == "passed" for row in app_cases[:6])
    assert app_cases[-1]["status"] == "failed"
    assert consumers["not_run_cases"] == ["complete"]
    timing = object_record(app_cases[-1]["terminal_observation"])
    assert timing["parent_stopped_ns"] is None
    before = timing["before_ns"]
    deadline = timing["deadline_ns"]
    after = object_record(app_cases[-1]["phase_boundary"])["after_ns"]
    assert isinstance(before, int)
    assert isinstance(deadline, int)
    assert isinstance(after, int)
    assert deadline - before == 2_000_000_000
    assert after >= deadline
    assert consumers["binding"] == receipt["binding"]
    assert [row["name"] for row in object_rows(consumers["cases"])] == [
        row["name"] for row in cases
    ]
    receiver = object_record(consumers["receiver"])
    assert receiver["pid"] == object_record(receipt["peer"])["pid"]
    assert receiver["ancestor"] == result["broker_pid"]
    assert receiver["ancestor"] != object_record(receipt["worker"])["pid"]
    assert consumers["cleanup"] == {"status": "passed", "errors": []}
    exits = object_record(consumers["exits"])
    assert set(exits) == {"foreground", "cover"}
    assert all(
        object_record(row)["returncode"] == 0
        and object_record(row)["forced_kill"] is False
        for row in exits.values()
    )


def assert_legacy_failure(
    mode: str, result: dict[str, object], receipt: dict[str, object]
) -> None:
    """Reject completion after lost releases, premature completion or replay."""
    assert not any(
        row["name"] == "complete" and row["status"] == "passed"
        for row in object_rows(receipt["cases"])
    )
    if mode == "legacy-stuck-source":
        # ConsumerDiagnostic aborts its already failed root lease in finally;
        # the failed removal record and exact lost-release error must survive.
        consumers = object_record(result["consumer_receipt"])
        cases = object_rows(receipt["cases"])
        diagnostic = {
            "root_status": receipt["status"],
            "root_error": receipt.get("error"),
            "root_cases": [
                {key: row.get(key) for key in ("name", "status", "error", "events")}
                for row in cases
            ],
            "consumer_errors": consumers.get("errors"),
        }
        assert receipt["status"] == "aborted", diagnostic
        error = "Transport stock events or exact held state differ"
        assert receipt["error"] == error, diagnostic
        assert [row["name"] for row in cases] == [
            "normal-native-initial",
            "normal-x11-active",
            "normal-native-return",
            "hold-source",
            "remove-source",
        ], diagnostic
        assert all(row["status"] == "passed" for row in cases[:-1]), diagnostic
        assert cases[-1]["status"] == "failed", diagnostic
        assert cases[-1]["error"] == error, diagnostic
        assert object_record(cases[-1]["events"])["final"] == [], diagnostic
        assert consumers["status"] == "failed", diagnostic
        assert consumers["errors"] == [
            "Native input-service request refused: " + error
        ], diagnostic
    else:
        assert receipt["status"] == "failed"
        assert "repeated or out of order" in str(receipt["error"])
        if mode == "legacy-replay":
            replay_cases = object_rows(receipt["cases"])
            assert replay_cases[0]["name"] == "normal-native-initial"
            assert replay_cases[0]["status"] == "passed"
