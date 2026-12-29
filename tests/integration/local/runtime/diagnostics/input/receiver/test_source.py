"""Exercise probe decisions with owned files, sockets and display transcripts.

Injected event transcripts do not qualify stock evmapy, X11 or native devices.
"""

import json
import socket
import subprocess
from pathlib import Path
from queue import Queue
from threading import Thread

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
    legacy_source,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    probe as probe_owner,
)
from tests.integration.local.runtime.diagnostics.input.receiver.fixtures import (
    TranscriptPad,
    TranscriptReceiver,
)


@pytest.mark.parametrize(
    "payload", [b'[{"path":"/fixture/event7"}]', b"{}", b"[false]"]
)
def test_control_socket_validates_reply_and_removes_private_client(
    scratch_probe: probe_owner.Probe, payload: bytes
) -> None:
    """Use a real local datagram exchange and retire the reply socket on failure."""
    requests: Queue[bytes] = Queue()
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as server:
        server.bind(str(legacy_source.EVMAPY / "evmapy.socket"))
        server.settimeout(2)

        def respond() -> None:
            request, address = server.recvfrom(65536)
            requests.put(request)
            server.sendto(payload, address)

        thread = Thread(target=respond)
        thread.start()
        try:
            if payload.startswith(b'[{"'):
                assert scratch_probe.control_list() == [{"path": "/fixture/event7"}]
            else:
                with pytest.raises(evidence.ProbeError, match="diagnostic JSON"):
                    scratch_probe.control_list()
        finally:
            thread.join(timeout=3)
        assert not thread.is_alive()
        assert requests.get(timeout=1) == b'{"command":"list","wait":true}'
    assert not (scratch_probe.work_directory() / "control.socket").exists()
    assert scratch_probe.owned_files == {}


def test_missing_control_server_leaves_no_private_socket(
    scratch_probe: probe_owner.Probe,
) -> None:
    """Unavailable stock control remains pending, not fabricated readiness."""
    assert scratch_probe.control_list() is None
    assert scratch_probe.owned_files == {}
    assert not (scratch_probe.work_directory() / "control.socket").exists()


def test_owned_daemon_stop_reaps_child_and_only_its_matching_runtime_entries(
    scratch_probe: probe_owner.Probe, owned_child: subprocess.Popen[bytes]
) -> None:
    """Real process shutdown records identity and removes pinned socket/readiness."""
    ready = legacy_source.EVMAPY / "ready"
    ready.write_bytes(b"ready")
    unrelated = legacy_source.EVMAPY / "operator.json"
    unrelated.write_bytes(b"foreign")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as server:
        server.bind(str(legacy_source.EVMAPY / "evmapy.socket"))
        scratch_probe.evmapy = owned_child
        scratch_probe.stop_evmapy()
    assert owned_child.poll() is not None
    assert scratch_probe.evmapy is None
    assert scratch_probe.process_records == [
        {"pid": owned_child.pid, "returncode": -15, "forced_kill": False},
    ]
    assert not ready.exists()
    assert not (legacy_source.EVMAPY / "evmapy.socket").exists()
    assert unrelated.read_bytes() == b"foreign"


def test_controller_configuration_selects_only_stock_actions_and_refuses_overwrite(
    scratch_probe: probe_owner.Probe,
    receiver_probe: tuple[probe_owner.Probe, TranscriptReceiver, TranscriptPad],
    stock_inputs: tuple[Path, Path],
) -> None:
    """Publish a pinned mapping without descriptions or unrelated stock actions."""
    del stock_inputs
    evdev = receiver_probe[0].evdev
    assert evdev is not None
    scratch_probe.evdev = evdev
    scratch_probe.write_pad_configuration("event7")
    config = legacy_source.EVMAPY / "event7.json"
    value = evidence.object_record(json.loads(config.read_text(encoding="utf-8")))
    assert value == {
        "grab": False,
        "axes": [],
        "buttons": [
            {"name": "hotkey", "code": 316},
            {"name": "start", "code": 315},
            {"name": "b", "code": 304},
            {"name": "a", "code": 305},
            {"name": "y", "code": 307},
        ],
        "actions": [
            {"trigger": ["hotkey", "start"], "type": "key", "target": "KEY_EXIT"},
            {"trigger": ["hotkey", "b"], "type": "key", "target": "KEY_MENU"},
            {"trigger": ["hotkey", "y"], "type": "key", "target": "KEY_SAVE"},
        ],
    }
    original = config.read_bytes()
    with pytest.raises(FileExistsError):
        scratch_probe.write_pad_configuration("event7")
    assert config.read_bytes() == original
    scratch_probe.close()
    assert not config.exists()


@pytest.mark.parametrize(
    "fault", ["duplicate-action", "wrong-action-type", "wrong-shortcuts"]
)
def test_configuration_refuses_ambiguous_or_changed_stock_rules_before_write(
    scratch_probe: probe_owner.Probe,
    stock_inputs: tuple[Path, Path],
    fault: str,
) -> None:
    """Reject changed upstream prerequisites rather than invent replacement policy."""
    actions, mappings = stock_inputs
    if fault == "wrong-shortcuts":
        mappings.write_text('{"KEY_EXIT":"menu"}', encoding="utf-8")
    else:
        action: dict[str, object] = {
            "trigger": ["hotkey", "start"],
            "type": "key",
            "target": "KEY_EXIT",
        }
        rows = [
            action,
            {"trigger": ["hotkey", "b"], "type": "key"},
            {"trigger": ["hotkey", "y"], "type": "key"},
        ]
        if fault == "duplicate-action":
            rows.append(dict(action))
        else:
            action["type"] = "command"
        actions.write_text(json.dumps({"actions_player1": rows}), encoding="utf-8")
    with pytest.raises(evidence.ProbeError, match="stock"):
        scratch_probe.write_pad_configuration("event7")
    assert not (legacy_source.EVMAPY / "event7.json").exists()
    assert scratch_probe.owned_files == {}
