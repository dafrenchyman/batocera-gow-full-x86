"""Exercise failed replacement preservation and protected-candidate settlement."""

import errno
import os
import subprocess
from contextlib import ExitStack
from pathlib import Path

import pytest

from batocera_gow.host.build import cli as build_module
from batocera_gow.host.build.contracts import BuildSource
from batocera_gow.host.build.operation import Build
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.output import promotion as output_retention
from batocera_gow.host.output.records import (
    atomic_record,
    evidence_directory,
    read_record,
)
from batocera_gow.host.output.retention import OutputRetention
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from batocera_gow.host.qualification.workflow import preservation_evidence
from tests.integration.local.build.lifecycle_fixtures import TinyBuild
from tests.integration.local.build.selection import selected_payload


def _assert_interrupted_replacement(
    build: Build, artifact: Path, candidate_directory: Path, previous_image: object
) -> None:
    """Protect both durable origins until a later promotion reconciles the result."""
    owner = OutputRetention(build.root, build.docker, build.env)
    candidate = read_record(candidate_directory / "build-manifest.json")
    assert candidate["status"] == "not-promoted"
    assert {
        record["image_id"] for record in owner.selections.retained_selections()
    } == {
        previous_image,
        candidate["image_id"],
    }
    candidate_artifact = candidate["artifact"]
    assert isinstance(candidate_artifact, dict)
    assert set(build.output.glob("attempt-*/packaging-*/project.tar")) == {
        artifact,
        build.root / str(candidate_artifact["path"]),
    }


@pytest.mark.parametrize(
    "stage",
    [
        "capacity",
        "assembly",
        "packaging",
        "image-load",
        "loaded-order",
        "loaded-startup",
        "verification",
        "stock-content",
        "stock-share",
        "promotion",
        "durable-selection",
        "durable-replaced",
    ],
)
@pytest.mark.parametrize("same_source", [True, False])
def test_failed_normal_replacement_preserves_matching_last_good(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    *,
    same_source: bool,
) -> None:
    """Failure at each real lifecycle boundary preserves last-good bytes/evidence."""
    monkeypatch.setenv("BUILD_FIXTURE_STORE", tiny_build.env["BUILD_FIXTURE_STORE"])
    tiny_build.execute()
    previous = (tiny_build.output / "build-manifest.json").read_bytes()
    first, artifact = selected_payload(tiny_build)
    payload = artifact.read_bytes()
    directory = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    stock = (directory / "stock-manifest.json").read_bytes()
    if not same_source:
        (tiny_build.assets / "runtime/variant.env").write_text(
            "different selected input", encoding="utf-8"
        )
    tiny_build.failure = stage
    tiny_build.env["BUILD_FIXTURE_FAILURE"] = stage
    monkeypatch.setenv("BUILD_FIXTURE_FAILURE", stage)
    if stage in ("durable-selection", "durable-replaced"):
        original = atomic_record
        selection = tiny_build.output / "build-manifest.json"
        injected = False

        def fail_selection(path: Path, value: object) -> None:
            nonlocal injected
            if path == selection and not injected:
                injected = True
                if stage == "durable-replaced":
                    original(path, value)
                message = "fixture durable selection failed"
                raise OSError(message)
            original(path, value)

        monkeypatch.setattr(output_retention, "atomic_record", fail_selection)
    with pytest.raises(
        (RuntimeError, ValueError, OSError, subprocess.CalledProcessError)
    ):
        tiny_build.execute()
    assert (tiny_build.output / "build-manifest.json").read_bytes() == previous
    assert artifact.read_bytes() == payload
    assert (directory / "stock-manifest.json").read_bytes() == stock
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["image_id"]))["Id"]
        == first["image_id"]
    )
    failures = list(tiny_build.output.glob("attempt-*/failure.json"))
    assert len(failures) == 1
    failure_record = read_record(failures[0])
    assert failure_record["status"] == "failed"
    if stage in ("durable-selection", "durable-replaced"):
        _assert_interrupted_replacement(
            build=tiny_build,
            artifact=artifact,
            candidate_directory=failures[0].parent,
            previous_image=first["image_id"],
        )
        assert failure_record["stage"] == "promotion"
        assert failure_record["message"] == "fixture durable selection failed"
    else:
        assert set(tiny_build.output.glob("attempt-*/packaging-*/project.tar")) == {
            artifact
        }
    if stage == "stock-content":
        assert failure_record["stage"] == "layer-admission"
        assert "/stock-program" in str(failure_record["message"])
        assert failure_record["message_truncated"] is False


def test_failed_verification_cli_ignores_unrelated_host_visibility(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Owned tiny builds do not depend on visibility of unrelated host resources."""
    tiny_build.execute()
    first, artifact = selected_payload(tiny_build)
    previous = (tiny_build.output / "build-manifest.json").read_bytes()
    payload = artifact.read_bytes()
    directory = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    stock = (directory / "stock-manifest.json").read_bytes()
    original = Path.read_text

    def unavailable_host(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == Path("/proc/self/mountinfo"):
            raise PermissionError(errno.EACCES, "unrelated host visibility denied")
        return original(path, encoding=encoding, errors=errors)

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

    tiny_build.env["PATH"] = str(tiny_build.root / "no-sudo")
    tiny_build.failure = "verification"
    tiny_build.env["BUILD_FIXTURE_FAILURE"] = "verification"
    monkeypatch.setenv("BUILD_FIXTURE_FAILURE", "verification")
    monkeypatch.setattr(target=Path, name="read_text", value=unavailable_host)
    monkeypatch.setattr(target=build_module, name="Build", value=configured_build)
    capsys.readouterr()
    assert (
        build_module.main(["--project-root", str(tiny_build.root), "--working-tree"])
        == 1
    )
    assert "Build refused" in capsys.readouterr().err
    assert (tiny_build.output / "build-manifest.json").read_bytes() == previous
    assert artifact.read_bytes() == payload
    assert (directory / "stock-manifest.json").read_bytes() == stock
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["image_id"]))["Id"]
        == first["image_id"]
    )
    assert list(tiny_build.output.glob("attempt-*/packaging-*/project.tar")) == [
        artifact
    ]
    failures = list(tiny_build.output.glob("attempt-*/failure.json"))
    assert len(failures) == 1
    assert read_record(failures[0]) == {
        "status": "failed",
        "stage": "verification",
        "error": "CalledProcessError",
        "returncode": 11,
    }
    snapshot = BuildSnapshot.verify(
        root=tiny_build.root,
        manifest=tiny_build.output / "build-manifest.json",
        runtime=directory / "runtime",
        images=DockerImages(tiny_build.docker),
    )
    assert (
        preservation_evidence(
            snapshot=snapshot,
            manifest=directory / "build-manifest.json",
            stock=directory / "stock-manifest.json",
        )["status"]
        == "passed"
    )


def assert_retained_selection(expected: dict[Path, bytes]) -> None:
    """Check the selected manifest, archive and stock inventory stay byte-identical."""
    for path, contents in expected.items():
        assert path.read_bytes() == contents


@pytest.mark.parametrize("protection", ["open-reader", "incomplete-visibility"])
def test_failed_verification_preserves_protected_candidate_until_release(
    tiny_build: TinyBuild,
    build_references: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    protection: str,
) -> None:
    """The isolated inputs still defer actual readers and incomplete visibility."""
    tiny_build.execute()
    _first, artifact = selected_payload(tiny_build)
    manifest = tiny_build.output / "build-manifest.json"
    directory = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    retained_selection = {
        path: path.read_bytes()
        for path in (manifest, artifact, directory / "stock-manifest.json")
    }
    package = tiny_build.package
    original_read = Path.read_text

    def unavailable_owned(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == build_references[0] / "self/mountinfo":
            raise PermissionError(errno.EACCES, "owned visibility denied")
        return original_read(path, encoding=encoding, errors=errors)

    with ExitStack() as readers:

        def protected_package(
            base_share_layer: Path, runtime: Path, builder: str, source: BuildSource
        ) -> Path:
            packaging = package(
                base_share_layer=base_share_layer,
                runtime=runtime,
                builder=builder,
                source=source,
            )
            (packaging / "operator.tar").write_bytes(b"preserve unknown operator bytes")
            if protection == "open-reader":
                readers.enter_context((packaging / "project.tar").open("rb"))
            return packaging

        tiny_build.failure = "verification"
        tiny_build.env["BUILD_FIXTURE_FAILURE"] = "verification"
        tiny_build.env["PATH"] = str(tiny_build.root / "no-sudo")
        monkeypatch.setenv("BUILD_FIXTURE_FAILURE", "verification")
        monkeypatch.setattr(target=tiny_build, name="package", value=protected_package)
        with monkeypatch.context() as visibility:
            if protection == "incomplete-visibility":
                visibility.setattr(
                    target=Path, name="read_text", value=unavailable_owned
                )
            with pytest.raises(subprocess.CalledProcessError):
                tiny_build.execute()
            failures = list(tiny_build.output.glob("attempt-*/failure.json"))
            assert len(failures) == 1
            attempt = failures[0].parent
            candidates = list(attempt.glob("packaging-*/project.tar"))
            assert len(candidates) == 1
            candidate = candidates[0]
            report = read_record(tiny_build.output / "retention-report.json")
            assert report["status"] == "deferred"
            assert report["one_current_output"] is False
            payloads = report["payloads"]
            assert isinstance(payloads, dict)
            disposition = payloads[candidate.relative_to(tiny_build.output).as_posix()]
            reason = (
                f"process {os.getpid()} open file"
                if protection == "open-reader"
                else "unknown use: read-only subprocess unavailable or timed out"
            )
            assert disposition == {
                "kind": "final",
                "available": True,
                "disposition": reason,
            }
            assert_retained_selection(retained_selection)
    report = OutputRetention(
        root=tiny_build.root, docker=tiny_build.docker, environment=tiny_build.env
    ).settle(failed_attempt=attempt)
    assert report["status"] == "complete"
    assert report["one_current_output"] is True
    assert not candidate.exists()
    assert (candidate.parent / "operator.tar").read_bytes() == (
        b"preserve unknown operator bytes"
    )
    assert_retained_selection(retained_selection)
