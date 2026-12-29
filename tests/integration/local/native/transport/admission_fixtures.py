"""Credentialed diagnostic subprocess receipts and independent cleanup proof."""

import base64
import json
import shutil
import subprocess
import sys

import pytest

from tests.integration.local.processes.privileged_coverage import fixture_command

FIXTURE = "tests.integration.local.runtime.diagnostics.input.transport.admission"


def fixture_process(
    mode: str, *, fixture: str = FIXTURE
) -> subprocess.CompletedProcess[bytes]:
    """Retain actual subprocess failure output as well as successful receipts."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip(
            "receiver admission requires noninteractive numeric credential fixture"
        )
    completed = subprocess.run(  # noqa: S603 - fixed owned fixture module under the explicit numeric-credential test launcher.
        fixture_command(sudo, sys.executable, "-m", fixture, mode),
        capture_output=True,
        check=False,
        timeout=45,
    )
    if completed.returncode and b"a password is required" in completed.stderr:
        pytest.skip("receiver admission needs noninteractive sudo")
    return completed


def result_for(mode: str, *, fixture: str = FIXTURE) -> dict[str, object]:
    """Use real credentials/Unix requests; model only installed/kernel boundaries."""
    completed = fixture_process(mode, fixture=fixture)
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    value: object = json.loads(completed.stdout)
    assert isinstance(value, dict)
    receipt = value.get("receipt")
    consumers = value.get("consumer_receipt")
    assert completed.stderr == b"", {
        "stderr": completed.stderr.decode("utf-8", "replace"),
        "root": {key: receipt.get(key) for key in ("status", "error")}
        if isinstance(receipt, dict)
        else None,
        "consumer_errors": consumers.get("errors")
        if isinstance(consumers, dict)
        else None,
    }
    return {str(key): item for key, item in value.items()}


def lifecycle_result(mode: str) -> dict[str, object]:
    """Exercise production transaction/generation, with real owned Unix actors."""
    return result_for(
        mode,
        fixture=(
            "tests.integration.local.runtime.diagnostics.input.transport."
            "executable_fixtures.transport_lifecycle"
        ),
    )


def retained_receipt(result: dict[str, object]) -> dict[str, object]:
    """Cross-check parsed root evidence against the actual retained bounded bytes."""
    encoded = result["durable_bytes"]
    assert isinstance(encoded, str)
    raw = base64.b64decode(encoded, validate=True)
    assert len(raw) <= 65536
    value: object = json.loads(raw)
    assert isinstance(value, dict)
    assert value == result["receipt"]
    return {str(key): item for key, item in value.items()}


def assert_independent_cleanup(result: dict[str, object]) -> None:
    """Every owned resource is observed absent even after one cleanup fault."""
    cleanup = result["cleanup"]
    assert isinstance(cleanup, dict)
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
        "root_fds_closed",
    ):
        assert cleanup[name] is True, (name, cleanup)


def assert_eight_case_evidence(receipt: dict[str, object]) -> None:
    """Require all raw identity, edge, destruction and integer deadline facts."""
    cases = receipt["cases"]
    assert isinstance(cases, list)
    assert [case["name"] for case in cases] == [
        "normal-native-initial",
        "normal-x11-active",
        "normal-native-return",
        "hold-source",
        "remove-source",
        "hold-final",
        "remove-final",
        "complete",
    ]
    preparation = receipt["preparation"]
    assert isinstance(preparation, dict)
    assert preparation["shortcut"]["events"] == {"1": [139], "2": []}
    for case in cases:
        assert case["status"] == "passed"
        assert case["final"] == preparation["final"]
        assert case["compositor"] == preparation["compositor"]
        assert case["admission"] == preparation["admission"]
        assert case["begin_monotonic_ns"] <= case["end_monotonic_ns"]
        assert case["pending_events"] == {"shortcut": [], "final": []}
    for case in cases[:3]:
        assert case["events"] == {
            "shortcut": [[1, 139, 1], [1, 139, 0]],
            "final": [[1, 57, 1], [1, 57, 0]],
        }
        assert case["active_keys"] == {"shortcut": [], "final": []}
    assert cases[3]["active_keys"] == {"shortcut": [139], "final": [57]}
    assert cases[4]["events"]["final"] == [[1, 57, 0]]
    assert cases[4]["active_keys"] == {"shortcut": [], "final": []}
    assert cases[5]["api"]["argv"] == [
        "/usr/bin/hotkeygen",
        "--send",
        "menu",
        "--send-delay",
        "5",
    ]
    assert cases[5]["events"] == {"shortcut": [], "final": [[1, 57, 1]]}
    assert cases[5]["active_keys"] == {"shortcut": [], "final": [57]}
    assert cases[4]["removal"]["creator"] == preparation["shortcut"]["child"]
    assert cases[6]["removal"]["creator"] == preparation["final"]["creator"]
    for case in (cases[4], cases[6]):
        removal = case["removal"]
        assert removal["returncode"] == -9
        assert removal["signal"] == 9
        assert removal["creator_descriptors_before"]
        assert removal["creator_descriptors_after"] == []
        assert removal["enodev"] is True
        assert removal["reader_result"]["errno"] == 19
        assert (
            0
            <= removal["disappeared_monotonic_ns"] - case["begin_monotonic_ns"]
            <= 2_000_000_000
        )
        assert removal["disappeared_monotonic_ns"] <= case["end_monotonic_ns"]
        assert all(row["identity"] is None for row in removal["kernel_after"].values())
    assert (
        cases[4]["removal"]["input_fds_before"]
        == cases[4]["removal"]["input_fds_after"]
    )
    assert cases[6]["removal"]["input_fds_before"] == preparation["admission"]
    assert cases[6]["removal"]["input_fds_after"] == []
    assert cases[6]["removal"]["log_lines"] == ["event92 batocera hotkeys removed"]
    completed_ns = cases[6]["removal"]["observation_completed_monotonic_ns"]
    assert isinstance(completed_ns, int)
    assert (
        cases[6]["removal"]["disappeared_monotonic_ns"]
        <= completed_ns
        <= cases[6]["end_monotonic_ns"]
    )
    assert 0 <= completed_ns - cases[6]["begin_monotonic_ns"] <= 2_000_000_000
    assert cases[-1]["events"] == {"shortcut": [], "final": []}
    assert cases[-1]["device_removed"] == {"shortcut": True, "final": True}
