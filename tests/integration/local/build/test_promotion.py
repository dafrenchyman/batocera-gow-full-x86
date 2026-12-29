"""Exercise durable current-image promotion and incomplete postpromotion reporting."""

import errno
import json
import os
from pathlib import Path

import pytest

from batocera_gow.host.build import cli as build_module
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.output import promotion as output_retention
from batocera_gow.host.output import retention as payload_retention
from batocera_gow.host.output.records import (
    atomic_record,
    evidence_directory,
    read_record,
)
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from batocera_gow.host.qualification.workflow import preservation_evidence
from tests.integration.local.build.lifecycle_fixtures import TinyBuild
from tests.integration.local.build.selection import (
    assert_image_preservation,
    selected_payload,
)


def test_normal_build_promotes_global_current_and_retains_exact_image_evidence(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A/B replacement retires A's bytes, not its Docker image or compact inputs."""
    monkeypatch.setenv("BUILD_FIXTURE_STORE", tiny_build.env["BUILD_FIXTURE_STORE"])
    tiny_build.execute()
    first, first_tar = selected_payload(tiny_build)
    assert first["schema"] == 2
    assert first["adapter_revision"] == "worktree"
    first_evidence = assert_image_preservation(tiny_build, first)
    snapshot = BuildSnapshot.verify(
        tiny_build.root,
        tiny_build.output / "build-manifest.json",
        first_evidence / "runtime",
        DockerImages(tiny_build.docker),
    )
    assert (
        preservation_evidence(
            snapshot,
            tiny_build.output / "build-manifest.json",
            first_evidence / "stock-manifest.json",
        )["status"]
        == "passed"
    )
    (first_evidence / "publication-manifest.json").write_text(
        json.dumps({"image_id": first["image_id"], "status": "success"}),
        encoding="utf-8",
    )
    os.utime(first_tar, ns=(999_999_999_999_999_999, 999_999_999_999_999_999))
    (tiny_build.assets / "runtime/new-variant.env").write_text(
        "fixture variant B", encoding="utf-8"
    )
    sentinel = tiny_build.output / "operator-save.tar"
    sentinel.write_bytes(b"do not prune")
    operator_support = first_evidence / "parent-support-operator"
    operator_support.mkdir()
    (operator_support / "userdata.txt").write_bytes(b"operator support")
    unverified = tiny_build.output / "packaging-newest-invalid"
    unverified.mkdir()
    (unverified / "final-root.tar").write_bytes(b"unverified operator candidate")
    tiny_build.execute()
    second, second_tar = selected_payload(tiny_build)
    assert first["image_id"] != second["image_id"]
    assert second_tar.is_file()
    assert not first_tar.exists()
    assert (first_evidence / "build-manifest.json").is_file()
    assert (first_evidence / "stock-manifest.json").is_file()
    assert (first_evidence / "runtime").is_dir()
    assert (first_evidence / "publication-manifest.json").is_file()
    assert (
        preservation_evidence(
            snapshot,
            first_evidence / "build-manifest.json",
            first_evidence / "stock-manifest.json",
        )["status"]
        == "passed"
    )
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["image_id"]))["Id"]
        == first["image_id"]
    )
    availability = read_record(first_tar.parent / "artifact-availability.json")
    assert '"available": false' in json.dumps(availability)
    assert sentinel.read_bytes() == b"do not prune"
    assert (operator_support / "userdata.txt").read_bytes() == b"operator support"
    assert (
        unverified / "final-root.tar"
    ).read_bytes() == b"unverified operator candidate"
    assert not (unverified / "artifact-availability.json").exists()
    retention = read_record(tiny_build.output / "retention-report.json")
    assert retention["one_current_output"] is False
    assert retention["status"] == "deferred"


@pytest.mark.parametrize(
    "metadata",
    ["retention-report.json", "artifact-availability.json", "selection-role"],
)
def test_postpromotion_write_failure_reports_usable_selection(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    metadata: str,
) -> None:
    """Actual metadata replace failure is nonzero without undoing a good image."""
    tiny_build.execute()
    first, _ = selected_payload(tiny_build)
    (tiny_build.assets / "runtime/variant.env").write_text("B", encoding="utf-8")
    original = atomic_record
    failed: Path | None = None
    role = tiny_build.output / "selections/batocera-v43.1-generic.json"

    def blocked_write(path: Path, value: object) -> None:
        nonlocal failed
        if path == role and metadata == "selection-role" and failed is None:
            failed = path
            message = "fixture per-profile role publication failed"
            raise OSError(errno.EIO, message)
        if path.name == metadata and failed is None:
            failed = path
            path.unlink(missing_ok=True)
            path.mkdir()
        original(path, value)

    def configured_build(  # noqa: PLR0913 - Match the production injection boundary.
        paths: ProjectPaths,
        docker: list[str],
        environment: object,
        *,
        working_tree: bool = False,
        profile: str = "batocera-v43.1-generic",
        input_image: Path | None = None,
        windows_support: Path | None = None,
        parent_support: Path | None = None,
        provisioned_builder: str | None = None,
    ) -> TinyBuild:
        del paths, docker, environment, working_tree, profile, input_image
        del windows_support, parent_support, provisioned_builder
        return tiny_build

    monkeypatch.setattr(output_retention, "atomic_record", blocked_write)
    monkeypatch.setattr(payload_retention, "atomic_record", blocked_write)
    monkeypatch.setattr(build_module, "Build", configured_build)
    capsys.readouterr()
    assert (
        build_module.main(["--project-root", str(tiny_build.root), "--working-tree"])
        == 1
    )
    result = capsys.readouterr()
    assert "Build refused" not in result.err
    assert "verified and promoted" in result.err
    assert "incomplete" in result.err
    assert "Built " not in result.out
    selected, artifact = selected_payload(tiny_build)
    assert failed is not None
    if metadata == "selection-role":
        assert failed == role
        assert read_record(role) == first
    else:
        assert failed.is_dir()
    assert selected["status"] == "success"
    assert selected["image_id"] != first["image_id"]
    report = tiny_build.output / "retention-report.json"
    if report.is_file():
        assert (
            read_record(report)["current"]
            != artifact.relative_to(tiny_build.output).as_posix()
        )
    assert artifact.is_file()
    evidence = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    assert read_record(evidence / "build-manifest.json") == selected
    assert not (evidence / "failure.json").exists()
    snapshot = BuildSnapshot.verify(
        tiny_build.root,
        tiny_build.output / "build-manifest.json",
        evidence / "runtime",
        DockerImages(tiny_build.docker),
    )
    assert (
        preservation_evidence(
            snapshot, evidence / "build-manifest.json", evidence / "stock-manifest.json"
        )["status"]
        == "passed"
    )
