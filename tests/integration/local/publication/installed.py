"""Verify noneditable publication commands against explicitly owned local models."""

import argparse
import importlib
import json
import os
import pkgutil
import shlex
import subprocess
import sys
import zipfile
from pathlib import Path

from batocera_gow.host.build.inputs import (
    DEPENDENCY_INPUTS,
    compiled_inputs,
    runtime_inputs,
)
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.deployment.transport import payload_archive
from batocera_gow.host.publication.operation import Publisher
from batocera_gow.runtime.selection import profile_selection


class Arguments(argparse.Namespace):
    """Explicit source, artifact, prior proof and owned workspace inputs."""

    prepare: bool = False
    project: Path = Path()
    installed: Path = Path()
    wheel: Path = Path()
    prior_wheel: Path = Path()
    prior_staging: Path = Path()
    workspace: Path = Path()


def prepare(args: Arguments) -> None:
    """Use maintained test producers to create only private synthetic inputs."""
    # Fixture production runs in the test environment, not the isolated verifier.
    from tests.integration.local.publication.cli_fixtures import (  # noqa: PLC0415 - source-only producer is absent from the wheel.
        registry_process_state,
        smoke_selection,
    )
    from tests.integration.local.publication.registry_fixtures import (  # noqa: PLC0415 - source-only producer is absent from the wheel.
        POLICY,
        RegistryFixture,
        write_build,
    )

    assert not any(args.workspace.iterdir())
    for mode in ("dry-run", "success", "alias-failure"):
        root = args.workspace / mode
        root.mkdir(mode=0o700)
        for name in (".git", "src", "build-assets", "nix"):
            (root / name).mkdir()
        (root / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        (root / "build-assets/publication-policy.json").write_text(
            json.dumps(POLICY), encoding="utf-8"
        )
        output = root / "output/gow-full-x86"
        output.mkdir(parents=True)
        registry = RegistryFixture()
        write_build(root=root, output=output, registry=registry, worktree=True)
        publisher = Publisher(paths=ProjectPaths(root), output=output, runner=registry)
        manifest, _selected, _index = smoke_selection(
            publisher=publisher, registry=registry, output=output, retained=True
        )
        registry_process_state(
            registry=registry, manifest=manifest, output=output, mode=mode
        )


def environment(args: Arguments) -> dict[str, str]:
    """Override host tool, token, home and config defaults before every child."""
    home = args.workspace / "isolated-home"
    home.mkdir(exist_ok=True)
    return {
        "PATH": "/nonexistent",
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home),
        "DOCKER_CONFIG": str(home / "docker"),
        "GH_CONFIG_DIR": str(home / "gh"),
        "DOCKER": "/bin/false",
        "GH_TOKEN": "",
        "GITHUB_TOKEN": "",
        "GH_ENTERPRISE_TOKEN": "",
        "GITHUB_ENTERPRISE_TOKEN": "",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def resources(args: Arguments) -> int:
    """Require exact package names/bytes and only noneditable import origins."""
    source = args.project / "src/batocera_gow"
    expected = {
        path.relative_to(source).as_posix(): path.read_bytes()
        for path in source.rglob("*.py")
    }
    installed = args.installed / "batocera_gow"
    assert {
        path.relative_to(installed).as_posix(): path.read_bytes()
        for path in installed.rglob("*.py")
    } == expected
    with zipfile.ZipFile(args.wheel) as wheel:
        assert {
            name.removeprefix("batocera_gow/"): wheel.read(name)
            for name in wheel.namelist()
            if name.startswith("batocera_gow/") and name.endswith(".py")
        } == expected
    publication = importlib.import_module("batocera_gow.host.publication")
    for entry in pkgutil.walk_packages(
        publication.__path__, publication.__name__ + "."
    ):
        module = importlib.import_module(entry.name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(args.installed)
    for name, module in sys.modules.items():
        if name == "batocera_gow" or name.startswith("batocera_gow."):
            assert module.__file__ is not None
            assert Path(module.__file__).resolve().is_relative_to(args.installed)
    return len(expected)


def retained_staging(args: Arguments) -> list[int]:
    """Reuse staging against unchanged code and actual captured inputs."""
    package = args.project / "src/batocera_gow"
    with zipfile.ZipFile(args.prior_wheel) as prior:
        for name in prior.namelist():
            if name.endswith(".py") and name.startswith(
                (
                    "batocera_gow/builder/",
                    "batocera_gow/common/",
                    "batocera_gow/host/build/",
                    "batocera_gow/host/development/",
                    "batocera_gow/runtime/",
                )
            ):
                assert (
                    package / name.removeprefix("batocera_gow/")
                ).read_bytes() == prior.read(name)
        for name in (
            "__init__.py",
            "host/__init__.py",
            "host/output/records.py",
            "host/output/references.py",
            "provenance.py",
        ):
            assert (package / name).read_bytes() == prior.read("batocera_gow/" + name)
    counts: list[int] = []
    for profile in ("batocera-v43.1-generic", "batocera-v44-v3"):
        selection = profile_selection(profile)
        runtime = runtime_inputs(args.project, selection)
        inputs = [
            *(
                entry.source
                for entry in (*runtime, *compiled_inputs(args.project, selection))
            ),
            *(args.project / name for name in DEPENDENCY_INPUTS),
        ]
        captured = args.prior_staging / profile
        for path in inputs:
            previous = captured / path.relative_to(args.project)
            assert path.read_bytes() == previous.read_bytes()
            assert path.stat().st_mode & 0o777 == previous.stat().st_mode & 0o777
        counts.append(len(runtime))
    return counts


def commands(args: Arguments) -> None:
    """Exercise actual help, pre-effect refusals and all ordered local model stages."""
    env = environment(args)
    console = str(Path(sys.executable).parent / "batocera-gow-publish")
    module = [sys.executable, "-I", "-B", "-m", "batocera_gow.host.publication.cli"]
    for route in ([console], module):
        for tail, status, message in (
            (["--help"], 0, "--resumable-44"),
            (["--verify-public"], 1, "--verify-public requires --stock-base-record"),
            (["--resumable-43"], 1, "requires an exact stock-base record"),
            (
                ["--project-root", str(args.workspace / "missing")],
                1,
                "publication refused",
            ),
        ):
            result = subprocess.run(  # noqa: S603 - inspected installed help/refusals only.
                [*route, *tail],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            assert result.returncode == status, result.stderr
            assert message in result.stdout + result.stderr
    for mode in ("dry-run", "success", "alias-failure"):
        root = args.workspace / mode
        output = root / "output/gow-full-x86"
        state = output / "registry-process-state.json"
        index = output / "images" / ("b" * 64 + ".json")
        before = {
            path.relative_to(root): path.read_bytes()
            for path in root.rglob("*")
            if path.is_file()
        }
        fixture = (
            args.project / "tests/integration/local/publication/process_fixture.py"
        )
        command = [
            *module,
            "--project-root",
            str(root),
            "--working-tree",
            "--no-chunked",
            "--build-manifest",
            str(index),
            "--github-auth" if mode == "dry-run" else "--no-github-auth",
        ]
        if mode == "dry-run":
            command.append("--dry-run")
        result = subprocess.run(  # noqa: S603 - only the maintained owned process model.
            command,
            env={
                **env,
                "DOCKER": shlex.join(
                    [sys.executable, "-I", "-B", str(fixture), str(state)]
                ),
            },
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        assert result.returncode == (1 if mode == "alias-failure" else 0), result.stderr
        final = json.loads(state.read_text(encoding="utf-8"))
        pushes = [call[-1] for call in final["calls"] if call[0] == "push"]
        immutable = (
            "ghcr.io/dafrenchyman/batocera-gow-full-x86:batocera-v44-v3-build-"
            + "6" * 32
        )
        if mode == "dry-run":
            # The synthetic command observer may record read-only image inspections.
            after = {
                path.relative_to(root): path.read_bytes()
                for path in root.rglob("*")
                if path.is_file()
            }
            key = state.relative_to(root)
            assert {name: data for name, data in after.items() if name != key} == {
                name: data for name, data in before.items() if name != key
            }
            assert pushes == []
            assert all(call[:2] == ["image", "inspect"] for call in final["calls"])
            assert not (root / "output/tmp").exists()
        else:
            assert pushes[:3] == [
                immutable,
                "ghcr.io/dafrenchyman/batocera-gow-full-x86:batocera-v44-v3",
                "ghcr.io/dafrenchyman/batocera-gow-full-x86:batocera-v44",
            ]
            receipt = json.loads(
                (output / "attempt-cli44/publication-manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            assert receipt["status"] == (
                "failed" if mode == "alias-failure" else "success"
            )
            assert receipt["digest"] == "sha256:" + "c" * 64
            if mode == "success":
                assert pushes[-1].endswith(":latest")
            else:
                assert not any(reference.endswith(":latest") for reference in pushes)
        assert (output / "publication-manifest.json").read_bytes() == before[
            Path("output/gow-full-x86/publication-manifest.json")
        ]
        assert "example-credential" not in result.stdout + result.stderr


def checked_boundary(args: Arguments) -> None:
    """Execute the shipped deployment archive's original pre-effect refusal."""
    archive = args.workspace / "checked-deployment.pyz"
    archive.write_bytes(payload_archive())
    destination = args.workspace / "must-not-be-created"
    result = subprocess.run(  # noqa: S603 - checked stdlib archive with malformed admission.
        [sys.executable, "-I", "-B", str(archive)],
        input=json.dumps(
            {
                "action": "prepare",
                "deployment_root": str(destination),
                "publication": {},
            }
        ),
        env=environment(args),
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["ok"] is False
    assert result.stderr == ""
    assert not destination.exists()


def main() -> None:
    """Separate local fixture production from isolated installed application proof."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    for name in (
        "project",
        "workspace",
        "installed",
        "wheel",
        "prior-wheel",
        "prior-staging",
    ):
        parser.add_argument(
            "--" + name, type=Path, required=name in {"project", "workspace"}
        )
    args = parser.parse_args(namespace=Arguments())
    assert os.getuid() != 0
    if args.prepare:
        prepare(args)
        return
    assert not Path.cwd().resolve().is_relative_to(args.project.resolve())
    resource_count = resources(args)
    staging_counts = retained_staging(args)
    commands(args)
    checked_boundary(args)
    sys.stdout.write(
        json.dumps(
            {
                "resources": resource_count,
                "unchanged_staging_inputs": staging_counts,
                "publication_cli": "passed",
                "checked_deployment": "passed",
                "python": sys.version,
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
