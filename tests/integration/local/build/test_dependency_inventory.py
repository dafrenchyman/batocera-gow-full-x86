"""Selected dependency closure inventory and command-consumer contracts."""

import json
import os
import shutil
from pathlib import Path

import pytest

from batocera_gow.host.build import dependencies
from batocera_gow.host.build.contracts import BuildError
from batocera_gow.host.build.operation import Build
from batocera_gow.host.common import ProjectPaths
from tests.integration.local.build.executable_fixtures import FIXTURES
from tests.integration.local.processes.executables import install_executable


class _ClosureBuild(Build):
    """Keep input validation local without probing a Docker daemon."""

    def storage_admission(self, phases: object, *, name: str) -> None:
        """Record fixture storage demands without performing daemon admission."""
        self.save(name, {"fixture": True, "phases": phases})


@pytest.fixture
def closure_build(tmp_path: Path, request: pytest.FixtureRequest) -> Build:
    """Supply an owned Nix process transcript and real tar/file operations."""
    (tmp_path / ".git").mkdir()
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    store = tmp_path / "store with space"
    store.mkdir()
    (store / "payload").write_bytes(b"closure fixture content")
    (store / "payload").chmod(0o751)
    profile = getattr(request, "param", "batocera-v43.1-generic")
    names = (
        ("util-linux",)
        if profile == "batocera-v44-v3"
        else ("xwayland", "xauth", "util-linux", "mesa")
    )
    outputs = {name: str(store) for name in names}
    (tmp_path / "outputs.json").write_text(json.dumps(outputs), encoding="utf-8")
    (tmp_path / "sizes.json").write_text('[{"narSize": 17}]', encoding="utf-8")
    commands = tmp_path / "bin"
    commands.mkdir()
    for name in ("nix-instantiate", "nix", "nix-store", "nix-build"):
        executable = commands / name
        install_executable(FIXTURES / "nix_commands.py", executable)
    tar = shutil.which("tar")
    assert tar is not None
    (commands / "tar").symlink_to(tar)
    return _ClosureBuild(
        paths=ProjectPaths(tmp_path),
        docker=["must-not-contact-docker"],
        environment=dict(os.environ, PATH=str(commands)),
        profile=profile,
    )


@pytest.mark.parametrize(
    ("closure_build", "missing"),
    [
        ("batocera-v44-v3", "util-linux"),
        ("batocera-v43.1-generic", "util-linux"),
        ("batocera-v43.1-generic", "xwayland"),
        ("batocera-v43.1-generic", "xauth"),
        ("batocera-v43.1-generic", "mesa"),
    ],
    indirect=["closure_build"],
)
def test_missing_required_closure_output_cannot_publish_configuration(
    closure_build: Build, missing: str
) -> None:
    """Missing common support or required legacy display outputs refuse assembly."""
    path = closure_build.root / "outputs.json"
    outputs = json.loads(path.read_text(encoding="utf-8"))
    del outputs[missing]
    path.write_text(json.dumps(outputs), encoding="utf-8")
    with pytest.raises(ValueError):  # noqa: PT011 - Refusal, not wording, is the contract.
        dependencies.bridge(closure_build)
    assert not (closure_build.output / "bridge.env").exists()
    assert not (closure_build.output / "bridge-manifest.json").exists()


@pytest.mark.parametrize(
    "sizes", ['[{"narSize":true}]', '[{"narSize":-1}]', '[{"narSize":"17"}]', "null"]
)
def test_invalid_closure_sizes_cannot_publish_success_artifacts(
    closure_build: Build,
    sizes: str,
) -> None:
    """Refuse invalid external size evidence before creating a closure archive."""
    (closure_build.root / "sizes.json").write_text(sizes, encoding="utf-8")
    with pytest.raises((ValueError, BuildError)):
        dependencies.bridge(closure_build)
    assert not (closure_build.output / "bridge.tar").exists()
    assert not (closure_build.output / "bridge.env").exists()
    assert not (closure_build.output / "bridge-manifest.json").exists()
