"""Test lifecycle."""

import base64
import json
import shutil
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence, text
from tests.integration.local.native.system.protocol_fixtures import (
    ProtocolOperations,
    configured,
)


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
