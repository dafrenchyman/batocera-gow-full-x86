"""Exercise safe scans, archive headers and isolated fresh assembly attempts."""

import hashlib
import json
import os
import struct
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder import assemble


def test_scan_never_follows_absolute_stock_symlinks(tmp_path: Path) -> None:
    """A root symlink is inventoried without scanning the host filesystem."""
    (tmp_path / "root-link").symlink_to("/")
    assert assemble.walk_types(tmp_path) == {"root-link": False}


def test_squashfs_superblock_size_is_validated(tmp_path: Path) -> None:
    """The declared used length must fit inside the real SquashFS image."""
    path = tmp_path / "layer"
    data = bytearray(128)
    data[:4] = b"hsqs"
    struct.pack_into("<I", data, 4, 7)
    struct.pack_into("<H", data, 28, 4)
    struct.pack_into("<Q", data, 40, 100)
    path.write_bytes(data)
    assert assemble.squashfs_superblock(path) == {"bytes_used": 100, "inode_count": 7}
    struct.pack_into("<Q", data, 40, 1000)
    path.write_bytes(data)
    with pytest.raises(ValueError, match="invalid SquashFS superblock"):
        assemble.squashfs_superblock(path)


@pytest.fixture
def declared_project(tmp_path: Path) -> Path:
    """Provide all declared inputs in an independent checkout-like directory."""
    root = tmp_path / "project"
    for name in ("src/batocera_gow/builder", "build-assets/runtime", "tests/assets"):
        (root / name).mkdir(parents=True)
    for name in (
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        ".dockerignore",
        "LICENSE",
        "src/batocera_gow/builder/assemble.py",
        "build-assets/runtime/alsa.conf",
        "tests/assets/cases.json",
    ):
        (root / name).write_text("fixture input\n", encoding="utf-8")
    return root


def _write_assembly_evidence(output: Path, image: Path, project: Path) -> None:
    """Publish tiny complete archive products at the external builder seam."""
    del project
    manifest: dict[str, object] = {"schema": 2, "closure_bytes": 17}
    for name in ("stock-root.tar", "stock-share.tar"):
        with tarfile.open(output / name, "w") as archive:
            archive.add(image, arcname="fixture-stock")
    for name in ("stock-manifest.json", "share-manifest.json"):
        (output / name).write_text("{}", encoding="utf-8")
    (output / "assembly-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )


@pytest.fixture
def historical_assembly(declared_project: Path) -> tuple[Path, Path, list[str]]:
    """Provide official-input verification and an independently executed builder."""
    image = declared_project / "release.gz"
    image.write_bytes(b"verified fixture compressed image")
    (declared_project / "build-assets/release.json").write_text(
        json.dumps(
            {
                "compressed_md5": hashlib.md5(
                    image.read_bytes(), usedforsecurity=False
                ).hexdigest()
            }
        ),
        encoding="utf-8",
    )
    output = declared_project / "output/assembly-historical"
    output.mkdir(parents=True)
    _write_assembly_evidence(output, image, declared_project)
    docker = [
        sys.executable,
        str(Path(__file__).resolve()),
        str(declared_project),
        str(image),
    ]
    return image, output, docker


@pytest.mark.parametrize(
    "retired",
    [
        ("stock-root.tar",),
        ("stock-share.tar",),
        ("stock-root.tar", "stock-share.tar"),
    ],
)
def test_retired_assembly_reconstructs_in_fresh_sibling_without_mutating_history(
    historical_assembly: tuple[Path, Path, list[str]],
    declared_project: Path,
    retired: tuple[str, ...],
) -> None:
    """Retired archives are not caches, and rebuilding preserves compact history."""
    image, output, docker = historical_assembly
    assert (output / "stock-root.tar").is_file()
    assert (output / "stock-share.tar").is_file()
    for name in retired:
        (output / name).unlink()
    (output / "operator-sentinel").write_bytes(b"retain unknown data")
    (output / "operator-link").symlink_to(image)
    before = {
        path.name: path.read_bytes()
        for path in output.iterdir()
        if not path.is_symlink()
    }
    assert all(not (output / name).exists() for name in retired)
    actual = output.with_name(output.name + "-fresh")
    result = assemble.assemble_in_builder(
        image,
        actual,
        "fixture-builder",
        17,
        project_root=declared_project,
        docker=docker,
    )
    assert actual != output
    assert actual.parent == output.parent
    assert actual.name.startswith(output.name + "-")
    assert (actual / "stock-root.tar").is_file()
    assert (actual / "stock-share.tar").is_file()
    assert result["builder"] == "fixture-builder"
    with pytest.raises(ValueError, match="fresh empty directory"):
        assemble.assemble_in_builder(
            image,
            actual,
            "fixture-builder",
            17,
            project_root=declared_project,
            docker=["must-not-execute"],
        )
    assert {
        path.name: path.read_bytes()
        for path in output.iterdir()
        if not path.is_symlink()
    } == before
    assert (output / "operator-link").readlink() == image
    assert all(not (output / name).exists() for name in retired)
    assert len(list(output.parent.iterdir())) == 2


def test_retired_assembly_is_not_reused_as_a_cache(
    historical_assembly: tuple[Path, Path, list[str]], declared_project: Path
) -> None:
    """Calling an old generation directly still refuses incomplete cache reuse."""
    image, output, docker = historical_assembly
    (output / "stock-root.tar").unlink()
    with pytest.raises(ValueError, match="fresh empty directory"):
        assemble.assemble_in_builder(
            image,
            output,
            "fixture-builder",
            17,
            project_root=declared_project,
            docker=docker,
        )
    assert list(output.parent.iterdir()) == [output]


@pytest.mark.parametrize("retire_share", [False, True])
def test_present_corrupt_archive_never_reconstructs(
    historical_assembly: tuple[Path, Path, list[str]],
    declared_project: Path,
    *,
    retire_share: bool,
) -> None:
    """Present corrupt archives refuse reuse without invoking a replacement build."""
    image, output, docker = historical_assembly
    (output / "stock-root.tar").write_bytes(b"corrupt present archive")
    if retire_share:
        (output / "stock-share.tar").unlink()
    with pytest.raises(ValueError, match="fresh empty directory"):
        assemble.assemble_in_builder(
            image,
            output,
            "fixture-builder",
            17,
            project_root=declared_project,
            docker=docker,
        )
    assert list(output.parent.iterdir()) == [output]
    assert (output / "stock-root.tar").read_bytes() == b"corrupt present archive"


def test_retired_reconstruction_refuses_changed_official_input_before_allocation(
    historical_assembly: tuple[Path, Path, list[str]], declared_project: Path
) -> None:
    """Historical evidence cannot bypass the original compressed-image checksum."""
    image, output, docker = historical_assembly
    (output / "stock-root.tar").unlink()
    before = (output / "assembly-manifest.json").read_bytes()
    image.write_bytes(b"changed official input")
    with pytest.raises(ValueError, match="checksum mismatch"):
        assemble.assemble_in_builder(
            image,
            output.with_name(output.name + "-fresh"),
            "fixture-builder",
            17,
            project_root=declared_project,
            docker=docker,
        )
    assert list(output.parent.iterdir()) == [output]
    assert (output / "assembly-manifest.json").read_bytes() == before
    assert not (output / "stock-root.tar").exists()


def test_failed_assembly_cleanup_retains_unknown_and_successful_output(
    tmp_path: Path,
) -> None:
    """Cleanup validates the whole directory before deleting any product."""
    (tmp_path / "release.img").write_bytes(b"disposable")
    success = tmp_path / "assembly-manifest.json"
    success.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="unrecognized"):
        assemble.clean_failed_assembly(tmp_path)
    assert (tmp_path / "release.img").read_bytes() == b"disposable"
    success.unlink()
    (tmp_path / "operator-data").write_bytes(b"retain")
    with pytest.raises(ValueError, match="unrecognized"):
        assemble.clean_failed_assembly(tmp_path)
    assert (tmp_path / "release.img").exists()


def test_failed_assembly_cleanup_never_follows_symlinks(tmp_path: Path) -> None:
    """Generated symlink names are removed without touching foreign targets."""
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (foreign / "content").write_bytes(b"protected")
    output = tmp_path / "failed"
    output.mkdir()
    (output / "root").symlink_to(foreign, target_is_directory=True)
    (output / "tmp").mkdir()
    (output / "tmp/partial").write_bytes(b"discard")
    assemble.clean_failed_assembly(output)
    assert list(output.iterdir()) == []
    assert (foreign / "content").read_bytes() == b"protected"
    root_link = tmp_path / "root-link"
    root_link.symlink_to(output, target_is_directory=True)
    with pytest.raises(ValueError, match="real owned directory"):
        assemble.clean_failed_assembly(root_link)


def test_packaging_refuses_previous_output_without_touching_it(
    declared_project: Path,
) -> None:
    """A completed or partial prior attempt never authorizes package-cache reuse."""
    inputs = declared_project / "output/inputs"
    inputs.mkdir(parents=True)
    output = declared_project / "output/package"
    output.mkdir()
    archive = output / "final-root.tar"
    archive.write_bytes(b"previous successful layer")
    argv = ["--builder", "unused-builder", "--output", str(output)]
    for name in ("stock-root", "reference", "bridge", "runtime", "seed"):
        path = inputs / name
        path.write_bytes(b"input")
        argv.extend(["--" + name, str(path)])
    with pytest.raises(ValueError, match="packaging output must be fresh"):
        assemble.package_command(
            argv, project_root=declared_project, docker=["must-not-execute"]
        )
    assert archive.read_bytes() == b"previous successful layer"


def _retire_product(output: Path, name: str) -> subprocess.CompletedProcess[str]:
    """Run the installed retirement CLI with explicit shell-free argument data."""
    # The current interpreter and fixed module are trusted; names and paths
    # remain separate argv data, including the deliberately unsafe test names.
    return subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "batocera_gow.builder.assemble",
            "retire",
            "--inside",
            "--output",
            str(output),
            "--name",
            name,
        ],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("name", ["stock-root.tar", "root"])
def test_retire_cli_removes_only_requested_generated_payload(
    tmp_path: Path, name: str
) -> None:
    """A named payload can be retired while compact and operator evidence stays."""
    output = tmp_path / "generation"
    output.mkdir()
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (foreign / "content").write_bytes(b"protected")
    payload = output / name
    if name == "root":
        payload.mkdir()
        (payload / "stock").write_bytes(b"stock bytes")
        (payload / "foreign-link").symlink_to(foreign, target_is_directory=True)
    else:
        payload.write_bytes(b"archive bytes")
    for sibling in ("assembly-manifest.json", "operator-sentinel", "stock-share.tar"):
        (output / sibling).write_bytes(b"preserved")
    result = _retire_product(output, name)
    assert result.returncode == 0, result.stderr
    assert not payload.exists()
    remaining = {path.name: path.read_bytes() for path in output.iterdir()}
    assert remaining == {
        "assembly-manifest.json": b"preserved",
        "operator-sentinel": b"preserved",
        "stock-share.tar": b"preserved",
    }
    assert (foreign / "content").read_bytes() == b"protected"
    result = _retire_product(output, name)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "name", ["operator-sentinel", "../stock-root.tar", "root/../stock-root.tar"]
)
def test_retire_cli_refuses_unknown_or_nondirect_payloads(
    tmp_path: Path, name: str
) -> None:
    """Unknown and traversal names never authorize even a generated basename."""
    output = tmp_path / "generation"
    output.mkdir()
    for payload in ("operator-sentinel", "stock-root.tar"):
        (output / payload).write_bytes(b"protected")
    result = _retire_product(output, name)
    assert result.returncode != 0
    assert "unrecognized payload" in result.stderr
    assert all(path.read_bytes() == b"protected" for path in output.iterdir())


@pytest.mark.parametrize("symlink_root", [False, True])
def test_retire_cli_refuses_symlink_roots_and_payloads(
    tmp_path: Path, *, symlink_root: bool
) -> None:
    """A recognized name cannot authorize deletion through a foreign symlink."""
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (foreign / "stock-root.tar").write_bytes(b"protected")
    output = tmp_path / "generation"
    if symlink_root:
        output.symlink_to(foreign, target_is_directory=True)
    else:
        output.mkdir()
        (output / "stock-root.tar").symlink_to(foreign / "stock-root.tar")
    result = _retire_product(output, "stock-root.tar")
    assert result.returncode != 0
    assert (foreign / "stock-root.tar").read_bytes() == b"protected"
    assert (output if symlink_root else output / "stock-root.tar").is_symlink()


def test_retire_cli_refuses_nonregular_payload(tmp_path: Path) -> None:
    """A recognized filename does not authorize removing a special device."""
    output = tmp_path / "generation"
    output.mkdir()
    payload = output / "stock-root.tar"
    os.mkfifo(payload)
    result = _retire_product(output, payload.name)
    assert result.returncode != 0
    assert "nonregular payload" in result.stderr
    assert payload.exists()


def test_installed_builder_command_runs_outside_checkout(tmp_path: Path) -> None:
    """Installed command discovery requires neither source ancestry nor SSH."""
    completed = subprocess.run(
        [sys.executable, "-I", "-m", "batocera_gow.builder.assemble", "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--project-root" in completed.stdout
    assert "--image" in completed.stdout


if __name__ == "__main__":
    # Run this maintained fixture as the injected Docker executable.
    arguments = sys.argv[3:]
    assert arguments[:4] == ["run", "--rm", "--network", "none"]
    work_mount = next(
        arg
        for arg in arguments
        if arg.startswith("type=bind,src=") and arg.endswith(",dst=/work")
    )
    work = Path(work_mount.removeprefix("type=bind,src=").removesuffix(",dst=/work"))
    assert not any(work.iterdir())
    _write_assembly_evidence(work, Path(sys.argv[2]), Path(sys.argv[1]))
