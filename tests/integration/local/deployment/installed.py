"""Prove installed ordinary CLI and checked ZIP boundaries without host tools."""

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
from batocera_gow.host.native.transport.sources import (
    COMMON_SOURCE_NAMES,
    HOST_SOURCE_NAMES,
)
from batocera_gow.runtime.selection import profile_selection


class Arguments(argparse.Namespace):
    """Explicit source, current installation, prior evidence and private workspace."""

    project: Path = Path()
    installed: Path = Path()
    wheel: Path = Path()
    prior_wheel: Path = Path()
    prior_staging: Path = Path()
    workspace: Path = Path()


def resources(args: Arguments) -> int:
    """Compare actual source, wheel and installed resources and defining origins."""
    package = args.project / "src/batocera_gow"
    expected = {
        path.relative_to(package).as_posix(): path.read_bytes()
        for path in package.rglob("*.py")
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
    for name in (
        "batocera_gow.host.deployment",
        "batocera_gow.host.remote_payload.deployment",
    ):
        package_module = importlib.import_module(name)
        for entry in pkgutil.walk_packages(package_module.__path__, name + "."):
            importlib.import_module(entry.name)
    for name, module in sys.modules.items():
        if name == "batocera_gow" or name.startswith("batocera_gow."):
            assert module.__file__ is not None
            assert Path(module.__file__).resolve().is_relative_to(args.installed)
    return len(expected)


def unchanged_inputs(args: Arguments) -> tuple[list[int], int]:
    """Reuse unchanged staging, builder and native boundaries by direct bytes/modes."""
    package = args.project / "src/batocera_gow"
    native = [
        *("host/" + name for name in HOST_SOURCE_NAMES),
        *("common/" + name for name in COMMON_SOURCE_NAMES),
        "host/native/transport/sources.py",
        "host/native/transport/loader.py",
        "host/native/transport/local.py",
        "runtime/selection.py",
        "runtime/integration_cases.py",
        *(
            "runtime/diagnostics/emulators/renderer/" + name + ".py"
            for name in ("contract", "actor", "namespace", "devices", "observation")
        ),
    ]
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
        for name in [
            "__init__.py",
            "host/__init__.py",
            "host/output/records.py",
            "host/output/references.py",
            "provenance.py",
            *native,
        ]:
            assert (package / name).read_bytes() == prior.read("batocera_gow/" + name)
    counts: list[int] = []
    for profile in ("batocera-v43.1-generic", "batocera-v44-v3"):
        selection = profile_selection(profile)
        runtime = runtime_inputs(args.project, selection)
        paths = [
            *(
                entry.source
                for entry in (*runtime, *compiled_inputs(args.project, selection))
            ),
            *(args.project / name for name in DEPENDENCY_INPUTS),
        ]
        for path in paths:
            previous = args.prior_staging / profile / path.relative_to(args.project)
            assert path.read_bytes() == previous.read_bytes()
            assert path.stat().st_mode & 0o777 == previous.stat().st_mode & 0o777
        counts.append(len(runtime))
    return counts, len(native)


def environment(args: Arguments) -> dict[str, str]:
    """Do not inherit live target, credentials, tool selection or home configuration."""
    return {
        "PATH": str(args.workspace / "no-tools"),
        "HOME": str(args.workspace / "home"),
        "XDG_CONFIG_HOME": str(args.workspace / "config"),
        "DOCKER": "/bin/false",
        "LANG": "C.UTF-8",
    }


def commands(args: Arguments) -> None:
    """Exercise actual installed commands with only public disposable build evidence."""
    root = args.workspace / "project"
    (root / ".git").mkdir(parents=True)
    output = root / "output/gow-full-x86"
    output.mkdir(parents=True)
    manifest = {
        "schema": 2,
        "build_id": "c" * 32,
        "source_kind": "git",
        "status": "success",
        "inventory_verified": True,
        "release": "43.1",
        "cpu_variant": "generic",
        "display_backend": "xwayland-openbox",
        "adapter_revision": "a" * 40,
        "image_id": "sha256:" + "b" * 64,
        "local_image": "batocera-gow-full-experiment:batocera-v43.1-generic-build-"
        + "c" * 32,
    }
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    before = {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }
    console = str(Path(sys.executable).parent / "batocera-gow-remote")
    module = [sys.executable, "-I", "-B", "-m", "batocera_gow.host.deployment.cli"]
    for route in ([console], module):
        for tail, status, message in (
            (["--help"], 0, "--register-copy"),
            (
                ["--prepare", "--project-root", str(root)],
                1,
                "BATOCERA_GOW_DEPLOYMENT_ROOT is required",
            ),
            (
                ["--register-copy", "--project-root", str(root)],
                2,
                "--register-copy requires",
            ),
            (
                ["--prepare", "--local", "--dry-run", "--project-root", str(root)],
                0,
                "no SSH or remote mutation",
            ),
            (
                ["--prepare", "--dry-run", "--project-root", str(root)],
                1,
                "remote operation refused",
            ),
        ):
            result = subprocess.run(  # noqa: S603 - inspected installed help, admission and local dry-run only.
                [*route, *tail],
                env=environment(args),
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            assert result.returncode == status, result.stderr
            assert message in result.stdout + result.stderr
    assert {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    } == before
    assert not (args.workspace / "home").exists()
    assert not (args.workspace / "config").exists()


def checked_boundary(args: Arguments) -> int:
    """Run the actual stdlib ZIP with malformed admission before any target effect."""
    payload = payload_archive()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = archive.namelist()
        assert len(members) == len(set(members))
        assert "batocera_gow/host/remote_payload/deployment/entrypoint.py" in members
        assert "batocera_gow/host/publication/policy.py" in members
        assert "batocera_gow/host/deployment/operation.py" not in members
        assert "batocera_gow/host/publication/operation.py" not in members
        assert "batocera_gow/host/publication/authentication.py" not in members
        assert not any(name.endswith((".env", ".pyc")) for name in members)
    archive_path = args.workspace / "checked-deployment.pyz"
    archive_path.write_bytes(payload)
    destination = args.workspace / "must-not-exist"
    for request in (
        {"action": "prepare", "deployment_root": str(destination), "publication": {}},
        {"action": "inspect", "deployment_root": "/", "local": True},
    ):
        result = subprocess.run(  # noqa: S603 - isolated stdlib ZIP; both requests refuse before tools/writes.
            [sys.executable, "-I", "-S", "-B", str(archive_path)],
            input=json.dumps(request),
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
    """Run outside the checkout with a noneditable interpreter and empty workspace."""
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
    args = parser.parse_args(namespace=Arguments())
    assert os.getuid() != 0
    assert not Path.cwd().resolve().is_relative_to(args.project.resolve())
    args.workspace.mkdir()
    resource_count = resources(args)
    stages, native = unchanged_inputs(args)
    commands(args)
    members = checked_boundary(args)
    sys.stdout.write(
        json.dumps(
            {
                "resources": resource_count,
                "unchanged_staging_inputs": stages,
                "unchanged_native_inputs": native,
                "zip_members": members,
                "ordinary_cli": "passed",
                "checked_deployment": "passed",
                "python": sys.version,
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
