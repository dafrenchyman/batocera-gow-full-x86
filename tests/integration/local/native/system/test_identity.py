"""Test identity."""

import json
import shutil
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from tests.integration.local.native.system.protocol_fixtures import (
    ProtocolOperations,
    configured,
)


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
