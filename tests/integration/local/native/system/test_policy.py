"""Test policy."""

import base64
import json
import shutil
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from tests.integration.local.native.system.protocol_fixtures import (
    ProtocolOperations,
    configured,
)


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
