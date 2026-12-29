"""Exercise tiny metadata-rich stock bases through actual Docker load/save."""

import argparse
import json
import os
import shlex
import subprocess
import sys
import uuid
from pathlib import Path

from batocera_gow.builder.inventory.records import read_object
from batocera_gow.builder.inventory.snapshot import Inventory
from batocera_gow.builder.stock.layers import stock_base_layers
from batocera_gow.builder.stock.process import run
from batocera_gow.host.build.image import ImagePackager
from batocera_gow.host.common import ProjectPaths, isolated_environment
from batocera_gow.provenance import project_mounts


class Arguments(argparse.Namespace):
    """One explicit provisioned builder and owned fixture workspace."""

    project_root: Path | None = None
    docker: str = "sudo -n docker"
    builder: str | None = None
    inside: bool = False
    output: Path | None = None


def prepare(output: Path) -> None:
    """Create stock and SHARE with real ownership, ACLs and binary xattrs."""
    stock = output / "stock"
    (stock / "usr/share").mkdir(parents=True)
    (stock / "boot/EFI").mkdir(parents=True)
    (stock / "opt").mkdir()
    program = stock / "usr/share/program"
    program.write_bytes(bytes(range(256)) * 192)
    program.chmod(0o751)
    os.chown(program, 123, 456)
    os.setxattr(program, "user.stock", b"binary\x00metadata\xff")
    run(["setfacl", "-m", "u:234:r--", str(program)])
    os.link(program, stock / "usr/share/program-link")
    (stock / "absolute-link").symlink_to("/usr//share/./program")
    (stock / "boot/EFI/boot.bin").write_bytes(b"complete boot" * 4096)
    share = output / "share"
    share.mkdir()
    (share / "defaults").write_bytes(b"complete SHARE")
    run(["setfacl", "-m", "u:234:r--", str(share / "defaults")])
    for name, root in (("stock", stock), ("share", share)):
        (output / (name + "-manifest.json")).write_text(
            json.dumps(Inventory(root).capture()),
            encoding="utf-8",
        )
        archive = output / ("stock-root.tar" if name == "stock" else "stock-share.tar")
        run(
            [
                "tar",
                "--format=posix",
                "--numeric-owner",
                "--acls",
                "--xattrs",
                "--xattrs-include=*",
                "--pax-option=delete=atime,delete=ctime",
                "-cpf",
                str(archive),
                "-C",
                str(root),
                ".",
            ],
        )
    layers = output / "layers"
    layers.mkdir()
    paths = stock_base_layers(
        stock_root=output / "stock-root.tar",
        seed=output / "stock-share.tar",
        output=layers,
        limit=80_000,
    )
    (output / "layers.json").write_text(
        json.dumps([path.relative_to(output).as_posix() for path in paths]),
        encoding="utf-8",
    )


def main() -> None:
    """Own one tiny local image and remove only its unique nonforce reference."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--docker")
    parser.add_argument("--builder", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--inside", action="store_true")
    args = Arguments()
    parser.parse_args(namespace=args)
    if args.builder is None or args.output is None:
        parser.error("--builder and --output are required")
    if args.inside:
        prepare(args.output)
        return
    root = (args.project_root or Path.cwd()).resolve()
    output = ProjectPaths(root).assert_local(args.output)
    output.mkdir(parents=True)
    docker = shlex.split(args.docker)
    owner = uuid.uuid4().hex
    fixture = root / "tests/integration/builder/stock/fixtures.py"
    command = [
        *docker,
        "run",
        "--rm",
        "--network=none",
        "--label",
        "io.gow.stock-fixture=" + owner,
        *project_mounts(root),
        "--mount",
        f"type=bind,src={output},dst=/work",
        "--mount",
        f"type=bind,src={fixture},dst=/fixture.py,readonly",
        "--env",
        "PYTHONPATH=/project/src",
        "--entrypoint",
        "/opt/batocera-gow/bin/python",
        args.builder,
    ]
    run(
        [
            *command,
            "/fixture.py",
            "--inside",
            "--builder",
            args.builder,
            "--output",
            "/work",
        ]
    )
    paths = json.loads((output / "layers.json").read_text(encoding="utf-8"))
    tag = "batocera-gow-stock-fixture:" + owner
    image = ImagePackager(
        docker=docker,
        root=root,
        env=isolated_environment(ProjectPaths(root)),
    ).load_layers(
        layers=[output / path for path in paths],
        tag=tag,
        labels={"io.gow.stock-fixture": owner},
        stock_base=True,
    )
    try:
        saved = output / "image-save.tar"
        with saved.open("xb") as stream:
            # Docker argv comes from explicit fixture configuration.
            subprocess.run(  # noqa: S603
                [*docker, "image", "save", image.image_id], stdout=stream, check=True
            )
        (output / "verification").mkdir()
        run(
            [
                *command,
                "-m",
                "batocera_gow.builder.inventory.cli",
                "verify-base",
                "--archive",
                "/work/image-save.tar",
                "--stock-root",
                "/work/stock-root.tar",
                "--stock-share",
                "/work/stock-share.tar",
                "--reference",
                "/work/stock-manifest.json",
                "--share-reference",
                "/work/share-manifest.json",
                "--output",
                "/work/verification",
                "--expected-image",
                image.image_id,
                "--expected-layers",
                json.dumps(image.layers),
            ]
        )
        proof = read_object(output / "verification/inventory-verification.json")
        if (
            proof.get("image") != image.image_id
            or proof.get("share_verified") is not True
        ):
            message = "real Docker stock base verification failed"
            raise ValueError(message)
        (output / "fixture-result.json").write_text(
            json.dumps(
                {
                    "image": image.image_id,
                    "layers": list(image.layers),
                    "verification": proof,
                    "fixture_owner": owner,
                    "physical_layer_bytes": [
                        (output / path).stat().st_size for path in paths
                    ],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        sys.stdout.write(
            "Actual Docker stock/boot/SHARE metadata verification passed\n"
        )
    finally:
        # Revalidate the uniquely owned fixture image before nonforce removal.
        inspected = json.loads(
            subprocess.check_output(  # noqa: S603
                [*docker, "image", "inspect", tag],
                text=True,
            )
        )
        if (
            len(inspected) != 1
            or inspected[0]["Id"] != image.image_id
            or inspected[0]["Config"]["Labels"].get("io.gow.stock-fixture") != owner
        ):
            message = "fixture image ownership changed; cleanup refused"
            raise ValueError(message)
        run([*docker, "image", "rm", tag])


if __name__ == "__main__":
    main()
