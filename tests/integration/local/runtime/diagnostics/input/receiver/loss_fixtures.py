"""Native receiver loss, recreation, capture and independent cleanup assertions."""

import json
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.receiver import (
    control,
    evidence,
    native,
)
from batocera_gow.runtime.display.producer import ProducerMode
from tests.integration.local.runtime.diagnostics.input.transport.platform import (
    Platform,
)
from tests.integration.local.runtime.diagnostics.input.transport.stock_fixtures import (
    NativeEvdev,
)


def assert_stock_operation_envelopes(platform: Platform) -> None:
    """Keep ordinary stock replies distinct from the fixed-pad extension replies."""
    ordinary = {"start", "stop", "clear"}
    for value, response in zip(platform.requests, platform.responses, strict=True):
        command = value["command"]
        assert response["ok"] is True
        if command in ordinary:
            assert set(response) == {
                "ok",
                "operation",
                "generation",
                "last_stop",
                "output",
            }
            assert response["operation"] == command
            assert response["output"] == (
                "usable" if command == "start" else "inactive"
            )
            assert type(response["generation"]) is int
            assert response["generation"] > 0
        else:
            assert response["command"] == command
            assert "operation" not in response


def assert_loss_cleanup(
    platform: Platform, probe: native.NativeProbe, work: Path
) -> None:
    """Retain private-context, child-reaping and independent route assertions."""
    assert probe.result["cleanup"] == {"status": "passed", "errors": []}
    assert probe.context_changed is False
    assert json.loads(platform.original_read(platform.context_path)) == json.loads(
        platform.original_context
    )
    assert not work.exists()
    assert not list(platform.configuration.glob("*.json"))
    assert platform.display.closed is True
    assert platform.pad is False
    assert platform.pad_exits == [0, 0]
    assert len(platform.stops) == 2
    assert all(
        item["returncode"] == 0 and item["forced_kill"] is False
        for item in platform.stops
    )
    assert all(
        all(evidence.object_record(item["cleanup"]).values()) for item in platform.stops
    )
    assert (
        len([item for item in platform.requests if item.get("command") == "start"]) == 2
    )
    assert any(item.get("command") == "clear" for item in platform.requests)
    assert_stock_operation_envelopes(platform)
    chord_frames = [
        frame
        for frame in platform.frames
        if any(code == 315 for _kind, code, _value in frame)
    ]
    assert chord_frames == [
        [(1, 316, 1), (1, 315, 1)],
        [(1, 315, 0), (1, 316, 0)],
        [(1, 316, 1), (1, 315, 1)],
        [(1, 315, 0), (1, 316, 0)],
    ]


def configure_loss_probe(
    probe: native.NativeProbe, platform: Platform, root: Path
) -> Path:
    """Prepare shared scenario state using only root-observed context bytes."""
    probe.evdev = NativeEvdev()
    probe.receiver = platform.display
    probe.mode = ProducerMode(width=320, height=240, refresh=60)
    probe.output = root / "transport-probe.json"
    work = root / "work"
    work.mkdir()
    probe.work, probe.work_identity = work, evidence.file_identity(work)
    probe.save_initial_context(platform.state())
    probe.selected_case = "held_graceful_source_removal_and_recreation"
    return work


def assert_loss_sequence(row: evidence.CaseRow) -> None:
    """Require all optional loss observations before checking their exact values."""
    assert row["status"] == "passed"
    assert "disconnect_passed" in row
    assert row["disconnect_passed"] is True
    assert "disconnect_sequence" in row
    assert row["disconnect_sequence"] == [
        ["Control_L", "press"],
        ["F12", "press"],
        ["Control_L", "release"],
        ["F12", "release"],
    ]
    assert "recreated_first_use_passed" in row
    assert row["recreated_first_use_passed"] is True
    assert "recreated_held_duration_ms" in row
    assert control.integer(row["recreated_held_duration_ms"]) >= 230
    assert "held_after_recreated_first_use" in row
    assert row["held_after_recreated_first_use"] == []


def assert_loss_captures(
    probe: native.NativeProbe, row: evidence.CaseRow, root: Path
) -> None:
    """Join both real stock capture receipts to the actual output bytes."""
    assert "capture" in row
    capture = evidence.object_record(row["capture"])
    assert capture["mechanism"] == "stock grim/wlr-screencopy"
    assert capture["width"] == 320
    assert capture["height"] == 240
    image = root / "held_graceful_source_removal_and_recreation.png"
    assert image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    failure_capture = probe.capture_failure()
    assert failure_capture["mechanism"] == "stock grim/wlr-screencopy"
    assert failure_capture["width"] == 320
    assert failure_capture["height"] == 240
    assert (root / "receiver-failure.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
