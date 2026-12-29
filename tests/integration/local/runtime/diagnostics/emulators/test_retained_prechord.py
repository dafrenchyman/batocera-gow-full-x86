"""Test retained prechord."""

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
    text,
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
from batocera_gow.host.native.reports.admission import (
    admit_report,
)
from batocera_gow.host.native.reports.case_reduction import (
    reduce_case,
)
from batocera_gow.runtime.emulators.media.catalog import (
    load_catalog,
)
from batocera_gow.runtime.integration_cases import (
    get_case,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
)
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
)

from .lookup_world_fixtures import LookupEvidenceWorld
from .prechord_publication_fixtures import (
    damage_pre_chord_receipts,
    pre_chord_case_row,
    publish_pre_chord_fixture,
)


@pytest.mark.parametrize("control", ["pre-chord-death", "withhold-readiness"])
@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "missing-partial",
        "missing-recheck",
        "different-mount",
        "exhausted",
        "wrong-actor",
        "bad-sample",
        "unobserved",
        "terminal",
        "bad-cleanup",
        "outside",
    ],
)
def test_live_and_saved_pre_chord_refusal_admit_only_original_partial_log(
    tmp_path: Path, damage: str, control: str
) -> None:
    """The common reducer accepts a checked partial sample, not a terminal pass."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    definition = get_case(f"duckstation/vulkan/refusal/{control}")
    native_config = replace(
        config(),
        selectors=(definition.id,),
        image_selection=selection,
        negative_control=definition.control,
        debug="0",
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
    )
    producer = tmp_path / "producer"
    publish_pre_chord_fixture(producer, definition, selection)
    clock = FakeClock()
    artifacts = Artifacts(tmp_path / "evidence", "2" * 32)
    try:
        coordinator = Coordinator(
            native_config,
            LookupEvidenceWorld(clock, producer),
            clock,
            artifacts,
            "2" * 32,
        )
        coordinator.active_definition = definition
        case = NativeCase(
            name=definition.legacy_name,
            canonical_id=definition.id,
            case_id="fixture",
            token=coordinator.run_id,
            payload={},
            runner={},
        )
        assert not collect(coordinator=coordinator, case=case, deadline=clock.now() + 2)
        admit_report(
            case=case, settings=coordinator.config, directory=coordinator.artifacts.path
        )
        row = pre_chord_case_row(artifacts.path, case, native_config, definition)
        reduced = reduce_case(
            definition, row, selection=selection, directory=artifacts.path
        )
        assert reduced["status"] == reduced["diagnostics"] == "passed", reduced
        evidence = record(reduced["evidence"])
        files = record(evidence["files"])
        partial_name = "duckstation-source-log-private.json"
        private = artifacts.path / text(files[partial_name])
        raw = private.read_bytes()
        assert raw == (producer / partial_name).read_bytes()
        encoded_sample = text(record(json.loads(raw))["stdout_base64"])
        assert encoded_sample not in json.dumps(reduced)
        if damage == "none":
            return
        if damage == "missing-partial":
            private.unlink()
        elif damage == "outside":
            files[partial_name] = str(producer / partial_name)
            reduced["evidence"] = {**evidence, "files": files}
        elif damage == "bad-cleanup":
            reduced["cleanup"] = {**record(reduced["cleanup"]), "state_removed": False}
        else:
            damage_pre_chord_receipts(
                private, artifacts.path / text(files["emulator-probe.json"]), damage
            )
        reopened = reduce_case(
            definition, reduced, selection=selection, directory=artifacts.path
        )
        assert reopened["status"] == reopened["diagnostics"] == "failed"
    finally:
        artifacts.close()
