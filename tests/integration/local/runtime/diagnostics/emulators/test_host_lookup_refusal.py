"""Test host lookup refusal."""

import json
from dataclasses import (
    replace,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)
from batocera_gow.host.native.acquisition.collection import (
    collect,
)
from batocera_gow.host.native.artifacts.publisher import (
    Artifacts,
)
from batocera_gow.host.native.case import (
    NativeCase,
)
from batocera_gow.host.native.coordination import (
    Coordinator,
)
from batocera_gow.runtime.diagnostics.emulators.entrypoint import execute_probe
from batocera_gow.runtime.integration_cases import (
    get_case,
)
from batocera_gow.runtime.resources import (
    publish_json,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
)
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
)

from .lookup_world_fixtures import LookupEvidenceWorld
from .selection_probe_fixtures import SelectionOnlyProbe


@pytest.mark.parametrize("foreign_report", [False, True])
def test_host_keeps_only_the_selected_early_replay_refusal_as_primary(
    tmp_path: Path, *, foreign_report: bool
) -> None:
    """Prefer the producer's cause and retain the host diagnostic separately."""
    producer = tmp_path / "producer"
    producer.mkdir(mode=0o700)
    request: dict[str, object] = {
        "schema": 1,
        "system": "nes",
        "entry": "../private.nes",
    }
    reproduction = producer / "requested.json"
    publish_json(reproduction, request)
    definition = get_case("nes/fceumm")
    probe = SelectionOnlyProbe(
        directory=producer,
        reproduction=reproduction,
        reproduce_required=True,
        case=definition.legacy_name,
        catalog_path=Path("tests/assets/media/stock-es_systems-v43.1.cfg"),
    )
    assert execute_probe(probe) == 1
    report_path = producer / "emulator-probe.json"
    report = record(json.loads(report_path.read_bytes()))
    if foreign_report:
        report["case"] = "snes-snes9x"
        report_path.write_text(json.dumps(report), encoding="utf-8")
    settings = replace(
        config(),
        selectors=(definition.id,),
        case_selections={definition.id: request},
    )
    clock = FakeClock()
    run_id = "3" * 32
    host_failure: dict[str, object] = {"operation": "collect", "class": "NativeError"}
    with Artifacts(tmp_path / "evidence", run_id) as artifacts:
        coordinator = Coordinator(
            settings, LookupEvidenceWorld(clock, producer), clock, artifacts, run_id
        )
        case = NativeCase(
            name=definition.legacy_name,
            case_id="fixture",
            canonical_id=definition.id,
            token=run_id,
            payload={},
            runner={},
            original_failure=host_failure,
        )
        assert collect(coordinator=coordinator, case=case, deadline=clock.now() + 2)
        # Re-collection must not append the same host cause again.
        assert collect(coordinator=coordinator, case=case, deadline=clock.now() + 2)
        retained = record(
            json.loads(
                (artifacts.path / (case.name + "-emulator-probe.json")).read_bytes()
            )
        )
        assert retained["original_failure"] == report["original_failure"]
        if foreign_report:
            assert case.original_failure == host_failure
            assert case.diagnostic_failures == []
        else:
            assert case.original_failure == retained["original_failure"]
            assert case.diagnostic_failures == [host_failure]
