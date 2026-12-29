"""Retain exact kernel phases, helper execution and strict host admission."""

import base64
import json
import os
import signal

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.validation.transport_proof import (
    validate_native_transport,
)
from batocera_gow.runtime.diagnostics.input.transport import contracts as diagnostic
from tests.integration.local.native.transport.admission_fixtures import (
    assert_eight_case_evidence,
    assert_independent_cleanup,
    lifecycle_result,
    retained_receipt,
)


def test_pointer_service_reads_original_edges_without_injection() -> None:
    """Use the same credentialed service and independent pipe-backed device readers."""
    result = lifecycle_result("pointer-observation")
    assert record(result["arm"])["ok"] is True
    opened = record(record(result["pre_release"])["pointer_armed"])
    assert {role: record(item)["status"] for role, item in opened.items()} == {
        "pad": "armed",
        "shortcut": "armed",
        "final": "armed",
    }
    identities = {
        tuple(sequence(record(item)["node_identity"])) for item in opened.values()
    }
    assert len(identities) == 3
    assert record(result["finish"])["armed"] == opened
    for sample, expected in (
        (
            record(result["pre_release"])["pointer_before_release"],
            {"pad": [[316, 1], [304, 1]], "shortcut": [[139, 1]], "final": [[272, 1]]},
        ),
        (
            record(result["finish"])["after_action"],
            {"pad": [[304, 0], [316, 0]], "shortcut": [[139, 0]], "final": [[272, 0]]},
        ),
    ):
        for role, keys in expected.items():
            item = record(record(sample)[role])
            assert item["coverage"] == "drained"
            assert item["frames"] == [{"keys": keys, "syn_us": 10}]
    assert result["edges"] == [[1, 316, 1], [1, 304, 1], [1, 304, 0], [1, 316, 0]]
    assert_independent_cleanup(result)


@pytest.mark.parametrize(
    "mode",
    [
        "complete",
        "wrong-peer",
        "no-post-final-edges",
        "completed-exit",
        "delayed-final-observation",
    ],
)
def test_public_receiver_completes_exact_eight_with_owned_kernel_boundary_lifetimes(
    mode: str,
) -> None:
    """Literal MENU/SPACE and cleanup come from process/FD/file observations."""
    result = lifecycle_result(mode)
    receipt = retained_receipt(result)
    assert result["durable_owner"] == [0, 0]
    assert result["durable_mode"] == 0o600
    assert result["durable_nlink"] == 1
    assert receipt["status"] == "passed"
    assert_eight_case_evidence(receipt)
    if mode == "wrong-peer":
        wrong_peer = result["wrong_peer"]
        assert isinstance(wrong_peer, dict)
        assert wrong_peer["ok"] is False
    if mode == "no-post-final-edges":
        post_final = result["post_final"]
        assert isinstance(post_final, dict)
        assert post_final["ok"] is False
        assert result["post_final_edge_delta"] == 0
    if mode == "completed-exit":
        exited = result["completed_exit"]
        assert isinstance(exited, dict)
        assert exited == {
            "returncode": 0,
            "loop_poll": None,
            "wait_status": 0,
            "wait_stderr": "",
            "compositor_live": False,
            "settled_live": False,
            "completion_refusal": None,
            "stale_refusal": "Owned compositor identity changed",
            "replacement_refusal": "Owned compositor identity changed",
            "receipt_unchanged": True,
        }
    assert_independent_cleanup(result)
    cleanup = result["cleanup"]
    assert isinstance(cleanup, dict)
    assert cleanup["errors"] == []
    assert result["compositor_returncode"] == 0


def test_legacy_root_and_consumers_cross_strict_host_boundary() -> None:
    """Six live phases survive; modeled absence cannot qualify terminal delivery."""
    previous = os.umask(0o077)
    try:
        result = lifecycle_result("legacy-no-session")
    finally:
        os.umask(previous)
    receipt = retained_receipt(result)
    app = record(result["consumer_receipt"])
    encoded = result["consumer_bytes"]
    assert isinstance(encoded, str)
    assert json.loads(base64.b64decode(encoded, validate=True)) == app
    assert_independent_cleanup(result)
    assert receipt["status"] == "terminal-fault"
    root_cases = [record(row) for row in sequence(receipt["cases"])]
    app_cases = [record(row) for row in sequence(app["cases"])]
    assert [row["name"] for row in root_cases] == list(diagnostic.TRANSPORT_CASES[:-1])
    assert all(row["status"] == "passed" for row in root_cases[:6])
    assert all(row["status"] == "passed" for row in app_cases[:6])
    assert app["not_run_cases"] == ["complete"]
    assert app["status"] == "failed"
    assert app_cases[-1]["status"] == "failed"
    assert record(app_cases[-1]["terminal_observation"])["parent_stopped_ns"] is None
    terminal = root_cases[-1]
    removal = record(terminal["removal"])
    assert removal["signal"] == signal.SIGKILL
    assert removal["root_wait"] == "not-child"
    assert removal["root_reaped"] is False
    assert removal["creator_absent"] is True
    assert "returncode" not in removal
    assert "worker_reader_closed" not in removal
    prepared = record(receipt["preparation"])
    binding = record(receipt["binding"])
    receiver = record(app["receiver"])
    final = record(prepared["final"])
    expected = {
        **binding,
        "release": "43.1",
        "backend": "x11",
        "worker": prepared["worker"],
        "final_source": final["source"],
        "final_creator_start": record(final["creator"])["start"],
        "initial_input_fds": [
            record(row)["fd"] for row in sequence(prepared["admission"])
        ],
        "uid": 1000,
        "gid": 1000,
        "groups": [1000],
        "render_node": "/dev/dri/renderD128",
        "receiver_ancestor": result["broker_pid"],
        "display": ":0",
        "producer": {"width": 320, "height": 240, "refresh": 60},
    }
    evidence = {
        "binding": binding,
        "consumers": app,
        "root": {
            "binding": binding,
            "receipt": receipt,
            "observation": {
                "source": "root-owned-durable-control",
                "control": binding["control"],
            },
        },
    }
    assert receiver["ancestor"] == result["broker_pid"]
    with pytest.raises(NativeError):
        validate_native_transport(evidence, expected=expected)
    assert record(prepared["shortcut"])["app_wait_required"] is True
    assert app["prepare"] == prepared
    # This fixture has no LegacySession supervision. Even exact container
    # absence cannot manufacture a required-process failure or XTEST release.
    observation = record(evidence["root"])
    evidence["root"] = observation
    observation["terminal_lifecycle"] = {"container": "absent"}
    with pytest.raises(NativeError):
        validate_native_transport(evidence, expected=expected)
    app_cases[-1]["held_release"] = "missing"
    with pytest.raises(NativeError):
        validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    ("mode", "helper_accepted"),
    [
        ("legacy-helper-exec", True),
        ("legacy-helper-exec-neutral", False),
        ("legacy-helper-exec-extra-key", False),
    ],
)
def test_legacy_helper_receipt_observes_bound_executable_after_real_exec(
    mode: str, *, helper_accepted: bool
) -> None:
    """Final SPACE delivery cannot substitute for exactly MENU held by the helper."""
    result = lifecycle_result(mode)
    receipt = retained_receipt(result)
    transition = record(result["helper_exec"])
    before = record(transition["before"])
    after = record(transition["after"])
    assert before["executable_inode"] != after["executable_inode"]
    assert {
        key: value for key, value in before.items() if key != "executable_inode"
    } == {key: value for key, value in after.items() if key != "executable_inode"}
    cases = [record(row) for row in sequence(receipt["cases"])]
    assert [row["name"] for row in cases[:6]] == list(diagnostic.TRANSPORT_CASES[:6])
    assert all(row["status"] == "passed" for row in cases[:5])
    hold_final = cases[5]
    assert hold_final["events"] == {"shortcut": [], "final": [[1, 57, 1]]}
    api = record(hold_final["api"])
    if helper_accepted:
        assert hold_final["status"] == "passed"
        assert hold_final["active_keys"] == {"shortcut": [], "final": [57]}
        assert api["process"] == record(api["helper_source"])["creator"] == after
    else:
        assert cases[-1] == hold_final
        assert receipt["status"] == hold_final["status"] == "failed"
        assert hold_final["error"] == "Legacy send helper source/held state differs"
        assert "helper_source" not in api
    assert_independent_cleanup(result)
    assert record(result["cleanup"])["errors"] == []
