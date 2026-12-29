"""Run inventory verification through an explicitly selected isolated builder."""

import os
import subprocess
from pathlib import Path

from batocera_gow.builder.inventory.records import read_object
from batocera_gow.provenance import project_mounts

BUILDER_PYTHON = "/opt/batocera-gow/bin/python"


def checked_local(path: Path, project_root: Path) -> Path:
    """Resolve an owned descendant and reject roots or symlink escapes."""
    resolved, root = path.resolve(), project_root.resolve()
    if resolved == root or not resolved.is_relative_to(root):
        message = f"path escapes independent project: {resolved}"
        raise ValueError(message)
    return resolved


def verify_image(  # noqa: PLR0913
    reference: Path,
    image: str,
    builder: str,
    output: Path,
    *,
    project_root: Path,
    docker: list[str],
    stock_root: Path,
    stock_share: Path | None = None,
) -> dict[str, object]:
    """Save an exact image and compare its sole layer in a networkless builder.

    Args:
        reference: Owned complete stock inventory.
        image: Local immutable image identity or selected local fixture tag.
        builder: Provisioned tools image with the installed package.
        output: Fresh owned verification destination.
        project_root: Explicit independent checkout root.
        docker: Configured Docker argv, borrowed from the command boundary.
        stock_root: Original stock archive retained by the current assembly.
        stock_share: Original SHARE archive when verifying a packaged image.

    Returns:
        Stock comparison counts and the verified image selector.
    """
    output = checked_local(output, project_root)
    reference = checked_local(reference, project_root)
    stock_root = checked_local(stock_root, project_root)
    share_mounts: list[str] = []
    share_arguments: list[str] = []
    if stock_share is not None:
        stock_share = checked_local(stock_share, project_root)
        share_mounts = [
            "--mount",
            f"type=bind,src={stock_share},dst=/inputs/stock-share.tar,readonly",
        ]
        share_arguments = ["--stock-share", "/inputs/stock-share.tar"]
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        message = "verification output must be fresh"
        raise ValueError(message)
    archive = output / "image-save.tar"
    with archive.open("xb") as stream:
        # Configured Docker argv and image data stay separate; no shell is used.
        subprocess.run(  # noqa: S603
            [*docker, "image", "save", image], stdout=stream, check=True
        )
    # Mounts come from declared inputs and checked owned destinations.
    subprocess.run(  # noqa: S603
        [
            *docker,
            "run",
            "--rm",
            "--network",
            "none",
            "--name",
            "batocera-gow-full-experiment-inventory-" + os.urandom(4).hex(),
            *project_mounts(project_root.resolve()),
            "--mount",
            f"type=bind,src={output},dst=/work",
            "--mount",
            f"type=bind,src={reference},dst=/inputs/reference.json,readonly",
            "--mount",
            f"type=bind,src={stock_root},dst=/inputs/stock-root.tar,readonly",
            *share_mounts,
            "--env",
            "PYTHONPATH=/project/src",
            "--entrypoint",
            BUILDER_PYTHON,
            builder,
            "-m",
            "batocera_gow.builder.inventory.cli",
            "--project-root",
            "/project",
            "unpack-verify",
            "--archive",
            "/work/image-save.tar",
            "--saved-image",
            "--reference",
            "/inputs/reference.json",
            "--stock-root",
            "/inputs/stock-root.tar",
            *share_arguments,
            "--output",
            "/work",
        ],
        check=True,
    )
    result = read_object(output / "inventory-verification.json")
    result["image"] = image
    return result
