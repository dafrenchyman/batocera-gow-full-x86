"""Provisioned builder selection and one stock assembly process lifetime."""

import json
import re
import subprocess
import uuid
from pathlib import Path

from batocera_gow.builder.stock.commands import assemble_in_builder
from batocera_gow.host.build.contracts import (
    BuildContext,
    BuildError,
    build_record,
    build_text,
)
from batocera_gow.host.output.retention import OutputRetention
from batocera_gow.provenance import project_mounts


def builder(build: BuildContext) -> tuple[str, str]:
    """Provision the stock-aligned project interpreter before networkless work."""
    if build.provisioned_builder is not None:
        builder = build.provisioned_builder
        if re.fullmatch(r"sha256:[0-9a-f]{64}", builder) is None:
            message = "Provisioned builder must be an exact local image ID"
            raise BuildError(message)
        raw: object = json.loads(
            build.run(
                [*build.docker, "image", "inspect", builder],
                capture=True,
            )
        )
        if (
            not isinstance(raw, list)
            or len(raw) != 1
            or build_record(raw[0]).get("Id") != builder
        ):
            message = "Provisioned builder image is unavailable"
            raise BuildError(message)
        base = builder
    else:
        build.run([*build.docker, "pull", "debian:trixie"])
        raw = json.loads(
            build.run(
                [*build.docker, "image", "inspect", "debian:trixie"],
                capture=True,
            )
        )
        if not isinstance(raw, list) or len(raw) != 1:
            message = "Cannot identify the builder base image"
            raise BuildError(message)
        digests = build_record(raw[0]).get("RepoDigests")
        if not isinstance(digests, list) or not digests:
            message = "Builder base lacks immutable provenance"
            raise BuildError(message)
        base = build_text(digests[0])
        builder = "batocera-gow-full-experiment-builder:trixie"
        build.run(
            [
                *build.docker,
                "build",
                "--build-arg",
                "DEBIAN_BASE=" + base,
                "-t",
                builder,
                "-f",
                build.assets / "builder.Dockerfile",
                build.root,
            ]
        )
    packages = build.run(
        [
            *build.docker,
            "run",
            "--rm",
            "--network=none",
            "--entrypoint",
            "dpkg-query",
            builder,
            "-W",
            "-f=${Package}\t${Version}\n",
        ],
        capture=True,
    )
    interpreter = build.run(
        [
            *build.docker,
            "run",
            "--rm",
            "--network=none",
            "--entrypoint",
            "/opt/batocera-gow/bin/python",
            builder,
            "-I",
            "-c",
            "import sys; print(sys.version)",
        ],
        capture=True,
    ).strip()
    build.save(
        "builder-manifest.json",
        {"base": base, "packages": packages, "project_python": interpreter},
    )
    return builder, base


def assemble(
    build: BuildContext, image: Path, builder: str, closure_bytes: int
) -> Path:
    """Assemble complete stock input, cleaning only fresh failed owned staging."""
    assembly = build.paths.assert_local(build.output / ("assembly-" + uuid.uuid4().hex))
    assembly.mkdir()
    try:
        assemble_in_builder(
            image,
            assembly,
            builder,
            closure_bytes,
            project_root=build.root,
            docker=build.docker,
            profile=build.selection.profile,
            environment=build.env,
        )
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError):
        if not (assembly / "assembly-manifest.json").exists() and not OutputRetention(
            build.root, build.docker, build.env
        ).references.protected([assembly]):
            build.run(
                [
                    *build.docker,
                    "run",
                    "--rm",
                    "--network=none",
                    *project_mounts(build.root),
                    "--mount",
                    f"type=bind,src={assembly},dst=/work",
                    "--env",
                    "PYTHONPATH=/project/src",
                    "--entrypoint",
                    "/opt/batocera-gow/bin/python",
                    builder,
                    "-m",
                    "batocera_gow.builder.stock.commands",
                    "--project-root",
                    "/project",
                    "cleanup",
                    "--output",
                    "/work",
                    "--inside",
                ]
            )
        raise
    return assembly
