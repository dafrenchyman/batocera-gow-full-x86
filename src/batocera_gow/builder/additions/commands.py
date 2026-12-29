"""Host dispatch for installed networkless additive packaging."""

import argparse
import uuid
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.builder.additions.packaging import package_additions
from batocera_gow.builder.inventory.invocation import checked_local
from batocera_gow.builder.inventory.records import read_object
from batocera_gow.builder.stock.process import run
from batocera_gow.host.output.records import atomic_record
from batocera_gow.provenance import project_mounts


class PackageArguments(argparse.Namespace):
    """Explicit paths at the package CLI boundary."""

    runtime: Path | None = None
    bridge: Path | None = None
    base_share_layer: Path | None = None
    output: Path | None = None
    compiled_layer: Path | None = None
    dependency_layer: Path | None = None
    parent_support: Path | None = None
    builder: str | None = None
    inside: bool = False


def _finalize_package_manifest(
    *,
    compiled_layer: Path | None,
    dependency_layer: Path | None,
    output: Path,
    project_root: Path,
) -> dict[str, object]:
    """Durably record host paths for the networkless builder's package result."""
    result = read_object(output / "package-manifest.json")
    for name, value in (
        ("compiled_layer", compiled_layer),
        ("dependency_layer", dependency_layer),
    ):
        if value is not None:
            result[name] = str(checked_local(value, project_root).resolve())
    # The networkless builder owns the original record. Replace it through the
    # host-owned output directory instead of reopening its root-owned inode.
    atomic_record(output / "package-manifest.json", result)
    return result


def package_command(
    argv: Sequence[str], *, project_root: Path, docker: list[str]
) -> dict[str, object]:
    """Dispatch additive packaging to the installed networkless builder."""
    parser = argparse.ArgumentParser(description="Create additive runtime archives")
    required = ("runtime", "base_share_layer")
    optional = ("bridge", "compiled_layer", "dependency_layer", "parent_support")
    for name in (*required, "output"):
        parser.add_argument("--" + name.replace("_", "-"), required=True, type=Path)
    for name in optional:
        parser.add_argument("--" + name.replace("_", "-"), type=Path)
    parser.add_argument("--builder")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = PackageArguments()
    parser.parse_args(argv, namespace=args)
    if args.runtime is None or args.base_share_layer is None or args.output is None:
        parser.error("runtime, base-share-layer and output are required")
    if args.inside:
        return package_additions(
            runtime=args.runtime,
            bridge=args.bridge,
            base_share_layer=args.base_share_layer,
            output=args.output,
            compiled_layer=args.compiled_layer,
            dependency_layer=args.dependency_layer,
            parent_support=args.parent_support,
        )
    if not args.builder:
        parser.error("--builder is required")
    output = checked_local(args.output, project_root)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        message = "packaging output must be fresh"
        raise ValueError(message)
    command = [
        *docker,
        "run",
        "--rm",
        "--network",
        "none",
        "--name",
        "batocera-gow-full-experiment-package-" + uuid.uuid4().hex[:12],
        *project_mounts(project_root.resolve()),
        "--mount",
        f"type=bind,src={output},dst=/work",
        "--env",
        "PYTHONPATH=/project/src",
    ]
    inner = ["--project-root", "/project", "package", "--inside", "--output", "/work"]
    for name in (*required, *optional):
        value = getattr(args, name)
        if value is None:
            continue
        source = checked_local(value, project_root)
        target = "/inputs/" + name
        command.extend(["--mount", f"type=bind,src={source},dst={target},readonly"])
        inner.extend(["--" + name.replace("_", "-"), target])
    run(
        [
            *command,
            "--entrypoint",
            "/opt/batocera-gow/bin/python",
            args.builder,
            "-m",
            "batocera_gow.builder.stock.commands",
            *inner,
        ]
    )
    return _finalize_package_manifest(
        compiled_layer=args.compiled_layer,
        dependency_layer=args.dependency_layer,
        output=output,
        project_root=project_root,
    )
