"""Provide isolated declared inputs and owned process-reference fixtures."""

import hashlib
import json
import os
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

from batocera_gow.host.build import dependencies, stock, toolchain
from batocera_gow.host.build.operation import Build
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.output import retention as output_retention
from batocera_gow.host.output.references import ReferenceScanner
from tests.integration.local.build.executable_fixtures import FIXTURES
from tests.integration.local.build.lifecycle_fixtures import TinyBuild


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
        paths=ProjectPaths(tmp_path),
        docker=["unconfigured-docker"],
        environment=dict(os.environ),
        working_tree=True,
    )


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
                "compressed_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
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
    runtime_source = Path(__file__).resolve().parents[4] / "src/batocera_gow"
    fixture_source = build_project.root / "src/batocera_gow"
    for name in (
        "__init__.py",
        "runtime/__init__.py",
        "runtime/integration_cases.py",
        "runtime/selection.py",
    ):
        shutil.copyfile(runtime_source / name, fixture_source / name)
    environment = dict(build_project.env)
    environment["BUILD_FIXTURE_STORE"] = str(build_project.root / "docker-store")
    monkeypatch.setenv("BUILD_FIXTURE_STORE", environment["BUILD_FIXTURE_STORE"])
    monkeypatch.setattr(dependencies, "bridge", TinyBuild.bridge)
    monkeypatch.setattr(toolchain, "builder", TinyBuild.builder)
    monkeypatch.setattr(stock, "verified_stock_base", TinyBuild.verified_stock_base)
    return TinyBuild(
        paths=build_project.paths,
        docker=[sys.executable, str(FIXTURES / "normal_build_docker.py")],
        environment=environment,
        working_tree=True,
    )
