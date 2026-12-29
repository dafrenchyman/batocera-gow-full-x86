"""Real archive inputs and independently owned additive package artifacts."""

import io
import os
import tarfile
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.builder.additions import packaging
from batocera_gow.builder.stock import layers, process


def create_tar(source: Path, destination: Path) -> None:
    """Archive real metadata with the same host tar features used by packaging."""
    process.run(
        [
            "tar",
            "--create",
            "--file",
            destination,
            "--directory",
            source,
            "--format=posix",
            "--numeric-owner",
            "--acls",
            "--xattrs",
            "--xattrs-include=*",
            "--pax-option=delete=atime,delete=ctime",
            ".",
        ]
    )


def write_members(path: Path, members: list[tuple[str, bytes]]) -> None:
    """Write explicit archive bytes without extracting any member."""
    with tarfile.open(path, "w") as archive:
        for name, data in members:
            member = tarfile.TarInfo(name)
            member.uid, member.gid = os.getuid(), os.getgid()
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))


@dataclass(frozen=True)
class PackageCase:
    """Keep independently owned package artifacts together for each case."""

    project: Path
    source: Path
    stock: Path
    reference: Path
    bridge: Path
    runtime: Path
    seed: Path
    output: Path

    def package(self) -> dict[str, object]:
        """Invoke the installed packaging operation with all explicit inputs."""
        return packaging.package_additions(
            runtime=self.runtime,
            bridge=self.bridge,
            base_share_layer=self.project / "base-share.tar",
            output=self.output,
        )

    def restore(self, destination: Path) -> None:
        """Consume retained stock followed by the actual ordered additions."""
        layers.extract_archive(self.stock, destination)
        layers.extract_archive(self.project / "base-share.tar", destination)
        for name in ("dependency.tar", "compiled.tar", "project.tar"):
            layers.extract_archive(self.output / name, destination)


@dataclass(frozen=True)
class AvailableStorage:
    """Expose only the storage observation used at the allocation boundary."""

    total: int = 1024
    used: int = 1023
    free: int = 1
