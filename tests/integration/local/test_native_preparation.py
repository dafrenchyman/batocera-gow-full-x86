"""Exercise selected native image validation before any transport effects."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.host.native_freshness import BuildSnapshot
from batocera_gow.host.native_preparation import open_native_session
from batocera_gow.host.native_remote import NativeError
from batocera_gow.host.settings import HostSettings
from batocera_gow.provenance import INPUT_FILES
from tests.integration.local.build_executable_fixtures import FIXTURES


class LocalImage:
    """Observe immutable local image checks without contacting a Docker daemon."""

    def __init__(
        self, image: str, *, build_id: str = "f" * 32, source: str = "worktree"
    ) -> None:
        """Retain the supplied actual image identity and all inspection requests."""
        self.image: str = image
        self.calls: list[str] = []
        self.labels: dict[str, object] = {
            "org.opencontainers.image.revision": source,
            "org.opencontainers.image.version": "43.1",
            "io.gow.full-x86.cpu-variant": "generic",
            "io.gow.full-x86.display-backend": "xwayland-openbox",
            "io.gow.full-x86.experimental": "true",
            "io.gow.full-x86.input.sha256": "c" * 64,
            "io.gow.full-x86.source.kind": "worktree"
            if source == "worktree"
            else "git",
            "io.gow.full-x86.build-id": build_id,
        }

    def inspect(self, image: str) -> dict[str, object]:
        """Return the actual available immutable identity, not a mutable tag."""
        self.calls.append(image)
        return {"Id": self.image, "Config": {"Labels": self.labels}}

    def save(self, image: str, destination: Path, timeout: float) -> None:
        """Write synthetic archive bytes only at the explicit process seam."""
        assert image == self.image
        assert 0 < timeout <= 300
        destination.write_bytes(b"synthetic image archive")


@pytest.fixture
def built_checkout(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create complete declared inputs and stock-verified committed provenance."""
    root = tmp_path / "checkout"
    for relative in (
        "src/batocera_gow/runtime",
        "build-assets/runtime",
        "tests/assets/input",
    ):
        (root / relative).mkdir(parents=True)
    for name in INPUT_FILES:
        (root / name).write_text("fixture", encoding="utf-8")
    stage = root / "output/runtime"
    (stage / "batocera_gow/runtime").mkdir(parents=True)
    source = b'"""Synthetic runtime module."""\n'
    (root / "src/batocera_gow/runtime/example.py").write_bytes(source)
    (stage / "batocera_gow/runtime/example.py").write_bytes(source)
    manifest = root / "output/build.json"
    manifest.write_text(
        json.dumps(
            {
                "schema": 2,
                "build_id": "f" * 32,
                "source_kind": "worktree",
                "status": "success",
                "inventory_verified": True,
                "release": "43.1",
                "cpu_variant": "generic",
                "display_backend": "xwayland-openbox",
                "local_image": (
                    "batocera-gow-full-experiment:batocera-v43.1-generic-build-"
                    + "f" * 32
                ),
                "image_id": "sha256:" + "a" * 64,
                "adapter_revision": "worktree",
                "input_sha256": "c" * 64,
            }
        ),
        encoding="utf-8",
    )
    return root, manifest, stage


@pytest.mark.parametrize("source", ["b" * 40, "worktree"])
def test_selected_image_accepts_descriptive_source(
    built_checkout: tuple[Path, Path, Path],
    source: str,
) -> None:
    """Source describes the selected build rather than the current checkout."""
    root, manifest, stage = built_checkout
    document = json.loads(manifest.read_text(encoding="utf-8"))
    document["adapter_revision"] = source
    document["source_kind"] = "worktree" if source == "worktree" else "git"
    manifest.write_text(json.dumps(document), encoding="utf-8")
    local = LocalImage("sha256:" + "a" * 64, source=source)
    snapshot = BuildSnapshot.verify(root, manifest, stage, local)
    assert snapshot == BuildSnapshot(root, stage, "sha256:" + "a" * 64, "f" * 32)
    assert local.calls == [snapshot.image]


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "invalid",
        "schema",
        "unverified",
        "build_id",
        "source",
        "local_image",
        "image_id",
    ],
)
def test_malformed_selection_refuses_before_local_image_or_transport(
    built_checkout: tuple[Path, Path, Path],
    damage: str,
) -> None:
    """Invalid selected build records cannot authorize remote activity."""
    root, manifest, stage = built_checkout
    if damage == "missing":
        manifest.unlink()
    elif damage == "invalid":
        manifest.write_text("not JSON", encoding="utf-8")
    else:
        document = json.loads(manifest.read_text(encoding="utf-8"))
        key, value = {
            "schema": ("schema", 1),
            "unverified": ("inventory_verified", False),
            "build_id": ("build_id", "invalid"),
            "source": ("adapter_revision", "invalid"),
            "local_image": ("local_image", "unselected:latest"),
            "image_id": ("image_id", "unselected:latest"),
        }[damage]
        document[key] = value
        manifest.write_text(json.dumps(document), encoding="utf-8")
    local = LocalImage("sha256:" + "a" * 64)
    with pytest.raises(NativeError, match=r"explicit.*build|build.*explicit"):
        BuildSnapshot.verify(root, manifest, stage, local)
    assert local.calls == []


@pytest.mark.parametrize(
    "edit", ["module", "added", "deleted", "mode", "asset", "dependency", "stage"]
)
def test_selected_image_remains_testable_after_checkout_and_stage_edits(
    built_checkout: tuple[Path, Path, Path],
    edit: str,
) -> None:
    """Reopening the public selection seam keeps the existing immutable image."""
    root, manifest, stage = built_checkout
    local = LocalImage("sha256:" + "a" * 64)
    selected = BuildSnapshot.verify(root, manifest, stage, local)
    module = root / "src/batocera_gow/runtime/example.py"
    if edit == "module":
        module.write_bytes(b"changed")
    elif edit == "added":
        (root / "src/added.py").write_bytes(b"added")
    elif edit == "deleted":
        module.unlink()
    elif edit == "mode":
        module.chmod(0o700)
    elif edit == "asset":
        (root / "build-assets/runtime/new.conf").write_bytes(b"new")
    elif edit == "dependency":
        (root / "uv.lock").write_bytes(b"changed")
    else:
        (stage / "batocera_gow/runtime/example.py").write_bytes(b"swapped")
    assert BuildSnapshot.verify(root, manifest, stage, local) == selected
    assert local.calls == [selected.image, selected.image]


def test_wrong_local_image_is_rejected(
    built_checkout: tuple[Path, Path, Path],
) -> None:
    """A mutable tag cannot substitute a different Docker image ID."""
    root, manifest, stage = built_checkout
    with pytest.raises(NativeError, match=r"explicit.*build|build.*explicit"):
        BuildSnapshot.verify(root, manifest, stage, LocalImage("sha256:" + "e" * 64))


@pytest.mark.parametrize(
    "label",
    [
        "org.opencontainers.image.revision",
        "org.opencontainers.image.version",
        "io.gow.full-x86.cpu-variant",
        "io.gow.full-x86.display-backend",
        "io.gow.full-x86.experimental",
        "io.gow.full-x86.input.sha256",
        "io.gow.full-x86.source.kind",
        "io.gow.full-x86.build-id",
    ],
)
@pytest.mark.parametrize("disposition", ["missing", "mismatched"])
def test_local_image_metadata_must_bind_selected_build(
    built_checkout: tuple[Path, Path, Path],
    label: str,
    disposition: str,
) -> None:
    """Exact Docker identity also requires the selected build's labels."""
    root, manifest, stage = built_checkout
    image = "sha256:" + "a" * 64
    local = LocalImage(image)
    if disposition == "missing":
        del local.labels[label]
    else:
        local.labels[label] = "unrelated"
    with pytest.raises(NativeError, match=r"explicit.*build|build.*explicit"):
        BuildSnapshot.verify(root, manifest, stage, local)
    assert local.calls == [image]


@pytest.mark.parametrize("consumer", ["session", "cli"])
def test_native_consumers_use_selected_file_docker_snapshot(
    built_checkout: tuple[Path, Path, Path],
    tmp_path: Path,
    consumer: str,
) -> None:
    """Selected-file Docker reaches freshness without ambient settings rereads."""
    root, manifest, stage = built_checkout
    marker = tmp_path / "docker-request.json"
    docker = FIXTURES / "inspect_docker.py"
    dotenv = tmp_path / "selected.env"
    values = {
        "DOCKER": shlex.join([sys.executable, str(docker), str(marker)]),
        "BATOCERA_GOW_SSH_TARGET": "fixture",
        "BATOCERA_GOW_HOST_ROOT": "/owned",
        "BATOCERA_GOW_BUILD_MANIFEST": str(manifest),
        "BATOCERA_GOW_STOCK_MANIFEST": str(tmp_path / "stock.json"),
        "BATOCERA_GOW_RUNTIME_ROOT": str(stage),
        "BATOCERA_GOW_RENDER_NODE": "/dev/dri/renderD128",
        "BATOCERA_GOW_VIDEO_CAPS": "caps",
        "BATOCERA_GOW_ROMS_ROOT": "/srv/roms",
        "BATOCERA_GOW_BIOS_ROOT": "/srv/bios",
    }
    dotenv.write_text(
        "".join(f"{name}='{value}'\n" for name, value in values.items()),
        encoding="utf-8",
    )
    if consumer == "session":
        settings = HostSettings.resolve(env_file=dotenv, environ={})
        dotenv.write_text("DOCKER=must-not-reread\n", encoding="utf-8")
        with (
            pytest.raises(NativeError, match="explicit batocera-gow-build"),
            open_native_session(
                settings,
                project_root=root,
                enabled=True,
                authorized_target="fixture",
                authorized_root="/owned",
                worker_environment={},
            ),
        ):
            pytest.fail("Invalid local image cannot authorize remote activity")
    else:
        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("BATOCERA_GOW_") and key != "DOCKER"
        }
        result = subprocess.run(  # noqa: S603 - installed command with synthetic explicit settings only.
            [
                sys.executable,
                "-I",
                "-m",
                "batocera_gow.host.native_integration",
                "--env-file",
                str(dotenv),
                "--project-root",
                str(root),
                "run",
                "--authorize-native",
                "--native-authorized-target",
                "fixture",
                "--native-authorized-root",
                "/owned",
            ],
            env=environment,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
        assert result.returncode == 2
        assert "explicit batocera-gow-build" in result.stderr
    assert json.loads(marker.read_bytes()) == [
        "image",
        "inspect",
        "sha256:" + "a" * 64,
    ]
