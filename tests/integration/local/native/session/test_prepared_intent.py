"""Retain prepared media requests without inventing observed provider acceptance."""

import json
from dataclasses import replace

import pytest

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native import session as native_session
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.preparation.cases import retain_psx_selection
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.host.native.reports.replay import load_replay
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.emulators.media.discovery import inspect_media
from batocera_gow.runtime.emulators.media.records import write_selection
from batocera_gow.runtime.emulators.media.selection import select_media
from batocera_gow.runtime.integration_cases import get_case
from tests.integration.local.native.emulators.matrix_fixtures import matrix_config
from tests.integration.local.native.session.session_fixtures import SessionWorld
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)


@pytest.mark.parametrize("prepared", [False, True])
@pytest.mark.parametrize(
    "identifier",
    [
        "duckstation/opengl",
        "duckstation/opengl/refusal/withhold-readiness",
    ],
)
def test_failed_gl_preparation_preserves_intent_without_provider_acceptance(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    identifier: str,
    *,
    prepared: bool,
) -> None:
    """Real private prepared records feed later preparation, not GPU acceptance."""

    class PairedSelectionSession(NativeSession):
        """Supply first-case evidence without running a provider observer."""

        def retain_first_case(self, report: dict[str, object]) -> None:
            """Retain the failed first case's prepared selection, if present."""
            retain_psx_selection(
                self, identifier=identifier, report=report, directory=artifacts.path
            )

    snapshot, _config, images, artifacts = session_inputs
    config = replace(matrix_config(), build_id=snapshot.build_id)
    world = SessionWorld()
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = PairedSelectionSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )
    selected_record = None
    try:
        with session:
            with Artifacts(
                artifacts.path, "b" * 32, parent=artifacts, case_id=identifier
            ) as owner:
                owner.put(
                    "case-context.json",
                    json.dumps(
                        {
                            "case_id": identifier,
                            "image": config.image,
                        }
                    ).encode(),
                )
                if prepared:
                    library = snapshot.root / "library"
                    (library / "psx").mkdir(parents=True)
                    (library / "psx/private-disc.chd").write_bytes(b"synthetic fixture")
                    chosen = select_media(
                        inspect_media(load_catalog().system("psx"), library),
                        lambda _count: 0,
                    )
                    write_selection(
                        owner.path / "psx-duckstation-selection.json", chosen
                    )
                    selected_record = read_reproduction_record(
                        owner.path / "psx-duckstation-selection.json"
                    )
            failed: dict[str, object] = {
                "cases": [
                    {
                        "case_id": identifier,
                        "legacy_name": "psx-duckstation",
                        "status": "failed",
                        "behavior": "failed",
                        "artifact_directory": "b" * 32,
                    }
                ]
            }
            session.retain_first_case(failed)
            report = session.run("duckstation/vulkan")
            assert report["status"] != "passed"
            requested = list(
                artifacts.path.rglob("psx-duckstation-vulkan-requested-selection.json")
            )
            if prepared:
                assert len(requested) == 1
                assert read_reproduction_record(requested[0]) == selected_record
            else:
                assert requested == []
            origins = list(
                artifacts.path.rglob("psx-duckstation-vulkan-replay-origin.json")
            )
            assert len(origins) == 1
            origin = record(json.loads(origins[0].read_bytes()))
            assert origin["original_observed"] is None
            assert origin["comparison"] == (
                "explicit-request-unobserved" if prepared else "additional-content"
            )
            assert not any(
                request["action"] == "provider-observe" for request in world.requests
            )
    finally:
        artifacts.close()


def test_conflicting_paired_requests_refuse_before_session_allocation() -> None:
    """Conflicting explicit GL/Vulkan intent cannot enter preparation."""
    with pytest.raises(NativeError, match="same selected media"):
        replace(
            matrix_config(),
            case_selections={
                "duckstation/opengl": {
                    "schema": 1,
                    "system": "psx",
                    "identity": "a" * 32,
                },
                "duckstation/vulkan": {
                    "schema": 1,
                    "system": "psx",
                    "identity": "b" * 32,
                },
            },
        )


def test_same_backend_replay_requests_survive_session_and_provenance(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Positive and refusal recipes seed their own exact saved private request."""
    snapshot, _config, images, artifacts = session_inputs
    definitions = [
        get_case("nes/fceumm"),
        get_case("nes/fceumm/refusal/withhold-readiness"),
    ]
    config = replace(
        matrix_config(),
        build_id=snapshot.build_id,
        selectors=tuple(definition.id for definition in definitions),
    )
    rows = []
    source = artifacts.path / "original"
    source.mkdir(mode=0o700)
    for index, definition in enumerate(definitions):
        directory = source / str(index)
        directory.mkdir(mode=0o700)
        for filename, value in (
            ("case-context.json", {"case_id": definition.id}),
            (
                "nes-fceumm-requested-selection.json",
                {
                    "schema": 1,
                    "system": "nes",
                    "entry": "nes/private-title.nes",
                    "identity": str(index + 1) * 32,
                    "members": [["private-title", [1, 2, 3, 4], 1]],
                },
            ),
        ):
            path = directory / filename
            path.write_text(json.dumps(value), encoding="utf-8")
            path.chmod(0o600)
        rows.append({"case_id": definition.id, "artifact_directory": str(index)})
    report_path = source / "report.json"
    report_path.write_text(json.dumps({"cases": rows}), encoding="utf-8")
    report_path.chmod(0o600)
    replay = load_replay(
        path=source, definitions=definitions, selection=config.image_selection
    )
    config = replace(
        config,
        case_selections={
            identifier: value.requested for identifier, value in replay.items()
        },
        replay_origins={
            identifier: value.private_record() for identifier, value in replay.items()
        },
    )
    world = SessionWorld()
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )
    try:
        with session:
            for definition in definitions:
                report = session.run(definition.id)
                assert report["cleanup_complete"] is True
                evidence = record(session.report_evidence[definition.id])
                row = record(sequence(report["cases"])[0])
                directory = (artifacts.path / text(evidence["path"])).parent / text(
                    row["artifact_directory"]
                )
                requested = read_reproduction_record(
                    directory / "nes-fceumm-requested-selection.json"
                )
                assert requested == replay[definition.id].requested
                origin = record(
                    json.loads(
                        (directory / "nes-fceumm-replay-origin.json").read_bytes()
                    )
                )
                assert origin["source"] == str(replay[definition.id].source)
                assert origin["original_requested"] == requested
                assert origin["original_observed"] is None
                assert origin["comparison"] == "saved-request-unobserved"
            seeded = [
                record(request["selection"])["identity"]
                for request in world.requests
                if request["action"] == "seed_selection"
            ]
            assert seeded == ["1" * 32, "2" * 32]
    finally:
        artifacts.close()
