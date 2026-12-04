"""Exercise owned build artifacts with disposable files and local process models."""

import errno
import hashlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
from collections.abc import Mapping
from contextlib import ExitStack
from pathlib import Path

import pytest

from batocera_gow.builder.assemble import assemble_in_builder, extract_archive
from batocera_gow.builder.inventory import saved_image_layer
from batocera_gow.host import build as build_module
from batocera_gow.host import output_retention
from batocera_gow.host.build import Build, BuildError, BuildSource
from batocera_gow.host.common import ProjectPaths, docker_command
from batocera_gow.host.native_freshness import BuildSnapshot, DockerImages
from batocera_gow.host.output_references import ReferenceScanner
from batocera_gow.host.output_retention import (
    OutputRetention,
    evidence_directory,
    read_record,
)
from batocera_gow.host.qualification import preservation_evidence
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.build_executable_fixtures import (
    FIXTURES,
    install_executable,
)
from tests.integration.local.build_lifecycle_fixtures import TinyBuild


@pytest.fixture
def build_project(tmp_path: Path, build_references: tuple[Path, Path]) -> Build:
    """Create an independent declared-input tree without consulting real Git."""
    del build_references
    for directory in (
        ".git",
        "src/batocera_gow/runtime",
        "src/batocera_gow/host",
        "build-assets/runtime",
        "build-assets/native-parent-input",
        "tests/assets/input",
        "output/gow-full-x86",
    ):
        (tmp_path / directory).mkdir(parents=True)
    for name in (
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        ".dockerignore",
        "LICENSE",
    ):
        (tmp_path / name).write_text("fixture\n", encoding="utf-8")
    for name in (
        "src/batocera_gow/__init__.py",
        "src/batocera_gow/runtime/__init__.py",
        "src/batocera_gow/runtime/session.py",
        "src/batocera_gow/host/private.py",
        "build-assets/runtime/launch.sh",
        "tests/assets/input/gamepad.json",
    ):
        (tmp_path / name).write_text(name + "\n", encoding="utf-8")
    (tmp_path / "build-assets/native-parent-input/NOTICE").write_text(
        "independent native-library fixture\n",
        encoding="utf-8",
    )
    return Build(
        ProjectPaths(tmp_path),
        ["unconfigured-docker"],
        dict(os.environ),
        working_tree=True,
    )


def test_download_reuses_only_checksum_verified_cache(build_project: Build) -> None:
    """Verified cache avoids downloading; corruption is retained and refused."""
    cache = build_project.root / "cache"
    cache.mkdir()
    image = cache / "release.img.gz"
    image.write_bytes(b"official fixture bytes")
    release: dict[str, object] = {
        "image_url": "https://invalid.example/release.img.gz",
        "compressed_md5": hashlib.md5(
            b"official fixture bytes", usedforsecurity=False
        ).hexdigest(),
    }
    path, digest = build_project.download(release)
    assert path == image
    assert digest == hashlib.sha256(b"official fixture bytes").hexdigest()
    release["compressed_sha256"] = "0" * 64
    with pytest.raises(BuildError, match="checksum mismatch"):
        build_project.download(release)
    release["compressed_sha256"] = digest
    image.write_bytes(b"corrupt")
    with pytest.raises(BuildError, match="checksum mismatch"):
        build_project.download(release)
    assert image.read_bytes() == b"corrupt"
    assert not image.with_suffix(".gz.partial").exists()


def test_download_promotes_owned_partial_only_after_validation(
    build_project: Build,
) -> None:
    """A local curl model resumes partial bytes and failure cannot promote them."""
    executable = build_project.root / "curl"
    install_executable("curl_append.py", executable)
    build_project.env["PATH"] = str(build_project.root)
    cache = build_project.root / "cache"
    cache.mkdir()
    partial = cache / "release.gz.partial"
    partial.write_bytes(b"in")
    release: dict[str, object] = {
        "image_url": "https://invalid.example/release.gz",
        "compressed_md5": hashlib.md5(b"incomplete", usedforsecurity=False).hexdigest(),
    }
    image, _digest = build_project.download(release)
    assert image.read_bytes() == b"incomplete"
    assert not partial.exists()
    image.unlink()
    with pytest.raises(BuildError, match="checksum mismatch"):
        build_project.download(release)
    assert not image.exists()
    assert partial.read_bytes() == b"complete"


def test_worktree_attempts_have_fresh_identity_without_source_receipts(
    build_project: Build,
) -> None:
    """Source changes do not mutate an existing attempt's image identity."""
    first = build_project.source_identity()
    launcher = build_project.root / "build-assets/runtime/launch.sh"
    launcher.chmod(0o755)
    second = build_project.source_identity()
    assert first.kind == second.kind == "worktree"
    assert first.revision == second.revision == "worktree"
    assert first.build_id != second.build_id
    assert first.tag != second.tag
    assert not list(build_project.output.glob("source-*.json"))


def test_runtime_staging_replaces_stale_output_and_excludes_host_code(
    build_project: Build,
) -> None:
    """Runtime gets required assets and fixtures but no host dependencies or pyc."""
    root = build_project.root
    (root / "tests/assets/input/directory").mkdir()
    bytecode = root / "src/batocera_gow/runtime/__pycache__"
    bytecode.mkdir()
    (bytecode / "session.pyc").write_bytes(b"host bytecode")
    (root / "src/batocera_gow/runtime/stray.pyc").write_bytes(b"bytecode")
    (build_project.output / "bridge.env").write_text(
        "export BRIDGE=fixture\n", encoding="utf-8"
    )
    stale = build_project.output / "runtime"
    stale.mkdir()
    (stale / "obsolete").write_bytes(b"remove")
    previous = os.umask(0o077)
    try:
        staged = build_project.stage_runtime()
    finally:
        os.umask(previous)
    assert (staged / "image-selection.json").stat().st_mode & 0o777 == 0o644
    assert (
        build_project.output / "image-selection.json"
    ).stat().st_mode & 0o777 == 0o600
    assert (staged / "batocera_gow/runtime/session.py").read_text(
        encoding="utf-8"
    ) == "src/batocera_gow/runtime/session.py\n"
    assert (staged / "gamepad.json").read_text(
        encoding="utf-8"
    ) == "tests/assets/input/gamepad.json\n"
    assert (staged / "bridge.env").read_text(
        encoding="utf-8"
    ) == "export BRIDGE=fixture\n"
    assert not (staged / "obsolete").exists()
    assert not (staged / "batocera_gow/host").exists()
    assert not list(staged.rglob("*.pyc"))
    assert not list(staged.rglob("__pycache__"))


@pytest.mark.parametrize("profile", ["batocera-v43.1-generic", "batocera-v44-v3"])
def test_runtime_stages_native_library_source_only_for_stock_labwc(
    build_project: Build,
    profile: str,
) -> None:
    """Source/legal artifacts accompany native44 without entering legacy closure."""
    build_project.selection = profile_selection(profile)
    source = build_project.root / "build-assets/native-parent-input"
    source.mkdir(exist_ok=True)
    for name in (
        "parent-pointer.c",
        "build.sh",
        "NOTICE",
        "BUILDING",
        "COPYING.LGPL-2.1",
    ):
        (source / name).write_text("owned " + name, encoding="utf-8")
    (build_project.output / "bridge.env").write_text("", encoding="utf-8")
    staged = build_project.stage_runtime() / "native-parent-input"
    if profile == "batocera-v43.1-generic":
        assert not staged.exists()
    else:
        assert (staged / "parent-pointer.c").read_text(
            encoding="utf-8"
        ) == "owned parent-pointer.c"
        assert (staged / "NOTICE").read_text(encoding="utf-8") == "owned NOTICE"
        assert not (staged / "parent-pointer.so").exists()


@pytest.mark.parametrize("selection", ["configured", "direct"])
@pytest.mark.parametrize("exit_code", [0, 9])
def test_packaging_consumes_frozen_docker_argv(
    build_project: Build,
    monkeypatch: pytest.MonkeyPatch,
    exit_code: int,
    selection: str,
) -> None:
    """The real child uses selected argv, not changed dotenv or environment."""
    root = build_project.root
    executable = root / ("selected docker" if selection == "configured" else "docker")
    context = "fixture context 'quoted' ; $(touch injected)"
    prefix = ["--context", context] if selection == "configured" else []
    install_executable("package_docker.py", executable)
    selected = root / "selected.env"
    selected.write_text(
        "DOCKER="
        + json.dumps(
            shlex.join(
                [str(executable), *prefix] if selection == "configured" else ["docker"]
            )
        )
        + "\n",
        encoding="utf-8",
    )
    settings = HostSettings.resolve(env_file=selected, environ={})
    docker = docker_command(settings.values)
    build = Build(build_project.paths, docker, dict(os.environ), working_tree=True)
    build.env["PATH"] = str(root)
    build.env["BUILD_FIXTURE_DOCKER_PREFIX"] = json.dumps(prefix)
    build.env["BUILD_FIXTURE_DOCKER_EXIT"] = str(exit_code)
    source = build.source_identity()
    selected.write_text("DOCKER=must-not-reread\n", encoding="utf-8")
    monkeypatch.setenv("DOCKER", "must-not-use-ambient-docker")
    build.env["DOCKER"] = "must-not-use-child-environment"
    docker[:] = ["must-not-use-mutated-caller-argv"]
    assembly = root / "assembly"
    assembly.mkdir()
    (assembly / "stock-root.tar").write_bytes(b"complete fixture stock")
    (assembly / "stock-share.tar").write_bytes(b"fixture share")
    (build.output / "stock-manifest.json").write_text("{}", encoding="utf-8")
    (build.output / "bridge.tar").write_bytes(b"fixture bridge")
    runtime = root / "runtime"
    runtime.mkdir()
    output = build.output / ("packaging-" + source.tag)
    if exit_code:
        with pytest.raises(subprocess.CalledProcessError) as failure:
            build.package(assembly, runtime, "fixture-builder", source)
        assert failure.value.returncode == 1
        assert not (output / "package-manifest.json").exists()
    else:
        assert build.package(assembly, runtime, "fixture-builder", source) == output
        manifest = json.loads(
            (output / "package-manifest.json").read_text(encoding="utf-8")
        )
        assert manifest == {"verified_stock_paths": 1}
    assert (output / "consumed-stock").read_bytes() == b"complete fixture stock"
    assert not (root / "injected").exists()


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
        build_project.assemble(image, "fixture-builder", 0)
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


@pytest.mark.parametrize("valid_provenance", [True, False])
def test_builder_records_immutable_base_and_selected_interpreter(
    build_project: Build, *, valid_provenance: bool
) -> None:
    """A tools-image claim needs a pinned base plus package/interpreter evidence."""
    model = FIXTURES / "builder_docker.py"
    build_project.env["BUILD_FIXTURE_VALID_PROVENANCE"] = str(int(valid_provenance))
    build_project.docker = [sys.executable, str(model)]
    evidence = build_project.output / "builder-manifest.json"
    if not valid_provenance:
        with pytest.raises(ValueError, match="lacks immutable provenance"):
            build_project.builder()
        assert not evidence.exists()
        assert not (build_project.root / "selected-base").exists()
        return
    _builder, base = build_project.builder()
    assert base == "debian@sha256:" + "d" * 64
    assert (build_project.root / "selected-base").read_text(
        encoding="utf-8"
    ) == "DEBIAN_BASE=debian@sha256:" + "d" * 64
    assert json.loads(evidence.read_text(encoding="utf-8")) == {
        "base": "debian@sha256:" + "d" * 64,
        "packages": "tar\t1.35\nacl\t2.3\n",
        "project_python": "3.12.8 fixture interpreter",
    }


@pytest.fixture
def build_references(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path]:
    """Scan the real owning process, not unrelated workstation users or loops."""
    proc = tmp_path / "reference-proc"
    proc.mkdir()
    (proc / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    (proc / "self").symlink_to(str(os.getpid()), target_is_directory=True)
    system = tmp_path / "reference-sys"
    (system / "block").mkdir(parents=True)

    def owned_scanner(
        root: Path, docker: list[str], environment: Mapping[str, str]
    ) -> ReferenceScanner:
        return ReferenceScanner(
            root=root,
            docker=docker,
            environment=environment,
            proc_root=proc,
            sys_root=system,
        )

    monkeypatch.setattr(
        target=output_retention, name="ReferenceScanner", value=owned_scanner
    )
    return proc, system


@pytest.fixture
def tiny_build(
    build_project: Build,
    monkeypatch: pytest.MonkeyPatch,
) -> TinyBuild:
    """Run normal orchestration with tiny stock and an external Docker store."""
    image = build_project.root / "cache/release.img.gz"
    image.parent.mkdir()
    image.write_bytes(b"tiny complete stock")
    (build_project.assets / "release.json").write_text(
        json.dumps(
            {
                "release": "43.1",
                "cpu_variant": "generic",
                "display_backend": "xwayland-openbox",
                "image_url": "https://invalid.example/release.img.gz",
                "compressed_md5": hashlib.md5(
                    image.read_bytes(), usedforsecurity=False
                ).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    release = json.loads(
        (build_project.assets / "release.json").read_text(encoding="utf-8")
    )
    release.update(release="44", cpu_variant="v3", display_backend="stock-labwc")
    (build_project.assets / "release-v44-v3.json").write_text(
        json.dumps(release), encoding="utf-8"
    )
    environment = dict(build_project.env)
    environment["BUILD_FIXTURE_STORE"] = str(build_project.root / "docker-store")
    monkeypatch.setenv("BUILD_FIXTURE_STORE", environment["BUILD_FIXTURE_STORE"])
    return TinyBuild(
        build_project.paths,
        [sys.executable, str(FIXTURES / "normal_build_docker.py")],
        environment,
        working_tree=True,
    )


def selected_payload(build: Build) -> tuple[dict[str, object], Path]:
    """Read only the durably selected normal-build artifact."""
    manifest = read_record(build.output / "build-manifest.json")
    artifact = manifest["artifact"]
    assert isinstance(artifact, dict)
    return manifest, build.root / str(artifact["path"])


def test_normal_build_promotes_global_current_and_retains_exact_image_evidence(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A/B replacement retires A's bytes, not its Docker image or compact inputs."""
    monkeypatch.setenv("BUILD_FIXTURE_STORE", tiny_build.env["BUILD_FIXTURE_STORE"])
    tiny_build.execute()
    first, first_tar = selected_payload(tiny_build)
    assert first["schema"] == 2
    assert first["adapter_revision"] == "worktree"
    preservation = first["preservation"]
    assert isinstance(preservation, dict)
    result = preservation["result"]
    assert isinstance(result, dict)
    assert result["share_verified"] is True
    first_evidence = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    snapshot = BuildSnapshot.verify(
        tiny_build.root,
        tiny_build.output / "build-manifest.json",
        first_evidence / "runtime",
        DockerImages(tiny_build.docker),
    )
    assert (
        preservation_evidence(
            snapshot,
            tiny_build.output / "build-manifest.json",
            first_evidence / "stock-manifest.json",
        )["status"]
        == "passed"
    )
    (first_evidence / "publication-manifest.json").write_text(
        json.dumps({"image_id": first["image_id"], "status": "success"}),
        encoding="utf-8",
    )
    os.utime(first_tar, ns=(999_999_999_999_999_999, 999_999_999_999_999_999))
    (tiny_build.assets / "runtime/new-variant.env").write_text(
        "fixture variant B", encoding="utf-8"
    )
    sentinel = tiny_build.output / "operator-save.tar"
    sentinel.write_bytes(b"do not prune")
    unverified = tiny_build.output / "packaging-newest-invalid"
    unverified.mkdir()
    (unverified / "final-root.tar").write_bytes(b"unverified operator candidate")
    tiny_build.execute()
    second, second_tar = selected_payload(tiny_build)
    assert first["image_id"] != second["image_id"]
    assert second_tar.is_file()
    assert not first_tar.exists()
    assert (first_evidence / "build-manifest.json").is_file()
    assert (first_evidence / "stock-manifest.json").is_file()
    assert (first_evidence / "runtime").is_dir()
    assert (first_evidence / "publication-manifest.json").is_file()
    assert (
        preservation_evidence(
            snapshot,
            first_evidence / "build-manifest.json",
            first_evidence / "stock-manifest.json",
        )["status"]
        == "passed"
    )
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["image_id"]))["Id"]
        == first["image_id"]
    )
    availability = read_record(first_tar.parent / "artifact-availability.json")
    assert '"available": false' in json.dumps(availability)
    assert sentinel.read_bytes() == b"do not prune"
    assert (
        unverified / "final-root.tar"
    ).read_bytes() == b"unverified operator candidate"
    assert not (unverified / "artifact-availability.json").exists()
    report = read_record(tiny_build.output / "retention-report.json")
    assert report["one_current_output"] is False
    assert report["status"] == "deferred"


def test_rebuild_from_previous_source_keeps_all_immutable_tags(
    tiny_build: TinyBuild,
) -> None:
    """A/B/changed-A builds select unique attempts without retagging either image."""
    tiny_build.execute()
    first, _ = selected_payload(tiny_build)
    variant = tiny_build.assets / "runtime/variant.env"
    variant.write_text("variant B", encoding="utf-8")
    tiny_build.execute()
    second, _ = selected_payload(tiny_build)
    variant.unlink()
    tiny_build.failure = "different-image"
    tiny_build.execute()
    third, artifact = selected_payload(tiny_build)
    assert len({first["build_id"], second["build_id"], third["build_id"]}) == 3
    assert artifact.is_file()
    images = DockerImages(tiny_build.docker)
    for manifest in (first, second, third):
        assert (
            images.inspect(str(manifest["local_image"]))["Id"] == manifest["image_id"]
        )


def test_colliding_build_id_cannot_retag_selected_image(
    tiny_build: TinyBuild, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even a repeated attempt identifier cannot replace an immutable local tag."""
    source = tiny_build.source_identity()
    monkeypatch.setattr(tiny_build, "source_identity", lambda: source)
    tiny_build.execute()
    first, artifact = selected_payload(tiny_build)
    selected = (tiny_build.output / "build-manifest.json").read_bytes()
    payload = artifact.read_bytes()
    (tiny_build.assets / "runtime/changed.env").write_bytes(b"different payload")
    with pytest.raises(BuildError, match="Immutable local build tag"):
        tiny_build.execute()
    assert (tiny_build.output / "build-manifest.json").read_bytes() == selected
    assert artifact.read_bytes() == payload
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["local_image"]))["Id"]
        == first["image_id"]
    )


@pytest.mark.parametrize("failure", ["tag-list", "tag-inspect"])
def test_tag_visibility_failure_preserves_selected_image(
    tiny_build: TinyBuild, failure: str
) -> None:
    """A failed Docker query is not permission to replace an immutable name."""
    tiny_build.execute()
    selected = (tiny_build.output / "build-manifest.json").read_bytes()
    first, artifact = selected_payload(tiny_build)
    payload = artifact.read_bytes()
    tiny_build.env["BUILD_FIXTURE_FAILURE"] = failure
    with pytest.raises(subprocess.CalledProcessError):
        tiny_build.execute()
    assert (tiny_build.output / "build-manifest.json").read_bytes() == selected
    assert artifact.read_bytes() == payload
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["local_image"]))["Id"]
        == first["image_id"]
    )


@pytest.mark.parametrize(
    "metadata", ["retention-report.json", "artifact-availability.json"]
)
def test_postpromotion_write_failure_reports_usable_selection(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    metadata: str,
) -> None:
    """Actual metadata replace failure is nonzero without undoing a good image."""
    tiny_build.execute()
    first, _ = selected_payload(tiny_build)
    (tiny_build.assets / "runtime/variant.env").write_text("B", encoding="utf-8")
    original = output_retention.atomic_record
    failed: Path | None = None

    def blocked_write(path: Path, value: object) -> None:
        nonlocal failed
        if path.name == metadata and failed is None:
            failed = path
            path.unlink(missing_ok=True)
            path.mkdir()
        original(path, value)

    def configured_build(  # noqa: PLR0913 - Match the production injection boundary.
        paths: ProjectPaths,
        docker: list[str],
        environment: object,
        *,
        working_tree: bool = False,
        profile: str = "batocera-v43.1-generic",
        input_image: Path | None = None,
    ) -> TinyBuild:
        del paths, docker, environment, working_tree, profile, input_image
        return tiny_build

    monkeypatch.setattr(output_retention, "atomic_record", blocked_write)
    monkeypatch.setattr(build_module, "Build", configured_build)
    capsys.readouterr()
    assert (
        build_module.main(["--project-root", str(tiny_build.root), "--working-tree"])
        == 1
    )
    result = capsys.readouterr()
    assert "Build refused" not in result.err
    assert "verified and promoted" in result.err
    assert "incomplete" in result.err
    assert "Built " not in result.out
    selected, artifact = selected_payload(tiny_build)
    assert failed is not None
    assert failed.is_dir()
    assert selected["status"] == "success"
    assert selected["image_id"] != first["image_id"]
    report = tiny_build.output / "retention-report.json"
    if report.is_file():
        assert (
            read_record(report)["current"]
            != artifact.relative_to(tiny_build.output).as_posix()
        )
    assert artifact.is_file()
    evidence = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    assert read_record(evidence / "build-manifest.json") == selected
    assert not (evidence / "failure.json").exists()
    snapshot = BuildSnapshot.verify(
        tiny_build.root,
        tiny_build.output / "build-manifest.json",
        evidence / "runtime",
        DockerImages(tiny_build.docker),
    )
    assert (
        preservation_evidence(
            snapshot, evidence / "build-manifest.json", evidence / "stock-manifest.json"
        )["status"]
        == "passed"
    )


@pytest.mark.parametrize(
    "stage",
    [
        "capacity",
        "assembly",
        "packaging",
        "image-load",
        "verification",
        "stock-content",
        "stock-share",
        "promotion",
        "durable-selection",
        "durable-replaced",
    ],
)
@pytest.mark.parametrize("same_source", [True, False])
def test_failed_normal_replacement_preserves_matching_last_good(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    *,
    same_source: bool,
) -> None:
    """Failure at each real lifecycle boundary preserves last-good bytes/evidence."""
    monkeypatch.setenv("BUILD_FIXTURE_STORE", tiny_build.env["BUILD_FIXTURE_STORE"])
    tiny_build.execute()
    previous = (tiny_build.output / "build-manifest.json").read_bytes()
    first, artifact = selected_payload(tiny_build)
    payload = artifact.read_bytes()
    directory = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    stock = (directory / "stock-manifest.json").read_bytes()
    if not same_source:
        (tiny_build.assets / "runtime/variant.env").write_text(
            "different selected input", encoding="utf-8"
        )
    tiny_build.failure = stage
    tiny_build.env["BUILD_FIXTURE_FAILURE"] = stage
    monkeypatch.setenv("BUILD_FIXTURE_FAILURE", stage)
    if stage in ("durable-selection", "durable-replaced"):
        original = output_retention.atomic_record
        selection = tiny_build.output / "build-manifest.json"
        injected = False

        def fail_selection(path: Path, value: object) -> None:
            nonlocal injected
            if path == selection and not injected:
                injected = True
                if stage == "durable-replaced":
                    original(path, value)
                message = "fixture durable selection failed"
                raise OSError(message)
            original(path, value)

        monkeypatch.setattr(output_retention, "atomic_record", fail_selection)
    with pytest.raises(
        (RuntimeError, ValueError, OSError, subprocess.CalledProcessError)
    ):
        tiny_build.execute()
    assert (tiny_build.output / "build-manifest.json").read_bytes() == previous
    assert artifact.read_bytes() == payload
    assert (directory / "stock-manifest.json").read_bytes() == stock
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["image_id"]))["Id"]
        == first["image_id"]
    )
    assert list(tiny_build.output.glob("attempt-*/packaging-*/final-root.tar")) == [
        artifact
    ]
    failures = list(tiny_build.output.glob("attempt-*/failure.json"))
    assert len(failures) == 1
    assert read_record(failures[0])["status"] == "failed"


def test_failed_verification_cli_ignores_unrelated_host_visibility(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Owned tiny builds do not depend on visibility of unrelated host resources."""
    tiny_build.execute()
    first, artifact = selected_payload(tiny_build)
    previous = (tiny_build.output / "build-manifest.json").read_bytes()
    payload = artifact.read_bytes()
    directory = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    stock = (directory / "stock-manifest.json").read_bytes()
    original = Path.read_text

    def unavailable_host(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == Path("/proc/self/mountinfo"):
            raise PermissionError(errno.EACCES, "unrelated host visibility denied")
        return original(path, encoding=encoding, errors=errors)

    def configured_build(  # noqa: PLR0913 - Match the production injection boundary.
        paths: ProjectPaths,
        docker: list[str],
        environment: object,
        *,
        working_tree: bool = False,
        profile: str = "batocera-v43.1-generic",
        input_image: Path | None = None,
    ) -> TinyBuild:
        del paths, docker, environment, working_tree, profile, input_image
        return tiny_build

    tiny_build.env["PATH"] = str(tiny_build.root / "no-sudo")
    tiny_build.failure = "verification"
    tiny_build.env["BUILD_FIXTURE_FAILURE"] = "verification"
    monkeypatch.setenv("BUILD_FIXTURE_FAILURE", "verification")
    monkeypatch.setattr(target=Path, name="read_text", value=unavailable_host)
    monkeypatch.setattr(target=build_module, name="Build", value=configured_build)
    capsys.readouterr()
    assert (
        build_module.main(["--project-root", str(tiny_build.root), "--working-tree"])
        == 1
    )
    assert "Build refused" in capsys.readouterr().err
    assert (tiny_build.output / "build-manifest.json").read_bytes() == previous
    assert artifact.read_bytes() == payload
    assert (directory / "stock-manifest.json").read_bytes() == stock
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["image_id"]))["Id"]
        == first["image_id"]
    )
    assert list(tiny_build.output.glob("attempt-*/packaging-*/final-root.tar")) == [
        artifact
    ]
    failures = list(tiny_build.output.glob("attempt-*/failure.json"))
    assert len(failures) == 1
    assert read_record(failures[0]) == {
        "status": "failed",
        "stage": "verification",
        "error": "CalledProcessError",
    }
    snapshot = BuildSnapshot.verify(
        root=tiny_build.root,
        manifest=tiny_build.output / "build-manifest.json",
        runtime=directory / "runtime",
        images=DockerImages(tiny_build.docker),
    )
    assert (
        preservation_evidence(
            snapshot=snapshot,
            manifest=directory / "build-manifest.json",
            stock=directory / "stock-manifest.json",
        )["status"]
        == "passed"
    )


def assert_retained_selection(expected: dict[Path, bytes]) -> None:
    """Check the selected manifest, archive and stock inventory stay byte-identical."""
    for path, contents in expected.items():
        assert path.read_bytes() == contents


@pytest.mark.parametrize("protection", ["open-reader", "incomplete-visibility"])
def test_failed_verification_preserves_protected_candidate_until_release(
    tiny_build: TinyBuild,
    build_references: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    protection: str,
) -> None:
    """The isolated inputs still defer actual readers and incomplete visibility."""
    tiny_build.execute()
    _first, artifact = selected_payload(tiny_build)
    manifest = tiny_build.output / "build-manifest.json"
    directory = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    retained_selection = {
        path: path.read_bytes()
        for path in (manifest, artifact, directory / "stock-manifest.json")
    }
    package = tiny_build.package
    original_read = Path.read_text

    def unavailable_owned(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == build_references[0] / "self/mountinfo":
            raise PermissionError(errno.EACCES, "owned visibility denied")
        return original_read(path, encoding=encoding, errors=errors)

    with ExitStack() as readers:

        def protected_package(
            assembly: Path, runtime: Path, builder: str, source: BuildSource
        ) -> Path:
            packaging = package(
                assembly=assembly, runtime=runtime, builder=builder, source=source
            )
            (packaging / "operator.tar").write_bytes(b"preserve unknown operator bytes")
            if protection == "open-reader":
                readers.enter_context((packaging / "final-root.tar").open("rb"))
            return packaging

        tiny_build.failure = "verification"
        tiny_build.env["BUILD_FIXTURE_FAILURE"] = "verification"
        tiny_build.env["PATH"] = str(tiny_build.root / "no-sudo")
        monkeypatch.setenv("BUILD_FIXTURE_FAILURE", "verification")
        monkeypatch.setattr(target=tiny_build, name="package", value=protected_package)
        with monkeypatch.context() as visibility:
            if protection == "incomplete-visibility":
                visibility.setattr(
                    target=Path, name="read_text", value=unavailable_owned
                )
            with pytest.raises(subprocess.CalledProcessError):
                tiny_build.execute()
            failures = list(tiny_build.output.glob("attempt-*/failure.json"))
            assert len(failures) == 1
            attempt = failures[0].parent
            candidates = list(attempt.glob("packaging-*/final-root.tar"))
            assert len(candidates) == 1
            candidate = candidates[0]
            report = read_record(tiny_build.output / "retention-report.json")
            assert report["status"] == "deferred"
            assert report["one_current_output"] is False
            payloads = report["payloads"]
            assert isinstance(payloads, dict)
            disposition = payloads[candidate.relative_to(tiny_build.output).as_posix()]
            reason = (
                f"process {os.getpid()} open file"
                if protection == "open-reader"
                else "unknown use: read-only subprocess unavailable or timed out"
            )
            assert disposition == {
                "kind": "final",
                "available": True,
                "disposition": reason,
            }
            assert_retained_selection(retained_selection)
    report = OutputRetention(
        root=tiny_build.root, docker=tiny_build.docker, environment=tiny_build.env
    ).settle(failed_attempt=attempt)
    assert report["status"] == "complete"
    assert report["one_current_output"] is True
    assert not candidate.exists()
    assert (candidate.parent / "operator.tar").read_bytes() == (
        b"preserve unknown operator bytes"
    )
    assert_retained_selection(retained_selection)


def test_repeated_normal_build_reconstructs_retired_inputs(
    tiny_build: TinyBuild,
) -> None:
    """Same-identity replacement uses fresh verified input, not retired TAR caches."""
    tiny_build.execute()
    first, old_tar = selected_payload(tiny_build)
    old_evidence = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    assert not list(old_evidence.glob("assembly-*/stock-root.tar"))
    tiny_build.execute()
    second, current_tar = selected_payload(tiny_build)
    assert current_tar != old_tar
    assert first["image_id"] != second["image_id"]
    assert not old_tar.exists()
    assert current_tar.exists()
    assert not list(tiny_build.output.glob("attempt-*/assembly-*/stock-root.tar"))
    assert (
        read_record(tiny_build.output / "retention-report.json")["one_current_output"]
        is True
    )
    lifecycle = OutputRetention(tiny_build.root, tiny_build.docker, tiny_build.env)
    assert lifecycle.settle()["one_current_output"] is True
    assert current_tar.exists()


def test_retention_preserves_symlink_escape_and_reports_failed_delete(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unowned targets and actual deletion errors cannot become retention passes."""
    tiny_build.execute()
    _manifest, current_tar = selected_payload(tiny_build)
    foreign = tiny_build.root / "foreign"
    foreign.mkdir()
    (foreign / "final-root.tar").write_bytes(b"operator")
    link = tiny_build.output / "packaging-escape"
    link.symlink_to(foreign, target_is_directory=True)
    owned = tiny_build.output / "packaging-owned"
    owned.mkdir()
    (owned / "package-manifest.json").write_text(
        json.dumps({"verified_stock_paths": 2}),
        encoding="utf-8",
    )
    blocked = owned / "final-root.tar"
    blocked.write_bytes(b"owned obsolete")
    original = Path.unlink

    def refuse(path: Path, *, missing_ok: bool = False) -> None:
        if path == blocked:
            message = "fixture filesystem refuses deletion"
            raise PermissionError(message)
        original(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", refuse)
    report = OutputRetention(
        tiny_build.root, tiny_build.docker, tiny_build.env
    ).settle()
    assert report["one_current_output"] is False
    assert "deletion-failed" in json.dumps(report)
    assert blocked.exists()
    assert current_tar.exists()
    assert link.is_symlink()
    assert (foreign / "final-root.tar").read_bytes() == b"operator"


def test_open_prior_artifact_defers_retirement_until_reader_releases_it(
    tiny_build: TinyBuild,
) -> None:
    """A real open reader keeps A alive during B promotion without stopping users."""
    tiny_build.execute()
    _first, old_tar = selected_payload(tiny_build)
    (tiny_build.assets / "runtime/selection.env").write_text("B", encoding="utf-8")
    with old_tar.open("rb") as reader:
        tiny_build.execute()
        _second, new_tar = selected_payload(tiny_build)
        assert reader.read(4)
        assert old_tar.exists()
        assert new_tar.exists()
        report = read_record(tiny_build.output / "retention-report.json")
        assert report["status"] == "deferred"
        assert report["one_current_output"] is False
    report = OutputRetention(
        tiny_build.root, tiny_build.docker, tiny_build.env
    ).settle()
    assert not old_tar.exists()
    assert new_tar.exists()
    assert report["status"] == "complete"
    assert report["one_current_output"] is True


@pytest.mark.parametrize(
    "selected",
    ["/etc", "../escape", "output/gow-full-x86/../../escape", 7],
)
def test_selected_evidence_refuses_out_of_scope_records(
    build_project: Build,
    selected: object,
) -> None:
    """On-disk selection cannot redirect consumer defaults outside owned evidence."""
    manifest = build_project.output / "build-manifest.json"
    manifest.write_text(json.dumps({"evidence_root": selected}), encoding="utf-8")
    with pytest.raises(ValueError, match="evidence"):
        evidence_directory(build_project.root, manifest)


def test_selected_evidence_refuses_symlink_ancestors(build_project: Build) -> None:
    """Even a lexically local evidence path must not follow an operator escape."""
    external = build_project.root / "external-evidence"
    external.mkdir()
    link = build_project.output / "attempt-escape"
    link.symlink_to(external, target_is_directory=True)
    manifest = build_project.output / "build-manifest.json"
    manifest.write_text(
        json.dumps({"evidence_root": "output/gow-full-x86/attempt-escape"}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="symlink"):
        evidence_directory(build_project.root, manifest)


def test_concurrent_build_lock_preserves_in_progress_owner(
    build_project: Build,
) -> None:
    """Another attempt refuses before it can touch the active owner's output."""
    lifecycle = OutputRetention(
        build_project.root, build_project.docker, build_project.env
    )
    with lifecycle.locked():
        attempt = lifecycle.attempt()
        sentinel = attempt / "operator"
        sentinel.write_bytes(b"active generation")
        with pytest.raises(RuntimeError, match="owns"), lifecycle.locked():
            pytest.fail("A second build acquired the active owner's lock")
        assert sentinel.read_bytes() == b"active generation"
    with lifecycle.locked():
        assert sentinel.is_file()


def test_legacy_evidence_snapshot_recovers_after_copy_failure(
    build_project: Build,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retired legacy archives stay absent while compact migration retries safely."""
    output = build_project.output
    manifest = output / "build-manifest.json"
    original = {"status": "success", "image_id": "sha256:" + "a" * 64}
    manifest.write_text(json.dumps(original), encoding="utf-8")
    previous = manifest.read_bytes()
    stock = output / "stock-manifest.json"
    stock.write_bytes(b"compact stock evidence")
    lifecycle = OutputRetention(
        build_project.root, build_project.docker, build_project.env
    )
    copy = shutil.copyfile

    def fail_copy(source: Path, target: Path) -> Path:
        del source, target
        message = "fixture evidence copy failed"
        raise OSError(message)

    with monkeypatch.context() as isolated:
        isolated.setattr(shutil, "copyfile", fail_copy)
        with pytest.raises(OSError, match="evidence copy"):
            lifecycle.preserve_previous()
    assert manifest.read_bytes() == previous
    assert not list((output / "images").glob(".evidence-*"))
    assert shutil.copyfile is copy
    lifecycle.preserve_previous()
    retained = output / "images" / ("a" * 64)
    assert (retained / "stock-manifest.json").read_bytes() == stock.read_bytes()
    index = output / "images" / ("a" * 64 + ".json")
    assert evidence_directory(build_project.root, index) == retained
    assert "artifact" not in read_record(index)
    assert not list(output.rglob("*.tar"))
    assert manifest.read_bytes() == previous


@pytest.mark.parametrize(
    "mismatch", [None, "image_id", "evidence_root", "source", "status"]
)
def test_existing_legacy_evidence_must_match_before_reindexing_or_publication(
    build_project: Build, mismatch: str | None
) -> None:
    """Unrelated compact records never become another image's consumer inputs."""
    output = build_project.output
    image = "a" * 64
    directory = output / "images" / image
    directory.mkdir(parents=True)
    original = {
        "status": "success",
        "image_id": "sha256:" + image,
        "source": "original-source",
    }
    canonical = output / "build-manifest.json"
    canonical.write_text(json.dumps(original), encoding="utf-8")
    retained = {
        **original,
        "evidence_root": directory.relative_to(build_project.root).as_posix(),
    }
    if mismatch is not None:
        retained[mismatch] = "unrelated-record"
    selected = directory / "build-manifest.json"
    selected.write_text(json.dumps(retained), encoding="utf-8")
    publication = {"image_id": original["image_id"], "status": "success"}
    (output / "publication-manifest.json").write_text(
        json.dumps(publication), encoding="utf-8"
    )
    previous = canonical.read_bytes()
    previous_retained = selected.read_bytes()
    index = output / "images" / (image + ".json")
    lifecycle = OutputRetention(
        build_project.root, build_project.docker, build_project.env
    )
    if mismatch is None:
        lifecycle.preserve_previous()
        assert read_record(index) == retained
        assert evidence_directory(build_project.root, index) == directory
        assert read_record(directory / "publication-manifest.json") == publication
    else:
        with pytest.raises(ValueError, match="does not match canonical"):
            lifecycle.preserve_previous()
        assert not index.exists()
        assert not (directory / "publication-manifest.json").exists()
    assert canonical.read_bytes() == previous
    assert selected.read_bytes() == previous_retained


def test_same_source_different_attempt_preserves_previous_immutable_image(
    tiny_build: TinyBuild,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A changed package gets a new build tag rather than retagging an old image."""
    tiny_build.execute()
    first, archive = selected_payload(tiny_build)
    previous = (tiny_build.output / "build-manifest.json").read_bytes()
    package = tiny_build.package

    def changed_layer(
        assembly: Path,
        runtime: Path,
        builder: str,
        source: BuildSource,
    ) -> Path:
        directory = package(assembly, runtime, builder, source)
        layer = directory / "final-root.tar"
        with tarfile.open(layer, "a") as stream:
            addition = tarfile.TarInfo("opt/gow-full-x86/nondeterministic")
            addition.size = 4
            addition.uid, addition.gid = os.getuid(), os.getgid()
            stream.addfile(addition, io.BytesIO(b"new!"))
        manifest = directory / "package-manifest.json"
        manifest.write_text(
            json.dumps({"verified_stock_paths": 2}),
            encoding="utf-8",
        )
        return directory

    monkeypatch.setattr(tiny_build, "package", changed_layer)
    tiny_build.execute()
    second, current = selected_payload(tiny_build)
    assert second["build_id"] != first["build_id"]
    assert second["image_id"] != first["image_id"]
    assert current.is_file()
    assert not archive.exists()
    assert (tiny_build.output / "build-manifest.json").read_bytes() != previous
    assert (
        DockerImages(tiny_build.docker).inspect(str(first["local_image"]))["Id"]
        == first["image_id"]
    )


def test_atomic_evidence_preserves_operator_symlink(build_project: Build) -> None:
    """Publishing generated metadata must not replace a foreign operator link."""
    foreign = build_project.root / "operator-evidence"
    foreign.write_bytes(b"preserve operator metadata")
    destination = build_project.output / "artifact-availability.json"
    destination.symlink_to(foreign)
    with pytest.raises(ValueError, match="symlink"):
        output_retention.atomic_record(destination, {"schema": 1})
    assert destination.is_symlink()
    assert foreign.read_bytes() == b"preserve operator metadata"


@pytest.mark.parametrize(
    "escape", ["image-directory", "image-parent", "preservation-report"]
)
def test_legacy_snapshot_refuses_evidence_symlink_escape(
    build_project: Build,
    escape: str,
) -> None:
    """Legacy migration cannot read or write beyond its owned evidence scope."""
    image = "b" * 64
    manifest: dict[str, object] = {"status": "success", "image_id": "sha256:" + image}
    foreign = build_project.root / "operator-directory"
    foreign.mkdir()
    sentinel = foreign / "inventory-verification.json"
    sentinel.write_bytes(b"private operator evidence")
    images = build_project.output / "images"
    if escape == "image-parent":
        images.symlink_to(foreign, target_is_directory=True)
    else:
        images.mkdir()
    if escape == "image-directory":
        (images / image).symlink_to(foreign, target_is_directory=True)
    else:
        (build_project.output / "verification-operator").symlink_to(
            foreign,
            target_is_directory=True,
        )
        manifest["preservation"] = {
            "report": "verification-operator/inventory-verification.json",
        }
    canonical = build_project.output / "build-manifest.json"
    canonical.write_text(json.dumps(manifest), encoding="utf-8")
    previous = canonical.read_bytes()
    lifecycle = OutputRetention(
        build_project.root,
        build_project.docker,
        build_project.env,
    )
    with pytest.raises(ValueError, match=r"symlinks|escapes"):
        lifecycle.preserve_previous()
    assert canonical.read_bytes() == previous
    assert sentinel.read_bytes() == b"private operator evidence"
    assert list(foreign.iterdir()) == [sentinel]
    assert not (images / (image + ".json")).exists()


@pytest.mark.parametrize("metadata", ["symlink", "operator-file"])
def test_retirement_preserves_unknown_availability_metadata(
    build_project: Build,
    metadata: str,
) -> None:
    """Availability reporting cannot overwrite operator files or claim completion."""
    directory = build_project.output / "packaging-owned"
    directory.mkdir()
    layer = directory / "final-root.tar"
    layer.write_bytes(b"owned unused layer")
    (directory / "package-manifest.json").write_text(
        json.dumps({"verified_stock_paths": 2}),
        encoding="utf-8",
    )
    availability = directory / "artifact-availability.json"
    foreign = build_project.root / "operator-availability"
    foreign.write_bytes(b"operator availability record")
    if metadata == "symlink":
        availability.symlink_to(foreign)
    else:
        availability.write_bytes(b"operator availability record")
    result = OutputRetention(
        build_project.root,
        [sys.executable, str(FIXTURES / "normal_build_docker.py")],
        dict(build_project.env, BUILD_FIXTURE_STORE=str(build_project.root / "docker")),
    ).settle()
    assert result["status"] == "deferred"
    assert result["one_current_output"] is False
    assert availability.read_bytes() == b"operator availability record"
    assert availability.is_symlink() is (metadata == "symlink")
    assert foreign.read_bytes() == b"operator availability record"
    assert not layer.exists()


def test_same_source_cross_profile_builds_keep_distinct_images_and_evidence(
    tiny_build: TinyBuild,
) -> None:
    """Global archive retirement retains both profile-bound compact image records."""
    tiny_build.execute()
    first, first_tar = selected_payload(tiny_build)
    first_evidence = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    second_build = TinyBuild(
        tiny_build.paths,
        tiny_build.docker,
        tiny_build.env,
        working_tree=True,
        profile="batocera-v44-v3",
    )
    second_build.execute()
    second, second_tar = selected_payload(second_build)
    assert first["build_id"] != second["build_id"]
    assert first["adapter_revision"] == second["adapter_revision"]
    assert first["local_image"] != second["local_image"]
    assert first["image_id"] != second["image_id"]
    assert not first_tar.exists()
    assert second_tar.is_file()
    second_evidence = evidence_directory(
        tiny_build.root, tiny_build.output / "build-manifest.json"
    )
    assert first["release"] == "43.1"
    assert second["release"] == "44"
    assert (
        json.loads((first_evidence / "runtime/image-selection.json").read_text())[
            "release"
        ]
        == "43.1"
    )
    assert (
        json.loads((second_evidence / "runtime/image-selection.json").read_text())[
            "release"
        ]
        == "44"
    )
    for record in (first, second):
        assert (
            DockerImages(tiny_build.docker).inspect(str(record["local_image"]))["Id"]
            == record["image_id"]
        )
