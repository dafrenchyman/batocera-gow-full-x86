"""Keep two X11 consumer focus and action roles independently pinned."""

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
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    probe as probe_owner,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.input.process_pins import process_stat
from batocera_gow.runtime.selection import ImageSelection, profile_selection

from .consumer_fixtures import (
    observe_credential_operands,
)


def assert_legacy_consumer_roles(driver: consumers.ConsumerDiagnostic) -> None:
    """Retain independent process, backend, role, neutrality and exit assertions."""
    states = evidence.object_record(driver.consumer_cases[1]["consumers"])
    first = evidence.object_record(states["foreground"])
    second = evidence.object_record(states["cover"])
    assert first["pid"] != second["pid"]
    assert first["role"] == "foreground"
    assert second["role"] == "cover"
    assert first["backend_actual"] == second["backend_actual"] == "x11"
    assert first["events"] == []
    assert driver.exits["cover"]


@pytest.mark.parametrize(
    "fault", ["none", "repeat", "duplicate", "background", "action", "focus-return"]
)
def test_two_x11_consumers_keep_independent_focus_action_and_return_ownership(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Exercise two real pinned children with the same SDL backend, never one alias."""
    unused, marker = external_consumer
    unused.close()
    constructor = consumer_process.ConsumerProcess
    owner = probe_owner.Probe()
    driver = consumers.ConsumerDiagnostic(
        owner=owner,
        mode=unused.mode,
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    observe_credential_operands(monkeypatch, {"CapBnd": "00000000a80425fb"})
    prepared: dict[str, object] = {
        "final": {"devt": 123},
        "worker": {"pid": 25, "start": 2500},
        "admission": [{"fd": 17}],
    }
    driver.consumer_result["prepare"] = prepared
    children: list[consumer_process.ConsumerProcess] = []

    def launch(
        backend: str,
        *,
        mode: ProducerMode,
        selection: ImageSelection,
        role: str | None = None,
    ) -> consumer_process.ConsumerProcess:
        assert backend == "x11"
        assert role in ("foreground", "cover")
        child = constructor(backend=backend, mode=mode, role=role, selection=selection)
        children.append(child)
        if role == "cover":
            assert child.pin is not None
            marker.with_name("foreground-unfocus-while").write_text(
                json.dumps({"pid": child.pin.pid, "start": child.pin.start}),
                encoding="ascii",
            )
        return child

    def root_phase(value: Mapping[str, object]) -> dict[str, object]:
        name = str(value["operation"])
        began = time.monotonic_ns()
        role = "cover" if name == "normal-x11-active" else "foreground"
        actions: dict[str, object] = {role: ["press", "release"]}
        if name == "normal-x11-active":
            if fault == "background":
                actions["foreground"] = ["press", "release"]
            else:
                marker.with_name("fault").write_text(fault, encoding="ascii")
        marker.write_text(
            json.dumps({"phase": name, "actions": actions}), encoding="ascii"
        )
        return {
            "record": {
                **prepared,
                "name": name,
                "status": "passed",
                "begin_monotonic_ns": began,
                "end_monotonic_ns": time.monotonic_ns(),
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
        driver.consumer_phase("normal-native-initial")
        if fault in ("repeat", "duplicate", "background", "action"):
            with pytest.raises(evidence.ProbeError):
                driver.consumer_phase("normal-x11-active")
        else:
            driver.consumer_phase("normal-x11-active")
            if fault == "focus-return":
                marker.with_name("foreground-unfocus-while").write_text(
                    json.dumps(
                        {"pid": os.getpid(), "start": process_stat(os.getpid())[1]}
                    ),
                    encoding="ascii",
                )
                with pytest.raises(evidence.ProbeError, match="deadline"):
                    driver.consumer_phase("normal-native-return")
            else:
                driver.consumer_phase("normal-native-return")
                assert_legacy_consumer_roles(driver)
    finally:
        for role in list(driver.consumers):
            driver.stop_consumer(role)
        for child in children:
            child.close()
