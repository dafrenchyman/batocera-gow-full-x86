"""Observe receiver role admission and exact owned creator FD destruction."""

import base64
import errno
import json
import os
import pty
import shutil
import signal
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from batocera_gow.host.native_remote import NativeError, record, sequence
from batocera_gow.host.native_transport import validate_native_transport
from batocera_gow.runtime import native_transport_diagnostic as diagnostic
from batocera_gow.runtime.input_transport import OwnedProcess
from tests.integration.local.privileged_coverage import fixture_command

FIXTURE = "tests.integration.local.native_executable_fixtures.transport_admission"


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


@pytest.mark.parametrize("profile", ["43", "43-inherited", "receiver"])
def test_receiver_starts_before_seed_and_rechecks_each_real_grant(profile: str) -> None:
    """Cross startup and real legacy peers, including inherited ceiling/groups."""
    result = result_for(
        profile,
        fixture="tests.integration.local.native_executable_fixtures.transport_startup",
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
        fixture="tests.integration.local.native_executable_fixtures.transport_startup",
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


def test_creator_scan_closes_every_retained_copy_but_no_foreign_descriptor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only UI_GET_SYSNAME is modeled; FD duplication/closure and pidfd are real."""
    master, creator = pty.openpty()
    copies = [creator, os.dup(creator), os.dup(creator)]
    foreign = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    identity = os.fstat(creator)

    def kernel_sysname(descriptor: int) -> str:
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino, info.st_rdev) == (
            identity.st_dev,
            identity.st_ino,
            identity.st_rdev,
        ):
            return "input-receiver-owned"
        raise OSError(errno.ENOTTY, "not the modeled creator")

    monkeypatch.setattr(diagnostic, "sysname", kernel_sysname)
    try:
        with closing(OwnedProcess(os.getpid())) as pin:
            before = diagnostic.creator_descriptors(pin, "input-receiver-owned")
            actual: list[int] = []
            for row in before:
                descriptor = row["fd"]
                assert type(descriptor) is int
                actual.append(descriptor)
            assert sorted(actual) == sorted(copies)
            closed = diagnostic.close_creator_duplicates("input-receiver-owned")
            assert sorted(closed) == sorted(copies)
            assert diagnostic.creator_descriptors(pin, "input-receiver-owned") == []
        for descriptor in copies:
            with pytest.raises(OSError, match="Bad file descriptor") as error:
                os.fstat(descriptor)
            assert error.value.errno == errno.EBADF
        assert os.fstat(foreign).st_rdev == Path("/dev/null").stat().st_rdev
    finally:
        for descriptor in [*copies, master, foreign]:
            try:
                os.close(descriptor)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise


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


def test_readonly_context_state_pins_actual_inode_bytes_and_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual persisted file changes remain visible without app write authority."""
    path = tmp_path / "hotkeygen.state"
    monkeypatch.setattr(diagnostic, "CONTEXT_PATH", path)
    assert diagnostic.context_file(os.getuid()) is None
    raw = b'{"context":{"name":"trial","keys":{"menu":"KEY_SPACE"}}}\n'
    path.write_bytes(raw)
    first = diagnostic.context_file(os.getuid())
    assert first is not None
    info = path.stat()
    assert first["identity"] == [info.st_dev, info.st_ino]
    assert first["uid"] == os.getuid()
    encoded = first["bytes_base64"]
    assert isinstance(encoded, str)
    assert base64.b64decode(encoded, validate=True) == raw
    assert first["value"] == {
        "context": {"name": "trial", "keys": {"menu": "KEY_SPACE"}}
    }
    path.write_bytes(raw.replace(b"trial", b"other"))
    second = diagnostic.context_file(os.getuid())
    assert second is not None
    assert second["identity"] == first["identity"]
    assert second["bytes_base64"] != first["bytes_base64"]
    path.chmod(0o666)
    with pytest.raises(PermissionError, match="ownership"):
        diagnostic.context_file(os.getuid())


def test_readonly_stock_context_refuses_symlinks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An expected basename cannot redirect the privileged observer elsewhere."""
    target = tmp_path / "keep"
    raw = b'{"context":{"name":"keep","keys":{}}}\n'
    target.write_bytes(raw)
    path = tmp_path / "hotkeygen.state"
    path.symlink_to(target)
    monkeypatch.setattr(diagnostic, "CONTEXT_PATH", path)
    with pytest.raises(OSError, match=os.strerror(errno.ELOOP)) as refused:
        diagnostic.context_file(os.getuid())
    assert refused.value.errno == errno.ELOOP
    assert target.read_bytes() == raw


def test_readonly_stock_context_refuses_replacement_during_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual atomic replacement cannot join old bytes to a new file identity."""
    path = tmp_path / "hotkeygen.state"
    path.write_bytes(b'{"context":{"name":"first","keys":{}}}\n')
    replacement = tmp_path / "replacement"
    replacement.write_bytes(b'{"context":{"name":"second","keys":{}}}\n')
    identity = path.stat().st_dev, path.stat().st_ino
    original_read = os.read

    def replace_after_read(descriptor: int, size: int) -> bytes:
        content = original_read(descriptor, size)
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino) == identity:
            replacement.replace(path)
        return content

    monkeypatch.setattr(diagnostic, "CONTEXT_PATH", path)
    monkeypatch.setattr(os, "read", replace_after_read)
    with pytest.raises(RuntimeError, match="changed during ownership observation"):
        diagnostic.context_file(os.getuid())
    assert not replacement.exists()
    assert json.loads(path.read_bytes())["context"]["name"] == "second"


def lifecycle_result(mode: str) -> dict[str, object]:
    """Exercise production transaction/generation, with real owned Unix actors."""
    return result_for(
        mode,
        fixture="tests.integration.local.native_executable_fixtures.transport_lifecycle",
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
        fixture="tests.integration.local.native_executable_fixtures.transport_lifecycle",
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
