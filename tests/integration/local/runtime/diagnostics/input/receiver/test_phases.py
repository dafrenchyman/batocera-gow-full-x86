"""Join actual child transcript, original focus stages and normal reaping."""

import json
import os
import time
from collections.abc import Mapping
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    consumer_process,
    consumers,
    control,
    evidence,
    native,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.selection import ImageSelection


@pytest.mark.parametrize("fault", ["none", "repeat", "unfocused", "stuck"])
def test_native_phase_uses_real_child_transcript_and_reaps_normally(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """An app pass needs exact consumer events, not the root phase's passed bit."""
    process, marker = external_consumer
    # The child reads this file as external input; changing the parent environment
    # after spawn would not change the child's independent observations.
    probe = native.NativeProbe()
    probe.mode = process.mode
    probe.consumer_diagnostic.mode = process.mode

    def launched(
        backend: str, *, mode: ProducerMode, selection: ImageSelection
    ) -> consumer_process.ConsumerProcess:
        assert (backend, mode, selection) == (
            "wayland",
            process.mode,
            probe.consumer_diagnostic.selection,
        )
        return process

    monkeypatch.setattr(consumers, "ConsumerProcess", launched)
    prepared: dict[str, object] = {
        "final": {"devt": 123},
        "compositor": {"pid": 41, "start": 99},
        "admission": [{"fd": 17}],
    }
    probe.consumer_diagnostic.consumer_result["prepare"] = prepared
    root_record: dict[str, object] = {}

    def root_phase(value: Mapping[str, object]) -> dict[str, object]:
        assert value == {
            "command": "transport-diagnostic",
            "operation": "normal-native-initial",
        }
        root_record.update(
            name="normal-native-initial",
            status="passed",
            begin_monotonic_ns=time.monotonic_ns(),
            final=prepared["final"],
            compositor=prepared["compositor"],
            admission=prepared["admission"],
            events={
                "shortcut": [[1, 139, 1], [1, 139, 0]],
                "final": [[1, 57, 1], [1, 57, 0]],
            },
            active_keys={"shortcut": [], "final": []},
            device_removed={"shortcut": False, "final": False},
        )
        marker.with_name("fault").write_text(fault, encoding="ascii")
        marker.write_bytes(b"ready")
        root_record["end_monotonic_ns"] = time.monotonic_ns()
        return {
            "phase": "normal-native-initial",
            "name": "normal-native-initial",
            "status": "passed",
            "record": root_record,
        }

    monkeypatch.setattr(control, "request", root_phase)
    if fault == "none":
        probe.consumer_diagnostic.consumer_phase("normal-native-initial")
        assert probe.consumer_diagnostic.consumer_cases[0]["status"] == "passed"
    else:
        with pytest.raises(evidence.ProbeError, match=r"SDL|timeout"):
            probe.consumer_diagnostic.consumer_phase("normal-native-initial")
        assert probe.consumer_diagnostic.consumer_cases[0]["status"] == "failed"
    assert probe.consumer_diagnostic.consumer_cases[0]["root_phase"] == root_record
    stages = evidence.object_rows(probe.consumer_diagnostic.consumer_cases[0]["focus"])
    assert len(stages) == 1
    assert stages[0]["status"] == "passed"
    assert stages[0]["before_ns"] == process.launched_ns
    assert int(str(stages[0]["after_ns"])) - process.launched_ns <= 10_000_000_000
    focus_snapshot = evidence.object_record(stages[0]["snapshot"])
    assert process.process is not None
    assert focus_snapshot["pid"] == process.process.pid
    assert focus_snapshot["events"] == []
    assert focus_snapshot["sequence_start"] == focus_snapshot["sequence_end"] == 0
    assert probe.consumer_diagnostic.consumer_cases[0]["consumers"]
    probe.consumer_diagnostic.stop_consumer("wayland")
    exit_record = evidence.object_record(probe.consumer_diagnostic.exits["wayland"])
    assert exit_record["returncode"] == 0
    assert exit_record["forced_kill"] is False
    probe.output = marker.parent / "transport-probe.json"
    probe.consumer_diagnostic.publish_consumers()
    data = (marker.parent / "native-transport-consumers.json").read_bytes()
    report = evidence.object_record(json.loads(data))
    assert report["status"] == "failed"
    assert (
        evidence.object_rows(report["cases"])[0]["status"]
        == probe.consumer_diagnostic.consumer_cases[0]["status"]
    )
    reference = evidence.object_record(probe.result["native_transport"])
    assert reference["bytes"] == len(data)


def assert_normal_focus_roles(probe: native.NativeProbe) -> None:
    """Check raw stage roles and original deadlines against each case snapshot."""
    expected = [
        [("wayland", True, 10_000_000_000, 0)],
        [("x11", True, 10_000_000_000, 0), ("wayland", False, 3_000_000_000, 2)],
        [("wayland", True, 5_000_000_000, 2)],
    ]
    previous_root_end = 0
    for row, wanted in zip(
        probe.consumer_diagnostic.consumer_cases, expected, strict=True
    ):
        assert row["status"] == "passed"
        stages = evidence.object_rows(row["focus"])
        assert len(stages) == len(wanted)
        root = evidence.object_record(row["root_phase"])
        consumers = evidence.object_record(row["consumers"])
        for stage, (backend, focused, budget, offset) in zip(
            stages, wanted, strict=True
        ):
            assert set(stage) == {
                "backend",
                "focused",
                "status",
                "before_ns",
                "after_ns",
                "snapshot",
            }
            assert (stage["backend"], stage["focused"], stage["status"]) == (
                backend,
                focused,
                "passed",
            )
            before, after = int(str(stage["before_ns"])), int(str(stage["after_ns"]))
            snapshot = evidence.object_record(stage["snapshot"])
            case_snapshot = evidence.object_record(consumers[backend])
            assert (
                previous_root_end < before <= int(str(snapshot["sampled_ns"])) <= after
            )
            assert after - before <= budget
            assert after <= int(str(root["begin_monotonic_ns"]))
            assert snapshot["events"] == []
            assert snapshot["space_held"] is False
            assert snapshot["focused"] is focused
            assert snapshot["sequence_start"] == snapshot["sequence_end"] == offset
            for key in (
                "pid",
                "start",
                "backend_actual",
                "window_id",
                "credentials",
                "identity",
            ):
                assert snapshot[key] == case_snapshot[key]
            previous_root_end = after
        previous_root_end = int(str(root["end_monotonic_ns"]))
    x11_exit = evidence.object_record(probe.consumer_diagnostic.exits["x11"])
    assert x11_exit["returncode"] == 0
    assert x11_exit["forced_kill"] is False
    returned = evidence.object_rows(
        probe.consumer_diagnostic.consumer_cases[2]["focus"]
    )[0]
    assert int(str(returned["before_ns"])) >= int(str(x11_exit["end_ns"]))
    with pytest.raises(ChildProcessError):
        os.waitpid(int(str(x11_exit["pid"])), os.WNOHANG)


def test_native_normal_focus_stages_pin_raw_roles_and_original_order(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise actual children/sockets/reaping across all three normal phases."""
    initial, marker = external_consumer
    constructor = consumer_process.ConsumerProcess
    children: list[consumer_process.ConsumerProcess] = []
    probe = native.NativeProbe()
    probe.mode = initial.mode
    probe.consumer_diagnostic.mode = initial.mode
    prepared: dict[str, object] = {
        "final": {"devt": 123},
        "compositor": {"pid": 41, "start": 99},
        "admission": [{"fd": 17}],
    }
    probe.consumer_diagnostic.consumer_result["prepare"] = prepared

    def launch(
        backend: str, *, mode: ProducerMode, selection: ImageSelection
    ) -> consumer_process.ConsumerProcess:
        if backend == "wayland":
            return initial
        assert backend == "x11"
        child = constructor(backend=backend, mode=mode, selection=selection)
        children.append(child)
        assert child.pin is not None
        marker.with_name("wayland-unfocus-while").write_text(
            json.dumps({"pid": child.pin.pid, "start": child.pin.start}),
            encoding="ascii",
        )
        return child

    def root_phase(value: Mapping[str, object]) -> dict[str, object]:
        name = str(value["operation"])
        assert value["command"] == "transport-diagnostic"
        assert name in (
            "normal-native-initial",
            "normal-x11-active",
            "normal-native-return",
        )
        started = time.monotonic_ns()
        backend = "x11" if name == "normal-x11-active" else "wayland"
        marker.write_text(
            json.dumps(
                {
                    "phase": name,
                    "actions": {backend: ["press", "release"]},
                }
            ),
            encoding="ascii",
        )
        return {
            "record": {
                "name": name,
                "status": "passed",
                "begin_monotonic_ns": started,
                "end_monotonic_ns": time.monotonic_ns(),
                "final": prepared["final"],
                "compositor": prepared["compositor"],
                "admission": prepared["admission"],
                "events": {
                    "shortcut": [[1, 139, 1], [1, 139, 0]],
                    "final": [[1, 57, 1], [1, 57, 0]],
                },
                "active_keys": {"shortcut": [], "final": []},
                "device_removed": {"shortcut": False, "final": False},
            }
        }

    monkeypatch.setattr(consumers, "ConsumerProcess", launch)
    monkeypatch.setattr(control, "request", root_phase)
    try:
        for name in (
            "normal-native-initial",
            "normal-x11-active",
            "normal-native-return",
        ):
            probe.consumer_diagnostic.consumer_phase(name)
        assert_normal_focus_roles(probe)
    finally:
        for backend in list(probe.consumer_diagnostic.consumers):
            probe.consumer_diagnostic.stop_consumer(backend)
        for child in children:
            child.close()
