"""Exercise replay resolution through real private retained artifacts."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.readers import retention_file_pin
from batocera_gow.host.native.reports.replay import load_replay
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.emulators.media.discovery import inspect_media
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.emulators.media.records import read_selection, write_selection
from batocera_gow.runtime.emulators.media.selection import select_media
from batocera_gow.runtime.integration_cases import get_case, resolve_selectors
from batocera_gow.runtime.selection import LEGACY_SELECTION


def private_json(path: Path, value: object) -> None:
    """Publish fixture records with the production reader's actual permissions."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    path.write_text(json.dumps(value), encoding="utf-8")
    path.chmod(0o600)


def test_saved_request_without_observation_stays_unobserved(tmp_path: Path) -> None:
    """Early failure preserves intent without manufacturing consumed evidence."""
    definition = get_case("duckstation/opengl")
    private_json(tmp_path / "case-context.json", {"case_id": definition.id})
    request = {"schema": 1, "identity": "a" * 32}
    private_json(tmp_path / "psx-duckstation-requested-selection.json", request)
    private_json(tmp_path / "psx-duckstation-selection.json", request)
    replay = load_replay(
        path=tmp_path,
        definitions=[definition],
        selection=LEGACY_SELECTION,
    )[definition.id]
    assert replay.requested == request
    assert replay.observed is None


def test_prepared_selection_alone_is_not_past_consumption(tmp_path: Path) -> None:
    """The old prelaunch artifact cannot silently become observed selection."""
    definition = get_case("duckstation/opengl")
    private_json(tmp_path / "case-context.json", {"case_id": definition.id})
    private_json(tmp_path / "psx-duckstation-selection.json", {"schema": 1})
    replay = load_replay(
        path=tmp_path,
        definitions=[definition],
        selection=LEGACY_SELECTION,
    )[definition.id]
    assert replay.requested == {"schema": 1}
    assert replay.observed is None


@pytest.mark.parametrize(
    "fault",
    ["ambiguous", "escape", "unsafe-request", "different-disc"],
)
def test_run_replay_refuses_ambiguous_unsafe_or_divergent_inputs(
    tmp_path: Path,
    fault: str,
) -> None:
    """The maintained private reader and run consumer reject unsafe case origins."""
    definitions = [get_case("duckstation/opengl"), get_case("duckstation/vulkan")]
    rows = []
    for index, definition in enumerate(definitions):
        relative = str(index)
        rows.append({"case_id": definition.id, "artifact_directory": relative})
        directory = tmp_path / relative
        private_json(directory / "case-context.json", {"case_id": definition.id})
        private_json(
            directory / (definition.legacy_name + "-requested-selection.json"),
            {"identity": "b" if fault == "different-disc" and index else "a"},
        )
        private_json(
            directory / (definition.legacy_name + "-observed-selection.json"),
            {"identity": "b" if fault == "different-disc" and index else "a"},
        )
    if fault == "ambiguous":
        rows.append(rows[0])
    elif fault == "escape":
        rows[0]["artifact_directory"] = "../outside"
    elif fault == "unsafe-request":
        (tmp_path / "0/psx-duckstation-requested-selection.json").chmod(0o644)
    private_json(tmp_path / "report.json", {"cases": rows})
    with pytest.raises(NativeError):
        load_replay(path=tmp_path, definitions=definitions, selection=LEGACY_SELECTION)


def test_run_resolves_two_exact_consumed_cases_without_scanning(tmp_path: Path) -> None:
    """A multi-case origin preserves both producer observations and one disc."""
    definitions = [get_case("duckstation/opengl"), get_case("duckstation/vulkan")]
    selection = {"schema": 1, "identity": "c" * 32}
    rows = []
    for index, definition in enumerate(definitions):
        directory = tmp_path / str(index)
        rows.append({"case_id": definition.id, "artifact_directory": str(index)})
        private_json(directory / "case-context.json", {"case_id": definition.id})
        private_json(
            directory / (definition.legacy_name + "-requested-selection.json"),
            selection,
        )
        private_json(
            directory / (definition.legacy_name + "-observed-selection.json"),
            selection,
        )
    private_json(tmp_path / "report.json", {"cases": rows})
    result = load_replay(
        path=tmp_path / "report.json",
        definitions=definitions,
        selection=LEGACY_SELECTION,
    )
    assert list(result) == ["duckstation/opengl", "duckstation/vulkan"]
    assert all(value.observed == selection for value in result.values())


def test_actual_reader_reports_changed_inode_without_rebinding(tmp_path: Path) -> None:
    """The production consumer rejects metadata changes and retains exact fields."""
    library = tmp_path / "library"
    (library / "nes").mkdir(parents=True)
    member = library / "nes/private-title.nes"
    member.write_bytes(b"synthetic")
    selected = select_media(
        inspect_media(load_catalog().system("nes"), library),
        lambda _count: 0,
    )
    destination = tmp_path / "private/selection.json"
    destination.parent.mkdir(mode=0o700)
    write_selection(destination, selected)
    original = destination.read_bytes()
    replacement = member.with_name("replacement.nes")
    replacement.write_bytes(b"synthetic")
    replacement.replace(member)
    with pytest.raises(MediaError) as refused:
        read_selection(destination, library)
    assert refused.value.code == "replay-selection-changed"
    assert "members[0].inode" in refused.value.mismatch_fields
    assert "private-title" not in str(refused.value)
    assert destination.read_bytes() == original


@pytest.mark.parametrize("unsafe", ["parent", "record", "link"])
def test_actual_reader_refuses_unsafe_private_record_before_media(
    tmp_path: Path,
    unsafe: str,
) -> None:
    """Private metadata admission precedes unavailable media/catalog access."""
    destination = tmp_path / "private/selection.json"
    private_json(destination, {"schema": 1})
    expected = "record.mode"
    if unsafe == "parent":
        destination.parent.chmod(0o755)
        expected = "record.parent.mode"
    elif unsafe == "record":
        destination.chmod(0o644)
    else:
        destination.with_name("other-link").hardlink_to(destination)
        expected = "record.links"
    with pytest.raises(MediaError) as refused:
        read_selection(destination, tmp_path / "absent-media")
    assert refused.value.code == "replay-record-unsafe"
    assert expected in refused.value.mismatch_fields


def test_session_replay_uses_original_nested_coordinator_origin(tmp_path: Path) -> None:
    """Compact session rows resolve media only through their pinned originals."""
    definition = get_case("duckstation/opengl")
    directory = tmp_path / "coordinator/case"
    selection = {"schema": 1, "system": "psx", "identity": "e" * 32}
    private_json(directory / "case-context.json", {"case_id": definition.id})
    private_json(directory / "psx-duckstation-selection.json", selection)
    row = {"case_id": definition.id, "artifact_directory": "case"}
    private_json(tmp_path / "coordinator/report.json", {"cases": [row]})
    private_json(
        tmp_path / "session-report.json",
        {
            "session_schema": 1,
            "cases": [{"case_id": definition.id, "status": "failed"}],
            "report_evidence": {
                definition.id: {
                    "path": "coordinator/report.json",
                    "pin": retention_file_pin(
                        tmp_path, "coordinator/report.json", exact_change=True
                    ),
                }
            },
        },
    )
    replay = load_replay(
        path=tmp_path,
        definitions=[definition],
        selection=LEGACY_SELECTION,
    )[definition.id]
    assert replay.source == directory
    assert replay.requested == selection
    assert replay.observed is None


def test_same_backend_recipes_keep_distinct_canonical_requests(tmp_path: Path) -> None:
    """A refusal recipe cannot overwrite its positive recipe's exact request."""
    definitions = [
        get_case("nes/fceumm"),
        get_case("nes/fceumm/refusal/withhold-readiness"),
    ]
    rows = []
    for index, definition in enumerate(definitions):
        directory = tmp_path / str(index)
        rows.append({"case_id": definition.id, "artifact_directory": str(index)})
        private_json(directory / "case-context.json", {"case_id": definition.id})
        private_json(
            directory / "nes-fceumm-requested-selection.json",
            {
                "schema": 1,
                "system": "nes",
                "identity": str(index),
            },
        )
    private_json(tmp_path / "report.json", {"cases": rows})
    result = load_replay(
        path=tmp_path,
        definitions=definitions,
        selection=LEGACY_SELECTION,
    )
    assert list(result) == ["nes/fceumm", "nes/fceumm/refusal/withhold-readiness"]
    assert result["nes/fceumm"].requested["identity"] == "0"
    assert result["nes/fceumm/refusal/withhold-readiness"].requested["identity"] == "1"
    assert all(value.observed is None for value in result.values())


def test_legacy_group_replay_requires_only_applicable_origins(tmp_path: Path) -> None:
    """Unsupported Wayland recipes remain visible without demanding artifacts."""
    definitions = resolve_selectors(("mrboom",))
    rows = []
    origins = {}
    expected = []
    for index, definition in enumerate(definitions):
        if not definition.applicable(LEGACY_SELECTION):
            rows.append({"case_id": definition.id, "status": "inapplicable"})
            continue
        expected.append(definition.id)
        directory = tmp_path / str(index) / "case"
        row = {"case_id": definition.id, "artifact_directory": "case"}
        rows.append({"case_id": definition.id, "status": "failed"})
        private_json(directory / "case-context.json", {"case_id": definition.id})
        private_json(
            directory / "mrboom-mrboom-requested-selection.json",
            {
                "schema": 1,
                "system": "mrboom",
                "identity": str(index),
            },
        )
        private_json(directory.parent / "report.json", {"cases": [row]})
        name = str(index) + "/report.json"
        origins[definition.id] = {
            "path": name,
            "pin": retention_file_pin(tmp_path, name, exact_change=True),
        }
    report = {"session_schema": 1, "cases": rows, "report_evidence": origins}
    private_json(tmp_path / "session-report.json", report)
    result = load_replay(
        path=tmp_path,
        definitions=definitions,
        selection=LEGACY_SELECTION,
    )
    assert list(result) == expected
    assert len({value.requested["identity"] for value in result.values()}) == len(
        expected,
    )
    assert any(row.get("status") == "inapplicable" for row in rows)
    assert (
        json.loads((tmp_path / "session-report.json").read_text(encoding="utf-8"))
        == report
    )
