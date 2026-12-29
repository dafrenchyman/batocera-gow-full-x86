"""Ordinary runtime capture and declared compiled-support reuse."""

import shutil
import subprocess
import sys
from pathlib import Path

from batocera_gow.builder.inventory.records import read_object
from batocera_gow.host.build import dependencies
from batocera_gow.host.build.contracts import BuildContext, BuildError
from batocera_gow.host.build.inputs import (
    RuntimeInput,
    compiled_inputs,
    read_input,
    runtime_inputs,
    stage_project_inputs,
)


def stage_runtime(build: BuildContext) -> Path:
    """Stage runtime modules, assets and license, never host dependencies."""
    runtime = build.paths.assert_local(build.output / "runtime")
    if runtime.exists():
        shutil.rmtree(runtime)
    stage_project_inputs(
        root=build.root, destination=runtime, selection=build.selection
    )
    shutil.copyfile(build.output / "bridge.env", runtime / "bridge.env")
    build.save("image-selection.json", build.selection.record())
    shutil.copyfile(
        build.output / "image-selection.json", runtime / "image-selection.json"
    )
    # This public immutable selection is also consumed after privilege drop.
    (runtime / "image-selection.json").chmod(0o644)
    sys.stdout.write(
        "Project source capture complete: " + build.selection.profile + "\n"
    )
    sys.stdout.flush()
    return runtime


def stable_inputs(build: BuildContext) -> tuple[RuntimeInput, ...]:
    """Derive complete stable-layer inputs from the shared source manifest."""
    entries = {
        entry.destination: entry
        for entry in compiled_inputs(build.root, build.selection)
    }
    for entry in runtime_inputs(build.root, build.selection):
        if entry.destination.parts[0] in ("native-parent-input", "parent-input"):
            entries[entry.destination] = entry
    return tuple(entries[key] for key in sorted(entries))


def reusable_compiled(build: BuildContext) -> Path | None:
    """Reuse support only for unchanged declared compiler inputs and toolchain."""
    previous = dependencies.dependency_selection(build)
    toolchain = read_object(build.output / "builder-manifest.json")
    if previous.get("toolchain") != toolchain:
        return None
    inputs = stable_inputs(build)
    expected = [entry.destination.as_posix() for entry in inputs]
    if previous.get("compiled_inputs") != expected:
        return None
    stage = previous.get("runtime")
    layer = previous.get("compiled_layer")
    if not isinstance(stage, str) or not isinstance(layer, str):
        message = "Compiled producer selection is incomplete"
        raise BuildError(message)
    prior_runtime = build.paths.assert_local(stage)
    for entry in inputs:
        prior = prior_runtime / entry.destination
        if read_input(entry.source) != read_input(prior):
            return None
    archive = build.paths.assert_local(layer)
    if archive.is_symlink() or not archive.is_file():
        message = "Selected compiled support archive is unavailable"
        raise BuildError(message)
    return archive


def integration_manifest_label(build: BuildContext, runtime: Path) -> str:
    """Read revisions from the staged declarations shipped in this image."""
    # Ignore PYTHONPATH and site packages so another host install can't win.
    result = subprocess.run(  # noqa: S603 - trusted staged build inputs.
        [
            sys.executable,
            "-BES",
            "-m",
            "batocera_gow.runtime.integration_cases",
            build.selection.profile,
        ],
        cwd=runtime,
        env=build.env,
        capture_output=True,
        check=True,
        text=True,
        timeout=10,
    )
    return result.stdout.strip()
