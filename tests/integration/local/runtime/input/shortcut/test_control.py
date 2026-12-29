"""Exercise owned CLI transitions and real Unix peers without kernel input."""

import array
import json
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.input.shortcut.protocol import packet, target_events
from tests.integration.local.processes.privileged_coverage import fixture_command

FIXTURE = "tests.integration.local.runtime.input.shortcut.executable_fixtures.control"


@pytest.mark.parametrize(
    "mode", ["confined", "unconfined", "root", "root-group", "bounding-ceiling"]
)
def test_actual_unix_credentials_admit_only_permanently_confined_app(mode: str) -> None:
    """Same UID alone cannot authorize a stock service operation."""
    result = run_fixture(mode)
    assert result["accepted"] is (mode == "confined")
    if mode == "confined":
        assert result["peer_pid"] == result["expected_pid"]
        assert result["live"] is True
    if mode in {"root-group", "bounding-ceiling"}:
        status = result["status"]
        assert isinstance(status, dict)
        assert status["NoNewPrivs"] == "1"
        assert ("0" in status["Groups"].split()) is (mode == "root-group")
        assert (int(status["CapBnd"], 16) != 0) is (mode == "bounding-ceiling")


def test_custom_command_exec_cannot_regain_root_or_bounding_capabilities() -> None:
    """Actual exec keeps numeric identity, NNP and all five empty capsets."""
    result = run_fixture("command")
    assert result["uids"] == [1000, 1000, 1000]
    assert result["gids"] == [1000, 1000, 1000]
    assert result["groups"] == [1000]
    capsets = ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
    assert result["caps"] == dict.fromkeys(capsets, 0)
    assert result["nnp"] == 1
    assert result["root_restore_denied"] is True


def run_fixture(mode: str, *, umask: int = -1) -> dict[str, object]:
    """Run a bounded root fixture which creates no device, mount or namespace."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("real numeric credential fixture requires sudo")
    result = subprocess.run(  # noqa: S603 - fixed sudo/interpreter/fixture path, closed mode argument.
        fixture_command(sudo, sys.executable, "-m", FIXTURE, mode),
        capture_output=True,
        timeout=35,
        check=False,
        umask=umask,
    )
    if result.returncode and b"a password is required" in result.stderr:
        pytest.skip("real numeric credential fixture needs noninteractive sudo")
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert result.stderr == b""
    value: object = json.loads(result.stdout)
    assert isinstance(value, dict)
    return {str(key): item for key, item in value.items()}


def test_owned_control_restarts_fresh_growth_and_cleans_partial_failure() -> None:
    """Real files/FDs observe lifecycle ownership around modeled kernel creation."""
    result = run_fixture("transitions")
    states = result["states"]
    assert isinstance(states, list)
    assert states == [
        {
            "state": {
                "schema": 1,
                "generation": 1,
                "phase": "running",
                "uid": 1000,
                "gid": 1000,
                "modeled_capabilities": "139",
            },
            "resources": ["owned-generation-1"],
        },
        {
            "state": {
                "schema": 1,
                "generation": 2,
                "phase": "running",
                "uid": 1000,
                "gid": 1000,
                "modeled_capabilities": "139,114",
            },
            "resources": ["owned-generation-2"],
        },
        {
            "state": {
                "schema": 1,
                "generation": 2,
                "phase": "stopped",
                "uid": 1000,
                "gid": 1000,
            },
            "resources": [],
        },
        {
            "state": {
                "schema": 1,
                "generation": 2,
                "phase": "stopped",
                "uid": 1000,
                "gid": 1000,
            },
            "resources": [],
        },
    ]
    assert result["constructor_failure_refused"] is True
    assert result["failed_resources"] == []
    assert result["same_final"] is True


@pytest.mark.parametrize(
    "data", [b"[]", b'{"command":"start","command":"clear"}', b'{"command":']
)
def test_control_refuses_nonobjects_duplicate_fields_and_partial_json(
    data: bytes,
) -> None:
    """An ambiguous request cannot select an operation by JSON parser accident."""
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, child:
        parent.send(data)
        # Malformed packets share ValueError; parser wording is not the protocol.
        with pytest.raises(ValueError):  # noqa: PT011
            packet(child)


def test_control_refuses_truncated_packets_and_transferred_descriptors() -> None:
    """Neither a valid JSON prefix nor ancillary rights cross this boundary."""
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, child:
        parent.send(b" " * 65536 + b"{}")
        with pytest.raises(RuntimeError, match="oversized"):
            packet(child)
        with Path("/dev/null").open("rb") as control:
            parent.sendmsg(
                [b"{}"],
                [
                    (
                        socket.SOL_SOCKET,
                        socket.SCM_RIGHTS,
                        array.array("i", [control.fileno()]),
                    )
                ],
            )
            with pytest.raises(RuntimeError):
                packet(child)


@pytest.mark.parametrize(
    "value",
    [
        None,
        {"1": [True], "2": []},
        {"1": [768], "2": []},
        {"1": [], "2": [16]},
        {"1": [139, 139], "2": []},
        {"1": [], "2": [], "0": []},
    ],
)
def test_invalid_or_broadened_target_capabilities_refuse(value: object) -> None:
    """No caller can turn an empty or malformed union into speculative allkeys."""
    with pytest.raises(ValueError, match="Stock shortcut"):
        target_events(value)


def test_empty_target_union_stays_empty_not_an_allkeys_default() -> None:
    """The two truthy stock event keys do not imply a usable kernel output."""
    assert target_events({"1": [], "2": []}) == {"1": [], "2": []}
    assert target_events({"1": [139, 114], "2": [1, 0]}) == {
        "1": [114, 139],
        "2": [0, 1],
    }


@pytest.mark.parametrize(
    ("mode", "output", "retained"),
    [
        ("parent-inactive", "inactive-no-output", True),
        ("parent-action-only", "action-only", True),
        ("parent-inactive-no-target", "inactive-no-output", False),
        ("parent-action-only-no-target", "action-only", False),
        ("parent-usable", "usable", True),
    ],
)
def test_real_parent_consumes_helper_receipt_and_owns_exact_lifecycle(
    mode: str, output: str, *, retained: bool
) -> None:
    """Real parent lifecycle methods consume the real helper's protocol packets."""
    result = run_fixture(mode)
    state = result["state"]
    assert isinstance(state, dict)
    assert state["phase"] == "running"
    assert state["output"] == output
    assert state["events"] == {"1": [57] if output == "usable" else [], "2": []}
    assert (state["creator"] is not None) is retained
    assert state["sysname"] == ("input91" if retained else None)
    assert state["event"] == ("/dev/input/event91" if retained else None)
    assert state["devt"] == (3419 if retained else None)
    assert bool(state["node_identity"]) is retained
    assert result["running_notifications"] == (["add"] if output == "usable" else [])
    assert result["notifications"] == (["add", "remove"] if output == "usable" else [])
    assert result["prepared_absent"] is True
    assert result["socket_absent"] is True
    assert result["grant_absent"] is True
    assert result["reaped"] is True
    assert result["same_final"] is True
    actions = result["actions"]
    assert isinstance(actions, list)
    assert "stock-run" in actions
    if retained:
        assert actions[-2:] == ["reader-close", "creator-close"]
        assert "active-keys" in actions
        assert "syn" in actions
    else:
        assert "stock-warning" in actions
        assert "creator-close" not in actions


@pytest.mark.parametrize(
    "mode",
    [
        "disconnect-before-request",
        "disconnect-peer-gone",
        "disconnect-before-dispatch",
        "disconnect-after-start",
        "disconnect-after-stop",
        "disconnect-after-clear",
    ],
)
def test_dead_real_control_client_never_retires_session_or_unrelated_generation(
    mode: str,
) -> None:
    """Committed operations persist; a dead pre-dispatch peer does nothing."""
    result = run_fixture(mode)
    before, after = result["before"], result["after"]
    assert isinstance(before, dict)
    assert isinstance(after, dict)
    assert result["same_final"] is True
    if mode == "disconnect-after-start":
        assert after["generation"] == 2
        assert after["phase"] == "running"
        assert after["child"] != before["child"]
    elif mode == "disconnect-after-stop":
        assert after["generation"] == 1
        assert after["phase"] == "stopped"
    else:
        assert after == before
    assert result["prepared_exists"] is (mode != "disconnect-after-clear")
    assert result["running_children"] == (
        0 if mode in ("disconnect-after-stop", "disconnect-after-clear") else 1
    )
    assert result["cleanup_reaped"] is True
    assert result["cleanup_grants_absent"] is True
    assert result["cleanup_socket_absent"] is True
    assert result["cleanup_control_absent"] is True


@pytest.mark.parametrize("mode", ["clear-owned", "clear-preserve"])
def test_stopped_real_generation_clears_only_unchanged_prepared_files(
    mode: str,
) -> None:
    """Actual helper main clears captured app-owned JSON, never later replacements."""
    result = run_fixture(mode)
    records = result["records"]
    assert isinstance(records, list)
    assert [record["name"] for record in records] == [
        f"event{number}.json" for number in range(1, 7)
    ]
    assert result["remaining"] == (
        [
            "event2.json",
            "event3.json",
            "event4.json",
            "event5.json",
            "event6.json",
            "unknown.json",
        ]
        if mode == "clear-preserve"
        else []
    )
    if mode == "clear-preserve":
        assert result["saved"] == '{"actions":[]}'
        assert result["changed"] == '{"actions":["new"]}'
        assert result["unknown"] == "unknown"
        assert result["symlink"] is True
    for observation in (
        "same_final",
        "reaped",
        "control_absent",
        "socket_absent",
        "grants_absent",
        "fds_closed",
    ):
        assert result[observation] is True


@pytest.mark.parametrize(
    "mode",
    [
        "prepared-count",
        "prepared-total",
        "prepared-size",
        "prepared-owner",
        "prepared-links",
    ],
)
def test_unsafe_prepared_files_refuse_before_stock_construction(mode: str) -> None:
    """Private creation modes still reach count, byte, owner and link refusals."""
    result = run_fixture(mode, umask=0o077)
    assert result["error_type"] == "RuntimeError"
    assert result["actions"] == ["confine"]
    for observation in (
        "unchanged",
        "same_final",
        "inactive",
        "reaped",
        "control_absent",
        "socket_absent",
        "grants_absent",
        "fds_closed",
    ):
        assert result[observation] is True
