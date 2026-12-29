"""Preserve state observations contracts through actual owned boundaries."""

import base64
import json
import os
import shutil
import tarfile
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.system import state as system_state
from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.observations import (
    observe_state_refusal,
    records,
    require_unchanged,
)
from batocera_gow.runtime.session.state import StateInitializer

from .archive import retain_failed_probe
from .fixtures import V43


@pytest.mark.parametrize("mode", ["accepted", "wrong", "changed", "other", "clipped"])
def test_failed_refusal_retains_both_operands_and_actual_cause_after_cleanup(
    tmp_path: Path, mode: str
) -> None:
    """Unexpected acceptance and refusal cannot discard their mutated baseline."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    protected = tmp_path / "protected"
    protected.write_bytes(
        b"before\x00\xff\n" + (b"a" * 8000 if mode == "clipped" else b"")
    )

    def faulty_run() -> None:
        protected.write_bytes(b"after\x00\xfe\n")
        if mode == "wrong":
            message = "different production refusal"
            raise RuntimeError(message)
        if mode == "other":
            message = "unexpected input failure"
            raise ValueError(message)
        if mode != "accepted":
            message = "expected refusal"
            raise RuntimeError(message)

    evidence = ProbeEvidence(directory)
    try:
        with pytest.raises(RuntimeError):
            evidence.run(
                "deliberate-fault",
                lambda: observe_state_refusal(
                    run=faulty_run, expected="expected refusal", paths=[protected]
                ),
            )
    finally:
        protected.unlink()
        evidence.close()
    retained = retain_failed_probe(
        directory=directory,
        root=tmp_path / "retained",
        diagnostic_failure=(
            "System refusal diagnostic clipped" if mode == "clipped" else None
        ),
    )
    operation = json.loads((retained / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    operands = operation["original_failure"]["operands"]
    assert operands["expected"] == "expected refusal"
    assert operands["equal"] is False
    before = operands["before"][str(protected)]
    after = operands["after"][str(protected)]
    encoded = before.get("bytes_base64", before.get("bytes_base64_sample"))
    assert base64.b64decode(encoded).startswith(b"before\x00\xff\n")
    assert base64.b64decode(after["bytes_base64"]) == b"after\x00\xfe\n"
    assert operands["diagnostic_truncated"] is (mode == "clipped")
    if mode == "accepted":
        assert operands["actual"] == {"outcome": "accepted"}
    else:
        assert operands["actual"]["class"] == (
            "ValueError" if mode == "other" else "RuntimeError"
        )
        assert operands["actual"]["message"] == (
            "different production refusal"
            if mode == "wrong"
            else "unexpected input failure"
            if mode == "other"
            else "expected refusal"
        )


def test_marker_equality_cannot_hide_changed_user_bytes_or_link_text(
    tmp_path: Path,
) -> None:
    """Selected records include user bytes, identity, mode and exact symlink text."""
    marker = tmp_path / "marker"
    marker.write_bytes(b"stable marker")
    saved = tmp_path / "save"
    saved.write_bytes(b"user save\x00\xff")
    link = tmp_path / "link"
    link.symlink_to("save")
    paths = (marker, saved, link)
    before = records(paths)
    saved.write_bytes(b"changed user save")
    with pytest.raises(RuntimeError, match="Protected system fixture changed"):
        require_unchanged(before, paths)
    saved.write_bytes(b"user save\x00\xff")
    before = records(paths)
    link.unlink()
    link.symlink_to("./save")
    with pytest.raises(RuntimeError, match="Protected system fixture changed"):
        require_unchanged(before, paths)
    assert marker.read_bytes() == b"stable marker"


def test_actual_share_archive_comparison_rejects_changed_bytes_and_link_spelling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The installed fixture compares actual tar members, not marker equality/counts."""
    source = tmp_path / "share"
    (source / "roms").mkdir(parents=True)
    (source / "bios").mkdir()
    (source / "roms/demo").write_bytes(b"legal owned seed bytes\x00\xff")
    (source / "roms/alias").symlink_to("demo")
    (source / "bios/owned.bin").write_bytes(
        b"owned firmware fixture, not licensed BIOS"
    )
    with tarfile.open(tmp_path / "stock-share.tar", "w") as archive:
        archive.add(source, arcname=".")
    home = tmp_path / "home"
    state = StateInitializer(uid=os.getuid(), gid=os.getgid(), home=home, selection=V43)
    shutil.copytree(source, state.final, symlinks=True)
    monkeypatch.setattr(system_state, "RUNTIME_ROOT", tmp_path)
    observed = system_state.seeded_libraries(state)
    assert observed["exact_seed_links"] == {"roms/alias": "demo"}
    (state.final / "roms/demo").write_bytes(b"corrupt seed")
    with pytest.raises(RuntimeError, match="library content differs"):
        system_state.seeded_libraries(state)
    (state.final / "roms/demo").write_bytes(b"legal owned seed bytes\x00\xff")
    (state.final / "roms/alias").unlink()
    (state.final / "roms/alias").symlink_to("./demo")
    with pytest.raises(RuntimeError, match="symlink text differs"):
        system_state.seeded_libraries(state)


def test_representative_user_fixture_preserves_real_catalog_declarations(
    tmp_path: Path,
) -> None:
    """User fixture edits retain valid config/controller/catalog content."""
    state = StateInitializer(
        uid=os.getuid(), gid=os.getgid(), home=tmp_path, selection=V43
    )
    for relative, content in (
        ("system/batocera.conf", b"system.language=en_US\n"),
        (
            "system/configs/emulationstation/es_systems_gow_duckstation.cfg",
            b"<systemList><system><name>psx</name></system></systemList>\n",
        ),
        (
            "system/configs/emulationstation/es_systems_gow_xenia.cfg",
            b"<systemList><system><name>xbox360</name></system></systemList>\n",
        ),
    ):
        path = state.final / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    system_state.add_user_content(state)
    catalog = (
        state.final / "system/configs/emulationstation/es_systems_gow_duckstation.cfg"
    )
    assert b"<name>psx</name>" in catalog.read_bytes()
    assert b"user catalog note" in catalog.read_bytes()
    mapping = (
        state.final / "system/.gow-full-x86-generated/duckstation/gamecontrollerdb.txt"
    )
    assert b"a:b0,b:b1,leftx:a0,lefty:a1,platform:Linux," in mapping.read_bytes()
    assert (
        (state.final / "saves/system-probe/save.bin")
        .read_bytes()
        .startswith(b"owned user save bytes\x00\xff")
    )


def test_failed_preservation_retains_changed_operands_beyond_large_baseline(
    tmp_path: Path,
) -> None:
    """Changed bytes/metadata survive the real journal even when notes are clipped."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    paths = []
    for index in range(12):
        path = tmp_path / ("protected-" + str(index).zfill(2))
        path.write_bytes(b"old user bytes:" + b"a" * 8000)
        paths.append(path)
    before = records(paths)
    changed = paths[-1]
    changed.write_bytes(b"new user bytes:" + b"z" * 12000)
    evidence = ProbeEvidence(directory)

    def compare() -> None:
        try:
            require_unchanged(before, paths)
        except RuntimeError as error:
            error.add_note("private bounded note:" + "x" * 4096)
            raise

    try:
        with pytest.raises(RuntimeError, match="Protected system fixture changed"):
            evidence.run("repeat-user-preservation", compare)
    finally:
        evidence.close()
    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    original = operation["original_failure"]
    assert original["class"] == "StateComparisonError"
    assert original["notes_truncated"] is True
    operands = original["operands"]
    assert operands["changed_paths"] == [str(changed)]
    assert operands["changed_path_count"] == 1
    assert operands["changed_paths_truncated"] is False
    delta = operands["changes"][str(changed)]
    for phase, prefix in (
        ("before", b"old user bytes:"),
        ("after", b"new user bytes:"),
    ):
        value = delta[phase]
        assert value["kind"] == "file"
        assert value["uid"] == os.getuid()
        assert value["gid"] == os.getgid()
        assert value["bytes_base64_truncated"] is True
        assert value["bytes_base64_sample_scope"] == "head-tail"
        assert value["bytes_base64_omitted_characters"] > 0
        assert base64.b64decode(value["bytes_base64_sample"]).startswith(prefix)
    assert len(json.dumps(operation)) < 16384
