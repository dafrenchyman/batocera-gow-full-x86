"""Check noneditable host build commands and actual recursive/snapshot staging.

The image compatibility view is a private test model. No Docker, Nix, compiler
or image is invoked, and these checks do not qualify a stock runtime.
"""

import argparse
import importlib
import json
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

from batocera_gow.host.build.inputs import (
    DEPENDENCY_INPUTS,
    PRESERVED_PATHS,
    compiled_inputs,
    runtime_inputs,
)
from batocera_gow.host.build.operation import Build
from batocera_gow.host.build.staging import stage_runtime
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.development.snapshot import (
    DevelopmentSnapshot,
    admit_image_runtime,
)
from batocera_gow.runtime.selection import ImageSelection, profile_selection


class Arguments(argparse.Namespace):
    """Explicit source, installed artifact and owned proof destination."""

    project: Path = Path()
    installed: Path = Path()
    wheel: Path = Path()
    workspace: Path = Path()


def resources(args: Arguments) -> int:
    """Compare all package Python resource names and bytes at three boundaries."""
    source = args.project / "src/batocera_gow"
    expected = {
        path.relative_to(source): path.read_bytes() for path in source.rglob("*.py")
    }
    package = args.installed / "batocera_gow"
    assert {
        path.relative_to(package): path.read_bytes() for path in package.rglob("*.py")
    } == expected
    with zipfile.ZipFile(args.wheel) as archive:
        actual = {
            Path(name).relative_to("batocera_gow"): archive.read(name)
            for name in archive.namelist()
            if name.startswith("batocera_gow/") and name.endswith(".py")
        }
    assert actual == expected
    for package_name, members in (
        (
            "build",
            (
                "cli",
                "contracts",
                "dependencies",
                "image",
                "inputs",
                "official",
                "operation",
                "staging",
                "stock",
                "storage",
                "toolchain",
                "verification",
                "windows_support",
            ),
        ),
        ("development", ("consumers", "dependencies", "image", "remote", "snapshot")),
    ):
        package_module = importlib.import_module("batocera_gow.host." + package_name)
        assert not hasattr(package_module, "Build")
        for member in members:
            module = importlib.import_module(
                "batocera_gow.host." + package_name + "." + member
            )
            assert module.__file__ is not None
            assert Path(module.__file__).resolve().is_relative_to(args.installed)
    for name, module in sys.modules.items():
        if name == "batocera_gow" or name.startswith("batocera_gow."):
            assert module.__file__ is not None
            assert Path(module.__file__).resolve().is_relative_to(args.installed)
    return len(expected)


def commands(args: Arguments) -> None:
    """Use both actual command routes and refuse before any external build tool."""
    private = args.workspace / "command-root"
    private.mkdir()
    (private / ".git").mkdir()
    routes = (
        [str(Path(sys.executable).parent / "batocera-gow-build")],
        [sys.executable, "-I", "-B", "-m", "batocera_gow.host.build.cli"],
    )
    for route in routes:
        for tail, status, message in (
            (["--help"], 0, b"--stock-base-assembly"),
            (
                ["--project-root", str(private), "--stock-base"],
                2,
                b"--stock-base requires --builder-image",
            ),
            (
                ["--project-root", str(private), "--input-image", "absent"],
                2,
                b"--input-image requires --stock-base",
            ),
            (["--project-root", str(private / "absent")], 1, b"Build refused"),
        ):
            result = subprocess.run(  # noqa: S603 - installed help and pre-effect refusals only.
                [*route, *tail],
                env={**os.environ, "DOCKER": "/bin/false"},
                capture_output=True,
                timeout=10,
                check=False,
            )
            assert result.returncode == status, result.stderr
            assert message in result.stdout + result.stderr
    assert not list(private.rglob("build-manifest.json"))


def source_view(args: Arguments, selection: ImageSelection, destination: Path) -> None:
    """Copy actual declared inputs, never host implementation or private state."""
    destination.mkdir()
    (destination / ".git").mkdir()
    entries = (
        *runtime_inputs(args.project, selection),
        *compiled_inputs(args.project, selection),
    )
    for source in (
        *(entry.source for entry in entries),
        *(args.project / name for name in DEPENDENCY_INPUTS),
    ):
        target = destination / source.relative_to(args.project)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        target.chmod(stat.S_IMODE(source.stat().st_mode))
    (destination / ".env").write_bytes(b"excluded private fixture")
    host = destination / "src/batocera_gow/host"
    host.mkdir()
    (host / "private.py").write_bytes(b"excluded host fixture")
    cache = destination / "src/batocera_gow/runtime/__pycache__"
    cache.mkdir()
    (cache / "private.pyc").write_bytes(b"excluded bytecode fixture")


def image_view(
    ordinary: Path, root: Path, selection: ImageSelection, bridge: str
) -> dict[str, object]:
    """Admit the private compatibility model without executing compiled support."""
    # This is a controlled interface view, not a claim of a newly built image.
    (ordinary / "seed-presence.json").write_text(
        '{"regular":true,"size":1234}', encoding="utf-8"
    )
    (ordinary / "dependency-interface.json").write_text(
        json.dumps({"selection": selection.record(), "bridge_env": bridge}),
        encoding="utf-8",
    )
    captured = ordinary / ".source-inputs/build-assets/bridge.nix"
    captured.parent.mkdir(parents=True)
    shutil.copyfile(root / "build-assets/bridge.nix", captured)
    if selection.display_backend == "stock-labwc":
        (ordinary / "native-parent-input/parent-pointer.so").write_bytes(
            b"\x7fELF\x02\x01" + b"\0" * 12 + b"\x3e\0"
        )
        (ordinary / "native-parent-input/build-info.txt").write_bytes(
            b"fixture header only"
        )
    return admit_image_runtime(
        root=root, installed=ordinary, selection=selection, cases=[]
    )


def staging(args: Arguments, profile: str) -> int:
    """Check ordinary capture separately from an admitted frozen snapshot."""
    selection = profile_selection(profile)
    root = args.workspace / profile
    source_view(args, selection, root)
    build = Build(
        paths=ProjectPaths(root),
        docker=["must-not-run"],
        environment={},
        working_tree=True,
        profile=profile,
    )
    build.output.mkdir(parents=True)
    bridge = "export TOOL=/nix/store/selected/tool\n"
    (build.output / "bridge.env").write_text(bridge, encoding="utf-8")
    ordinary = stage_runtime(build)
    entries = runtime_inputs(root, selection)
    expected = {
        entry.destination.as_posix(): entry.source.read_bytes() for entry in entries
    }
    for name, content in expected.items():
        assert (ordinary / name).read_bytes() == content
    generated = {
        "runtime-inputs.json",
        "bridge.env",
        "image-selection.json",
        *(".build-inputs/" + name for name in DEPENDENCY_INPUTS),
    }
    assert {
        path.relative_to(ordinary).as_posix()
        for path in ordinary.rglob("*")
        if path.is_file()
    } == expected.keys() | generated
    for launcher in (
        "runtime.py",
        "startup.py",
        "resolution_prepare.py",
        "emulator_probe.py",
    ):
        assert launcher in expected
        assert (ordinary / launcher).read_bytes() == (
            args.project / "build-assets/runtime" / launcher
        ).read_bytes()
    assert not (ordinary / "batocera_gow/host").exists()
    assert not (ordinary / ".env").exists()
    assert not list(ordinary.rglob("*.pyc"))
    assert not list(ordinary.rglob("__pycache__"))
    assert (ordinary / "bridge.env").read_text(encoding="utf-8") == bridge
    assert (
        json.loads((ordinary / "image-selection.json").read_bytes())
        == selection.record()
    )
    compatibility = image_view(
        ordinary=ordinary, root=root, selection=selection, bridge=bridge
    )
    parent = args.workspace / (profile + "-snapshots")
    parent.mkdir(mode=0o700)
    snapshot = DevelopmentSnapshot.create(
        root=root,
        parent=parent,
        selection=selection,
        image="sha256:" + "a" * 64,
        build_id="b" * 32,
        compatibility=compatibility,
    )
    frozen = snapshot.path / "runtime"
    for name, content in expected.items():
        assert (frozen / name).read_bytes() == content
    snapshot_generated = generated - {"bridge.env", "image-selection.json"}
    snapshot_generated.add(".development-snapshot.json")
    assert {
        path.relative_to(frozen).as_posix()
        for path in frozen.rglob("*")
        if path.is_file()
    } == expected.keys() | snapshot_generated
    for path in frozen.rglob("*"):
        assert path.stat().st_mode & 0o222 == 0
    assert all(mount["mode"] == "ro" for mount in snapshot.mounts())
    destinations = {mount["destination"] for mount in snapshot.mounts()}
    assert "/opt/gow-full-x86" not in destinations
    for name in PRESERVED_PATHS:
        assert "/opt/gow-full-x86/" + name not in destinations
    try:
        with (frozen / "runtime.py").open("ab"):
            pass
    except PermissionError:
        pass
    else:
        message = "frozen launcher accepted an ordinary-user write"
        raise AssertionError(message)
    snapshot.retire(consumers=[], visibility_complete=True)
    assert not snapshot.path.exists()
    return len(entries)


def main() -> None:
    """Require isolated noneditable imports and an empty private proof directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("project", "installed", "wheel", "workspace"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(namespace=Arguments())
    assert os.getuid() != 0
    assert not Path.cwd().resolve().is_relative_to(args.project.resolve())
    assert args.workspace.is_dir()
    assert not any(args.workspace.iterdir())
    resource_count = resources(args)
    commands(args)
    counts = [
        staging(args, profile)
        for profile in ("batocera-v43.1-generic", "batocera-v44-v3")
    ]
    sys.stdout.write(
        json.dumps(
            {
                "resources": resource_count,
                "ordinary_and_snapshot_entries": counts,
                "python": sys.version,
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
