"""Exercise dependency reuse through producer commands and actual tiny archives."""

import json
import os
import tarfile
from pathlib import Path

from batocera_gow.builder.inventory import read_object
from batocera_gow.host.build import Build
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.output_retention import atomic_record
from tests.integration.local.build_executable_fixtures import install_executable


class ProducerBuild(Build):
    """Keep the producer boundary real without allocating Docker/store resources."""

    def _base_storage_admission(self, phases: object, *, name: str) -> None:
        """Record bounded demands; other fixtures test actual capacity guards."""
        self.save(name, {"fixture": True, "phases": phases})


def test_selected_producer_outputs_invalidate_dependency_not_project_edits(
    tmp_path: Path,
) -> None:
    """Reuse immutable outputs, then export the newly selected real producer tree."""
    (tmp_path / ".git").mkdir()
    assets = tmp_path / "build-assets"
    assets.mkdir()
    expression = assets / "bridge.nix"
    project = tmp_path / "runtime.py"
    project.write_text("old project bytes\n", encoding="utf-8")
    commands = tmp_path / "commands"
    commands.mkdir()
    for command in ("nix-instantiate", "nix-build", "nix-store", "nix"):
        install_executable("dependency_producer.py", commands / command)
    environment = dict(os.environ)
    environment["PATH"] = str(commands) + os.pathsep + environment["PATH"]
    paths = ProjectPaths(tmp_path)

    def build_attempt(name: str) -> ProducerBuild:
        build = ProducerBuild(
            paths,
            ["unconfigured-docker"],
            environment,
            profile="batocera-v44-v3",
            working_tree=True,
        )
        build.output = paths.assert_local("output/" + name)
        build.output.mkdir(parents=True)
        return build

    first_output = tmp_path / "producer/one-util-linux"
    second_output = tmp_path / "producer/two-util-linux"
    for output, payload in (
        (first_output, b"first output"),
        (second_output, b"new output"),
    ):
        (output / "bin").mkdir(parents=True)
        (output / "bin/setpriv").write_bytes(payload)
    expression.write_text(
        json.dumps({"util-linux": str(first_output)}), encoding="utf-8"
    )
    first = build_attempt("first")
    assert first.bridge() == len(b"first output")
    archive = first.output / "bridge.tar"
    before = archive.stat()
    record = read_object(first.output / "bridge-manifest.json")
    (tmp_path / "output/gow-full-x86/dependencies").mkdir(parents=True)
    atomic_record(
        tmp_path / "output/gow-full-x86/dependencies/batocera-v44-v3.json",
        {
            **record,
            "schema": 1,
            "dependency_layer": archive.relative_to(tmp_path).as_posix(),
        },
    )

    # Both project bytes and irrelevant producer-expression formatting change.
    # A source fingerprint would needlessly re-export the same selected closure.
    project.write_text("fresh project bytes\n", encoding="utf-8")
    expression.write_text(
        json.dumps({"util-linux": str(first_output)}, indent=2),
        encoding="utf-8",
    )
    reused = build_attempt("reused")
    assert reused.bridge() == len(b"first output")
    assert not (reused.output / "bridge.tar").exists()
    assert read_object(reused.output / "dependency-reuse.json") == {
        "dependency_layer": archive.relative_to(tmp_path).as_posix(),
    }
    assert archive.stat() == before
    assert read_object(reused.output / "bridge-manifest.json") == record

    # The real command boundary now selects another immutable output path.
    expression.write_text(
        json.dumps({"util-linux": str(second_output)}), encoding="utf-8"
    )
    changed = build_attempt("changed")
    assert changed.bridge() == len(b"new output")
    assert not (changed.output / "dependency-reuse.json").exists()
    changed_record = read_object(changed.output / "bridge-manifest.json")
    assert changed_record["outputs"] == {"util-linux": str(second_output)}
    assert changed_record["requisites"] == [str(second_output)]
    with tarfile.open(changed.output / "bridge.tar") as exported:
        stream = exported.extractfile(str(second_output / "bin/setpriv").lstrip("/"))
        assert stream is not None
        assert stream.read() == b"new output"
    assert archive.stat() == before
