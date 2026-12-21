"""Exercise generic lower-level ownership without claiming installed system success."""

import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import uuid
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from batocera_gow.host.integration_recovery import reconcile_run
from batocera_gow.host.integration_report import public_summary
from batocera_gow.host.integration_results import RunContext
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_integration import (
    Coordinator,
    NativeCase,
    SSHTransport,
    SystemClock,
)
from batocera_gow.host.native_remote import (
    NativeError,
    Operations,
    OwnedState,
    identity,
    record,
    sequence,
    text,
)
from batocera_gow.host.ssh_config import SSHConfig
from tests.integration.local.test_native_integration import config

if TYPE_CHECKING:
    from batocera_gow.host.native_request import Exchange

FIXTURE = (
    Path(__file__).with_name("native_executable_fixtures") / "system_docker_protocol.py"
)


class ProtocolOperations(Operations):
    """Control absent image residency, not state, process drains or ownership."""

    def verified_image(self) -> dict[str, object]:
        """Return the independently selected fixture image identity."""
        return {"Id": self.request["image"]}

    def image_preflight(self) -> dict[str, object]:
        """Control unavailable Docker daemon admission, not the actual state pin."""
        return {"root_pin": identity(Path(str(self.request["host_root"])).stat())}

    def image_storage(self) -> dict[str, object]:
        """Leave actual daemon capacity outside this explicit protocol fixture."""
        return {
            "fixture_only": True,
            "requested_phases": self.request["storage_phases"],
        }


def configured(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[OwnedState, dict[str, object]]:
    """Qualify the child interpreter and use a persisted daemon model."""
    executable = tmp_path / "docker"
    shutil.copyfile(FIXTURE, executable)
    executable.chmod(0o700)
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_ROOT", str(tmp_path))
    monkeypatch.setenv(
        "PATH",
        str(Path(sys.executable).parent)
        + os.pathsep
        + str(tmp_path)
        + os.pathsep
        + os.environ.get("PATH", ""),
    )
    state = OwnedState(
        root=tmp_path,
        run_id=uuid.uuid4().hex + "-001",
        token=uuid.uuid4().hex,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    pin = state.allocate()
    return state, {
        "host_root": str(tmp_path),
        "case_id": state.run_id,
        "token": state.token,
        "uid": state.uid,
        "gid": state.gid,
        "pin": pin,
        "root_pin": identity(tmp_path.stat()),
        "timeout": 8,
        "image": "sha256:" + "a" * 64,
        "canonical_id": "system/packaged-runtime",
        "debug": "0",
        "target_kind": "ssh",
        "target": "test-target",
        "target_identity": None,
    }


def test_device_free_protocol_settles_writers_retains_bytes_and_removes_owned_state(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real control children supply EOF/exit apart from modeled app metadata."""
    state, request = configured(tmp_path, monkeypatch)
    try:
        created = ProtocolOperations(
            {**request, "action": "image_system_create"}
        ).dispatch()
        request["container_id"] = created["container_id"]
        observed = ProtocolOperations(
            {**request, "action": "image_system_observe"}
        ).dispatch()
        assert record(observed["state"])["Running"] is True
        container = record(observed["container"])
        assert record(container["Config"])["User"] == "0"
        assert sorted(
            text(item) for item in sequence(record(container["HostConfig"])["CapAdd"])
        ) == [
            "CHOWN",
            "DAC_OVERRIDE",
            "FOWNER",
            "KILL",
            "SETGID",
            "SETUID",
        ]
        with pytest.raises(NativeError, match="settled original writers"):
            ProtocolOperations({**request, "action": "image_system_collect"}).dispatch()
        stopped = ProtocolOperations(
            {**request, "action": "image_system_stop"}
        ).dispatch()
        assert stopped["settled"] is True
        result = ProtocolOperations(
            {**request, "action": "image_system_collect"}
        ).dispatch()
        # There is deliberately no fabricated passing system probe in this fixture.
        assert result["files"] == {}
        operations = [record(value) for value in sequence(result["operations"])]
        logs = operations[-1]
        private = record(logs["private_output"])
        assert (
            base64.b64decode(str(private["stdout"]))
            == b"original-system-output\x00\xff\n"
        )
        assert (
            base64.b64decode(str(private["stderr"])) == b"unmatched-system-error\xff\n"
        )
        assert logs["stdout_eof"] is True
        assert logs["stderr_eof"] is True
        assert logs["exit_observed"] is True
        assert logs["settled"] is True
        assert record(result["state"])["ExitCode"] == 23
        cleaned = ProtocolOperations(
            {**request, "action": "image_system_cleanup"}
        ).dispatch()
        assert cleaned["absent"] is True
        assert (
            ProtocolOperations({**request, "action": "image_remove_state"}).dispatch()[
                "removed"
            ]
            is True
        )
        assert not state.path.exists()
        commands = [
            json.loads(line)
            for line in (tmp_path / "commands.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        assert {command[0] for command in commands} <= {
            "create",
            "ps",
            "inspect",
            "start",
            "stop",
            "logs",
            "rm",
        }
        assert all(
            "/dev/uinput" not in str(command) and "Wolf" not in str(command)
            for command in commands
        )
    finally:
        if state.path.exists():
            shutil.rmtree(state.path)


@pytest.mark.parametrize(
    "damage",
    [
        "owner",
        "run-label",
        "case-label",
        "id",
        "epoch",
        "restart",
        "name",
        "root-pin",
        "target",
        "missing-created-id",
        "missing-start-epoch",
    ],
)
def test_system_cleanup_refuses_replaced_or_unauthenticated_actor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
) -> None:
    """A saved name or old successful creation never authorizes another actor."""
    state, request = configured(tmp_path, monkeypatch)
    try:
        created = ProtocolOperations(
            {**request, "action": "image_system_create"}
        ).dispatch()
        request["container_id"] = created["container_id"]
        path = tmp_path / "container.json"
        value = json.loads(path.read_bytes())
        label_damage = {
            "owner": ("io.gow.integration.owner", "foreign"),
            "run-label": ("io.gow.integration.run", "foreign"),
            "case-label": ("io.gow.integration.case", "system/foreign"),
        }
        if damage in label_damage:
            key, replacement = label_damage[damage]
            value["Config"]["Labels"][key] = replacement
        elif damage == "id":
            value["Id"] = "d" * 64
        elif damage == "epoch":
            value["State"]["StartedAt"] = "2026-12-06T09:01:00Z"
        elif damage == "restart":
            value["RestartCount"] = 1
        elif damage == "name":
            value["Name"] = "/replacement"
        elif damage == "root-pin":
            request["root_pin"] = {}
        elif damage == "target":
            request["target"] = "foreign-target"
        elif damage == "missing-created-id":
            (state.path / ".native-control/system-container.json").unlink()
        else:
            (state.path / ".native-control/system-started.json").unlink()
        path.write_text(json.dumps(value), encoding="utf-8")
        before = (tmp_path / "commands.jsonl").read_text(encoding="utf-8")
        for action in (
            "image_system_stop",
            "image_system_collect",
            "image_system_cleanup",
            "image_remove_state",
        ):
            with pytest.raises(NativeError):
                ProtocolOperations({**request, "action": action}).dispatch()
        later = (tmp_path / "commands.jsonl").read_text(encoding="utf-8")[len(before) :]
        assert '"stop"' not in later
        assert '"rm"' not in later
        assert path.exists()
    finally:
        shutil.rmtree(state.path)


@pytest.mark.parametrize(
    "damage",
    [
        "capabilities",
        "missing-kill",
        "user",
        "mount",
        "environment",
        "network",
        "tmpfs",
        "memory",
    ],
)
def test_failed_policy_refuses_observation_but_collects_and_cleans_original(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
) -> None:
    """Isolation failure cannot strand an independently authenticated original actor."""
    state, request = configured(tmp_path, monkeypatch)
    try:
        ProtocolOperations({**request, "action": "image_system_create"}).dispatch()
        path = tmp_path / "container.json"
        value = json.loads(path.read_bytes())
        if damage == "capabilities":
            value["HostConfig"]["CapAdd"].append("SYS_ADMIN")
        elif damage == "missing-kill":
            value["HostConfig"]["CapAdd"].remove("KILL")
        elif damage == "user":
            value["Config"]["User"] = "1000"
        elif damage == "mount":
            value["Mounts"].append(
                {
                    "Type": "bind",
                    "Source": "/foreign",
                    "Destination": "/operator",
                    "RW": True,
                }
            )
        elif damage == "environment":
            value["Config"]["Env"].append("PUID=99999")
        elif damage == "network":
            value["HostConfig"]["NetworkMode"] = "host"
        elif damage == "tmpfs":
            value["HostConfig"]["Tmpfs"] = {}
        else:
            value["HostConfig"]["Memory"] = 0
        path.write_text(json.dumps(value), encoding="utf-8")
        with pytest.raises(NativeError, match="policy"):
            ProtocolOperations({**request, "action": "image_system_observe"}).dispatch()
        assert (
            ProtocolOperations({**request, "action": "image_system_stop"}).dispatch()[
                "settled"
            ]
            is True
        )
        result = ProtocolOperations(
            {**request, "action": "image_system_collect"}
        ).dispatch()
        logs = record(sequence(result["operations"])[-1])
        assert (
            base64.b64decode(str(record(logs["private_output"])["stderr"]))
            == b"unmatched-system-error\xff\n"
        )
        assert (
            ProtocolOperations(
                {**request, "action": "image_system_cleanup"}
            ).dispatch()["absent"]
            is True
        )
        assert (
            ProtocolOperations({**request, "action": "image_remove_state"}).dispatch()[
                "removed"
            ]
            is True
        )
    finally:
        if state.path.exists():
            shutil.rmtree(state.path)


@pytest.mark.parametrize(
    "policy", ["create:missing-kill", "create:user", "start:missing-kill"]
)
def test_create_policy_failure_retains_receipts_and_removes_only_authenticated_original(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    policy: str,
) -> None:
    """Never-started and original-started refusals stay failed after cleanup."""
    state, request = configured(tmp_path, monkeypatch)
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_POLICY", policy)
    operations = ProtocolOperations({**request, "action": "image_system_create"})
    try:
        with pytest.raises(NativeError, match="policy"):
            operations.dispatch()
        assert operations.system_operations[0]["operation"] == "system.docker.create"
        assert (
            state.path / ".native-control/system-started.json"
        ).exists() is policy.startswith("start:")
        assert (
            ProtocolOperations({**request, "action": "image_system_stop"}).dispatch()[
                "settled"
            ]
            is True
        )
        collected = ProtocolOperations(
            {**request, "action": "image_system_collect"}
        ).dispatch()
        logs = record(sequence(collected["operations"])[-1])
        assert (
            base64.b64decode(str(record(logs["private_output"])["stdout"]))
            == b"original-system-output\x00\xff\n"
        )
        assert (
            ProtocolOperations(
                {**request, "action": "image_system_cleanup"}
            ).dispatch()["absent"]
            is True
        )
        assert (
            ProtocolOperations({**request, "action": "image_remove_state"}).dispatch()[
                "removed"
            ]
            is True
        )
        commands = [
            json.loads(line)
            for line in (tmp_path / "commands.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        assert any(command[0] == "start" for command in commands) is policy.startswith(
            "start:"
        )
        assert all(
            "--force" not in command and "-v" not in command for command in commands
        )
    finally:
        if state.path.exists():
            shutil.rmtree(state.path)


@pytest.mark.parametrize("lost", ["created-id", "both-checkpoints"])
@pytest.mark.parametrize("daemon_absent", [False, True])
def test_unknown_creation_identity_refuses_even_when_daemon_reports_absence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    lost: str,
    *,
    daemon_absent: bool,
) -> None:
    """A vanished client checkpoint is not proof that its original actor settled."""
    state, request = configured(tmp_path, monkeypatch)
    try:
        ProtocolOperations({**request, "action": "image_system_create"}).dispatch()
        (state.path / ".native-control/system-container.json").unlink()
        request["startup_resolved"] = False
        if lost == "both-checkpoints":
            (state.path / ".native-control/system-create-entered.json").unlink()
        if daemon_absent:
            (tmp_path / "container.json").unlink()
        else:
            value = json.loads((tmp_path / "container.json").read_bytes())
            value["Name"] = "/renamed-original"
            (tmp_path / "container.json").write_text(
                json.dumps(value), encoding="utf-8"
            )
        for action in (
            "image_system_stop",
            "image_system_collect",
            "image_system_cleanup",
            "image_remove_state",
        ):
            with pytest.raises(NativeError, match="identity is unresolved"):
                ProtocolOperations({**request, "action": action}).dispatch()
        assert state.path.is_dir()
    finally:
        shutil.rmtree(state.path)


def test_precreation_absence_requires_explicit_unstarted_context_and_fresh_daemon_query(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Never-dispatched allocation retirement requires absence/non-use readback."""
    state, request = configured(tmp_path, monkeypatch)
    request["startup_resolved"] = True
    assert (
        ProtocolOperations({**request, "action": "image_system_stop"}).dispatch()[
            "settled"
        ]
        is True
    )
    assert (
        ProtocolOperations({**request, "action": "image_system_cleanup"}).dispatch()[
            "absent"
        ]
        is True
    )
    commands = [
        json.loads(line)
        for line in (tmp_path / "commands.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert [command[0] for command in commands] == ["ps", "ps"]
    assert (
        ProtocolOperations({**request, "action": "image_remove_state"}).dispatch()[
            "removed"
        ]
        is True
    )
    assert not state.path.exists()


def test_unsafe_original_file_preserves_siblings_and_console_after_policy_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unsafe source acquisition fails without hiding other original bytes."""
    state, request = configured(tmp_path, monkeypatch)
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_POLICY", "start:missing-kill")
    try:
        with pytest.raises(NativeError, match="policy"):
            ProtocolOperations({**request, "action": "image_system_create"}).dispatch()
        outside = tmp_path / "outside.json"
        outside.write_bytes(b'{"private":"outside"}')
        probe = state.path / ".native-evidence/system-probe.json"
        probe.unlink()
        probe.symlink_to(outside)
        assert (
            ProtocolOperations({**request, "action": "image_system_stop"}).dispatch()[
                "settled"
            ]
            is True
        )
        collected = ProtocolOperations(
            {**request, "action": "image_system_collect"}
        ).dispatch()
        assert "integration-manifest.json" in record(collected["files"])
        assert "system-probe.json" not in record(collected["files"])
        assert collected["unavailable"] == ["system-probe.json"]
        assert sequence(collected["collection_failures"])
        assert collected["console_observation"] == "observed"
        assert (
            record(sequence(collected["operations"])[-1])["operation"]
            == "system.docker.logs"
        )
        assert outside.read_bytes() == b'{"private":"outside"}'
        assert (
            ProtocolOperations(
                {**request, "action": "image_system_cleanup"}
            ).dispatch()["absent"]
            is True
        )
        assert state.path.is_dir()
    finally:
        shutil.rmtree(state.path)


class SystemProtocolTransport:
    """Use the maintained dispatcher with only external Docker protocol modeled."""

    target_kind: str = "ssh"
    target: str = "test-target"
    target_identity: dict[str, str] | None = None

    def __init__(self, *, interrupt: bool = False) -> None:
        """Select whether the real observation call receives SIGINT."""
        self.interrupt: bool = interrupt

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch the actual operation with its original finite timeout."""
        if self.interrupt and value["action"] == "image_system_observe":
            self.interrupt = False
            os.kill(os.getpid(), signal.SIGINT)
        return ProtocolOperations({**value, "timeout": timeout}).dispatch()


@pytest.mark.parametrize("interrupt", [False, True])
def test_full_device_free_failure_lifecycle_retains_actual_probe_refusal_and_cleans(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    interrupt: bool,
) -> None:
    """The maintained probe refuses non-PID1 without fabricated success."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    native = replace(
        config(("system/packaged-runtime",)),
        host_root=str(tmp_path),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        coordinator = Coordinator(
            config=native,
            transport=SystemProtocolTransport(interrupt=interrupt),
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=uuid.uuid4().hex,
        )
        result = coordinator.run()
        assert result["status"] == "failed"
        assert result["acceptance_complete"] is False
        assert result["cleanup_complete"] is True
        rows = sequence(result["cases"])
        assert len(rows) == 1
        row = record(rows[0])
        assert row["case_id"] == "system/packaged-runtime"
        assert record(row["cleanup"])["status"] == "passed"
        original = artifacts.path / str(row["artifact_directory"]) / "system-probe.json"
        probe = json.loads(original.read_bytes())
        assert probe["status"] == "failed"
        assert probe["substeps"] == []
        assert probe["original_failure"]["class"] == "RuntimeError"
        assert "root container PID1" in probe["original_failure"]["message"]
        assert not (tmp_path / "container.json").exists()
        assert list((tmp_path / "test-runs").iterdir()) == []
        if interrupt:
            assert result["interruption"] == "KeyboardInterrupt"
            assert row["behavior"] == "interrupted"
            assert record(row["original_failure"])["class"] == "KeyboardInterrupt"


@pytest.mark.parametrize("policy", ["create:missing-kill", "start:missing-kill"])
def test_saved_system_cleanup_reconciles_original_after_policy_failure_without_replay(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    policy: str,
) -> None:
    """Saved ownership and fresh authority recover only the original failed actor."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_POLICY", policy)
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    native = replace(
        config(("system/packaged-runtime",)),
        host_root=str(tmp_path),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    transport = SystemProtocolTransport()
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": native.image,
                "build_id": native.build_id,
                "selection": native.image_selection.record(),
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "local_namespace": None,
                "host_root": str(tmp_path),
                "configuration": native.context_record(),
            },
        )
        coordinator = Coordinator(
            config=native,
            transport=transport,
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=uuid.uuid4().hex,
        )
        coordinator.context = context
        coordinator.preflight = transport.request(
            coordinator.base("image_preflight"), 2
        )
        case = NativeCase(
            name="system/packaged-runtime",
            canonical_id="system/packaged-runtime",
            case_id=uuid.uuid4().hex + "-001",
            token=uuid.uuid4().hex,
            payload={},
            runner={},
        )
        coordinator.call("image_allocate", coordinator.clock.now() + 3, case)
        case.create_dispatched = True
        with pytest.raises(NativeError, match="policy"):
            coordinator.call(
                "image_system_create", coordinator.clock.now() + 3, case, debug="0"
            )
        assert case.container_id is None
        context.settled("failed", cleanup_complete=False)
        original_context = (artifacts.path / "run-context.json").read_bytes()
        command_path = tmp_path / "commands.jsonl"
        before = command_path.read_bytes()
        recovered = reconcile_run(
            artifacts.path,
            operation="cleanup",
            transport=transport,
            target="test-target",
            authorized_target="test-target",
            host_root=str(tmp_path),
            authorized_root=str(tmp_path),
            enabled=True,
        )
        assert recovered["status"] == "completed"
        assert recovered["acceptance_complete"] is False
        assert recovered["test_execution_resumed"] is False
        assert not (tmp_path / "test-runs" / case.case_id).exists()
        assert not (tmp_path / "container.json").exists()
        assert (artifacts.path / "run-context.json").read_bytes() == original_context
        later = command_path.read_bytes()[len(before) :]
        assert b'"create"' not in later
        assert b'"start"' not in later
        assert b'"logs"' in later
        assert b'"rm"' in later


class DeliveredFailureTransport(SystemProtocolTransport):
    """Deliver failed actions unchanged; model only unavailable daemon admission."""

    def __init__(self, target: str, mode: str) -> None:
        """Deliver the selected failed action through the maintained SSH payload."""
        super().__init__()
        self.target = target
        self.mode = mode
        self.last_exchange: Exchange | None = None
        self.delivered = SSHTransport(
            SSHConfig("fixture-only"),
            files("batocera_gow.host")
            .joinpath("native_remote.py")
            .read_text(encoding="utf-8"),
        )

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Retain the actual failed exchange while modeling only daemon admission."""
        action = (
            "image_system_create" if self.target == "start" else "image_system_collect"
        )
        if value["action"] != action:
            return super().request(value, timeout)
        try:
            return self.delivered.request(
                {**value, "timeout": 1.5 if self.mode == "timeout" else timeout},
                timeout + 5,
            )
        finally:
            self.last_exchange = self.delivered.last_exchange


def install_delivered_image(*, root: Path, image: str, build_id: str) -> None:
    """Supply explicit external daemon metadata, never a successful system body."""
    ssh = root / "ssh"
    shutil.copyfile(FIXTURE.with_name("ssh_payload.py"), ssh)
    ssh.chmod(0o700)
    (root / "image.json").write_text(
        json.dumps(
            [
                {
                    "Id": image,
                    "Config": {
                        "Labels": {
                            "org.opencontainers.image.revision": "worktree",
                            "io.gow.full-x86.build-id": build_id,
                            "org.opencontainers.image.version": "43.1",
                            "io.gow.full-x86.cpu-variant": "generic",
                            "io.gow.full-x86.display-backend": "xwayland-openbox",
                            "io.gow.full-x86.experimental": "true",
                            "io.gow.full-x86.source.kind": "worktree",
                        },
                        "Entrypoint": [
                            "/usr/bin/python3",
                            "/opt/gow-full-x86/startup.py",
                            "--",
                            "/opt/gow-full-x86/entrypoint.sh",
                        ],
                        "Cmd": ["/opt/gow-full-x86/frontend.sh"],
                    },
                }
            ]
        ),
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    "policy", ["create:missing-kill", "create:user", "start:missing-kill"]
)
def test_delivered_create_policy_refusal_stays_failed_after_owned_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    policy: str,
) -> None:
    """Original refusal and receipts cross the payload and reducer unchanged."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_POLICY", policy)
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    native = replace(
        config(("system/packaged-runtime",)),
        host_root=str(tmp_path),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    install_delivered_image(root=tmp_path, image=native.image, build_id=native.build_id)
    sibling = subprocess.Popen(  # noqa: S603 - Owned independent process must survive failed-policy cleanup.
        [sys.executable, str(FIXTURE.with_name("sleep_child.py"))],
    )
    try:
        with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
            coordinator = Coordinator(
                config=native,
                transport=DeliveredFailureTransport("start", "nonzero"),
                clock=SystemClock(),
                artifacts=artifacts,
                run_id=uuid.uuid4().hex,
            )
            coordinator.run()
            saved = json.loads((artifacts.path / "report.json").read_bytes())
            assert saved["status"] == "failed"
            assert saved["acceptance_complete"] is False
            row = saved["cases"][0]
            assert row["behavior"] == "failed"
            assert row["cleanup"]["status"] == "passed"
            original = row["original_failure"]["details"]["original_failure"]
            assert original["class"] == "NativeError"
            assert (
                original["message"]
                == "System container lower-level isolation policy differs"
            )
            receipts = original["operations"]
            assert receipts[0]["operation"] == "system.docker.create"
            assert all(receipt["settled"] is True for receipt in receipts)
            assert any(
                receipt["operation"] == "system.docker.start" for receipt in receipts
            ) is policy.startswith("start:")
            directory = artifacts.path / row["artifact_directory"]
            collection = json.loads(
                (directory / "system-host-collection.json").read_bytes()
            )
            assert collection["operations"][-1]["operation"] == "system.docker.logs"
            assert collection["console_observation"] == "observed"
            assert not (tmp_path / "container.json").exists()
            assert not (tmp_path / "test-runs" / coordinator.cases[0].case_id).exists()
            assert sibling.poll() is None
    finally:
        sibling.terminate()
        sibling.wait(timeout=3)


@pytest.mark.parametrize(
    "name", ["system-host-create.json", "system-probe.json", "case-observations.json"]
)
def test_system_publication_collision_retains_root_and_independent_original_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    """A genuine exclusive-file collision cannot authorize remote state retirement."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    original_put = Artifacts.put
    collided = False

    def collide(owner: Artifacts, filename: str, data: bytes) -> None:
        nonlocal collided
        if filename == name and not collided:
            collided = True
            original_put(owner, filename, data)
        return original_put(owner, filename, data)

    monkeypatch.setattr(Artifacts, "put", collide)
    native = replace(
        config(("system/packaged-runtime",)),
        host_root=str(tmp_path),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        coordinator = Coordinator(
            config=native,
            transport=SystemProtocolTransport(),
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=uuid.uuid4().hex,
        )
        coordinator.run()
        saved = json.loads((artifacts.path / "report.json").read_bytes())
        assert collided is True
        assert saved["status"] == "failed"
        assert saved["cleanup_complete"] is False
        row = saved["cases"][0]
        assert row["cleanup"]["actor_settled"] is True
        assert row["cleanup"]["container_absent"] is True
        assert row["diagnostic_failures"]
        assert (tmp_path / "test-runs" / coordinator.cases[0].case_id).is_dir()
        assert not (tmp_path / "container.json").exists()
        directory = artifacts.path / row["artifact_directory"]
        assert (directory / "integration-manifest.json").is_file()
        collection = json.loads(
            (directory / "system-host-collection.json").read_bytes()
        )
        assert collection["console_observation"] == "observed"
        assert collection["operations"][-1]["operation"] == "system.docker.logs"
        if name == "system-host-create.json":
            assert row["original_failure"]["class"] in (
                "NativeError",
                "FileExistsError",
            )


def _assert_failed_system_streams(
    *,
    failure: dict[str, object],
    target: str,
    mode: str,
) -> None:
    """Check independent stream, lifetime and cause facts from the failed child."""
    receipts = sequence(failure["operations"])
    failed = record(receipts[-1])
    assert failed["operation"] == "system.docker." + target
    assert type(failed["stdout_eof"]) is bool
    assert type(failed["stderr_eof"]) is bool
    assert failed["exit_observed"] is True
    assert failed["settled"] is True
    deadline = failed["deadline"]
    started = failed["started"]
    assert isinstance(deadline, int | float)
    assert isinstance(started, int | float)
    assert deadline > started
    assert failed["deadline_owner"] == "system.docker." + target
    assert record(failed["settlement"])["cleanup_complete"] is True
    assert record(failed["settlement"])["supervisor_exit"] == 0
    assert (
        base64.b64decode(str(record(failed["private_output"])["stdout"]))
        == b"private-system-stdout\x00\xff\n" * 1000
    )
    assert (
        base64.b64decode(str(record(failed["private_output"])["stderr"]))
        == b"private-system-stderr\xff\n" * 1000
    )
    if mode == "nonzero":
        assert failed["stdout_eof"] is True
        assert failed["stderr_eof"] is True
        assert failed["returncode"] == 27
        cause = record(sequence(failure["causes"])[0])
        assert cause["class"] == "CalledProcessError"
        assert cause["returncode"] == 27
        assert (
            base64.b64decode(str(cause["stdout_base64"]))
            == b"private-system-stdout\x00\xff\n" * 1000
        )
        assert (
            base64.b64decode(str(cause["stderr_base64"]))
            == b"private-system-stderr\xff\n" * 1000
        )
    else:
        assert failed["remaining"] == 0
        cause = record(sequence(failure["causes"])[0])
        assert cause["class"] == "ParentOperationError"
        # Alarm interruption can end the drain before EOF is observed.
        # Settlement must not upgrade those original pipe facts to true.
        assert cause["process"] == failed
        assert record(sequence(failure["causes"])[1])["class"] in (
            "NativeError",
            "TimeoutError",
        )


@pytest.mark.parametrize("target", ["start", "logs"])
@pytest.mark.parametrize("mode", ["nonzero", "timeout"])
def test_delivered_system_failure_retains_prior_receipts_original_streams_and_siblings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    mode: str,
) -> None:
    """Real failed children cross the payload, request error and saved report."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_FAILURE", target + ":" + mode)
    native = replace(
        config(("system/packaged-runtime",)),
        host_root=str(tmp_path),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    install_delivered_image(root=tmp_path, image=native.image, build_id=native.build_id)
    sibling = subprocess.Popen(  # noqa: S603 - Owned unrelated local sleeper proves cleanup isolation.
        [sys.executable, str(FIXTURE.with_name("sleep_child.py"))],
    )
    try:
        with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
            coordinator = Coordinator(
                config=native,
                transport=DeliveredFailureTransport(target, mode),
                clock=SystemClock(),
                artifacts=artifacts,
                run_id=uuid.uuid4().hex,
            )
            coordinator.run()
            saved = json.loads((artifacts.path / "report.json").read_bytes())
            assert saved["status"] == "failed"
            assert saved["acceptance_complete"] is False
            row = saved["cases"][0]
            directory = artifacts.path / row["artifact_directory"]
            if target == "start":
                failure = row["original_failure"]["details"]["original_failure"]
                assert [
                    receipt["operation"] for receipt in failure["operations"][:-1]
                ] == [
                    "system.docker.create",
                    "system.docker.ps",
                    "system.docker.inspect",
                ]
                assert row["original_failure"]["details_truncated"] is False
            else:
                collection = json.loads(
                    (directory / "system-host-collection.json").read_bytes()
                )
                failure = collection["console_failure"]
                assert [
                    receipt["operation"] for receipt in failure["operations"][:-1]
                ] == [
                    "system.docker.ps",
                    "system.docker.inspect",
                ]
                probe = json.loads((directory / "system-probe.json").read_bytes())
                assert probe["status"] == "failed"
                assert "root container PID1" in probe["original_failure"]["message"]
                assert collection["state"]["ExitCode"] != 0
                assert (directory / "integration-manifest.json").exists()
            _assert_failed_system_streams(
                failure=record(failure),
                target=target,
                mode=mode,
            )
            assert sibling.poll() is None
            summary = json.dumps(public_summary(saved))
            assert str(tmp_path) not in summary
            assert "private-system" not in summary
            assert all(
                key not in summary
                for key in (
                    "private_output",
                    "operations",
                    "original_failure",
                    "operands",
                )
            )
    finally:
        sibling.terminate()
        sibling.wait(timeout=3)
