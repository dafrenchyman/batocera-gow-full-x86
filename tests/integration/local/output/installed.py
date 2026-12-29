"""Prove installed output commands, resources and unchanged runtime inputs."""

import argparse
import importlib
import io
import json
import os
import pkgutil
import subprocess
import sys
import zipfile
from pathlib import Path

from batocera_gow.host.build.inputs import (
    DEPENDENCY_INPUTS,
    compiled_inputs,
    runtime_inputs,
)
from batocera_gow.host.deployment.transport import payload_archive
from batocera_gow.runtime.selection import profile_selection


class Arguments(argparse.Namespace):
    """Current source/wheel and actual prior staging with independent scratch."""

    project: Path = Path()
    installed: Path = Path()
    wheel: Path = Path()
    prior_wheel: Path = Path()
    prior_staging: Path = Path()
    workspace: Path = Path()


def tree(root: Path) -> dict[Path, tuple[int, int, int, int, int, bytes | None]]:
    """Observe actual bytes and non-access metadata without changing a fixture."""
    return {
        path.relative_to(root): (
            path.lstat().st_ino,
            path.lstat().st_mode,
            path.lstat().st_uid,
            path.lstat().st_gid,
            path.lstat().st_mtime_ns,
            path.read_bytes() if path.is_file() and not path.is_symlink() else None,
        )
        for path in (root, *root.rglob("*"))
    }


def resources(args: Arguments) -> int:
    """Compare complete actual source, wheel and noneditable installed resources."""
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
    package = importlib.import_module("batocera_gow.host.output")
    for entry in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        importlib.import_module(entry.name)
    importlib.import_module("batocera_gow.host.cleanup")
    for name, module in sys.modules.items():
        if name == "batocera_gow" or name.startswith("batocera_gow."):
            assert module.__file__ is not None
            assert Path(module.__file__).resolve().is_relative_to(args.installed)
    return len(expected)


def retained_staging(args: Arguments) -> list[int]:
    """Reuse only unchanged staging implementations and actual captured input bytes."""
    source = args.project / "src/batocera_gow"
    with zipfile.ZipFile(args.prior_wheel) as prior:
        for name in (
            "host/build/inputs.py",
            "host/build/staging.py",
            "host/development/snapshot.py",
            "host/development/dependencies.py",
            "host/development/image.py",
        ):
            assert (source / name).read_bytes() == prior.read("batocera_gow/" + name)
        for path in (source / "runtime").rglob("*.py"):
            name = path.relative_to(source).as_posix()
            assert path.read_bytes() == prior.read("batocera_gow/" + name)
    counts = []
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
        for path in inputs:
            captured = args.prior_staging / profile / path.relative_to(args.project)
            assert path.read_bytes() == captured.read_bytes()
            assert path.stat().st_mode & 0o777 == captured.stat().st_mode & 0o777
        counts.append(len(runtime))
    return counts


def environment(args: Arguments) -> dict[str, str]:
    """Exclude inherited credentials, target configuration and host tool discovery."""
    return {
        "PATH": str(args.workspace / "no-tools"),
        "HOME": str(args.workspace / "home"),
        "XDG_CONFIG_HOME": str(args.workspace / "config"),
        "DOCKER": "/bin/false",
        "BATOCERA_GOW_SSH_TARGET": "fixture-only",
        "LANG": "C.UTF-8",
    }


def commands(args: Arguments) -> None:
    """Run the real public cleanup assembly without writes or target authority."""
    root = args.workspace / "project"
    (root / ".git").mkdir(parents=True)
    module = [sys.executable, "-I", "-B", "-m", "batocera_gow.host.cleanup"]
    before = tree(root)
    for tail, expected in (
        (["--help"], 0),
        (["--category", "build-outputs"], 0),
        (["--category", "images", "--target", "ssh", "--apply"], 1),
    ):
        result = subprocess.run(  # noqa: S603 - actual help, no-write preview and pre-authority refusal only.
            [*module, "--project-root", str(root), *tail],
            env=environment(args),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert result.returncode == expected, result.stderr
        if tail == ["--category", "build-outputs"]:
            report = json.loads(result.stdout)
            assert report["mode"] == "preview"
            assert report["categories"]["build-outputs"]["payloads"] == {}
        elif expected:
            assert "cleanup refused:" in result.stderr
            assert "fixture-only" not in result.stderr
        assert tree(root) == before
    native = subprocess.run(  # noqa: S603 - installed read-only console selection/help only.
        [str(Path(sys.executable).parent / "batocera-gow-native"), "list", "all"],
        env=environment(args),
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert native.returncode == 0, native.stderr
    assert json.loads(native.stdout)["native_effects"] is False
    assert not (args.workspace / "home").exists()
    assert not (args.workspace / "config").exists()


def checked_boundary(args: Arguments) -> int:
    """Execute the actual updated stdlib ZIP without an installed package overlay."""
    payload = payload_archive()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = archive.namelist()
        assert len(members) == len(set(members))
        for name in (
            "visibility",
            "descriptor_pins",
            "reference_matches",
            "mounts",
            "retention_matches",
            "local_references",
            "output_references",
            "references",
            "image_target",
        ):
            assert "batocera_gow/host/output/" + name + ".py" in members
        assert "batocera_gow/host/output/__init__.py" in members
        assert "batocera_gow/host/output/images.py" not in members
        assert "batocera_gow/host/output/retention.py" not in members
        assert not any(name.endswith((".env", ".pyc")) for name in members)
    archive_path = args.workspace / "checked-deployment.pyz"
    archive_path.write_bytes(payload)
    destination = args.workspace / "must-not-exist"
    result = subprocess.run(  # noqa: S603 - isolated checked ZIP refuses before target allocation/tools.
        [sys.executable, "-I", "-S", "-B", str(archive_path)],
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
    return len(members)


def main() -> None:
    """Require current noneditable code, outside-checkout invocation and owned state."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "project",
        "installed",
        "wheel",
        "prior-wheel",
        "prior-staging",
        "workspace",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    args = Arguments()
    _ = parser.parse_args(namespace=args)
    assert os.getuid() != 0
    assert not Path.cwd().resolve().is_relative_to(args.project.resolve())
    args.workspace.mkdir()
    count = resources(args)
    stages = retained_staging(args)
    commands(args)
    members = checked_boundary(args)
    sys.stdout.write(
        json.dumps(
            {
                "python": sys.version,
                "resources": count,
                "unchanged_staging_inputs": stages,
                "zip_members": members,
                "cleanup_commands": "passed",
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
