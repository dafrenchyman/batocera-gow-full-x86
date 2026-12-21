"""Exercise bounded parent remote capture, cleanup and delivered error envelopes."""

import base64
import errno
import fcntl
import json
import os
import shutil
import stat
import sys
import uuid
from importlib.resources import files
from pathlib import Path

import pytest

from batocera_gow.host import parent_input_remote as remote
from batocera_gow.host.integration_recovery import reconcile_run
from batocera_gow.host.integration_results import RunContext
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_integration import SSHTransport
from batocera_gow.host.native_remote import record, sequence
from batocera_gow.host.native_request import RequestError, exchange
from batocera_gow.host.qualification_checks import ParentInputChecks
from batocera_gow.host.ssh_config import SSHConfig

FIXTURE = (
    Path(__file__).with_name("qualification_executable_fixtures")
    / "parent_remote_process.py"
)
IMAGE = "sha256:" + "a" * 64
OWNER = "1" * 32


def configure_driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> dict[str, object]:
    """Replace only native host admission with a real local Docker-protocol child."""
    executable = tmp_path / "docker"
    shutil.copyfile(FIXTURE, executable)
    executable.chmod(0o700)
    monkeypatch.setenv(
        "PATH",
        str(Path(sys.executable).parent)
        + os.pathsep
        + str(tmp_path)
        + os.pathsep
        + os.environ.get("PATH", ""),
    )
    monkeypatch.setenv("PARENT_REMOTE_FIXTURE_ROOT", str(tmp_path))
    monkeypatch.setenv("PARENT_REMOTE_FIXTURE_MODE", mode)
    monkeypatch.setattr(remote, "driver_docker", lambda: str(executable))
    monkeypatch.setattr(remote, "native_arguments", lambda _docker, _request: [])
    return {
        "owner": OWNER,
        "image": IMAGE,
        "build_id": "f" * 32,
        "required_cases": 1,
        "selected_cases": ["test_parent_pointer[wayland]"],
        "debug": "0",
        "render_node": "/dev/dri/renderD128",
        "files": {
            "src/driver.py": base64.b64encode(b"# maintained fixture input\n").decode()
        },
    }


def operations(tmp_path: Path) -> list[list[str]]:
    """Read actual external invocations after they changed modeled Docker state."""
    return [
        json.loads(line)
        for line in (tmp_path / "operations.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]


def test_parent_query_retains_nonzero_exit_operands_and_unmatched_private_bytes() -> (
    None
):
    """An actual failing child is not flattened to a generic Docker boolean."""
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.command([sys.executable, str(FIXTURE)], ["fail"])
    failure = remote.failure_record(caught.value, operation="query")
    assert failure["operation"] == "docker.fail"
    cause = record(sequence(failure["causes"])[0])
    assert cause["class"] == "CalledProcessError"
    assert record(cause["operands"])["returncode"] == 23
    assert record(cause["operands"])["command"] == [
        sys.executable,
        str(FIXTURE),
        "fail",
    ]
    facts = caught.value.facts
    assert facts["exit_observed"] is True
    assert facts["returncode"] == 23
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True
    private = record(facts["private_output"])
    assert base64.b64decode(str(private["stderr"])) == b"private-unmatched\x00\xff\n"
    assert base64.b64decode(str(private["stdout"])) == b'{"payload":"received"}\n'
    assert "private-unmatched" not in str(caught.value)


def test_parent_query_preserves_missing_executable_errno_and_original_operand(
    tmp_path: Path,
) -> None:
    """The supervisor's launch refusal retains ENOENT and the attempted executable."""
    executable = tmp_path / "absent-private-executable"
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.command([str(executable)], ["inspect", "private-resource"])
    assert isinstance(caught.value.__cause__, FileNotFoundError)
    assert caught.value.__cause__.errno == errno.ENOENT
    assert record(caught.value.facts["operands"])["argv"] == [
        str(executable),
        "inspect",
        "private-resource",
    ]
    assert caught.value.facts["exit_observed"] is False
    assert caught.value.facts["settled"] is True
    assert str(executable) not in str(caught.value)


@pytest.mark.parametrize("action", ["open-pipes", "closed-pipes"])
def test_parent_payload_and_pipe_closure_do_not_substitute_for_exit(
    action: str,
) -> None:
    """A payload and even both EOFs cannot turn a still-running actor into success."""
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.supervise(
            argv=[sys.executable, str(FIXTURE), action],
            timeout=0.2,
            operation="parent-driver",
            stdout_limit=65536,
        )
    facts = caught.value.facts
    assert isinstance(caught.value.__cause__, TimeoutError)
    assert facts["timed_out"] is True
    assert facts["payload_received"] is False
    assert facts["exit_observed"] is True
    assert facts["returncode"] != 0
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True
    assert facts["last_completed"] is None
    assert record(facts["settlement"])["cleanup_complete"] is True
    assert (
        base64.b64decode(str(record(facts["private_output"])["stderr"]))
        == b"private-unmatched\x00\xff\n"
    )


def test_parent_supervision_reaps_an_adopted_session_child(tmp_path: Path) -> None:
    """A setsid orphan holding inherited output descriptors is owned and reaped."""
    receipt = tmp_path / "descendant.pid"
    result = remote.supervise(
        argv=[sys.executable, str(FIXTURE), "adopted-child", str(receipt)],
        timeout=3,
        operation="parent-driver",
        stdout_limit=65536,
    )
    pid = int(receipt.read_text(encoding="utf-8"))
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert result.facts["returncode"] == 0
    assert result.facts["stdout_eof"] is True
    assert result.facts["stderr_eof"] is True
    assert result.facts["settled"] is True
    assert result.facts["payload_received"] is False


def test_parent_output_overflow_retains_bounded_bytes_and_still_reaps() -> None:
    """An actual pipe flood fails closed without blocking cleanup or losing stderr."""
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.supervise(
            argv=[sys.executable, str(FIXTURE), "overflow"],
            timeout=3,
            operation="parent-driver",
            stdout_limit=65536,
        )
    facts = caught.value.facts
    assert isinstance(caught.value.__cause__, ValueError)
    total = facts["stdout_bytes"]
    assert isinstance(total, int)
    assert total > 65536
    assert facts["stdout_truncated"] is True
    assert facts["settled"] is True
    assert facts["stdout_eof"] is True
    private = record(facts["private_output"])
    output = base64.b64decode(str(private["stdout"]))
    assert len(output) == 65536
    assert output.startswith(b'{"payload":"received"}\n')
    assert output.endswith(b"x" * 32)
    assert base64.b64decode(str(private["stderr"])) == b"private-unmatched\x00\xff\n"


def test_parent_driver_retains_inner_settlement_and_exact_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real run adapter publishes driver facts, not outer transport success."""
    result = remote.run(configure_driver(tmp_path, monkeypatch, "normal"))
    bundle = record(result["files"])
    settlement = record(
        json.loads(base64.b64decode(str(bundle["parent-driver-settlement.json"])))
    )
    assert settlement["source_role"] == "owned-parent-driver"
    assert settlement["clock_domain"] == "remote-host-monotonic"
    assert settlement["payload_received"] is True
    assert settlement["exit_observed"] is True
    assert settlement["returncode"] == 0
    assert settlement["stdout_eof"] is True
    assert settlement["stderr_eof"] is True
    assert settlement["settled"] is True
    assert result["cleanup_complete"] is True
    assert result["retained_remote_root"] is None
    assert not (tmp_path / "driver.json").exists()
    assert ["stop", "--time", "2", "c" * 64] in operations(tmp_path)
    assert (
        base64.b64decode(str(bundle["pytest.stderr"])) == b"private-unmatched\x00\xff\n"
    )


@pytest.mark.parametrize("mode", ["collision", "overflow"])
def test_parent_driver_cleanup_precedes_failed_output_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Publication refusal and flooded driver output cannot bypass owned stop."""
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.run(configure_driver(tmp_path, monkeypatch, mode))
    facts = caught.value.facts
    root = Path(str(facts["retained_remote_root"]))
    try:
        assert facts["cleanup_complete"] is True
        assert not (tmp_path / "driver.json").exists()
        assert ["stop", "--time", "2", "c" * 64] in operations(tmp_path)
        settlement = json.loads(
            (root / "evidence/parent-driver-settlement.json").read_bytes()
        )
        assert settlement["settled"] is True
        assert (
            stat.S_IMODE(
                (root / "evidence/parent-driver-settlement.json").stat().st_mode
            )
            == 0o600
        )
        assert stat.S_IMODE(root.stat().st_mode) == 0o700
        assert (
            base64.b64decode(str(record(facts["files"])["pytest.stderr"]))
            == b"private-unmatched\x00\xff\n"
        )
        if mode == "collision":
            assert isinstance(caught.value.__cause__, FileExistsError)
            assert (
                root / "evidence/pytest.stdout"
            ).read_bytes() == b"existing-private-proof"
        else:
            assert settlement["stdout_truncated"] is True
            assert settlement["stdout_bytes"] > 65536
    finally:
        shutil.rmtree(root)


@pytest.mark.parametrize(
    "mode", ["wrong-image", "wrong-label", "wrong-name", "replaced"]
)
def test_parent_driver_cleanup_refuses_changed_container_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Neither a shared name nor an old inspection authorizes stopping another actor."""
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.run(configure_driver(tmp_path, monkeypatch, mode))
    root = Path(str(caught.value.facts["retained_remote_root"]))
    try:
        assert caught.value.facts["cleanup_complete"] is False
        assert (tmp_path / "driver.json").exists()
        assert all(operation[0] != "stop" for operation in operations(tmp_path))
        failure = record(caught.value.facts["original_failure"])
        assert failure["operation"] == "cleanup-parent-driver"
        assert "changed" in str(failure["message"])
    finally:
        shutil.rmtree(root)


def test_delivered_parent_payload_preserves_typed_private_refusal_through_ssh_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retain original errors through the isolated loader and transport."""
    monkeypatch.setattr(
        SSHConfig, "argv", lambda _self: [sys.executable, str(FIXTURE), "ssh"]
    )
    payload = (
        files("batocera_gow.host")
        .joinpath("parent_input_remote.py")
        .read_text(encoding="utf-8")
    )
    transport = SSHTransport(SSHConfig("fixture"), payload)
    with pytest.raises(RequestError) as caught:
        transport.request({"owner": "private-owner-that-must-not-be-public"}, timeout=3)
    original = record(caught.value.facts["original_failure"])
    assert original["class"] == "ValueError"
    assert original["message"] == "Invalid parent-input identity"
    assert original["operation"] == "parent-input-request"
    assert "private-owner" not in str(caught.value)
    assert transport.last_exchange is not None
    facts = transport.last_exchange.facts
    assert facts["payload_received"] is True
    assert facts["returncode"] == 1
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True


def test_parent_error_envelope_keeps_implicit_os_error_and_both_path_operands(
    tmp_path: Path,
) -> None:
    """Keep the first filesystem error through implicit exception context."""
    source = tmp_path / "missing-private-source"
    destination = tmp_path / "private-destination"
    failure: dict[str, object] | None = None
    try:
        try:
            source.rename(destination)
        except OSError:
            message = "Nested parent operation failed"
            # Implicit context is the behavior under test.
            raise RuntimeError(message)  # noqa: B904
    except RuntimeError as error:
        failure = remote.failure_record(error, operation="parent.nested-query")
    assert failure is not None
    assert failure["class"] == "RuntimeError"
    cause = record(sequence(failure["causes"])[0])
    assert cause["class"] == "FileNotFoundError"
    assert cause["errno"] == errno.ENOENT
    assert record(cause["operands"])["filename"] == str(source)
    assert record(cause["operands"])["filename2"] == str(destination)


def test_parent_candidate_keeps_raw_query_bytes_when_json_interpretation_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A successful child exit does not erase the original unrecognized protocol."""
    request = configure_driver(tmp_path, monkeypatch, "malformed-query")
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.run(request)
    assert isinstance(caught.value.__cause__, json.JSONDecodeError)
    facts = caught.value.facts
    assert facts["operation"] == "docker.image.inspect"
    assert facts["returncode"] == 0
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True
    private = record(facts["private_output"])
    assert (
        base64.b64decode(str(private["stdout"])) == b"unclassified-private-candidate\n"
    )
    assert base64.b64decode(str(private["stderr"])) == b"private-query-error\x00\xff\n"
    assert all(operation[0] != "run" for operation in operations(tmp_path))


def retained_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    mode: str = "collision",
) -> dict[str, object]:
    """Let the original helper really exit before a fresh saved-state operation."""
    request = configure_driver(tmp_path, monkeypatch, mode)
    observed = exchange(
        command=[sys.executable, str(FIXTURE), "retained", str(tmp_path / "docker")],
        payload=json.dumps(request).encode(),
        timeout=5,
    )
    envelope = record(json.loads(observed.stdout))
    assert envelope["ok"] is False
    failure = record(envelope["private_failure"])
    pin = record(failure["root_pin"])
    return {
        "owner": OWNER,
        "image": IMAGE,
        "build_id": "f" * 32,
        "required_cases": 1,
        "root_pin": pin,
        "retained_remote_root": failure["retained_remote_root"],
    }


def test_saved_parent_collect_and_cleanup_use_original_capability_without_rerun(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fresh process can retain original evidence and remove only its unused root."""
    request = retained_request(tmp_path, monkeypatch)
    root = Path(str(request["retained_remote_root"]))
    foreign = tmp_path / "driver.json"
    foreign.write_text(
        json.dumps(
            {
                "Id": "a" * 64,
                "Mounts": [{"Type": "bind", "Source": str(tmp_path / "unrelated")}],
                "Config": {"Env": ["UNRELATED=" + "x" * (remote.QUERY_BYTES + 1)]},
            }
        ),
        encoding="utf-8",
    )
    before = operations(tmp_path)
    try:
        collected = remote.recover({**request, "operation": "collect"})
        assert collected["retained_remote_root"] == str(root)
        assert (
            base64.b64decode(str(record(collected["files"])["pytest.stdout"]))
            == b"existing-private-proof"
        )
        assert root.exists()
        cleaned = remote.recover({**request, "operation": "cleanup"})
        assert cleaned["cleanup_complete"] is True
        assert cleaned["retained_remote_root"] is None
        assert cleaned["files"] == collected["files"]
        assert not root.exists()
        assert foreign.exists()
        assert all(
            operation[0] not in ("run", "exec", "create", "start")
            for operation in operations(tmp_path)[len(before) :]
        )
    finally:
        if root.exists():
            shutil.rmtree(root)


def test_saved_parent_cleanup_stops_freshly_admitted_orphan_before_removing_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stop only the freshly admitted actor named by the original receipt."""
    request = retained_request(tmp_path, monkeypatch, mode="orphan")
    root = Path(str(request["retained_remote_root"]))
    try:
        monkeypatch.setenv("PARENT_REMOTE_FIXTURE_MODE", "normal")
        with pytest.raises(remote.ParentOperationError):
            remote.recover({**request, "operation": "collect"})
        assert (tmp_path / "driver.json").exists()
        assert root.exists()
        cleaned = remote.recover({**request, "operation": "cleanup"})
        assert cleaned["cleanup_complete"] is True
        assert not (tmp_path / "driver.json").exists()
        assert not root.exists()
        assert (
            base64.b64decode(str(record(cleaned["files"])["pytest.stderr"]))
            == b"private-unmatched\x00\xff\n"
        )
    finally:
        if root.exists():
            shutil.rmtree(root)


@pytest.mark.parametrize("late_failure", [False, True])
def test_saved_parent_cleanup_collects_finalizer_bytes_before_removal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    late_failure: bool,
) -> None:
    """Real stop-time writes are retained, or their failed collection keeps the root."""
    request = retained_request(tmp_path, monkeypatch, mode="orphan")
    root = Path(str(request["retained_remote_root"]))
    try:
        monkeypatch.setenv(
            "PARENT_REMOTE_FIXTURE_MODE",
            "late-overflow" if late_failure else "late-evidence",
        )
        if late_failure:
            monkeypatch.setattr(remote, "MAX_BYTES", 4096)
            with pytest.raises(remote.ParentOperationError) as caught:
                remote.recover({**request, "operation": "cleanup"})
            assert root.is_dir()
            assert not (tmp_path / "driver.json").exists()
            assert (
                record(caught.value.facts["original_failure"])["class"] == "ValueError"
            )
            assert (root / "evidence/cases/case/consumer.stderr").stat().st_size == 8192
        else:
            result = remote.recover({**request, "operation": "cleanup"})
            retained = record(result["files"])
            assert (
                base64.b64decode(str(retained["cases/case/consumer.stdout"]))
                == b"after-consumer-exit\x00\xff\n"
            )
            assert (
                base64.b64decode(str(retained["cases/case/consumer.stderr"]))
                == b"late-unmatched-error\xff\n"
            )
            cleanup = json.loads(
                base64.b64decode(str(retained["cases/case/consumer-cleanup.json"]))
            )
            assert cleanup["finalizer"] == "settled"
            assert not root.exists()
    finally:
        if root.exists():
            shutil.rmtree(root)


class ParentRecoveryTransport:
    """Drive the actual saved-root consumer over the external Docker fixture."""

    target_kind: str = "ssh"
    target: str = "fixture"
    target_identity: dict[str, str] | None = None

    # The transport interface requires timeout; real recovery owns its deadline.
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:  # noqa: ARG002
        """Use actual saved-root recovery without changing its original deadline."""
        return remote.recover(value)


def test_foreground_cleanup_reconciles_retained_root_after_child_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real publication collision can settle actors but still leave owned evidence."""
    request = configure_driver(tmp_path, monkeypatch, "collision")
    observed = exchange(
        command=[sys.executable, str(FIXTURE), "retained", str(tmp_path / "docker")],
        payload=json.dumps(request).encode(),
        timeout=5,
    )
    response = record(record(json.loads(observed.stdout))["private_failure"])
    assert response["cleanup_complete"] is True
    root = Path(str(response["retained_remote_root"]))
    native = ParentRecoveryTransport()
    try:
        with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
            parent_id = uuid.uuid4().hex
            context = RunContext(
                artifacts,
                {
                    "target": "fixture",
                    "host_root": str(tmp_path),
                    "target_kind": "ssh",
                    "target_identity": None,
                    "parent_case_directories": [parent_id],
                },
            )
            with Artifacts(artifacts.path, parent_id, parent=artifacts) as parent:
                parent.put(
                    "parent-input-launch.json",
                    json.dumps(
                        {key: request[key] for key in ("owner", "image", "build_id")}
                    ).encode(),
                )
                ParentInputChecks.retain_remote_response(parent, response)
            context.settled("interrupted", cleanup_complete=False)
            result = reconcile_run(
                directory=artifacts.path,
                operation="cleanup",
                transport=native,
                parent_transport=native,
                target="fixture",
                authorized_target="fixture",
                host_root=str(tmp_path),
                authorized_root=str(tmp_path),
                enabled=True,
            )
        assert result["status"] == "completed"
        resources = sequence(result["resources"])
        assert len(resources) == 1
        assert record(resources[0])["status"] == "cleaned"
        assert not root.exists()
        retained = list(Path(str(result["artifact_directory"])).rglob("pytest.stderr"))
        assert len(retained) == 1
        assert retained[0].read_bytes() == b"private-unmatched\x00\xff\n"
    finally:
        if root.exists():
            shutil.rmtree(root)


@pytest.mark.parametrize("damage", ["token", "root-inode", "lock", "live-creator"])
def test_saved_parent_root_authority_refuses_substitution_or_concurrent_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """A saved path or owner string alone never authorizes state removal."""
    request = retained_request(tmp_path, monkeypatch)
    root = Path(str(request["retained_remote_root"]))
    original = root.with_name(root.name + "-original")
    lock: int | None = None
    try:
        if damage == "token":
            request["root_pin"] = {**record(request["root_pin"]), "token": "0" * 64}
        elif damage == "root-inode":
            root.rename(original)
            root.mkdir(mode=0o700)
            (root / "foreign.json").write_bytes(b"unrelated-private-data")
        elif damage == "lock":
            lock = os.open(root / ".parent-lock", os.O_RDWR)
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            pin = {**record(request["root_pin"]), "creator_pid": os.getpid()}
            pin["creator_start"] = (
                (Path("/proc") / str(os.getpid()) / "stat")
                .read_text(encoding="utf-8")
                .rsplit(")", 1)[1]
                .split()[19]
            )
            request["root_pin"] = pin
            (root / ".parent-owner.json").write_text(json.dumps(pin), encoding="utf-8")
        with pytest.raises((OSError, ValueError, RuntimeError)):
            remote.recover({**request, "operation": "cleanup"})
        assert root.exists()
        if damage == "root-inode":
            assert (root / "foreign.json").read_bytes() == b"unrelated-private-data"
    finally:
        if lock is not None:
            os.close(lock)
        shutil.rmtree(root)
        if original.exists():
            shutil.rmtree(original)


def test_saved_parent_cleanup_preserves_foreign_container_and_its_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A mounted root cannot authorize stopping an unrecorded actor."""
    request = retained_request(tmp_path, monkeypatch, mode="orphan")
    root = Path(str(request["retained_remote_root"]))
    try:
        state_path = tmp_path / "driver.json"
        state = json.loads(state_path.read_bytes())
        state.update(Id="d" * 64, Name="/foreign-container")
        state_path.write_text(json.dumps(state), encoding="utf-8")
        monkeypatch.setenv("PARENT_REMOTE_FIXTURE_MODE", "normal")
        before = operations(tmp_path)
        with pytest.raises(remote.ParentOperationError):
            remote.recover({**request, "operation": "cleanup"})
        assert json.loads(state_path.read_bytes())["Id"] == "d" * 64
        assert root.exists()
        assert all(
            operation[0] not in ("stop", "rm", "run")
            for operation in operations(tmp_path)[len(before) :]
        )
    finally:
        shutil.rmtree(root)


def test_saved_parent_escaping_evidence_cannot_leak_bytes_or_prevent_owned_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse replaced evidence while still dispatching exact owned cleanup."""
    request = retained_request(tmp_path, monkeypatch, mode="orphan")
    root = Path(str(request["retained_remote_root"]))
    foreign = tmp_path / "foreign-evidence"
    foreign.mkdir()
    secret = foreign / "operator.json"
    secret.write_bytes(b'{"private":"unrelated operator bytes"}')
    try:
        (root / "evidence").rename(root / "original-evidence")
        (root / "evidence").symlink_to(foreign, target_is_directory=True)
        monkeypatch.setenv("PARENT_REMOTE_FIXTURE_MODE", "normal")
        with pytest.raises(remote.ParentOperationError) as caught:
            remote.recover({**request, "operation": "cleanup"})
        assert isinstance(caught.value.__cause__, OSError)
        assert caught.value.facts["files"] == {}
        assert caught.value.facts["cleanup_complete"] is False
        assert root.exists()
        assert not (tmp_path / "driver.json").exists()
        assert secret.read_bytes() == b'{"private":"unrelated operator bytes"}'
        assert ["stop", "--time", "2", "c" * 64] in operations(tmp_path)
    finally:
        shutil.rmtree(root)
