"""Tiny stock inputs at expensive build boundaries, with real image verification."""

import io
import json
import os
import shutil
import tarfile
from pathlib import Path

from batocera_gow.builder.assemble import require_space
from batocera_gow.builder.inventory import Inventory
from batocera_gow.host.build import Build, BuildSource


def normalized(member: tarfile.TarInfo) -> tarfile.TarInfo:
    """Keep repeated fixture builds byte-identical despite staging timestamps."""
    member.mtime = 0
    return member


class TinyBuild(Build):
    """Replace downloads/Nix/disk extraction with small owned verified inputs."""

    failure: str = ""

    def bridge(self) -> int:
        """Supply an empty additive closure, not an external Nix dependency."""
        with tarfile.open(self.output / "bridge.tar", "w"):
            pass
        (self.output / "bridge.env").write_text("export FIXTURE=1\n", encoding="utf-8")
        return 0

    def builder(self) -> tuple[str, str]:
        """Use the executable Docker model already selected by the fixture."""
        return "fixture-builder", "fixture-base"

    def assemble(self, image: Path, builder: str, closure_bytes: int) -> Path:
        """Supply a complete tiny stock archive and its actual inventory."""
        del builder, closure_bytes
        directory = self.output / "assembly-fixture"
        directory.mkdir()
        if self.failure == "capacity":
            require_space(directory, 2**100)
        root = directory / "root"
        root.mkdir()
        (root / "stock-program").write_bytes(image.read_bytes())
        os.utime(root / "stock-program", ns=(0, 0))
        os.utime(root, ns=(0, 0))
        (directory / "stock-manifest.json").write_text(
            json.dumps(Inventory(root).capture()), encoding="utf-8"
        )
        with tarfile.open(directory / "stock-root.tar", "w") as archive:
            archive.add(root, arcname=".")
        with tarfile.open(directory / "stock-share.tar", "w"):
            pass
        if self.failure == "assembly":
            message = "fixture assembly failed"
            raise RuntimeError(message)
        shutil.rmtree(root)
        return directory

    def package(
        self, assembly: Path, runtime: Path, builder: str, source: BuildSource
    ) -> Path:
        """Add runtime to tiny stock and emit a real metadata-preserving layer."""
        del builder
        directory = self.output / ("packaging-" + source.tag)
        directory.mkdir()
        layer = directory / "final-root.tar"
        with (
            tarfile.open(assembly / "stock-root.tar") as original,
            tarfile.open(layer, "w") as archive,
        ):
            for member in original:
                if self.failure == "stock-content" and member.name == "./stock-program":
                    archive.addfile(member, io.BytesIO(b"X" * member.size))
                else:
                    archive.addfile(member, original.extractfile(member))
            archive.add(runtime, arcname="opt/gow-full-x86", filter=normalized)
            seed = assembly / "stock-share.tar"
            seed_member = archive.gettarinfo(
                str(seed), arcname="opt/gow-full-x86/stock-share.tar"
            )
            if self.failure == "stock-share":
                archive.addfile(seed_member, io.BytesIO(b"X" * seed_member.size))
            else:
                with seed.open("rb") as stream:
                    archive.addfile(seed_member, stream)
            if self.failure == "different-image":
                extra = tarfile.TarInfo("opt/gow-full-x86/rebuild")
                extra.uid = os.getuid()
                extra.gid = os.getgid()
                archive.addfile(extra)
        (directory / "package-manifest.json").write_text(
            json.dumps({"verified_stock_paths": 2}), encoding="utf-8"
        )
        if self.failure == "packaging":
            message = "fixture packaging failed"
            raise RuntimeError(message)
        return directory
