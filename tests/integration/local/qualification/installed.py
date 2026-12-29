"""Exercise installed qualification admission without running qualification phases."""

import argparse
import json
import os
import subprocess
import sys
import zipfile
from importlib import import_module
from importlib.resources import files
from pathlib import Path

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.transport.sources import checked_loader
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.native_request import exchange
from batocera_gow.host.qualification.admission import admit_packaged_manifest
from batocera_gow.host.ssh_config import SSHConfig
from batocera_gow.runtime.integration_cases import (
    INTEGRATION_MANIFEST_LABEL,
    get_case,
    manifest_versions_label,
)
from batocera_gow.runtime.selection import LEGACY_SELECTION


class Arguments(argparse.Namespace):
    """Name the exact noneditable installation and private original input."""

    project: Path = Path()
    installed: Path = Path()
    wheel: Path = Path()
    workspace: Path = Path()
    saved_run: Path = Path()


def package_resources(args: Arguments) -> None:
    """Compare actual names and bytes, including every newly added resource."""
    source = args.project / "src/batocera_gow"
    current = {
        "batocera_gow/" + path.relative_to(source).as_posix(): path.read_bytes()
        for path in source.rglob("*.py")
    }
    with zipfile.ZipFile(args.wheel) as archive:
        packaged = {
            name: archive.read(name)
            for name in archive.namelist()
            if name.startswith("batocera_gow/") and name.endswith(".py")
        }
    assert packaged == current
    installed = {
        "batocera_gow/"
        + path.relative_to(
            args.installed / "batocera_gow"
        ).as_posix(): path.read_bytes()
        for path in (args.installed / "batocera_gow").rglob("*.py")
    }
    assert installed == current
    for name in current:
        if not name.startswith("batocera_gow/host/qualification/"):
            continue
        module_name = name.removesuffix(".py").replace("/", ".")
        if module_name.endswith(".__init__"):
            module_name = module_name.removesuffix(".__init__")
        module = import_module(module_name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(args.installed)
    sys.stdout.write(f"Exact source/wheel/installed resources: {len(current)}\n")


def commands(args: Arguments) -> None:
    """Invoke help and refusals without admitting Docker, SSH or check phases."""
    executable = Path(sys.executable).with_name("batocera-gow-qualify")
    environment = {
        "PATH": str(Path(sys.executable).parent),
        "HOME": str(args.workspace),
        "DOCKER": "/bin/false",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for argv in (
        [str(executable), "--help"],
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "batocera_gow.host.qualification.cli",
            "--help",
        ],
    ):
        result = subprocess.run(  # noqa: S603 - fixed installed inert help only.
            argv, env=environment, capture_output=True, timeout=10, check=False
        )
        assert result.returncode == 0, result.stderr
        assert b"--resume-review" in result.stdout
        assert b"--from-run" in result.stdout
    before = set(args.workspace.rglob("*"))
    refused = subprocess.run(  # noqa: S603 - parser refuses unmatched modes before settings or artifacts.
        [str(executable), "--resume-review", str(args.workspace / "absent")],
        env=environment,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert refused.returncode == 2
    assert b"required together" in refused.stderr
    assert set(args.workspace.rglob("*")) == before
    missing = subprocess.run(  # noqa: S603 - absent explicit build refuses before Docker or check assembly.
        [str(executable), "--project-root", str(args.workspace)],
        env=environment,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert missing.returncode == 1
    assert b"qualification refused or failed" in missing.stderr
    reports = list(
        args.workspace.glob("output/qualification/*/qualification-report.json")
    )
    assert len(reports) == 1
    report = json.loads(reports[0].read_bytes())
    assert report["schema"] == 2
    assert report["status"] == "failed"
    assert report["full_qualification"] is False
    assert report["image"] is None
    assert report["build_id"] is None
    assert report["cleanup_complete"] is True
    assert report["phases"]["preservation"]["status"] == "failed"
    for phase in ("local", "packaged", "native"):
        assert report["phases"][phase]["status"] == "not-run"
    assert reports[0].stat().st_mode & 0o777 == 0o600
    assert reports[0].parent.stat().st_mode & 0o777 == 0o700
    sys.stdout.write(
        "Installed qualifier help, parser refusal and private build refusal passed\n"
    )


def retained_admission(args: Arguments) -> None:
    """Read unchanged originals and admit exact declarations, never create a run."""
    original = {
        path: path.read_bytes()
        for path in args.saved_run.parent.rglob("*")
        if path.is_file()
    }
    saved = validate_saved_run(args.saved_run)
    assert saved["status"] == "passed"
    composed = compose_saved_runs((args.saved_run,), require=("transport/lifecycle",))
    assert composed["image"] == saved["image"]
    assert composed["build_id"] == saved["build_id"]
    assert composed["cleanup_complete"] is True
    assert all(path.read_bytes() == payload for path, payload in original.items())
    labels = {INTEGRATION_MANIFEST_LABEL: manifest_versions_label(LEGACY_SELECTION)}
    admit_packaged_manifest(labels, (get_case("transport/lifecycle"),))
    try:
        admit_packaged_manifest({}, (get_case("transport/lifecycle"),))
    except NativeError:
        pass
    else:
        message = "Missing exact installed declaration was admitted"
        raise AssertionError(message)
    sys.stdout.write(
        "Installed read-only saved admission and declaration refusal passed\n"
    )


def parent_dispatch() -> None:
    """Deliver the actual installed parent closure and refuse before resources."""
    payload = (
        files("batocera_gow.host.qualification.parent")
        .joinpath("remote.py")
        .read_text(encoding="utf-8")
    )
    transport = SSHTransport(SSHConfig("fixture-only"), payload)
    result = exchange(
        command=[
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-c",
            checked_loader(),
            "--stdin-bundle",
        ],
        payload=transport.control_prefix() + b'{"operation":"unsupported"}',
        timeout=5,
    )
    response = json.loads(result.stdout)
    assert response["ok"] is False
    assert response["private_failure"]["class"] == "ValueError"
    assert result.facts["returncode"] == 1
    assert result.facts["stdout_eof"] is True
    assert result.facts["stderr_eof"] is True
    assert result.facts["settled"] is True
    assert result.stderr == b""
    sys.stdout.write("Installed parent checked dispatch refused before effects\n")


def main() -> None:
    """Require private inputs and explicit installed paths outside the checkout."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("project", "installed", "wheel", "workspace", "saved-run"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args(namespace=Arguments())
    assert not Path.cwd().resolve().is_relative_to(args.project.resolve())
    assert args.workspace.is_dir()
    assert not list(args.workspace.iterdir())
    assert args.workspace.stat().st_uid == os.getuid()
    package_resources(args)
    commands(args)
    retained_admission(args)
    parent_dispatch()


if __name__ == "__main__":
    main()
