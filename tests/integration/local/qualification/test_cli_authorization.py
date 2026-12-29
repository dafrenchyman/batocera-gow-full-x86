"""Qualification CLI authorization, image conflicts and invocation defaults."""

import json
import os
import shlex
import subprocess
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

import batocera_gow.host.native.session as native_session
from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification import cli
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from batocera_gow.host.settings import HostSettings
from tests.integration.local.native.delivery.preparation_fixtures import Images
from tests.integration.local.native.emulators.matrix_fixtures import matrix_config
from tests.integration.local.native.session.session_fixtures import SessionWorld
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)
from tests.integration.local.qualification.build_fixtures import EXECUTABLE_FIXTURES
from tests.integration.local.qualification.native_fixtures import (
    assert_partial_native_inventory,
    finite_case_inventory,
)
from tests.integration.local.qualification.packaged_fixtures import (
    ContainerBoundary,
    use_packaged_component_result,
)


@pytest.mark.parametrize("authorization", ["missing", "wrong-target", "wrong-root"])
def test_installed_consumer_refuses_permission_before_docker_or_ssh(
    tmp_path: Path,
    authorization: str,
) -> None:
    """Configured target knowledge cannot grant effects, even with selected dotenv."""
    marker = tmp_path / "contacted"
    executable = tmp_path / "must-not-run"
    executable.write_text(
        '#!/bin/sh\ntouch "' + str(marker) + '"\nexit 99\n', encoding="utf-8"
    )
    executable.chmod(0o700)
    settings = tmp_path / "settings.env"
    settings.write_text(
        "BATOCERA_GOW_SSH_TARGET=wolf-test\nBATOCERA_GOW_HOST_ROOT=/etc/wolf\n"
        "DOCKER=" + str(executable) + "\n",
        encoding="utf-8",
    )
    arguments = (
        []
        if authorization == "missing"
        else [
            "--authorize-native",
            "--native-authorized-target",
            "different" if authorization == "wrong-target" else "wolf-test",
            "--native-authorized-root",
            "/different" if authorization == "wrong-root" else "/etc/wolf",
        ]
    )
    result = subprocess.run(  # noqa: S603 - actual installed module with owned fixture data.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.qualification.cli",
            "--env-file",
            str(settings),
            *arguments,
        ],
        env={**os.environ, "PATH": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 1
    assert not marker.exists()
    assert "wolf-test" not in result.stderr
    assert str(tmp_path) not in result.stderr


def test_command_rejects_conflicting_image_before_packaged_or_native(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
) -> None:
    """Use a real Docker process consumer and require an untouched remote boundary."""
    snapshot, manifest, stock = checkout
    observed = tmp_path / "docker-observation"
    executable = EXECUTABLE_FIXTURES / "docker_inspect.py"
    local = Images(snapshot.build_id).inspect(snapshot.image)
    response = tmp_path / "docker-response.json"
    response.write_text(json.dumps([local]), encoding="utf-8")
    output = tmp_path / "qualification"
    result = subprocess.run(  # noqa: S603 - installed consumer and owned external process fixture.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.qualification.cli",
            "--project-root",
            str(snapshot.root),
            "--build-manifest",
            str(manifest),
            "--stock-manifest",
            str(stock),
            "--runtime-root",
            str(snapshot.runtime),
            "--output",
            str(output),
            "--authorize-native",
            "--native-authorized-target",
            "wolf-test",
            "--native-authorized-root",
            "/etc/wolf",
            "--image",
            "sha256:" + "e" * 64,
        ],
        env={
            **os.environ,
            "DOCKER": shlex.join(
                [sys.executable, str(executable), str(observed), str(response)]
            ),
            "BATOCERA_GOW_SSH_TARGET": "wolf-test",
            "BATOCERA_GOW_HOST_ROOT": "/etc/wolf",
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert result.returncode == 1
    assert observed.exists()
    reports = list(output.glob("*/qualification-report.json"))
    assert len(reports) == 1
    aggregate = json.loads(reports[0].read_bytes())
    assert aggregate["full_qualification"] is False
    assert aggregate["phases"]["local"]["status"] == "not-run"
    assert aggregate["phases"]["packaged"]["status"] == "not-run"
    assert aggregate["phases"]["native"]["status"] == "not-run"
    assert str(tmp_path) not in reports[0].read_text(encoding="utf-8")


def test_qualification_defaults_follow_invocation_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Namespace initialization preserves invocation-time defaults and overrides."""
    monkeypatch.chdir(tmp_path)
    arguments = cli.parse_arguments([])
    assert arguments.project_root == tmp_path
    assert arguments.authorize_native is False
    assert arguments.resume_review is None
    assert arguments.reviewed_native is None
    explicit = cli.parse_arguments(["--project-root", "..", "--authorize-native"])
    assert explicit.project_root == Path("..")
    assert explicit.authorize_native is True


@pytest.mark.parametrize("option", ["--resume-review", "--reviewed-native"])
def test_review_cli_requires_both_original_and_accepted_references(option: str) -> None:
    """A partial local-resumption request is rejected before any phase or image I/O."""
    with pytest.raises(SystemExit) as error:
        cli.main([option, "missing-private-report.json"])
    assert error.value.code == 2


def test_installed_qualification_cli_runs_real_phases_and_keeps_partial_native_failure(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Normal authorized CLI execution cannot turn partial native coverage into pass."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = checkout
    finite_case_inventory(monkeypatch, *matrix_config().selectors)
    boundary = ContainerBoundary()
    world = SessionWorld()
    world.absent = True
    monkeypatch.setenv("DOCKER", "fixture-docker")
    monkeypatch.setenv("BATOCERA_GOW_SSH_TARGET", "wolf-test")
    monkeypatch.setenv("BATOCERA_GOW_HOST_ROOT", "/etc/wolf")

    def inspected_image(_self: object, image: str) -> dict[str, object]:
        return Images(snapshot.build_id).inspect(image)

    monkeypatch.setattr(DockerImages, "inspect", inspected_image)
    monkeypatch.setattr(cli, "SystemProcesses", lambda: boundary)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    output = tmp_path / "cli-ordinary"

    @contextmanager
    def native(settings: HostSettings, **_kwargs: object) -> Iterator[NativeSession]:
        native_output = settings.get("BATOCERA_GOW_OUTPUT")
        assert native_output is not None
        owned = Artifacts(Path(native_output), uuid.uuid4().hex)
        try:
            with NativeSession(
                snapshot,
                replace(matrix_config(), build_id=snapshot.build_id),
                FixtureTransport(world),
                Images(snapshot.build_id),
                owned,
            ) as session:
                yield session
        finally:
            owned.close()

    monkeypatch.setattr(cli, "open_native_session", native)
    assert (
        cli.main(
            [
                "--project-root",
                str(snapshot.root),
                "--build-manifest",
                str(manifest),
                "--stock-manifest",
                str(stock),
                "--runtime-root",
                str(snapshot.runtime),
                "--output",
                str(output),
                "--authorize-native",
                "--native-authorized-target",
                "wolf-test",
                "--native-authorized-root",
                "/etc/wolf",
            ]
        )
        == 1
    )
    reports = list(output.glob("*/qualification-report.json"))
    result = json.loads(reports[0].read_bytes())
    assert result["full_qualification"] is False
    assert result["phases"]["local"]["status"] == "passed"
    assert result["phases"]["packaged"]["status"] == "passed"
    assert "failure" not in result
    assert_partial_native_inventory(
        record(result["phases"]["native"]), reports[0].parent
    )
    assert boundary.container is None
