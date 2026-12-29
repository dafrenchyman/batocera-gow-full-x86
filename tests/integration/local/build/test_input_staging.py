"""Exercise official input admission, runtime staging and builder provenance."""

import hashlib
import json
import os
import sys

import pytest

from batocera_gow.host.build import official, staging, toolchain
from batocera_gow.host.build.contracts import BuildError
from batocera_gow.host.build.operation import Build
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.build.executable_fixtures import FIXTURES
from tests.integration.local.processes.executables import install_executable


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
    path, digest = official.download(build_project, release)
    assert path == image
    assert digest == hashlib.sha256(b"official fixture bytes").hexdigest()
    release["compressed_sha256"] = "0" * 64
    with pytest.raises(BuildError, match="checksum mismatch"):
        official.download(build_project, release)
    release["compressed_sha256"] = digest
    image.write_bytes(b"corrupt")
    with pytest.raises(BuildError, match="checksum mismatch"):
        official.download(build_project, release)
    assert image.read_bytes() == b"corrupt"
    assert not image.with_suffix(".gz.partial").exists()


def test_download_promotes_owned_partial_only_after_validation(
    build_project: Build,
) -> None:
    """A local curl model resumes partial bytes and failure cannot promote them."""
    executable = build_project.root / "curl"
    install_executable(FIXTURES / "curl_append.py", executable)
    build_project.env["PATH"] = str(build_project.root)
    cache = build_project.root / "cache"
    cache.mkdir()
    partial = cache / "release.gz.partial"
    partial.write_bytes(b"in")
    release: dict[str, object] = {
        "image_url": "https://invalid.example/release.gz",
        "compressed_md5": hashlib.md5(b"incomplete", usedforsecurity=False).hexdigest(),
    }
    image, _digest = official.download(build_project, release)
    assert image.read_bytes() == b"incomplete"
    assert not partial.exists()
    image.unlink()
    with pytest.raises(BuildError, match="checksum mismatch"):
        official.download(build_project, release)
    assert not image.exists()
    assert partial.read_bytes() == b"complete"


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
        staged = staging.stage_runtime(build_project)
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
    staged = staging.stage_runtime(build_project) / "native-parent-input"
    if profile == "batocera-v43.1-generic":
        assert not staged.exists()
    else:
        assert (staged / "parent-pointer.c").read_text(
            encoding="utf-8"
        ) == "owned parent-pointer.c"
        assert (staged / "NOTICE").read_text(encoding="utf-8") == "owned NOTICE"
        assert not (staged / "parent-pointer.so").exists()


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
        with pytest.raises(BuildError, match="lacks immutable provenance"):
            toolchain.builder(build_project)
        assert not evidence.exists()
        assert not (build_project.root / "selected-base").exists()
        return
    _builder, base = toolchain.builder(build_project)
    assert base == "debian@sha256:" + "d" * 64
    assert (build_project.root / "selected-base").read_text(
        encoding="utf-8"
    ) == "DEBIAN_BASE=debian@sha256:" + "d" * 64
    assert json.loads(evidence.read_text(encoding="utf-8")) == {
        "base": "debian@sha256:" + "d" * 64,
        "packages": "tar\t1.35\nacl\t2.3\n",
        "project_python": "3.12.8 fixture interpreter",
    }
