"""Capture complete stock metadata and verify exact Docker-save layers."""

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.builder.inventory.archives import validate_tar
from batocera_gow.builder.inventory.invocation import verify_image
from batocera_gow.builder.inventory.records import read_snapshot, string
from batocera_gow.builder.inventory.saved import saved_image_layer
from batocera_gow.builder.inventory.snapshot import Inventory, compare_file
from batocera_gow.builder.inventory.verification import verify_base_archive


class Arguments(argparse.Namespace):
    """Typed values selected by the capture, verify and unpack commands."""

    project_root: Path
    command: str
    root: Path
    output: Path | None
    reference: Path
    stock_root: Path
    stock_share: Path | None
    image: str
    builder: str
    docker: str
    archive: Path
    saved_image: bool

    def __init__(self) -> None:
        """Match existing defaults while required options overwrite placeholders."""
        super().__init__()
        self.project_root = Path.cwd()
        self.command = ""
        self.root = Path()
        self.output = None
        self.reference = Path()
        self.stock_root = Path()
        self.stock_share = None
        self.image = ""
        self.builder = ""
        self.docker = os.environ.get("DOCKER", "docker")
        self.archive = Path()
        self.saved_image = False


class BaseArguments(argparse.Namespace):
    """Explicit paths and intrinsic identities for isolated base verification."""

    archive: Path | None = None
    stock_root: Path | None = None
    stock_share: Path | None = None
    reference: Path | None = None
    share_reference: Path | None = None
    output: Path | None = None
    expected_image: str | None = None
    expected_layers: str | None = None


def verify_base_command(arguments: Sequence[str]) -> dict[str, object]:
    """Run saved stock-base verification through its maintained CLI."""
    parser = argparse.ArgumentParser(description=verify_base_archive.__doc__)
    for name in (
        "archive",
        "stock-root",
        "stock-share",
        "reference",
        "share-reference",
        "output",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--expected-image", required=True)
    parser.add_argument("--expected-layers", required=True)
    args = BaseArguments()
    parser.parse_args(arguments, namespace=args)
    if args.archive is None or args.stock_root is None or args.stock_share is None:
        parser.error("--archive, --stock-root and --stock-share are required")
    if args.reference is None or args.share_reference is None or args.output is None:
        parser.error("--reference, --share-reference and --output are required")
    if args.expected_image is None or args.expected_layers is None:
        parser.error("--expected-image and --expected-layers are required")
    layers: object = json.loads(args.expected_layers)
    if not isinstance(layers, list) or not all(
        isinstance(value, str) for value in layers
    ):
        parser.error("--expected-layers requires an ordered JSON array of OCI diff IDs")
    return verify_base_archive(
        archive=args.archive,
        stock_root=args.stock_root,
        stock_share=args.stock_share,
        reference=args.reference,
        share_reference=args.share_reference,
        output=args.output,
        expected_image=args.expected_image,
        expected_layers=[string(value) for value in layers],
    )


def parse_arguments() -> tuple[argparse.ArgumentParser, Arguments]:
    """Parse the unchanged capture, verify and unpack command contracts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("capture")
    capture.add_argument("--root", required=True, type=Path)
    capture.add_argument("--output", required=True, type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("--reference", required=True, type=Path)
    verify.add_argument("--stock-root", required=True, type=Path)
    verify.add_argument("--stock-share", type=Path)
    verify.add_argument("--image", required=True)
    verify.add_argument("--builder", required=True)
    verify.add_argument("--output", type=Path)
    verify.add_argument("--docker", default=os.environ.get("DOCKER", "docker"))
    unpack = commands.add_parser("unpack-verify")
    unpack.add_argument("--archive", required=True, type=Path)
    unpack.add_argument("--saved-image", action="store_true")
    unpack.add_argument("--reference", required=True, type=Path)
    unpack.add_argument("--stock-root", required=True, type=Path)
    unpack.add_argument("--stock-share", type=Path)
    unpack.add_argument("--output", required=True, type=Path)
    args = Arguments()
    parser.parse_args(namespace=args)
    return parser, args


def main() -> None:
    """Run installed inventory capture or networkless archive comparison."""
    if len(sys.argv) > 1 and sys.argv[1] == "verify-base":
        sys.stdout.write(json.dumps(verify_base_command(sys.argv[2:]), indent=2) + "\n")
        return
    parser, args = parse_arguments()
    output: Path | None
    if args.command == "capture":
        if args.output is None:
            parser.error("--output is required")
        args.output.write_text(
            json.dumps(Inventory(args.root).capture(), indent=2) + "\n",
            encoding="utf-8",
        )
        return
    if args.command == "verify":
        project_root = args.project_root.resolve()
        output = (
            args.output
            if args.output is not None
            else project_root / "output/gow-full-x86/inventory-verification"
        )
        docker = shlex.split(args.docker)
        if not docker:
            parser.error("--docker requires a nonempty executable argv")
        sys.stdout.write(
            json.dumps(
                verify_image(
                    args.reference,
                    args.image,
                    args.builder,
                    output,
                    project_root=project_root,
                    docker=docker,
                    stock_root=args.stock_root,
                    stock_share=args.stock_share,
                ),
                indent=2,
            )
            + "\n"
        )
        return
    output = args.output
    if output is None:
        parser.error("--output is required")
    root = output / "unpacked"
    root.mkdir()
    (output / "tmp").mkdir(exist_ok=True)
    archive = (
        saved_image_layer(args.archive, output) if args.saved_image else args.archive
    )
    validate_tar(archive)
    # Validated archive and owned extraction root are passed as separate argv.
    subprocess.run(  # noqa: S603
        [
            "/usr/bin/tar",
            "--extract",
            "--file",
            str(archive),
            "--directory",
            str(root),
            "--numeric-owner",
            "--same-owner",
            "--same-permissions",
            "--acls",
            "--xattrs",
            "--xattrs-include=*",
            "--delay-directory-restore",
        ],
        check=True,
    )
    result = Inventory.compare_archive(
        archive=args.stock_root, reference=read_snapshot(args.reference), root=root
    )
    if args.stock_share is not None:
        compare_file(args.stock_share, root / "opt/gow-full-x86/stock-share.tar")
        result["share_verified"] = True
    (output / "inventory-verification.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    shutil.rmtree(root)
    if args.saved_image:
        archive.unlink()
        args.archive.unlink()


if __name__ == "__main__":
    main()
