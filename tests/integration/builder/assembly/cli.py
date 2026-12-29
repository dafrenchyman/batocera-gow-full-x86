"""Run explicitly selected disposable builder assembly and preservation fixtures."""

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from batocera_gow.builder.inventory.records import read_object, string
from batocera_gow.builder.inventory.verification import verify_derived_archive
from batocera_gow.builder.stock.process import run
from batocera_gow.host.build.image import ImagePackager
from batocera_gow.host.common import ProjectPaths, docker_command, isolated_environment
from batocera_gow.provenance import project_mounts

from .disk_fixtures import make_disk
from .dispatch_fixtures import exercise_current_source_dispatch
from .preservation_fixtures import exercise


class AssemblyFixtureArguments(argparse.Namespace):
    """Explicit fixture routes and builder selection without import-time cwd."""

    project_root: Path | None = None
    inside: bool = False
    dispatch_admission: bool = False
    prepare_dispatch: bool = False
    builder: str | None = None


def main() -> None:
    """Run real disposable builder assembly and exact Docker-load preservation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--inside", action="store_true")
    parser.add_argument("--dispatch-admission", action="store_true")
    parser.add_argument("--prepare-dispatch", action="store_true")
    parser.add_argument("--builder")
    args = AssemblyFixtureArguments()
    parser.parse_args(namespace=args)
    project_root = (args.project_root or Path.cwd()).resolve()
    builder = args.builder or os.environ.get(
        "GOW_FULL_X86_BUILDER", "batocera-gow-full-experiment-builder:trixie"
    )
    if args.inside:
        if args.prepare_dispatch:
            make_disk(Path("/work/input"))
            return
        exercise(Path("/work"), project_root)
        return
    if args.dispatch_admission:
        result = exercise_current_source_dispatch(
            project_root=project_root,
            builder=builder,
            docker=docker_command(),
        )
        sys.stdout.write(json.dumps(result) + "\n")
        return
    fixture = project_root / "tests/integration/builder/assembly"
    output = project_root / "output/gow-full-x86/fixtures" / uuid.uuid4().hex
    output.mkdir(parents=True)

    docker = docker_command()
    run(
        [
            *docker,
            "run",
            "--rm",
            "--network",
            "none",
            "--name",
            "batocera-gow-full-experiment-fixtures-" + uuid.uuid4().hex[:12],
            *project_mounts(project_root),
            "--mount",
            f"type=bind,src={fixture},dst=/fixtures/assembly,readonly",
            "--mount",
            f"type=bind,src={output},dst=/work",
            "--env",
            "PYTHONPATH=/project/src:/fixtures",
            "--entrypoint",
            "/opt/batocera-gow-tests/bin/python",
            builder,
            "-m",
            "assembly.cli",
            "--project-root",
            "/project",
            "--inside",
        ]
    )
    composition = read_object(output / "composition.json")
    base_names = composition["base_layers"]
    added_names = composition["added_layers"]
    assert isinstance(base_names, list)
    assert isinstance(added_names, list)
    base_layers = [output / string(name) for name in base_names]
    added_layers = [output / string(name) for name in added_names]
    image = "batocera-gow-full-experiment-fixture:metadata-" + uuid.uuid4().hex
    try:
        packager = ImagePackager(
            docker=docker,
            root=project_root,
            env=isolated_environment(ProjectPaths(project_root)),
        )
        labels = {"io.gow.full-x86.fixture": "true"}
        loaded = packager.load_layers(
            layers=[*base_layers, *added_layers],
            tag=image,
            labels=labels,
        )
        packager.verify_loaded(loaded, labels)
        saved = output / "exact-image-save.tar"
        with saved.open("xb") as stream:
            subprocess.run(  # noqa: S603 - Exact owned fixture image and frozen Docker argv.
                [*docker, "image", "save", image], stdout=stream, check=True
            )
        verification = output / "verification"
        verification.mkdir()
        verify_derived_archive(
            archive=saved,
            output=verification,
            expected_image=loaded.image_id,
            expected_layers=loaded.layers,
            base_layers=loaded.layers[: len(base_layers)],
            stock=output / "assembled/stock-manifest.json",
            base_share_layer=base_layers[-1],
        )
    finally:
        run([*docker, "image", "rm", image])


if __name__ == "__main__":
    main()
