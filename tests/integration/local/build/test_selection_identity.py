"""Exercise immutable build-attempt identities and profile-specific selections."""

import io
import json
import os
import subprocess
import tarfile
from pathlib import Path

import pytest

from batocera_gow.host.build.contracts import BuildError, BuildSource
from batocera_gow.host.build.operation import Build
from batocera_gow.host.output.records import evidence_directory, read_record
from batocera_gow.host.qualification.admission import DockerImages
from batocera_gow.runtime.integration_cases import resolve_selectors
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.build.lifecycle_fixtures import TinyBuild
from tests.integration.local.build.selection import selected_payload


def test_worktree_attempts_have_fresh_identity_without_source_receipts(
    build_project: Build,
) -> None:
    """Source changes do not mutate an existing attempt's image identity."""
    first = build_project.source_identity()
    launcher = build_project.root / "build-assets/runtime/launch.sh"
    launcher.chmod(0o755)
    second = build_project.source_identity()
    assert first.kind == second.kind == "worktree"
    assert first.revision == second.revision == "worktree"
    assert first.build_id != second.build_id
    assert first.tag != second.tag
    assert not list(build_project.output.glob("source-*.json"))


@pytest.mark.parametrize(
    ("profile", "native"),
    [("batocera-v43.1-generic", False), ("batocera-v44-v3", True)],
)
def test_normal_image_carries_compact_applicable_contract_revisions(
    tiny_build: TinyBuild, profile: str, *, native: bool
) -> None:
    """The loaded ordinary config tells a runner which case revisions it can use."""
    tiny_build.selection = profile_selection(profile)
    tiny_build.execute()
    manifest, _ = selected_payload(tiny_build)
    inspected = DockerImages(tiny_build.docker).inspect(str(manifest["image_id"]))
    config = inspected["Config"]
    assert isinstance(config, dict)
    encoded = config["Labels"]["io.gow.full-x86.integration-manifest"]
    assert isinstance(encoded, str)
    assert len(encoded) < 8192
    declared = json.loads(encoded)
    assert declared["version"] == 1
    expected = {
        case.id: case.contract_version
        for case in resolve_selectors(("all",))
        if case.applicable(tiny_build.selection)
    }
    assert declared["cases"] == expected
    assert ("frontend/display" in declared["cases"]) is native


def test_rebuild_from_previous_source_keeps_all_immutable_tags(
    tiny_build: TinyBuild,
) -> None:
    """A/B/changed-A builds select unique attempts without retagging either image."""
    tiny_build.execute()
    first, _ = selected_payload(tiny_build)
    variant = tiny_build.assets / "runtime/variant.env"
    variant.write_text("variant B", encoding="utf-8")
    tiny_build.execute()
    second, _ = selected_payload(tiny_build)
    variant.unlink()
    tiny_build.failure = "different-image"
    tiny_build.execute()
    third, artifact = selected_payload(tiny_build)
    assert len({first["build_id"], second["build_id"], third["build_id"]}) == 3
    assert artifact.is_file()
    images = DockerImages(tiny_build.docker)
    for manifest in (first, second, third):
        assert (
            images.inspect(str(manifest["local_image"]))["Id"] == manifest["image_id"]
        )


def test_colliding_build_id_cannot_retag_selected_image(
    tiny_build: TinyBuild, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even a repeated attempt identifier cannot replace an immutable local tag."""
    source = tiny_build.source_identity()
    monkeypatch.setattr(tiny_build, "source_identity", lambda: source)
    tiny_build.execute()
    first, artifact = selected_payload(tiny_build)
    selected = (tiny_build.output / "build-manifest.json").read_bytes()
    payload = artifact.read_bytes()
    (tiny_build.assets / "runtime/changed.env").write_bytes(b"different payload")
    with pytest.raises(BuildError, match="Immutable local build tag"):
        tiny_build.execute()
    assert (tiny_build.output / "build-manifest.json").read_bytes() == selected
    assert artifact.read_bytes() == payload
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["local_image"]))["Id"]
        == first["image_id"]
    )


@pytest.mark.parametrize("failure", ["tag-list", "tag-inspect"])
def test_tag_visibility_failure_preserves_selected_image(
    tiny_build: TinyBuild, failure: str
) -> None:
    """A failed Docker query is not permission to replace an immutable name."""
    tiny_build.execute()
    selected = (tiny_build.output / "build-manifest.json").read_bytes()
    first, artifact = selected_payload(tiny_build)
    payload = artifact.read_bytes()
    tiny_build.env["BUILD_FIXTURE_FAILURE"] = failure
    with pytest.raises(subprocess.CalledProcessError):
        tiny_build.execute()
    assert (tiny_build.output / "build-manifest.json").read_bytes() == selected
    assert artifact.read_bytes() == payload
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["local_image"]))["Id"]
        == first["image_id"]
    )


def test_same_source_different_attempt_preserves_previous_immutable_image(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A changed package gets a new build tag rather than retagging an old image."""
    tiny_build.execute()
    first, archive = selected_payload(tiny_build)
    previous = (tiny_build.output / "build-manifest.json").read_bytes()
    package = tiny_build.package

    def changed_layer(
        base_share_layer: Path,
        runtime: Path,
        builder: str,
        source: BuildSource,
    ) -> Path:
        directory = package(base_share_layer, runtime, builder, source)
        layer = directory / "project.tar"
        with tarfile.open(layer, "a") as stream:
            addition = tarfile.TarInfo("opt/gow-full-x86/nondeterministic")
            addition.size = 4
            addition.uid, addition.gid = os.getuid(), os.getgid()
            stream.addfile(addition, io.BytesIO(b"new!"))
        return directory

    monkeypatch.setattr(tiny_build, "package", changed_layer)
    tiny_build.execute()
    second, current = selected_payload(tiny_build)
    assert second["build_id"] != first["build_id"]
    assert second["image_id"] != first["image_id"]
    assert current.is_file()
    assert not archive.exists()
    assert (tiny_build.output / "build-manifest.json").read_bytes() != previous
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["local_image"]))["Id"]
        == first["image_id"]
    )


def test_same_source_cross_profile_builds_keep_distinct_images_and_evidence(
    tiny_build: TinyBuild,
) -> None:
    """Cross-profile promotion preserves both current working artifacts and evidence."""
    tiny_build.execute()
    first, first_tar = selected_payload(tiny_build)
    first_evidence = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    second_build = TinyBuild(
        paths=tiny_build.paths,
        docker=tiny_build.docker,
        environment=tiny_build.env,
        working_tree=True,
        profile="batocera-v44-v3",
    )
    second_build.execute()
    second, second_tar = selected_payload(second_build)
    assert first["build_id"] != second["build_id"]
    assert first["adapter_revision"] == second["adapter_revision"]
    assert first["local_image"] != second["local_image"]
    assert first["image_id"] != second["image_id"]
    assert first_tar.is_file()
    assert second_tar.is_file()
    retention = read_record(tiny_build.output / "retention-report.json")
    assert retention["status"] == "complete"
    assert retention["one_current_output"] is True
    payloads = retention["payloads"]
    assert isinstance(payloads, dict)
    assert payloads[str(first_tar.relative_to(tiny_build.output))] == {
        "kind": "final",
        "available": True,
        "disposition": "selected-dependency",
    }
    assert payloads[str(second_tar.relative_to(tiny_build.output))] == {
        "kind": "final",
        "available": True,
        "disposition": "current",
    }
    second_evidence = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    assert first["release"] == "43.1"
    assert second["release"] == "44"
    assert (
        json.loads((first_evidence / "runtime/image-selection.json").read_text())[
            "release"
        ]
        == "43.1"
    )
    assert (
        json.loads((second_evidence / "runtime/image-selection.json").read_text())[
            "release"
        ]
        == "44"
    )
    for record in (first, second):
        assert (
            DockerImages(tiny_build.docker).inspect(str(record["local_image"]))["Id"]
            == record["image_id"]
        )
