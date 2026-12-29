"""Exercise exact layer reuse and guarded retirement of obsolete build payloads."""

import json
import sys
from pathlib import Path

import pytest

from batocera_gow.host.build.operation import Build
from batocera_gow.host.output.records import evidence_directory, read_record
from batocera_gow.host.output.retention import OutputRetention
from tests.integration.local.build.executable_fixtures import FIXTURES
from tests.integration.local.build.lifecycle_fixtures import TinyBuild
from tests.integration.local.build.selection import selected_payload


def test_repeated_normal_build_reuses_verified_stock_and_stable_layers(
    tiny_build: TinyBuild,
) -> None:
    """A new project attempt reuses exact protected and stable producer layers."""
    tiny_build.execute()
    first, old_tar = selected_payload(tiny_build)
    first_composition = first["composition"]
    assert isinstance(first_composition, dict)
    old_evidence = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    assert not list(old_evidence.glob("assembly-*/stock-root.tar"))
    tiny_build.execute()
    second, current_tar = selected_payload(tiny_build)
    second_composition = second["composition"]
    assert isinstance(second_composition, dict)
    assert (
        second_composition["dependency_layer"] == first_composition["dependency_layer"]
    )
    assert second_composition["compiled_layer"] == first_composition["compiled_layer"]
    assert second["base"] == first["base"]
    assert current_tar != old_tar
    assert first["image_id"] != second["image_id"]
    assert not old_tar.exists()
    assert current_tar.exists()
    assert not list(tiny_build.output.glob("attempt-*/assembly-*/stock-root.tar"))
    assert (
        read_record(tiny_build.output / "retention-report.json")["one_current_output"]
        is True
    )
    lifecycle = OutputRetention(tiny_build.root, tiny_build.docker, tiny_build.env)
    assert lifecycle.settle()["one_current_output"] is True
    assert current_tar.exists()


def test_retention_preserves_symlink_escape_and_reports_failed_delete(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unowned targets and actual deletion errors cannot become retention passes."""
    tiny_build.execute()
    _manifest, current_tar = selected_payload(tiny_build)
    foreign = tiny_build.root / "foreign"
    foreign.mkdir()
    (foreign / "final-root.tar").write_bytes(b"operator")
    link = tiny_build.output / "packaging-escape"
    link.symlink_to(foreign, target_is_directory=True)
    owned = tiny_build.output / "packaging-owned"
    owned.mkdir()
    (owned / "package-manifest.json").write_text(
        json.dumps({"verified_stock_paths": 2}),
        encoding="utf-8",
    )
    blocked = owned / "final-root.tar"
    blocked.write_bytes(b"owned obsolete")
    original = Path.unlink

    def refuse(path: Path, *, missing_ok: bool = False) -> None:
        if path == blocked:
            message = "fixture filesystem refuses deletion"
            raise PermissionError(message)
        original(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", refuse)
    report = OutputRetention(
        tiny_build.root, tiny_build.docker, tiny_build.env
    ).settle()
    assert report["one_current_output"] is False
    assert "deletion-failed" in json.dumps(report)
    assert blocked.exists()
    assert current_tar.exists()
    assert link.is_symlink()
    assert (foreign / "final-root.tar").read_bytes() == b"operator"


def test_open_prior_artifact_defers_retirement_until_reader_releases_it(
    tiny_build: TinyBuild,
) -> None:
    """A real open reader keeps A alive during B promotion without stopping users."""
    tiny_build.execute()
    _first, old_tar = selected_payload(tiny_build)
    (tiny_build.assets / "runtime/selection.env").write_text("B", encoding="utf-8")
    with old_tar.open("rb") as reader:
        tiny_build.execute()
        _second, new_tar = selected_payload(tiny_build)
        assert reader.read(4)
        assert old_tar.exists()
        assert new_tar.exists()
        report = read_record(tiny_build.output / "retention-report.json")
        assert report["status"] == "deferred"
        assert report["one_current_output"] is False
    report = OutputRetention(
        tiny_build.root, tiny_build.docker, tiny_build.env
    ).settle()
    assert not old_tar.exists()
    assert new_tar.exists()
    assert report["status"] == "complete"
    assert report["one_current_output"] is True


@pytest.mark.parametrize("metadata", ["symlink", "operator-file"])
def test_retirement_preserves_unknown_availability_metadata(
    build_project: Build,
    metadata: str,
) -> None:
    """Availability reporting cannot overwrite operator files or claim completion."""
    directory = build_project.output / "packaging-owned"
    directory.mkdir()
    layer = directory / "final-root.tar"
    layer.write_bytes(b"owned unused layer")
    (directory / "package-manifest.json").write_text(
        json.dumps({"verified_stock_paths": 2}),
        encoding="utf-8",
    )
    availability = directory / "artifact-availability.json"
    foreign = build_project.root / "operator-availability"
    foreign.write_bytes(b"operator availability record")
    if metadata == "symlink":
        availability.symlink_to(foreign)
    else:
        availability.write_bytes(b"operator availability record")
    result = OutputRetention(
        build_project.root,
        [sys.executable, str(FIXTURES / "normal_build_docker.py")],
        dict(build_project.env, BUILD_FIXTURE_STORE=str(build_project.root / "docker")),
    ).settle()
    assert result["status"] == "deferred"
    assert result["one_current_output"] is False
    assert availability.read_bytes() == b"operator availability record"
    assert availability.is_symlink() is (metadata == "symlink")
    assert foreign.read_bytes() == b"operator availability record"
    assert not layer.exists()
