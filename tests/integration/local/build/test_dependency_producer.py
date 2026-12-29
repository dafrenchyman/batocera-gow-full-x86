"""Exercise dependency reuse through producer commands and actual tiny archives."""

import json
import os
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder.inventory.records import read_object
from batocera_gow.host.build import dependencies
from batocera_gow.host.build.operation import Build
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.output.records import atomic_record
from tests.integration.local.build.executable_fixtures import FIXTURES
from tests.integration.local.processes.executables import install_executable


class ProducerBuild(Build):
    """Keep the producer boundary real without allocating Docker/store resources."""

    def storage_admission(self, phases: object, *, name: str) -> None:
        """Record bounded demands; other fixtures test actual capacity guards."""
        self.save(name, {"fixture": True, "phases": phases})


def _assert_exported_output(build: ProducerBuild, output: Path) -> None:
    """Check the archive has exactly the selected producer tree and file bytes."""
    with tarfile.open(build.output / "bridge.tar") as exported:
        directory = output.as_posix().lstrip("/")
        executable_name = f"{directory}/bin/setpriv"
        assert sorted(exported.getnames()) == [
            directory,
            f"{directory}/bin",
            executable_name,
        ]
        member = exported.getmember(executable_name)
        assert member.mode == 0o751
        stream = exported.extractfile(member)
        assert stream is not None
        assert stream.read() == b"new output"


def _install_producer_commands(tmp_path: Path, size_shape: str) -> dict[str, str]:
    """Give the real producer bridge a private command directory."""
    commands = tmp_path / "commands"
    commands.mkdir()
    for command in ("nix-instantiate", "nix-build", "nix-store", "nix"):
        install_executable(FIXTURES / "dependency_producer.py", commands / command)
    environment = dict(os.environ)
    environment["PATH"] = str(commands) + os.pathsep + environment["PATH"]
    environment["GOW_TEST_NIX_SIZE_SHAPE"] = size_shape
    return environment


@pytest.mark.parametrize(
    ("profile", "size_shape"),
    [("batocera-v43.1-generic", "list"), ("batocera-v44-v3", "object")],
)
def test_selected_producer_outputs_invalidate_dependency_not_project_edits(
    tmp_path: Path,
    profile: str,
    size_shape: str,
) -> None:
    """Reuse immutable outputs, then export the newly selected real producer tree."""
    (tmp_path / ".git").mkdir()
    assets = tmp_path / "build-assets"
    assets.mkdir()
    expression = assets / "bridge.nix"
    project = tmp_path / "runtime.py"
    project.write_text("old project bytes\n", encoding="utf-8")
    environment = _install_producer_commands(tmp_path, size_shape)
    paths = ProjectPaths(tmp_path)

    def build_attempt(name: str) -> ProducerBuild:
        build = ProducerBuild(
            paths=paths,
            docker=["unconfigured-docker"],
            environment=environment,
            profile=profile,
            working_tree=True,
        )
        build.output = paths.assert_local("output/" + name)
        build.output.mkdir(parents=True)
        return build

    first_output = tmp_path / "producer/one-util-linux"
    second_output = tmp_path / "producer/two util-linux"
    attributes = (
        ("util-linux", "xwayland", "xauth", "mesa")
        if profile == "batocera-v43.1-generic"
        else ("util-linux",)
    )
    for output, payload in (
        (first_output, b"first output"),
        (second_output, b"new output"),
    ):
        (output / "bin").mkdir(parents=True)
        executable = output / "bin/setpriv"
        executable.write_bytes(payload)
        executable.chmod(0o751)
    first_outputs = dict.fromkeys(attributes, str(first_output))
    second_outputs = dict.fromkeys(attributes, str(second_output))
    expression.write_text(json.dumps(first_outputs), encoding="utf-8")
    first = build_attempt("first")
    assert dependencies.bridge(first) == len(b"first output")
    archive = first.output / "bridge.tar"
    before = archive.stat()
    record = read_object(first.output / "bridge-manifest.json")
    (tmp_path / "output/gow-full-x86/dependencies").mkdir(parents=True)
    atomic_record(
        tmp_path / "output/gow-full-x86/dependencies" / f"{profile}.json",
        {
            **record,
            "schema": 1,
            "dependency_layer": archive.relative_to(tmp_path).as_posix(),
        },
    )

    # Both project bytes and irrelevant producer-expression formatting change.
    # A source fingerprint would needlessly re-export the same selected closure.
    project.write_text("fresh project bytes\n", encoding="utf-8")
    expression.write_text(json.dumps(first_outputs, indent=2), encoding="utf-8")
    reused = build_attempt("reused")
    assert dependencies.bridge(reused) == len(b"first output")
    assert not (reused.output / "bridge.tar").exists()
    assert read_object(reused.output / "dependency-reuse.json") == {
        "dependency_layer": archive.relative_to(tmp_path).as_posix(),
    }
    assert archive.stat() == before
    assert read_object(reused.output / "bridge-manifest.json") == record

    # The real command boundary now selects another immutable output path.
    expression.write_text(json.dumps(second_outputs), encoding="utf-8")
    changed = build_attempt("changed")
    assert dependencies.bridge(changed) == len(b"new output")
    assert not (changed.output / "dependency-reuse.json").exists()
    changed_record = read_object(changed.output / "bridge-manifest.json")
    assert changed_record["outputs"] == second_outputs
    assert changed_record["selection"] == changed.selection.record()
    assert changed_record["closure_bytes"] == len(b"new output")
    assert changed_record["requisites"] == [str(second_output)]
    _assert_exported_output(changed, second_output)
    assert archive.stat() == before
