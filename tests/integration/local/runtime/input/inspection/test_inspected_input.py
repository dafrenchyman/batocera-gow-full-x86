"""Test inspected input."""

import dataclasses
import json
from contextlib import closing
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.acquisition.inspection import inspect
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case_setup import make_case
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.frontend_fixtures import (
    NativeDisplayWorld,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World
from tests.integration.local.runtime.input.inspection.native_fixtures import (
    prepare_native_runtime,
)
from tests.integration.local.runtime.input.inspection.proc_fixtures import (
    RuntimeFiles,
)


@pytest.mark.parametrize("separator", [" ", "\t", " \t "])
def test_proc_credential_separators_reach_the_inspected_input_gate(
    tmp_path: Path, runtime_files: RuntimeFiles, separator: str
) -> None:
    """Consume actual proc-file observations, including normal kernel tabs."""
    runtime_files.process(
        23,
        22,
        [0, 1000],
        "batocera_gow.runtime.diagnostics.input.receiver.entrypoint",
        fields={
            "Uid": separator.join(["1000"] * 4),
            "Gid": separator.join(["1000"] * 4),
        },
    )

    class ProcWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return runtime_files.inspect()
            return super().request(value, timeout)

    world = ProcWorld(FakeClock())
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), inventory=runtime_files.inventory
        ),
    )
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is not None
    integrity = record(record(row["isolation"])["packaged_integrity"])
    assert integrity["inventory"] == runtime_files.inventory
    assert (
        record(record(integrity["inventory"])["/opt/gow-full-x86/runtime.py"])["uid"]
        == 0
    )
    assert "input" in world.effects
    assert record(row["cleanup"])["state_removed"] is True


def test_restricted_worker_and_approved_native_actors_open_input(
    tmp_path: Path, runtime_files: RuntimeFiles
) -> None:
    """Legacy nonzero bounding sets preserve the observed input authority gate."""
    status = runtime_files.root / "proc/22/status"
    status.write_text(
        status.read_text(encoding="utf-8").replace(
            "CapBnd:\t0000000000000000\n",
            "CapBnd:\t0000000000000001\n",
        ),
        encoding="utf-8",
    )

    class InspectedWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return runtime_files.inspect()
            return super().request(value, timeout)

    world = InspectedWorld(FakeClock())
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), inventory=runtime_files.inventory
        ),
    )
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    integrity = record(record(row["isolation"])["packaged_integrity"])
    assert integrity["inventory"] == runtime_files.inventory
    assert {record(v)["pid"] for v in sequence(integrity["credentials"])} == {
        7,
        22,
        23,
    }
    assert all(
        "CapBnd" not in record(credential)
        for credential in sequence(integrity["credentials"])
    )
    actors = [record(v) for v in sequence(integrity["uinput_actors"])]
    assert {v["pid"] for v in actors} == {22, 23}
    assert all(v["application_root_pid"] == 22 for v in actors)
    assert all(v["read_write"] is True for v in actors)
    assert "input" in world.effects
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("uinput_actors", None),
        ("uinput_actors", []),
        ("approved_process_ids", None),
        ("approved_process_ids", []),
        ("approved_process_ids", [22]),
        ("approved_process_ids", [True, 22, 23]),
    ],
)
def test_host_refuses_incomplete_actual_actor_evidence_before_input(
    tmp_path: Path, runtime_files: RuntimeFiles, field: str, value: object
) -> None:
    """Lost or unapproved actor evidence cannot be replaced by credential success."""
    actor_value = value

    class IncompleteActorsWorld(World):
        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                result = runtime_files.inspect()
                result[field] = actor_value
                return result
            return super().request(value, timeout)

    world = IncompleteActorsWorld(FakeClock())
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), inventory=runtime_files.inventory
        ),
    )
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is None
    assert "input" not in world.effects
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["lobby_absent"] is True
    assert cleanup["container_absent"] is True
    assert cleanup["state_removed"] is True
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["cases"][0]["cleanup"] == cleanup


def test_actual_native_producer_reaches_maintained_host_isolation_gate(
    tmp_path: Path,
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real inspector observations, not copied credentials, reach host inspect."""
    prepare_native_runtime(runtime_files, monkeypatch)
    runtime_files.child(71)

    class ProcNativeWorld(NativeDisplayWorld):
        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return runtime_files.inspect()
            return super().request(value, timeout)

    world = ProcNativeWorld()
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/full",)),
        inventory=runtime_files.inventory,
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
    )
    with closing(Artifacts(tmp_path / "output", "1" * 32)) as artifacts:
        coordinator = Coordinator(settings, world, world.clock, artifacts, "1" * 32)
        deadline = world.clock.now() + 2
        coordinator.preflight = coordinator.call("preflight", deadline)
        coordinator.wolf_id = text(coordinator.preflight["wolf_id"])
        coordinator.active_definition = get_case("frontend/full")
        case = make_case(coordinator=coordinator, name="frontend")
        case.pin = record(coordinator.call("allocate", deadline, case)["pin"])
        case.create_dispatched = True
        coordinator.call("create", deadline, case, payload=case.payload)
        coordinator.discover(deadline, case)
        inspect(coordinator=coordinator, case=case, deadline=deadline)
        observed = record(record(case.isolation)["packaged_integrity"])
        assert observed["inventory"] == runtime_files.inventory
        installed = record(
            record(observed["inventory"])["/opt/gow-full-x86/runtime.py"]
        )
        assert installed["uid"] == 0
        assert type(installed["uid"]) is int
        assert installed["size"] == len(b"packaged runtime fixture\n")
        assert installed["link"] == ""
        credentials = [
            record(credential) for credential in sequence(observed["credentials"])
        ]
        assert {credential["pid"] for credential in credentials} == {22, 23, 24, 71}
        assert all(
            credential["CapBnd"] == "0000000000000000" for credential in credentials
        )
