"""Run mounted, root-only and ordinary runtime checks in their own environments."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from batocera_gow.host.common import docker_command
from batocera_gow.runtime.selection import LEGACY_SELECTION

_BUILDER_PYTHON = "/opt/batocera-gow-tests/bin/python"
_ROOT_UNIT_CASE = (
    "tests/unit/runtime/diagnostics/frontend/test_identity.py::"
    "test_live_confined_process_requires_exact_identity_and_owned_ancestry"
)
_ROOT_UNIT_NODES = (
    _ROOT_UNIT_CASE + "[batocera-v43.1-generic-True]",
    _ROOT_UNIT_CASE + "[batocera-v44-v3-True]",
)
_HOST_SELECTION = (
    "tests/integration/local/runtime/session/test_identity.py::TestRuntimeValues",
    "tests/integration/local/runtime/session/test_process.py::TestProcessOwnership",
    (
        "tests/integration/local/runtime/session/"
        "test_legacy_session.py::test_session_partial_setup_revokes_owned_resources"
    ),
    "tests/unit/runtime",
)
_PYTEST = ("-m", "pytest", "-p", "no:cacheprovider")
_SESSION_SETUP = (
    "install -D -o 0 -g 0 -m 0444 /fixture-selection.json "
    "/opt/gow-full-x86/image-selection.json; "
    "mkdir -p /usr/share/batocera; "
    "printf '%s\\n' '43.1 2026/05/29' > /usr/share/batocera/batocera.version; "
    'exec "$@"'
)


class Arguments(argparse.Namespace):
    """Inputs to the runtime suite launcher."""

    project_root: Path

    def __init__(self) -> None:
        """Initialize the namespace before parsing required CLI inputs."""
        super().__init__()
        self.project_root = Path.cwd()


def stock_archive(root: Path, environment: Mapping[str, str]) -> Path:
    """Select the explicit stock archive or the sole existing assembly archive.

    Args:
        root: Explicit project root containing existing assembly outputs.
        environment: Invocation settings, without implicit dotenv discovery.

    Returns:
        Canonical path to the existing stock-root tar file.

    Raises:
        ValueError: If selection is ambiguous or names a non-file.
        OSError: If the selected archive cannot be resolved.
    """
    setting = environment.get("GOW_STOCK_ROOT_TAR")
    if setting:
        selected = Path(setting)
    else:
        archives = sorted(
            (root / "output/gow-full-x86").glob("assembly-*/stock-root.tar"),
        )
        if len(archives) != 1:
            message = "Set GOW_STOCK_ROOT_TAR to the pinned stock-root.tar."
            raise ValueError(message)
        selected = archives[0]
    selected = selected.resolve(strict=True)
    if not selected.is_file():
        message = "GOW_STOCK_ROOT_TAR must name a stock archive file."
        raise ValueError(message)
    return selected


def _fixture_command(  # noqa: PLR0913 - one bounded fixture invocation.
    *,
    root: Path,
    output: Path,
    archive: Path,
    installed: Path,
    suite: str,
    environment: Mapping[str, str],
) -> list[str]:
    """Use the builder interpreter with this invocation's noneditable wheel."""
    image = environment.get(
        "GOW_BUILDER_IMAGE",
        "batocera-gow-full-experiment-builder:trixie",
    )
    if not image.startswith("batocera-gow-full-experiment-builder:"):
        message = "Fixture builder must use the isolated experimental image prefix."
        raise ValueError(message)
    readonly: tuple[tuple[Path, str], ...] = (
        (root / "tests", "/project/tests"),
        (root / "build-assets/runtime", "/project/build-assets/runtime"),
        (root / "pyproject.toml", "/project/pyproject.toml"),
        (installed, "/tested-package"),
    )
    if suite == "userdata":
        readonly += ((archive, "/stock-root.tar"),)
    if suite == "session":
        readonly += ((output / "image-selection.json", "/fixture-selection.json"),)
    command = [
        *docker_command(environment),
        "run",
        "--rm",
        "--pull=never",
        "--init",
        "--name",
        f"batocera-gow-full-experiment-runtime-fixture-{suite}-{uuid.uuid4().hex}",
        "--network",
        "none",
    ]
    if suite != "root":
        # Only mount-capable cases get the original fixture exception.
        command.extend(
            ("--cap-add", "SYS_ADMIN", "--security-opt", "apparmor=unconfined")
        )
    for source, destination in readonly:
        command.extend(
            ["--mount", f"type=bind,src={source},dst={destination},readonly"],
        )
    command.extend(
        [
            "--mount",
            f"type=bind,src={output},dst=/output",
            "--tmpfs",
            "/tmp:rw,exec",  # noqa: S108 - container-private tmpfs.
            "-e",
            "TMPDIR=/tmp",
            "-e",
            "PYTHONPATH=/tested-package",
            "-e",
            "GOW_RUNTIME_FIXTURE=1",
        ]
    )
    if suite == "session":
        command.extend(
            [
                "--entrypoint",
                "/bin/sh",
                image,
                "-eu",
                "-c",
                _SESSION_SETUP,
                "fixture",
                _BUILDER_PYTHON,
            ]
        )
    else:
        command.extend(("--entrypoint", _BUILDER_PYTHON, image))
    command.extend(
        (
            *_PYTEST,
            "-o",
            "addopts=",
            f"--junitxml=/output/{suite}.xml",
        )
    )
    if suite == "root":
        # Neither case uses fixtures; the sibling conftest needs host Pillow.
        command.append("--noconftest")
        command.extend(f"/project/{node}" for node in _ROOT_UNIT_NODES)
    else:
        command.append(f"/project/tests/integration/runtime/{suite}")
    return command


def _run(command: Sequence[str], root: Path, log: Path) -> int:
    with log.open("x", encoding="utf-8") as stream:
        result = subprocess.run(  # noqa: S603 - fixed local argv, never a shell.
            args=command,
            cwd=root,
            stdout=stream,
            stderr=subprocess.STDOUT,
            check=False,
        )
    with log.open(encoding="utf-8", errors="replace") as stream:
        shutil.copyfileobj(stream, sys.stdout)
    return result.returncode


def _install(root: Path, output: Path) -> Path:
    wheels = output / "wheel"
    wheels.mkdir()
    installed = output / "installed"
    build = ["uv", "build", "--offline", "--wheel", "--out-dir", str(wheels)]
    if _run(build, root, output / "wheel.log"):
        message = "Could not build the current runtime test wheel offline"
        raise ValueError(message)
    wheel_paths = list(wheels.glob("*.whl"))
    if len(wheel_paths) != 1:
        message = "Expected exactly one freshly built wheel"
        raise ValueError(message)
    command = [
        "uv",
        "pip",
        "install",
        "--offline",
        "--no-deps",
        "--target",
        str(installed),
        str(wheel_paths[0]),
    ]
    if _run(command, root, output / "install.log"):
        message = "Could not stage the current runtime test wheel"
        raise ValueError(message)
    return installed


def _run_suites(root: Path, archive: Path, output: Path) -> int:
    installed = _install(root, output)
    (output / "image-selection.json").write_text(
        json.dumps(LEGACY_SELECTION.record()) + "\n", encoding="utf-8"
    )
    for suite in ("userdata", "session", "root"):
        command = _fixture_command(
            root=root,
            output=output,
            archive=archive,
            installed=installed,
            suite=suite,
            environment=os.environ,
        )
        if result := _run(command, root, output / f"{suite}.log"):
            return result
    # Fixture Unix socket paths must fit sun_path even in long checkout paths.
    with tempfile.TemporaryDirectory(prefix="gow-rt-", dir="/tmp") as scratch:
        return _run(
            [
                sys.executable,
                *_PYTEST,
                f"--junitxml={output / 'host.xml'}",
                f"--basetemp={scratch}/pytest",
                *(f"--deselect={node}" for node in _ROOT_UNIT_NODES),
                *_HOST_SELECTION,
            ],
            root,
            output / "host.log",
        )


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the integrated selection and retain timestamped results."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", required=True, type=Path)
    options = Arguments()
    _ = parser.parse_args(arguments, namespace=options)
    if os.geteuid() == 0:
        sys.stderr.write("Run the launcher as a non-root user; set DOCKER if needed.\n")
        return 1
    try:
        root = options.project_root.resolve(strict=True)
        archive = stock_archive(root, os.environ)
        history = root / "output/test-runs"
        history.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        output = Path(tempfile.mkdtemp(prefix=f"{stamp}-mounted-runtime.", dir=history))
        sys.stdout.write(f"Test output: {output}\n")
        sys.stdout.flush()
        return _run_suites(root, archive, output)
    except (OSError, ValueError) as error:
        sys.stderr.write(f"Runtime verification refused: {error}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
