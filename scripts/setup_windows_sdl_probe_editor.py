"""Export the probe's real Windows compilation context for host clangd.

Only editor output and a separate diagnostic-builder tag are written. The
Batocera build inputs, diagnostic Dockerfile and CMake source remain unchanged.
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
import tarfile
import tempfile
import uuid
from pathlib import Path

from batocera_gow.host.common import ProjectPaths, docker_command
from batocera_gow.host.remote_payload.json_data import decode

IMAGE = "batocera-gow-windows-sdl-probe:editor"
EXPORT = """\
cmake -S /src/probe -B /build -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
mkdir -p /tmp/probe-editor/src/SDL /tmp/probe-editor/build/SDL
cp /build/compile_commands.json /tmp/probe-editor/
cp -R /src/SDL/include /tmp/probe-editor/src/SDL/
cp -R /build/SDL/include* /tmp/probe-editor/build/SDL/
cp -LR /usr/x86_64-w64-mingw32/include /tmp/probe-editor/mingw-include
"""


class Arguments(argparse.Namespace):
    """Keep the parsed project root typed without untyped CLI values downstream."""

    def __init__(self) -> None:
        """Select the invocation's working directory until argparse overrides it."""
        super().__init__()
        self.project_root: Path = Path.cwd()


def probe_arguments(context: Path, source: Path) -> list[str]:
    """Adapt CMake's probe command to host paths and clang's Windows parser.

    Preserve the actual target's definitions and include order. SDL includes come
    from that configured build; MinGW headers supply the Windows C library rather
    than accidentally borrowing the Linux host's headers or executing a driver.
    """
    document = decode((context / "compile_commands.json").read_text(encoding="utf-8"))
    if not isinstance(document, list):
        message = "CMake did not export a compilation database."
        raise TypeError(message)
    for entry in document:
        if not isinstance(entry, dict) or entry.get("file") != "/src/probe/probe.c":
            continue
        command: object = entry.get("command")
        if not isinstance(command, str):
            break
        arguments = shlex.split(command)
        replacements = {
            "/src/probe/probe.c": str(source),
            "/src/SDL": str(context / "src/SDL"),
            "/build/SDL": str(context / "build/SDL"),
        }
        for original, local in replacements.items():
            arguments = [argument.replace(original, local) for argument in arguments]
        return [
            "clang",
            "--target=x86_64-w64-windows-gnu",
            "-nostdlibinc",
            "-isystem",
            str(context / "mingw-include"),
            *arguments[1:],
        ]
    message = "CMake did not export the Windows probe's command."
    raise ValueError(message)


def setup(root: Path) -> Path:
    """Build the existing diagnostic stage and atomically select a fresh SDK export.

    Each invocation owns its container and export directory. Failed setup leaves
    any previously selected database intact; successful old exports remain for
    manual cleanup so an editor using the previous database retains its headers.
    """
    paths = ProjectPaths(root)
    output = paths.assert_local("output/windows-sdl-probe-editor")
    environment = dict(os.environ)
    docker = docker_command(environment)

    def run(arguments: list[str], *, timeout: int = 120) -> str:
        """Run fixed Docker operations using this invocation's settings snapshot."""
        result = subprocess.run(  # noqa: S603 - configured Docker prefix and fixed operations.
            [*docker, *arguments],
            cwd=paths.root,
            env=environment,
            text=True,
            stdout=subprocess.PIPE,
            check=True,
            timeout=timeout,
        )
        return result.stdout

    run(
        [
            "build",
            "--target",
            "build",
            "--tag",
            IMAGE,
            str(paths.root / "tests/assets/windows-sdl-probe"),
        ],
        timeout=600,
    )
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="context-", dir=output) as temporary:
        context = Path(temporary)
        container = run(
            ["create", "--network", "none", IMAGE, "/bin/sh", "-ec", EXPORT]
        ).strip()
        try:
            run(["start", "--attach", container])
            # A host-owned tar stream avoids root-owned output when Docker uses sudo.
            with tempfile.TemporaryFile() as stream:
                subprocess.run(  # noqa: S603 - exact owned container and fixed export path.
                    [*docker, "cp", container + ":/tmp/probe-editor/.", "-"],
                    cwd=paths.root,
                    env=environment,
                    stdout=stream,
                    check=True,
                    timeout=120,
                )
                stream.seek(0)
                with tarfile.open(fileobj=stream) as archive:
                    archive.extractall(context, filter="data")
            if run(["wait", container]).strip() != "0":
                message = "Diagnostic container failed to export its editor context."
                raise ValueError(message)
        finally:
            run(["rm", "--force", container])
        source = paths.root / "tests/assets/windows-sdl-probe/probe.c"
        # Retain the fresh export before publishing paths into it. No existing SDK
        # directory is deleted or overwritten, including on repeated setup.
        retained = output / ("sdk-" + uuid.uuid4().hex)
        database = [
            {
                "directory": str(retained),
                "file": str(source),
                "arguments": [
                    argument.replace(str(context), str(retained))
                    for argument in probe_arguments(context, source)
                ],
            }
        ]
        (context / "clangd-compile_commands.json").write_text(
            json.dumps(database, indent=2) + "\n", encoding="utf-8"
        )
        # Keep previous SDK exports alive for editors still using the old database.
        context.rename(retained)
        selected = output / "compile_commands.json"
        pending = output / (".compile_commands-" + uuid.uuid4().hex)
        try:
            pending.symlink_to(retained / "clangd-compile_commands.json")
            pending.replace(selected)
        finally:
            pending.unlink(missing_ok=True)
        return selected


def main() -> int:
    """Export local editor dependencies; never publish or deploy an image."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    arguments = parser.parse_args(namespace=Arguments())
    try:
        selected = setup(arguments.project_root)
    except (
        OSError,
        TypeError,
        ValueError,
        tarfile.TarError,
        subprocess.SubprocessError,
    ) as error:
        sys.stderr.write(f"Probe editor setup failed: {error}\n")
        return 1
    sys.stdout.write(f"Clangd compilation database: {selected}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
