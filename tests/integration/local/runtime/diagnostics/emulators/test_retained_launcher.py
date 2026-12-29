"""Test retained launcher."""

import json
from dataclasses import (
    replace,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    NativeError,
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
from batocera_gow.host.native.reports.admission import (
    admit_report,
)
from batocera_gow.host.native.reports.probe import (
    validate_retained_probe,
)
from batocera_gow.runtime.emulators.media.catalog import (
    load_catalog,
)
from batocera_gow.runtime.integration_cases import (
    get_case,
)
from batocera_gow.runtime.resources import (
    publish_json,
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

from .lookup_probe_fixtures import run_lookup_child
from .lookup_world_fixtures import LookupEvidenceWorld


@pytest.mark.parametrize(
    ("damage_file", "field", "replacement"),
    [
        ("launcher-output-private.json", "stdout_eof", False),
        ("launcher-output-private.json", "settlement_observation", True),
        ("launcher-output-private.json", "stdout_base64", "AAAA"),
        (
            "emulator-launcher-exit.json",
            "launcher",
            {"pid": 1, "start": 1, "code": 203},
        ),
        ("emulator-launcher-exit.json", "emulator", {"pid": 9, "start": 1}),
        ("emulator-cleanup-start.json", "observed", 1),
        ("selection.json", "identity", "0" * 32),
    ],
)
def test_live_and_saved_launcher_refusal_reopen_original_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage_file: str,
    field: str,
    replacement: object,
) -> None:
    """Accept pre-game MrBoom without a gameStop; reject spliced original proof."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    definition = get_case("mrboom/wayland/refusal/launcher-error")
    producer = tmp_path / "producer"
    run_lookup_child(
        directory=producer,
        selection=selection,
        mode="refused",
        monkeypatch=monkeypatch,
        case=definition.legacy_name,
    )
    native_config = replace(
        config(),
        roots=None,
        selectors=(definition.id,),
        image_selection=selection,
        negative_control=definition.control,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
    )
    clock = FakeClock()
    artifacts = Artifacts(tmp_path / "evidence", "2" * 32)
    try:
        coordinator = Coordinator(
            config=native_config,
            transport=LookupEvidenceWorld(clock, producer),
            clock=clock,
            artifacts=artifacts,
            run_id="2" * 32,
        )
        case = NativeCase(
            name=definition.legacy_name,
            case_id="fixture",
            token=coordinator.run_id,
            payload={},
            runner={},
            pin={},
            container_id="fixture",
            lobby_id="fixture",
            canonical_id=definition.id,
            evidence_directory=artifacts.path,
        )
        assert collect(coordinator=coordinator, case=case, deadline=clock.now() + 2)
        admit_report(
            case=case, settings=coordinator.config, directory=coordinator.artifacts.path
        )
        probe_name = case.captures[case.name + "-emulator-probe.json"]
        probe = record(json.loads((artifacts.path / probe_name).read_bytes()))
        publish_json(
            artifacts.path / "case-observations.json",
            {
                "schema": 1,
                "case_id": definition.id,
                "resource_case_id": "fixture",
                "token": case.token,
                "configuration": native_config.context_record(),
                "payload": {},
                "runner": {},
                "pin": {},
                "container_id": "fixture",
                "lobby_id": "fixture",
            },
        )
        row = {
            "image": native_config.image,
            "build_id": native_config.build_id,
            "selection": selection.record(),
            "cleanup": {"status": "passed"},
            "evidence": {
                "files": {
                    key.removeprefix(case.name + "-"): name
                    for key, name in case.captures.items()
                },
            },
        }
        validate_retained_probe(
            definition=definition, row=row, probe=probe, directory=artifacts.path
        )
        damaged = artifacts.path / case.captures[case.name + "-" + damage_file]
        changed = record(json.loads(damaged.read_bytes()))
        changed[field] = replacement
        damaged.write_text(json.dumps(changed), encoding="utf-8")
        with pytest.raises(NativeError, match="Stock launcher refusal"):
            admit_report(
                case=case,
                settings=coordinator.config,
                directory=coordinator.artifacts.path,
            )
        with pytest.raises(NativeError, match="Stock launcher refusal"):
            validate_retained_probe(
                definition=definition, row=row, probe=probe, directory=artifacts.path
            )
    finally:
        artifacts.close()
