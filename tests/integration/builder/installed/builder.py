"""Prove installed builder origins, CLI boundaries and two selected real cases.

The host route compares the current wheel/resources and recursive runtime stages.
The container route uses only its installed target, selected maintained fixtures
and one private writable workspace. It never enters full assembly or packaging.
"""

import argparse
import importlib
import importlib.util
import json
import os
import pkgutil
import runpy
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


class Arguments(argparse.Namespace):
    """Explicit installed package and private proof inputs."""

    installed: Path
    workspace: Path
    fixtures: Path | None
    project: Path | None
    wheel: Path | None
    previous_wheel: Path | None
    container: bool
    module_role: str | None
    module_arguments: list[str]

    def __init__(self) -> None:
        """Initialize explicit required paths and absent optional proof inputs."""
        super().__init__()
        self.installed = Path()
        self.workspace = Path()
        self.fixtures = None
        self.project = None
        self.wheel = None
        self.previous_wheel = None
        self.container = False
        self.module_role = None
        self.module_arguments = []


def origins(installed: Path) -> None:
    """Require every imported project module from the noneditable installation."""
    builder = importlib.import_module("batocera_gow.builder")
    for found in pkgutil.walk_packages(builder.__path__, builder.__name__ + "."):
        importlib.import_module(found.name)
    for name, module in sys.modules.items():
        if name == "batocera_gow" or name.startswith("batocera_gow."):
            assert module.__file__ is not None
            assert Path(module.__file__).resolve().is_relative_to(installed.resolve())
    assert importlib.util.find_spec("batocera_gow.builder.assemble") is None
    inventory = importlib.import_module("batocera_gow.builder.inventory")
    assert inventory.__file__ is not None
    assert Path(inventory.__file__).name == "__init__.py"
    assert not hasattr(inventory, "Inventory")


def commands(args: Arguments) -> None:
    """Observe help and missing-input refusals without allocating build products."""
    for module in (
        "batocera_gow.builder.stock.commands",
        "batocera_gow.builder.inventory.cli",
    ):
        for arguments, expected in ((["--help"], 0), ([], 2)):
            command = [sys.executable, "-I", "-B"]
            if args.container:
                command.extend(
                    [
                        str(Path(__file__).resolve()),
                        "--installed",
                        str(args.installed),
                        "--workspace",
                        str(args.workspace),
                        "--module-role",
                        module,
                        "--",
                        *arguments,
                    ]
                )
            else:
                command.extend(["-m", module, *arguments])
            result = subprocess.run(  # noqa: S603 - fixed installed help/refusal roles.
                command, capture_output=True, timeout=10, check=False
            )
            assert result.returncode == expected, result.stderr
            assert b"usage:" in (result.stdout if expected == 0 else result.stderr)
            if expected != 0:
                assert b"required" in result.stderr


def resources(args: Arguments) -> None:
    """Compare direct resource bytes, actual stages and unchanged checked inputs."""
    assert args.project is not None
    assert args.wheel is not None
    assert args.previous_wheel is not None
    manifest = importlib.import_module("batocera_gow.host.build.inputs")
    selection = importlib.import_module("batocera_gow.runtime.selection")
    sources = importlib.import_module("batocera_gow.host.native.transport.sources")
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
    counts = []
    for profile in ("batocera-v43.1-generic", "batocera-v44-v3"):
        selected = selection.profile_selection(profile)
        entries = manifest.runtime_inputs(args.project, selected)
        destination = args.workspace / profile
        names = manifest.stage_project_inputs(
            root=args.project, destination=destination, selection=selected
        )
        assert names == tuple(entry.destination.as_posix() for entry in entries)
        for entry in entries:
            assert (
                destination / entry.destination
            ).read_bytes() == entry.source.read_bytes()
        assert not (destination / "batocera_gow/host").exists()
        counts.append(len(entries))
    payload = (package / "host/remote_payload/native/request.py").read_text(
        encoding="utf-8"
    )
    bundle = sources.native_bundle(payload)
    paths = {
        "helper": "batocera_gow/host/remote_payload/native/request.py",
        **{
            name.removesuffix(".py").replace("/", "_"): "batocera_gow/host/" + name
            for name in sources.HOST_SOURCE_NAMES
            if name != "remote_payload/native/request.py"
        },
        **{
            "common_" + name.removesuffix(".py"): "batocera_gow/common/" + name
            for name in sources.COMMON_SOURCE_NAMES
        },
        "selection": "batocera_gow/runtime/selection.py",
        "integration_cases": "batocera_gow/runtime/integration_cases.py",
        **{
            "renderer_" + name: "batocera_gow/runtime/diagnostics/emulators/renderer/"
            + name
            + ".py"
            for name in ("contract", "actor", "namespace", "devices", "observation")
        },
    }
    assert bundle.keys() == paths.keys()
    with zipfile.ZipFile(args.previous_wheel) as previous:
        for name, content in bundle.items():
            assert previous.read(paths[name]).decode("utf-8") == content
        loader = "batocera_gow/host/native/transport/loader.py"
        assert previous.read(loader) == (args.installed / loader).read_bytes()
    sys.stdout.write(
        json.dumps(
            {
                "resources": len(expected),
                "stage_entries": counts,
                "unchanged_checked_inputs": len(bundle) + 1,
            }
        )
        + "\n"
    )


def selected_cases(args: Arguments) -> None:
    """Run only the two granted existing cases, then remove their owned children."""
    assert args.fixtures is not None
    assert sys.version_info[:3] == (3, 12, 8)
    sys.path.insert(0, str(args.fixtures))
    pytest = importlib.import_module("pytest")
    admission = importlib.import_module(
        "tests.integration.builder.assembly.test_admission"
    )
    derived = importlib.import_module(
        "tests.integration.local.builder.inventory.test_derived_archive"
    )
    fixtures = importlib.import_module(
        "tests.integration.local.builder.inventory.conftest"
    )
    cases = args.workspace / "selected-cases"
    cases.mkdir(mode=0o700)
    try:
        filesystem = cases / "filesystem"
        filesystem.mkdir(mode=0o700)
        with pytest.MonkeyPatch.context() as patch:
            admission.test_actual_filesystem_admission_precedes_disk_and_expanded_extraction(
                filesystem, patch
            )
        saved = cases / "derived"
        saved.mkdir(mode=0o700)
        protected = fixtures.protected.__wrapped__(saved)
        derived.test_derived_save_reads_only_added_bodies_and_saves_actual_evidence(
            saved, protected
        )
        origins(args.installed)
        sys.stdout.write(
            "PASS installed-current-wheel actual filesystem admission "
            "and derived saved evidence\n"
        )
    finally:
        shutil.rmtree(cases)


def main() -> None:
    """Admit only installed code, explicit fixtures and one private proof root."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    for name in ("fixtures", "project", "wheel", "previous-wheel"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--container", action="store_true")
    parser.add_argument(
        "--module-role",
        choices=(
            "batocera_gow.builder.stock.commands",
            "batocera_gow.builder.inventory.cli",
        ),
    )
    parser.add_argument("module_arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(namespace=Arguments())
    sys.path.insert(0, str(args.installed))
    if args.module_role is not None:
        arguments = args.module_arguments
        if arguments[:1] == ["--"]:
            arguments = arguments[1:]
        sys.argv = [args.module_role, *arguments]
        runpy.run_module(args.module_role, run_name="__main__")
        return
    assert args.workspace.is_dir()
    assert not any(args.workspace.iterdir())
    origins(args.installed)
    commands(args)
    if args.container:
        selected_cases(args)
    else:
        assert os.getuid() != 0
        assert args.project is not None
        assert not Path.cwd().resolve().is_relative_to(args.project.resolve())
        resources(args)
    sys.stdout.write(
        json.dumps(
            {
                "python": sys.version,
                "executable": sys.executable,
                "installed": str(args.installed),
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
