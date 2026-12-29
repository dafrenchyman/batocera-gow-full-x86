"""Assemble both complete official root layers, the complete FAT tree, and SHARE."""

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.builder.additions.commands import package_command
from batocera_gow.builder.inventory.invocation import checked_local
from batocera_gow.builder.inventory.records import read_object
from batocera_gow.builder.stock.assembly import Assembler
from batocera_gow.builder.stock.cleanup import (
    clean_failed_assembly,
    retire_assembly_product,
)
from batocera_gow.provenance import project_mounts
from batocera_gow.runtime.selection import profile_selection


def assemble_in_builder(  # noqa: PLR0913
    image: Path,
    output: Path,
    builder: str,
    closure_bytes: int,
    *,
    project_root: Path,
    docker: list[str],
    profile: str = "batocera-v43.1-generic",
    environment: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Check official bytes and run installed assembly without networking."""
    image = checked_local(image, project_root)
    output = checked_local(output, project_root)
    if not image.is_file():
        msg = "verified compressed input is missing"
        raise ValueError(msg)
    selection = profile_selection(profile)
    release = read_object(
        project_root
        / "build-assets"
        / ("release.json" if selection.release == "43.1" else "release-v44-v3.json")
    )
    md5, sha256 = hashlib.md5(usedforsecurity=False), hashlib.sha256()
    with image.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            md5.update(chunk)
            sha256.update(chunk)
    if md5.hexdigest() != release["compressed_md5"] or (
        release.get("compressed_sha256") is not None
        and sha256.hexdigest() != release["compressed_sha256"]
    ):
        msg = "official compressed image checksum mismatch"
        raise ValueError(msg)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        msg = "assembly output must be a fresh empty directory"
        raise ValueError(msg)
    # Docker configuration and validated mounts stay argv data without a shell.
    subprocess.run(  # noqa: S603
        [
            *docker,
            "run",
            "--rm",
            "--network",
            "none",
            "--name",
            "batocera-gow-full-experiment-assembly-" + uuid.uuid4().hex[:12],
            "--mount",
            f"type=bind,src={image},dst=/inputs/release.img.gz,readonly",
            *project_mounts(project_root.resolve()),
            "--mount",
            f"type=bind,src={output},dst=/work",
            "--env",
            "PYTHONPATH=/project/src",
            "--entrypoint",
            "/opt/batocera-gow/bin/python",
            builder,
            "-m",
            "batocera_gow.builder.stock.commands",
            "--project-root",
            "/project",
            "--profile",
            profile,
            "--inside",
            "--image",
            "/inputs/release.img.gz",
            "--output",
            "/work",
            "--input-sha256",
            sha256.hexdigest(),
            "--closure-bytes",
            str(closure_bytes),
        ],
        check=True,
        env=environment,
    )
    manifest = read_object(output / "assembly-manifest.json")
    manifest["builder"] = builder
    return manifest


@dataclass(frozen=True)
class AssemblyInput:
    """Isolated assembly values copied from the authoritative CLI parser."""

    image: Path
    output: Path
    closure_bytes: int
    input_sha256: str | None
    profile: str


def assemble_inside(args: AssemblyInput, project_root: Path) -> dict[str, object]:
    """Verify original compressed bytes and record isolated assembly metadata."""
    if args.input_sha256:
        digest = hashlib.sha256()
        with args.image.open("rb") as stream:
            for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != args.input_sha256:
            msg = "verified input changed before isolated assembly"
            raise ValueError(msg)
    result = Assembler(
        image=args.image,
        output=args.output,
        closure_bytes=args.closure_bytes,
        project_root=project_root,
    ).assemble()
    if args.input_sha256:
        selection = profile_selection(args.profile)
        release = read_object(
            project_root
            / "build-assets"
            / ("release.json" if selection.release == "43.1" else "release-v44-v3.json")
        )
        result.update(
            input_sha256=args.input_sha256,
            input_md5=release["compressed_md5"],
            release=release["release"],
            upstream_revision=release["upstream_revision"],
            cpu_variant=selection.cpu_variant,
            display_backend=selection.display_backend,
        )
        (args.output / "assembly-manifest.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
    return result


class RootArguments(argparse.Namespace):
    """Shared invocation selection without optional host parser dependencies."""

    project_root: Path
    docker: str
    profile: str

    def __init__(self) -> None:
        """Match the invocation-time defaults before argparse fills values."""
        super().__init__()
        self.project_root = Path.cwd()
        self.docker = os.environ.get("DOCKER", "docker")
        self.profile = "batocera-v43.1-generic"


class AssemblyArguments(RootArguments):
    """Explicit assembly inputs at the command boundary."""

    image: Path
    output: Path
    builder: str | None
    closure_bytes: int
    inside: bool
    input_sha256: str | None

    def __init__(self) -> None:
        """Initialize required fields and the unchanged assembly defaults."""
        super().__init__()
        self.image = Path()
        self.output = Path()
        self.builder = None
        self.closure_bytes = 0
        self.inside = False
        self.input_sha256 = None


class CleanupArguments(argparse.Namespace):
    """An explicitly owned cleanup destination and required inside flag."""

    output: Path
    inside: bool

    def __init__(self) -> None:
        """Initialize destinations that argparse requires explicitly."""
        super().__init__()
        self.output = Path()
        self.inside = False


class RetirementArguments(CleanupArguments):
    """One explicitly selected generated product."""

    name: str

    def __init__(self) -> None:
        """Initialize the required product selection."""
        super().__init__()
        self.name = ""


def main() -> None:
    """Parse explicit build roots and invoke installed assembly commands."""
    root_parser = argparse.ArgumentParser(add_help=False)
    root_parser.add_argument("--project-root", type=Path, default=Path.cwd())
    root_parser.add_argument("--docker", default=os.environ.get("DOCKER", "docker"))
    root_parser.add_argument("--profile", default="batocera-v43.1-generic")
    root_args, remaining = root_parser.parse_known_args(namespace=RootArguments())
    parser = argparse.ArgumentParser(description=__doc__, parents=[root_parser])
    docker = shlex.split(root_args.docker)
    if not docker:
        parser.error("--docker requires a nonempty executable argv")
    project_root = root_args.project_root.resolve()
    # Docker selection belongs to host entry points. Builder execution never
    # imports host orchestration or its optional parser dependencies.
    if remaining and remaining[0] == "retire":
        retirement = argparse.ArgumentParser(
            description=retire_assembly_product.__doc__
        )
        retirement.add_argument("--output", type=Path, required=True)
        retirement.add_argument("--name", required=True)
        retirement.add_argument("--inside", action="store_true", required=True)
        retirement_args = retirement.parse_args(
            remaining[1:], namespace=RetirementArguments()
        )
        retire_assembly_product(retirement_args.output, retirement_args.name)
        return
    if remaining and remaining[0] == "cleanup":
        cleanup = argparse.ArgumentParser(description=clean_failed_assembly.__doc__)
        cleanup.add_argument("--output", type=Path, required=True)
        cleanup.add_argument("--inside", action="store_true", required=True)
        cleanup_args = cleanup.parse_args(remaining[1:], namespace=CleanupArguments())
        clean_failed_assembly(cleanup_args.output)
        return
    if remaining and remaining[0] == "package":
        sys.stdout.write(
            json.dumps(
                package_command(
                    remaining[1:], project_root=project_root, docker=docker
                ),
                indent=2,
            )
            + "\n"
        )
        return
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--builder")
    parser.add_argument("--closure-bytes", type=int, default=0)
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--input-sha256", help=argparse.SUPPRESS)
    args = parser.parse_args(namespace=AssemblyArguments())
    if args.closure_bytes < 0:
        parser.error("closure size must not be negative")
    if args.inside:
        result = assemble_inside(
            AssemblyInput(
                image=args.image,
                output=args.output,
                closure_bytes=args.closure_bytes,
                input_sha256=args.input_sha256,
                profile=args.profile,
            ),
            project_root,
        )
    else:
        if not args.builder:
            parser.error("--builder is required for isolated processing")
        result = assemble_in_builder(
            image=args.image,
            output=args.output,
            builder=args.builder,
            closure_bytes=args.closure_bytes,
            project_root=project_root,
            docker=docker,
            profile=args.profile,
        )
    sys.stdout.write(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
