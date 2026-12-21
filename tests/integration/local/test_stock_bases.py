"""Stock bases preserve metadata across bounded physical layers and exact reuse."""

import hashlib
import http.server
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import threading
import urllib.error
from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from batocera_gow.builder.assemble import extract_archive, run, stock_base_layers
from batocera_gow.builder.inventory import (
    Inventory,
    integer,
    verify_base_archive,
    verify_base_command,
)
from batocera_gow.host import build as build_module
from batocera_gow.host.build import Build, BuildError
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.image import ImagePackager
from batocera_gow.host.native_remote import (
    NativeError,
    admit_storage,
    storage_observation,
)
from tests.integration.builder import stock_base_fixtures
from tests.integration.local.build_executable_fixtures import FIXTURES


@pytest.fixture
def stock_archives(tmp_path: Path) -> Path:
    """Create actual ACL/xattr/hardlink/symlink stock and complete SHARE archives."""
    stock = tmp_path / "stock"
    (stock / "usr/share").mkdir(parents=True)
    (stock / "boot/EFI").mkdir(parents=True)
    (stock / "opt").mkdir()
    program = stock / "usr/share/program"
    program.write_bytes(bytes(range(256)) * 192)
    program.chmod(0o751)
    os.link(program, stock / "usr/share/program-link")
    (stock / "absolute-link").symlink_to("/usr//share/./program")
    # GNU tar defers traversal-bearing symlinks until ordinary members settle.
    (stock / "usr/share/relative-link").symlink_to("../share/program")
    (stock / "boot/EFI/boot.bin").write_bytes(b"official boot" * 4096)
    os.setxattr(program, "user.stock", b"binary\x00metadata\xff")
    run(["setfacl", "-m", "u:234:r--", str(program)])
    share = tmp_path / "share"
    share.mkdir()
    (share / "defaults").write_bytes(b"complete seed")
    os.setxattr(share / "defaults", "user.seed", b"seed-metadata")
    for name, root in (("stock", stock), ("share", share)):
        (tmp_path / (name + "-manifest.json")).write_text(
            json.dumps(Inventory(root).capture()), encoding="utf-8"
        )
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
                str(
                    tmp_path
                    / ("stock-" + ("root" if name == "stock" else "share") + ".tar")
                ),
                "-C",
                str(root),
                ".",
            ],
        )
    return tmp_path


def test_stock_layers_preserve_complete_bytes_and_metadata(
    stock_archives: Path,
) -> None:
    """Splitting stock does not flatten ACLs, links, boot files or parent metadata."""
    output = stock_archives / "layers"
    output.mkdir()
    layers = stock_base_layers(
        stock_root=stock_archives / "stock-root.tar",
        seed=stock_archives / "stock-share.tar",
        output=output,
        limit=80_000,
    )
    assert len(layers) >= 3
    assert all(layer.stat().st_size <= 80_000 for layer in layers)
    loaded = stock_archives / "unpacked"
    loaded.mkdir()
    # Hardlinks may refer to files in an earlier physical stock layer.
    for layer in layers:
        run(
            [
                "tar",
                "-xpf",
                str(layer),
                "-C",
                str(loaded),
                "--numeric-owner",
                "--same-permissions",
                "--acls",
                "--xattrs",
                "--xattrs-include=*",
                "--delay-directory-restore",
            ],
        )
    reference = Inventory(stock_archives / "stock").capture()
    Inventory.compare_archive(
        archive=stock_archives / "stock-root.tar",
        reference=reference,
        root=loaded,
    )
    assert (loaded / "usr/share/program").read_bytes() == bytes(range(256)) * 192
    assert (loaded / "usr/share/program").stat().st_ino == (
        loaded / "usr/share/program-link"
    ).stat().st_ino
    # Path.readlink normalizes separators and dot segments, losing stock text.
    assert os.readlink(loaded / "absolute-link") == "/usr//share/./program"  # noqa: PTH115
    assert (loaded / "opt/gow-full-x86/stock-share.tar").read_bytes() == (
        stock_archives / "stock-share.tar"
    ).read_bytes()


def test_exact_saved_base_verification_rejects_reordered_layers(
    stock_archives: Path,
) -> None:
    """Actual config/layer identities bind preservation, not a tag or count."""
    output = stock_archives / "layers"
    output.mkdir()
    layers = stock_base_layers(
        stock_root=stock_archives / "stock-root.tar",
        seed=stock_archives / "stock-share.tar",
        output=output,
        limit=80_000,
    )
    saved = stock_archives / "saved.tar"
    image = ImagePackager(
        docker=[sys.executable, str(FIXTURES / "image_loader.py"), str(saved)],
        root=stock_archives,
        env=dict(os.environ),
    ).load_layers(layers=layers, tag="fixture:stock", labels={}, stock_base=True)
    verification = stock_archives / "verification"
    verification.mkdir()
    result = verify_base_command(
        [
            "--archive",
            str(saved),
            "--stock-root",
            str(stock_archives / "stock-root.tar"),
            "--stock-share",
            str(stock_archives / "stock-share.tar"),
            "--reference",
            str(stock_archives / "stock-manifest.json"),
            "--share-reference",
            str(stock_archives / "share-manifest.json"),
            "--output",
            str(verification),
            "--expected-image",
            image.image_id,
            "--expected-layers",
            json.dumps(image.layers),
        ]
    )
    assert result["share_verified"] is True
    assert result["image"] == image.image_id
    assert result["layers"] == list(image.layers)
    refused = stock_archives / "refused"
    refused.mkdir()
    with pytest.raises(ValueError, match="ordered layer"):
        verify_base_archive(
            archive=saved,
            stock_root=stock_archives / "stock-root.tar",
            stock_share=stock_archives / "stock-share.tar",
            reference=stock_archives / "stock-manifest.json",
            share_reference=stock_archives / "share-manifest.json",
            output=refused,
            expected_image=image.image_id,
            expected_layers=tuple(reversed(image.layers)),
        )
    assert not (refused / "inventory-verification.json").exists()
    with tarfile.open(saved) as archive:
        manifest = archive.extractfile("manifest.json")
        assert manifest is not None
        config_name = json.load(manifest)[0]["Config"]
        config_file = archive.extractfile(config_name)
        assert config_file is not None
        config_bytes = config_file.read()
        config = json.loads(config_bytes)
    assert (verification / "image-config.json").read_bytes() == config_bytes
    assert not (refused / "image-config.json").exists()
    assert config["config"]["Entrypoint"] == []
    assert config["config"]["Cmd"] == []


def test_oversized_stock_member_refuses_without_discarding_stock(
    stock_archives: Path,
) -> None:
    """A physical-layer cap cannot be met by truncating an indivisible stock file."""
    output = stock_archives / "too-small"
    output.mkdir()
    with pytest.raises(ValueError, match="physical layer"):
        stock_base_layers(
            stock_root=stock_archives / "stock-root.tar",
            seed=stock_archives / "stock-share.tar",
            output=output,
            limit=16_384,
        )
    assert not list(output.iterdir())
    root = stock_archives / "still-readable"
    root.mkdir()
    extract_archive(stock_archives / "stock-root.tar", root)
    assert (root / "boot/EFI/boot.bin").read_bytes() == b"official boot" * 4096


def test_saved_base_rejects_changed_stock_bytes_even_with_matching_oci(
    stock_archives: Path,
) -> None:
    """An internally valid image still fails if its stock payload was changed."""
    output = stock_archives / "changed-layers"
    output.mkdir()
    layers = stock_base_layers(
        stock_root=stock_archives / "stock-root.tar",
        seed=stock_archives / "stock-share.tar",
        output=output,
        limit=80_000,
    )
    changed = False
    for layer in layers:
        with tarfile.open(layer) as archive:
            for member in archive:
                if member.isfile() and Path(member.name).name in (
                    "program",
                    "program-link",
                ):
                    with layer.open("r+b") as stream:
                        stream.seek(member.offset_data)
                        stream.write(b"X")
                    changed = True
    assert changed, "fixture must alter the real hardlink group's payload"
    saved = stock_archives / "changed-image.tar"
    loaded = ImagePackager(
        docker=[sys.executable, str(FIXTURES / "image_loader.py"), str(saved)],
        root=stock_archives,
        env=dict(os.environ),
    ).load_layers(layers=layers, tag="fixture:changed", labels={}, stock_base=True)
    verification = stock_archives / "changed-verification"
    verification.mkdir()
    with pytest.raises(ValueError, match="changed stock content"):
        verify_base_archive(
            archive=saved,
            stock_root=stock_archives / "stock-root.tar",
            stock_share=stock_archives / "stock-share.tar",
            reference=stock_archives / "stock-manifest.json",
            share_reference=stock_archives / "share-manifest.json",
            output=verification,
            expected_image=loaded.image_id,
            expected_layers=loaded.layers,
        )
    assert not (verification / "inventory-verification.json").exists()


@pytest.mark.parametrize("changed", [None, "input", "format", "layers", "role"])
def test_verified_base_reuse_binds_official_input_format_and_actual_image(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    changed: str | None,
) -> None:
    """Unchanged proof reuses without extraction; changed assembly/input cannot."""
    (tmp_path / ".git").mkdir()
    build = Build(
        paths=ProjectPaths(tmp_path),
        docker=["unavailable-docker"],
        environment={},
        working_tree=True,
    )
    directory = tmp_path / "output/gow-full-x86/stock-bases/batocera-v43.1-generic"
    directory.mkdir(parents=True)
    proof = directory / "inventory-verification.json"
    image = "sha256:" + "a" * 64
    layers = ["sha256:" + "b" * 64, "sha256:" + "c" * 64]
    release: dict[str, object] = {
        "compressed_md5": "official-md5",
        "compressed_sha256": "official-sha256",
    }
    record: dict[str, object] = {
        "schema": 1,
        "role": "stock-base",
        "assembly_format": 2,
        "inventory_schema": 2,
        "selection": build.selection.record(),
        "input_md5": "official-md5",
        "input_sha256": "official-sha256",
        "image_id": image,
        "layers": layers,
        "verification": proof.relative_to(tmp_path).as_posix(),
    }
    proof.write_text(
        json.dumps(
            {
                "image": image,
                "layers": layers,
                "share_verified": True,
            }
        ),
        encoding="utf-8",
    )
    selected = directory / "base-selection.json"
    if changed == "input":
        release["compressed_sha256"] = "new-official-input"
    if changed == "format":
        record["assembly_format"] = 1
    selected.write_text(json.dumps(record), encoding="utf-8")
    inspected = [
        {
            "Id": image,
            "RootFS": {
                "Layers": list(reversed(layers)) if changed == "layers" else layers
            },
            "Config": {
                "Labels": {
                    "io.gow.full-x86.role": "application"
                    if changed == "role"
                    else "stock-base",
                    "io.gow.full-x86.base-format": "2",
                    "io.gow.full-x86.input.sha256": "official-sha256",
                }
            },
        }
    ]

    def inspect(arguments: object, *, capture: bool = False) -> str:
        del arguments
        assert capture
        return json.dumps(inspected)

    monkeypatch.setattr(build, "run", inspect)
    if changed in ("layers", "role"):
        with pytest.raises(BuildError, match="exact verified configuration/layers"):
            build.verified_stock_base(release)
    elif changed in ("input", "format"):
        assert build.verified_stock_base(release) is None
    else:
        assert build.verified_stock_base(release) == record


class TinyStockBuild(Build):
    """Replace only official disk extraction at its expensive external boundary."""

    def __init__(
        self,
        *,
        archives: Path,
        paths: ProjectPaths,
        docker: list[str],
        environment: Mapping[str, str],
        input_image: Path,
    ) -> None:
        """Own fixture inputs and count actual assembly attempts per build."""
        super().__init__(
            paths=paths,
            docker=docker,
            environment=environment,
            working_tree=True,
            input_image=input_image,
        )
        self.archives: Path = archives
        self.assemblies: int = 0

    def assemble(self, image: Path, builder: str, closure_bytes: int) -> Path:
        """Supply actual metadata-rich archives for normal load/save verification."""
        del image, builder, closure_bytes
        self.assemblies += 1
        directory = self.output / "assembly-fixture"
        directory.mkdir()
        for name in (
            "stock-root.tar",
            "stock-share.tar",
            "stock-manifest.json",
            "share-manifest.json",
        ):
            shutil.copyfile(self.archives / name, directory / name)
        stock = json.loads(
            (directory / "stock-manifest.json").read_text(encoding="utf-8")
        )
        (directory / "assembly-manifest.json").write_text(
            json.dumps({"stock_paths": len(stock["entries"])}),
            encoding="utf-8",
        )
        return directory


@pytest.fixture
def stock_build(
    stock_archives: Path,
) -> TinyStockBuild:
    """Use real files and processes, replacing only external daemon discovery."""
    root = stock_archives / "project"
    for name in (".git", "src", "build-assets", "tests/assets", "cache"):
        (root / name).mkdir(parents=True)
    for name in (
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        ".dockerignore",
        "LICENSE",
    ):
        (root / name).write_text("", encoding="utf-8")
    image = root / "cache/official-fixture.img.gz"
    image.write_bytes(b"tiny official input fixture")
    environment = {**os.environ, "BUILD_FIXTURE_STORE": str(root / "docker-store")}
    build = TinyStockBuild(
        archives=stock_archives,
        paths=ProjectPaths(root),
        docker=[sys.executable, str(FIXTURES / "normal_build_docker.py")],
        environment=environment,
        input_image=image,
    )
    release = {
        **build.selection.record(),
        "image_url": "https://example.invalid/official-fixture.img.gz",
        "compressed_md5": hashlib.md5(
            image.read_bytes(), usedforsecurity=False
        ).hexdigest(),
        "compressed_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
    }
    (root / "build-assets/release.json").write_text(
        json.dumps(release), encoding="utf-8"
    )
    build.output.mkdir(parents=True)
    application = build.output / "build-manifest.json"
    application.write_bytes(b"protected application selection")
    return build


@pytest.fixture
def local_base_storage(
    monkeypatch: pytest.MonkeyPatch,
) -> list[dict[str, object]]:
    """Observe a real filesystem while isolating the external Docker authority."""
    calls: list[dict[str, object]] = []

    def admission(
        *,
        command: object,
        state_root: Path,
        phases: dict[str, object],
        environment: object,
        cwd: Path,
    ) -> dict[str, object]:
        del command, environment, cwd
        observed = storage_observation(state_root)
        observations = {
            role: dict(observed)
            for role in ("state", "docker", "image_store", "docker_tmp")
        }
        calls.append({"observations": observations, "phases": phases})
        return {
            "observations": observations,
            "admission": admit_storage(observations, phases),
        }

    monkeypatch.setattr(build_module, "local_storage_admission", admission)
    return calls


def test_base_creation_and_reuse_keep_application_selection_untouched(
    stock_build: TinyStockBuild,
    local_base_storage: list[dict[str, object]],
) -> None:
    """Normal base orchestration verifies real saved bytes and reuses exact proof."""
    build = stock_build
    root = build.root
    image = root / "cache/official-fixture.img.gz"
    release = json.loads(
        (root / "build-assets/release.json").read_text(encoding="utf-8")
    )
    application = build.output / "build-manifest.json"
    builder = "sha256:" + "d" * 64
    first = build.stock_base(builder=builder)
    selected = (
        root
        / "output/gow-full-x86/stock-bases/batocera-v43.1-generic/base-selection.json"
    )
    before = selected.read_bytes()
    producer = json.loads(before)
    assert producer["source_kind"] == "worktree"
    assert producer["adapter_revision"] == "worktree"
    assert build.stock_base(builder=builder) == first
    assert build.assemblies == 1
    assert len(local_base_storage) == 3
    assert selected.read_bytes() == before
    assert application.read_bytes() == b"protected application selection"
    image.write_bytes(b"changed tiny official input fixture")
    release.update(
        compressed_md5=hashlib.md5(
            image.read_bytes(), usedforsecurity=False
        ).hexdigest(),
        compressed_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
    )
    (root / "build-assets/release.json").write_text(
        json.dumps(release), encoding="utf-8"
    )
    second = build.stock_base(builder=builder)
    assert second != first
    assert build.assemblies == 2
    assert len(local_base_storage) == 6
    assert application.read_bytes() == b"protected application selection"


@pytest.fixture
def retained_stock_assembly(stock_build: TinyStockBuild) -> Path:
    """Retain real archive references under the completed base-output contract."""
    build = stock_build
    generation = (
        build.output / "stock-bases" / build.selection.profile / ("build-" + "e" * 32)
    )
    generation.mkdir(parents=True)
    (generation / "image-selection.json").write_text(
        json.dumps(build.selection.record()), encoding="utf-8"
    )
    previous = build.output
    build.output = generation
    assert build.input_image is not None
    try:
        assembly = build.assemble(
            image=build.input_image, builder="fixture", closure_bytes=0
        )
    finally:
        build.output = previous
    assembly = assembly.rename(generation / ("assembly-" + "f" * 32))
    release = build.release_input()
    manifest = json.loads((assembly / "assembly-manifest.json").read_text())
    manifest.update(
        schema=2,
        input_md5=release["compressed_md5"],
        input_sha256=release["compressed_sha256"],
        upstream_revision=release.get("upstream_revision"),
        release=build.selection.release,
        cpu_variant=build.selection.cpu_variant,
        display_backend=build.selection.display_backend,
        squashfs={
            name: {"bytes_used": 1, "inode_count": 1, "estimated_expanded_bytes": 1}
            for name in ("batocera", "rufomaculata")
        },
    )
    (assembly / "assembly-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    return assembly


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "missing",
        "foreign",
        "partial",
        "unfinished",
        "selection",
        "input",
        "contract",
        "symlink",
        "inventory",
        "archive",
        "missing-reference",
    ],
)
def test_stock_base_cli_explicit_recovery_admits_only_complete_owned_same_input(
    stock_build: TinyStockBuild,
    retained_stock_assembly: Path,
    local_base_storage: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    fault: str | None,
) -> None:
    """Explicit recovery reuses extraction, never failed proof or an implicit path."""
    build = stock_build
    assembly = retained_stock_assembly
    original = (assembly / "stock-root.tar").read_bytes()
    manifest_path = assembly / "assembly-manifest.json"
    if fault == "missing":
        assembly = assembly / "missing"
    elif fault == "foreign":
        assembly = assembly.rename(build.root / "foreign-assembly")
    elif fault in ("partial", "missing-reference"):
        name = "assembly-manifest.json" if fault == "partial" else "stock-share.tar"
        (assembly / name).unlink()
    elif fault in ("unfinished", "archive"):
        name = "release.img" if fault == "unfinished" else "stock-share.tar"
        (assembly / name).write_bytes(b"interrupted generated product")
    elif fault == "selection":
        (assembly.parent / "image-selection.json").write_text("{}", encoding="utf-8")
    elif fault in ("input", "contract"):
        manifest = json.loads(manifest_path.read_text())
        manifest["input_sha256" if fault == "input" else "schema"] = (
            "different-input" if fault == "input" else 1
        )
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    elif fault == "symlink":
        link = assembly.with_name("assembly-" + "a" * 32)
        link.symlink_to(assembly, target_is_directory=True)
        assembly = link
    elif fault == "inventory":
        (assembly / "share-manifest.json").write_text(
            '{"schema":2,"entries":{}}', encoding="utf-8"
        )
    monkeypatch.setenv("DOCKER", shlex.join(build.docker))
    monkeypatch.setenv("BUILD_FIXTURE_STORE", build.env["BUILD_FIXTURE_STORE"])
    result = build_module.main(
        [
            "--project-root",
            str(build.root),
            "--stock-base",
            "--builder-image",
            "sha256:" + "d" * 64,
            "--input-image",
            str(build.input_image),
            "--stock-base-assembly",
            str(assembly),
        ]
    )
    selected = (
        build.output / "stock-bases" / build.selection.profile / "base-selection.json"
    )
    assert build.assemblies == 1
    assert (build.output / "build-manifest.json").read_bytes() == (
        b"protected application selection"
    )
    if fault is None:
        assert result == 0
        record = json.loads(selected.read_text())
        assert (
            record["assembly"]
            == (retained_stock_assembly / "assembly-manifest.json")
            .relative_to(build.root)
            .as_posix()
        )
        assert record["assembly_format"] == 2
        assert (build.root / record["verification"]).is_file()
        assert (retained_stock_assembly / "stock-root.tar").read_bytes() == original
        assert len(local_base_storage) == 3
    else:
        assert result == 1
        assert not selected.exists()
        assert not list((build.root / "docker-store").glob("*.tar"))
        assert not local_base_storage


@pytest.mark.parametrize("fault", ["quota", "inodes", "bytes", "missing-tmp"])
def test_base_storage_refusal_preserves_inputs_and_application_before_load(
    stock_build: TinyStockBuild,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Unknown actual storage cannot inherit a claimed temporary path's allowance."""
    build = stock_build
    image = build.root / "cache/official-fixture.img.gz"
    before = image.read_bytes()

    def admission(
        *,
        command: object,
        state_root: Path,
        phases: dict[str, object],
        environment: object,
        cwd: Path,
    ) -> dict[str, object]:
        del command, environment, cwd
        observed = storage_observation(state_root)
        observations = {
            role: dict(observed)
            for role in ("state", "docker", "image_store", "docker_tmp")
        }
        # The first discovery has no layer measurements yet. Apply growth
        # exhaustion at the later load boundary, and unknown policy immediately.
        if fault == "quota":
            observations["image_store"]["quota"] = "unknown"
        elif fault == "missing-tmp":
            observations["docker_tmp"] = storage_observation(
                state_root / "absent-daemon-tmp"
            )
        elif "load-save-verification" in phases:
            observations["docker_tmp"][
                "available_bytes" if fault == "bytes" else "available_inodes"
            ] = 0
        return {
            "observations": observations,
            "admission": admit_storage(observations, phases),
        }

    monkeypatch.setattr(build_module, "local_storage_admission", admission)
    with pytest.raises((NativeError, FileNotFoundError)):
        build.stock_base(builder="sha256:" + "d" * 64)
    assert image.read_bytes() == before
    assert (
        build.output / "build-manifest.json"
    ).read_bytes() == b"protected application selection"
    assert not list((build.root / "docker-store").glob("*.tar"))
    assert not (
        build.output / "stock-bases/batocera-v43.1-generic/base-selection.json"
    ).exists()
    assert build.assemblies == (0 if fault in ("quota", "missing-tmp") else 1)


def test_false_daemon_temporary_claim_is_rejected_by_installed_command(
    tmp_path: Path,
) -> None:
    """An unrelated writable filesystem is not an operator-selectable daemon tmp."""
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    marker = unrelated / "protected"
    marker.write_bytes(b"not daemon storage")
    # Only the installed build CLI and the disposable path reach this child.
    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "batocera_gow.host.build",
            "--stock-base",
            "--docker-tmp-directory",
            str(unrelated),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "unrecognized arguments: --docker-tmp-directory" in result.stderr
    assert marker.read_bytes() == b"not daemon storage"


def test_build_cli_defaults_use_each_invocations_current_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Importing the build CLI must not freeze its later default project root."""
    builds: list[Build] = []

    def execute(build: Build) -> str:
        builds.append(build)
        return "fixture:normal"

    monkeypatch.setattr(Build, "execute", execute)
    for name in ("first", "second"):
        root = tmp_path / name
        (root / ".git").mkdir(parents=True)
        monkeypatch.chdir(root)
        assert build_module.main([]) == 0
        built = builds[-1]
        assert built.root == root
        assert built.selection.profile == "batocera-v43.1-generic"
        assert built.working_tree is False
        assert built.input_image is None
        assert capsys.readouterr().out == (
            "Reused verified stock-base preservation proof. Built fixture:normal\n"
        )


def test_build_cli_explicit_base_settings_reach_real_build(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Explicit root, profile, input, environment and base builder win defaults."""
    root = tmp_path / "selected"
    (root / ".git").mkdir(parents=True)
    env_file = tmp_path / "build.env"
    env_file.write_text("DOCKER=fixture-docker --context isolated\n", encoding="utf-8")
    monkeypatch.delenv("DOCKER", raising=False)
    input_image = root / "cache/official.img.gz"
    builds: list[tuple[Build, str]] = []

    def stock_base(build: Build, *, builder: str, assembly: Path | None = None) -> str:
        assert assembly is None
        builds.append((build, builder))
        return "fixture:base"

    monkeypatch.setattr(Build, "stock_base", stock_base)
    assert (
        build_module.main(
            [
                "--project-root",
                str(root),
                "--env-file",
                str(env_file),
                "--profile",
                "batocera-v44-v3",
                "--input-image",
                str(input_image),
                "--stock-base",
                "--builder-image",
                "fixture:builder",
                "--working-tree",
            ]
        )
        == 0
    )
    built, builder = builds[0]
    assert built.root == root
    assert built.selection.profile == "batocera-v44-v3"
    assert built.input_image == input_image
    assert built.working_tree is True
    assert built.docker == ["fixture-docker", "--context", "isolated"]
    assert builder == "fixture:builder"
    assert (
        capsys.readouterr().out == "Verified stock base selected. Built fixture:base\n"
    )


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--stock-base"], "--stock-base requires --builder-image"),
        (
            ["--input-image", "cache/input.img.gz"],
            "--input-image requires --stock-base",
        ),
        (
            ["--stock-base-assembly", "retained"],
            "--stock-base-assembly requires --stock-base",
        ),
    ],
)
def test_build_cli_rejects_unpaired_base_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    message: str,
) -> None:
    """Namespace defaults cannot turn a missing companion flag into permission."""
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        build_module.main(arguments)
    assert error.value.code == 2
    assert message in capsys.readouterr().err


@pytest.mark.parametrize(
    "missing",
    [
        "archive",
        "stock-root",
        "stock-share",
        "reference",
        "share-reference",
        "output",
        "expected-image",
        "expected-layers",
    ],
)
def test_verify_base_cli_requires_every_path_and_identity(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], missing: str
) -> None:
    """None before parsing must not weaken argparse's required flag rejection."""
    values = {
        "archive": str(tmp_path / "saved.tar"),
        "stock-root": str(tmp_path / "stock.tar"),
        "stock-share": str(tmp_path / "share.tar"),
        "reference": str(tmp_path / "stock.json"),
        "share-reference": str(tmp_path / "share.json"),
        "output": str(tmp_path / "verification"),
        "expected-image": "sha256:" + "a" * 64,
        "expected-layers": json.dumps(["sha256:" + "b" * 64]),
    }
    arguments = [
        argument
        for name, value in values.items()
        if name != missing
        for argument in ("--" + name, value)
    ]
    with pytest.raises(SystemExit) as error:
        verify_base_command(arguments)
    assert error.value.code == 2
    assert "--" + missing in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("missing", ["builder", "output"])
@pytest.mark.parametrize("inside", [False, True])
def test_stock_fixture_cli_requires_builder_and_output_before_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    missing: str,
    *,
    inside: bool,
) -> None:
    """Even the inside route rejects omitted required inputs without allocation."""
    arguments = ["stock-base-fixture"]
    if missing != "builder":
        arguments.extend(("--builder", "fixture:builder"))
    if missing != "output":
        arguments.extend(("--output", str(tmp_path / "fixture")))
    if inside:
        arguments.append("--inside")
    monkeypatch.setattr(sys, "argv", arguments)
    with pytest.raises(SystemExit) as error:
        stock_base_fixtures.main()
    assert error.value.code == 2
    assert "--" + missing in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("explicit", [False, True])
def test_stock_fixture_cli_resolves_current_root_and_docker_at_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, explicit: bool
) -> None:
    """Fixture setup uses the selected root and actual default or explicit argv."""

    def refuse_docker(arguments: list[str]) -> None:
        raise subprocess.CalledProcessError(returncode=7, cmd=arguments)

    monkeypatch.setattr(stock_base_fixtures, "run", refuse_docker)
    for name in ("first", "second"):
        root = tmp_path / name
        (root / ".git").mkdir(parents=True)
        for directory in ("src", "build-assets", "tests/assets"):
            (root / directory).mkdir(parents=True)
        for filename in (
            "pyproject.toml",
            "uv.lock",
            ".python-version",
            ".dockerignore",
            "LICENSE",
        ):
            (root / filename).write_text("fixture\n", encoding="utf-8")
        monkeypatch.chdir(tmp_path if explicit else root)
        arguments = [
            "stock-base-fixture",
            "--builder",
            "fixture:builder",
            "--output",
            "fixture",
        ]
        if explicit:
            arguments.extend(
                (
                    "--project-root",
                    str(root),
                    "--docker",
                    "custom-docker --context test",
                )
            )
        monkeypatch.setattr(sys, "argv", arguments)
        with pytest.raises(subprocess.CalledProcessError) as error:
            stock_base_fixtures.main()
        command = error.value.cmd
        assert command[:3] == (
            ["custom-docker", "--context", "test"]
            if explicit
            else ["sudo", "-n", "docker"]
        )
        assert command[-6:] == [
            "/fixture.py",
            "--inside",
            "--builder",
            "fixture:builder",
            "--output",
            "/work",
        ]
        assert f"type=bind,src={root / 'fixture'},dst=/work" in command
        assert (root / "fixture").is_dir()


def test_stock_fixture_inside_route_prepares_only_its_explicit_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inside preparation needs neither a checkout nor Docker host setup."""
    output = tmp_path / "inside"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "stock-base-fixture",
            "--inside",
            "--builder",
            "fixture",
            "--output",
            str(output),
        ],
    )
    monkeypatch.setattr(stock_base_fixtures, "prepare", Path.mkdir)
    stock_base_fixtures.main()
    assert output.is_dir()
    assert list(tmp_path.iterdir()) == [output]


@pytest.mark.parametrize("shared", [True, False])
def test_base_phase_admission_groups_observed_storage_and_preserves_each_floor(
    stock_build: TinyStockBuild,
    monkeypatch: pytest.MonkeyPatch,
    *,
    shared: bool,
) -> None:
    """Aliases share one reserve, while a separate image store keeps its floor."""
    build = stock_build
    counts: list[int] = []

    def admission(
        *,
        command: object,
        state_root: Path,
        phases: dict[str, object],
        environment: object,
        cwd: Path,
    ) -> dict[str, object]:
        del command, environment, cwd
        observed = storage_observation(state_root)
        observations = {
            role: dict(observed)
            for role in ("state", "docker", "image_store", "docker_tmp")
        }
        if not shared:
            observations["image_store"]["device"] = int(str(observed["device"])) + 1
        admitted = admit_storage(observations, phases)
        if "load-save-verification" in admitted:
            phase = admitted["load-save-verification"]
            assert isinstance(phase, dict)
            counts.append(integer(phase["filesystems"]))
            if len(counts) == 1:
                # Existing per-consumer floors are independent serial checks.
                assert {
                    "minimum-state",
                    "minimum-docker",
                    "minimum-image_store",
                    "minimum-docker_tmp",
                } <= phases.keys()
                assert len(admitted) == 5
        return {"observations": observations, "admission": admitted}

    monkeypatch.setattr(build_module, "local_storage_admission", admission)
    built = build.stock_base(builder="sha256:" + "d" * 64)
    assert built.startswith("sha256:")
    assert counts == [1 if shared else 2, 1 if shared else 2]


class StockInputServer(http.server.BaseHTTPRequestHandler):
    """Serve tiny declared and deliberately misdeclared official-input responses."""

    payload: bytes = b"tiny complete official input"
    announced: int | None = len(payload)
    reads: int = 0
    final_requests: int = 0
    head_redirect: str | None = None
    get_redirect: str | None = None

    def do_HEAD(self) -> None:
        """Declare a finite bound without providing the input payload."""
        if self._redirect(self.head_redirect):
            return
        self.send_response(200)
        if self.announced is not None:
            self.send_header("Content-Length", str(self.announced))
        self.end_headers()

    def do_GET(self) -> None:
        """Exercise the consuming byte ceiling independently from HEAD metadata."""
        type(self).reads += 1
        if self._redirect(self.get_redirect):
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        self.end_headers()
        self.wfile.write(self.payload)

    def _redirect(self, destination: str | None) -> bool:
        if self.path == "/final.img.gz":
            type(self).final_requests += 1
            return False
        if destination is None:
            return False
        self.send_response(302)
        self.send_header("Location", destination)
        self.end_headers()
        return True

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - Match the stdlib override signature.
        """Keep synthetic server diagnostics out of the test output."""
        del format, args


@pytest.fixture
def stock_input_server() -> Iterator[tuple[str, type[StockInputServer]]]:
    """Own a loopback-only HTTP response process boundary and settle its thread."""

    class Response(StockInputServer):
        reads: int = 0

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Response)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/official.img.gz", Response
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        assert not thread.is_alive()


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "unknown-length",
        "overflow",
        "short",
        "quota",
        "inodes",
        "bytes",
        "prior-partial",
    ],
)
def test_base_download_admits_actual_cache_and_enforces_compressed_write_ceiling(
    stock_build: TinyStockBuild,
    stock_input_server: tuple[str, type[StockInputServer]],
    monkeypatch: pytest.MonkeyPatch,
    fault: str | None,
) -> None:
    """HEAD metadata cannot authorize unbounded or unadmitted new cache writes."""
    build = stock_build
    build.input_image = None
    url, response = stock_input_server
    image = build.root / "cache/official.img.gz"
    partial = image.with_suffix(".gz.partial")
    release: dict[str, object] = {
        "image_url": url,
        "compressed_md5": hashlib.md5(
            response.payload, usedforsecurity=False
        ).hexdigest(),
        "compressed_sha256": hashlib.sha256(response.payload).hexdigest(),
    }
    if fault == "unknown-length":
        response.announced = None
    elif fault == "overflow":
        response.announced = 8
    elif fault == "short":
        response.announced = len(response.payload) + 1
    elif fault in ("quota", "inodes", "bytes"):
        observed = storage_observation(image.parent)
        observed[
            {
                "quota": "quota",
                "inodes": "available_inodes",
                "bytes": "available_bytes",
            }[fault]
        ] = "unknown" if fault == "quota" else 0
        monkeypatch.setattr(build_module, "storage_observation", lambda _path: observed)
    elif fault == "prior-partial":
        partial.write_bytes(b"preserve prior partial")
    if fault is None:
        actual, _digest = build.download(release, stock_base=True)
        assert actual == image
        assert image.read_bytes() == response.payload
        assert not partial.exists()
        assert response.reads == 1
    else:
        with pytest.raises((BuildError, NativeError, FileExistsError)):
            build.download(release, stock_base=True)
        assert not image.exists()
        assert response.reads == (1 if fault in ("overflow", "short") else 0)
        if fault == "overflow":
            assert partial.stat().st_size <= 8
        elif fault == "short":
            assert partial.read_bytes() == response.payload
        elif fault == "prior-partial":
            assert partial.read_bytes() == b"preserve prior partial"
        else:
            assert not partial.exists()
    assert (
        build.output / "build-manifest.json"
    ).read_bytes() == b"protected application selection"


@pytest.mark.parametrize("phase", ["HEAD", "GET"])
@pytest.mark.parametrize("scheme", ["ftp", "file", "data"])
def test_base_download_rejects_redirects_outside_http_before_payload(
    stock_build: TinyStockBuild,
    stock_input_server: tuple[str, type[StockInputServer]],
    phase: str,
    scheme: str,
) -> None:
    """Both length discovery and payload fetching retain the protocol allowlist."""
    build = stock_build
    build.input_image = None
    url, response = stock_input_server
    protected = build.root / "protected-input"
    protected.write_bytes(b"never fetch this local input")
    redirect = {
        "ftp": "ftp://127.0.0.1:1/forbidden.img.gz",
        "file": protected.as_uri(),
        "data": "data:application/octet-stream;base64,Zm9yYmlkZGVu",
    }[scheme]
    if phase == "HEAD":
        response.head_redirect = redirect
    else:
        response.get_redirect = redirect
    release: dict[str, object] = {"image_url": url}
    partial = build.root / "cache/official.img.gz.partial"
    with pytest.raises(
        (BuildError, urllib.error.HTTPError), match=r"HTTP\(S\)|not allowed"
    ):
        build.download(release, stock_base=True)
    assert not partial.with_suffix("").exists()
    assert (partial.read_bytes() if partial.exists() else b"") == b""
    assert partial.exists() is (phase == "GET")
    assert response.reads == (1 if phase == "GET" else 0)
    assert protected.read_bytes() == b"never fetch this local input"
    assert (
        build.output / "build-manifest.json"
    ).read_bytes() == b"protected application selection"


@pytest.mark.parametrize("phase", ["HEAD", "GET"])
@pytest.mark.parametrize("relative", [True, False])
def test_base_download_follows_http_redirects_through_the_bounded_writer(
    stock_build: TinyStockBuild,
    stock_input_server: tuple[str, type[StockInputServer]],
    phase: str,
    *,
    relative: bool,
) -> None:
    """An allowed relative redirect still produces checksum-verified cache bytes."""
    build = stock_build
    build.input_image = None
    url, response = stock_input_server
    redirect = "/final.img.gz" if relative else url.replace("official", "final")
    if phase == "HEAD":
        response.head_redirect = redirect
    else:
        response.get_redirect = redirect
    release: dict[str, object] = {
        "image_url": url,
        "compressed_md5": hashlib.md5(
            response.payload, usedforsecurity=False
        ).hexdigest(),
        "compressed_sha256": hashlib.sha256(response.payload).hexdigest(),
    }
    actual, _digest = build.download(release, stock_base=True)
    assert actual.read_bytes() == response.payload
    assert response.final_requests == 1


@pytest.mark.parametrize("scheme", ["ftp", "file", "data"])
def test_base_download_rejects_non_http_input_without_creating_partial(
    stock_build: TinyStockBuild,
    scheme: str,
) -> None:
    """The same opener refuses forbidden initial protocols before allocation."""
    build = stock_build
    build.input_image = None
    protected = build.root / "protected-input"
    protected.write_bytes(b"unchanged local input")
    url = {
        "ftp": "ftp://127.0.0.1:1/forbidden.img.gz",
        "file": protected.as_uri(),
        "data": "data:application/octet-stream;base64,Zm9yYmlkZGVu",
    }[scheme]
    with pytest.raises(BuildError, match=r"HTTP\(S\)"):
        build.download({"image_url": url}, stock_base=True)
    assert not list((build.root / "cache").glob("*.partial"))
    assert protected.read_bytes() == b"unchanged local input"
