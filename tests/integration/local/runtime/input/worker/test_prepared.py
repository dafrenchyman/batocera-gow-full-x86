"""Exercise complete modeled stock lifecycle without creating real input devices."""

import errno
from pathlib import Path

import pytest

import batocera_gow.runtime.input.worker.prepared as input_worker_prepared


def test_clear_removes_only_unchanged_owned_generation_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preserve changed, replaced and unknown files when clearing owned config."""
    monkeypatch.setattr(input_worker_prepared, "CONFIGURATION", tmp_path)
    stable = tmp_path / "event1.json"
    changed = tmp_path / "event2.json"
    replaced = tmp_path / "event3.json"
    for path in (stable, changed, replaced):
        path.write_text('{"actions":[]}', encoding="utf-8")
    records: list[object] = list(input_worker_prepared.snapshot_prepared())
    changed.write_text('{"actions":["new"]}', encoding="utf-8")
    replaced.rename(tmp_path / "saved")
    replaced.write_text('{"actions":[]}', encoding="utf-8")
    unknown = tmp_path / "event4.json"
    unknown.write_text("unknown", encoding="utf-8")
    input_worker_prepared.clear_prepared(records)
    assert not stable.exists()
    assert changed.exists()
    assert replaced.exists()
    assert unknown.exists()
    input_worker_prepared.clear_prepared([])
    assert unknown.exists()


@pytest.mark.parametrize(
    "name",
    [
        "../event1.json",
        "/event1.json",
        ".hidden.json",
        "event1.json/other",
        "event1\x00.json",
    ],
)
def test_clear_refuses_path_injection_without_touching_unknowns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """No caller-supplied basename may redirect cleanup outside prepared state."""
    monkeypatch.setattr(input_worker_prepared, "CONFIGURATION", tmp_path)
    unknown = tmp_path / "event1.json"
    unknown.write_text("keep", encoding="utf-8")
    with pytest.raises(ValueError, match="configuration name"):
        input_worker_prepared.clear_prepared([{"name": name}])
    assert unknown.read_text(encoding="utf-8") == "keep"


def test_snapshot_refuses_symlink_instead_of_reading_foreign_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The nofollow boundary must reject rather than consume foreign config."""
    directory = tmp_path / "configuration"
    directory.mkdir()
    foreign = tmp_path / "secret"
    foreign.write_text("must not be opened", encoding="utf-8")
    (directory / "event1.json").symlink_to(foreign)
    monkeypatch.setattr(input_worker_prepared, "CONFIGURATION", directory)
    with pytest.raises(OSError, match=rf"\[Errno {errno.ELOOP}\]"):
        input_worker_prepared.snapshot_prepared()
