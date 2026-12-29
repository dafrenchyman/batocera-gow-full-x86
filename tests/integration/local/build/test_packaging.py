"""Exercise frozen packaging command selection through an owned real child."""

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from batocera_gow.host.build.operation import Build
from batocera_gow.host.build.windows_support import WINDOWS_SUPPORT_INPUTS
from batocera_gow.host.common import docker_command
from batocera_gow.host.settings import HostSettings
from tests.integration.local.build.executable_fixtures import FIXTURES
from tests.integration.local.build.windows_support_fixtures import (
    pe_fixture,
    source_archive_fixture,
)
from tests.integration.local.processes.executables import install_executable


def _package_windows_support(build: Build) -> Path:
    """Create the declared support export consumed by the packaging child."""
    support = build.root / "windows-support-export"
    support.mkdir(mode=0o700)
    for name, destination in WINDOWS_SUPPORT_INPUTS:
        path = build.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text("declared input\n", encoding="utf-8")
        shutil.copyfile(path, support / destination)
    for name in ("xenia-first-use.exe", "windows-sdl-probe.exe"):
        (support / name).write_bytes(pe_fixture())
    # Public pinned SDL source revision, not a credential.
    # pragma: allowlist nextline secret
    revision = "e11183ea6caa3ae4895f4bc54cad2bbb0e365417"
    (support / "BUILD-INFO.txt").write_text(
        f"SDL source: {revision}\n"
        "SDL linkage: static\nSDL version: 2.32.2\n"
        "x86_64-w64-mingw32-gcc fixture compiler\n",
        encoding="utf-8",
    )
    (support / "SDL-LICENSE.txt").write_bytes(b"fixture SDL legal notice\n")
    source_archive_fixture(support)
    for path in support.iterdir():
        path.chmod(0o600)
    return support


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
    install_executable(FIXTURES / "package_docker.py", executable)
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
    build = Build(
        paths=build_project.paths,
        docker=docker,
        environment=dict(os.environ),
        working_tree=True,
    )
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
    build.save("builder-manifest.json", {"base": "fixture-builder"})
    build.windows_support = _package_windows_support(build)
    if exit_code:
        with pytest.raises(subprocess.CalledProcessError) as failure:
            build.package(
                base_share_layer=assembly / "stock-share.tar",
                runtime=runtime,
                builder="fixture-builder",
                source=source,
            )
        assert failure.value.returncode == 1
        assert not (output / "package-manifest.json").exists()
    else:
        assert (
            build.package(
                base_share_layer=assembly / "stock-share.tar",
                runtime=runtime,
                builder="fixture-builder",
                source=source,
            )
            == output
        )
        manifest = json.loads(
            (output / "package-manifest.json").read_text(encoding="utf-8")
        )
        assert manifest == {"verified_stock_paths": 1}
    assert (output / "consumed-base-share").read_bytes() == b"fixture share"
    assert not (root / "injected").exists()
