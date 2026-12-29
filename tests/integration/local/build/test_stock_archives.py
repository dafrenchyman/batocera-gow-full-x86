"""Exercise stock assembly cleanup and metadata-preserving archive boundaries."""

import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder.inventory.saved import saved_image_layer
from batocera_gow.builder.stock.commands import assemble_in_builder
from batocera_gow.builder.stock.layers import extract_archive
from batocera_gow.host.build import toolchain
from batocera_gow.host.build.operation import Build
from tests.integration.local.build.executable_fixtures import FIXTURES


def test_assembly_process_failure_cleans_only_fresh_owned_products(
    build_project: Build,
) -> None:
    """Networkless builder failure triggers real cleanup, not unrelated deletion."""
    image = build_project.root / "cache/release.gz"
    image.parent.mkdir()
    image.write_bytes(b"compressed fixture")
    (build_project.assets / "release.json").write_text(
        json.dumps(
            {
                "compressed_md5": hashlib.md5(
                    image.read_bytes(), usedforsecurity=False
                ).hexdigest()
            }
        ),
        encoding="utf-8",
    )
    model = FIXTURES / "assembly_docker.py"
    build_project.docker = [sys.executable, str(model)]
    sentinel = build_project.output / "operator-save"
    sentinel.write_bytes(b"preserve")
    with pytest.raises(subprocess.CalledProcessError):
        toolchain.assemble(
            build=build_project, image=image, builder="fixture-builder", closure_bytes=0
        )
    assemblies = list(build_project.output.glob("assembly-*"))
    assert len(assemblies) == 1
    assert list(assemblies[0].iterdir()) == []
    assert sentinel.read_bytes() == b"preserve"
    assert not (build_project.output / "build-manifest.json").exists()


def test_assembly_refuses_bad_official_bytes_before_creating_output(
    build_project: Build,
) -> None:
    """Corrupt official input cannot start a builder or allocate assembly state."""
    image = build_project.root / "bad.gz"
    image.write_bytes(b"bad")
    (build_project.assets / "release.json").write_text(
        '{"compressed_md5":"not-the-checksum"}', encoding="utf-8"
    )
    output = build_project.output / "fresh"
    with pytest.raises(ValueError, match="checksum mismatch"):
        assemble_in_builder(
            image,
            output,
            "unused",
            1,
            project_root=build_project.root,
            docker=["must-not-execute"],
        )
    assert not output.exists()


def test_archive_extraction_preserves_links_and_modes(tmp_path: Path) -> None:
    """Validated real tar extraction retains executable, hardlink and symlink data."""
    source = tmp_path / "source"
    source.mkdir()
    executable = source / "program"
    executable.write_bytes(b"stock bytes")
    executable.chmod(0o751)
    (source / "alias").hardlink_to(executable)
    (source / "pointer").symlink_to("program")
    archive = tmp_path / "stock.tar"
    with tarfile.open(archive, "w") as stream:
        stream.add(source, arcname=".")
    destination = tmp_path / "root"
    destination.mkdir()
    extract_archive(archive, destination)
    assert (destination / "program").read_bytes() == b"stock bytes"
    assert (destination / "program").stat().st_mode & 0o777 == 0o751
    assert (destination / "alias").stat().st_ino == (
        destination / "program"
    ).stat().st_ino
    assert (destination / "pointer").readlink() == Path("program")


@pytest.mark.parametrize("layers", [[], ["one", "two"]])
def test_docker_save_rejects_nonflat_images_without_partial_layer(
    tmp_path: Path, layers: list[str]
) -> None:
    """No absent or multi-layer image can masquerade as verified flat stock."""
    archive = tmp_path / "save.tar"
    content = json.dumps([{"Layers": layers}]).encode()
    with tarfile.open(archive, "w") as stream:
        member = tarfile.TarInfo("manifest.json")
        member.size = len(content)
        stream.addfile(member, io.BytesIO(content))
    with pytest.raises(ValueError, match="one flattened filesystem layer"):
        saved_image_layer(archive, tmp_path)
    assert not (tmp_path / "filesystem-layer.tar").exists()


def test_docker_save_copies_untrusted_layer_bytes_without_unpacking(
    tmp_path: Path,
) -> None:
    """Reading a save archive does not extract nested paths or overwrite evidence."""
    archive = tmp_path / "save.tar"
    content = json.dumps([{"Layers": ["../../layer"]}]).encode()
    with tarfile.open(archive, "w") as stream:
        for name, data in (
            ("manifest.json", content),
            ("../../layer", b"unaltered layer\x00\xff"),
        ):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            stream.addfile(member, io.BytesIO(data))
    layer = saved_image_layer(archive, tmp_path)
    assert layer.read_bytes() == b"unaltered layer\x00\xff"
    with pytest.raises(FileExistsError):
        saved_image_layer(archive, tmp_path)
    assert layer.read_bytes() == b"unaltered layer\x00\xff"
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "filesystem-layer.tar",
        "save.tar",
    ]
