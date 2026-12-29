"""Modeled immutable images, target ownership and local build provenance."""

import gzip
import json
from collections.abc import Mapping
from pathlib import Path

import pytest

import batocera_gow.common.images as native_images
from batocera_gow.common.records import NativeError, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.provenance import INPUT_FILES
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.emulators.media.roots import ContentRoots
from batocera_gow.runtime.integration_cases import (
    INTEGRATION_MANIFEST_LABEL,
    manifest_versions_label,
)
from batocera_gow.runtime.selection import ImageSelection, profile_selection
from tests.integration.local.native.validation.audio.fixtures import audio_health


class Images:
    """Supply a local immutable image and synthetic save archive without Docker."""

    def __init__(self, build_id: str = "f" * 32) -> None:
        """Observe only explicit saves through the local process boundary."""
        self.saves: int = 0
        self.build_id: str = build_id
        # Shared modeled daemon also serves fixtures exercising v44-only cases.
        self.integration_label: str | None = manifest_versions_label(
            profile_selection("batocera-v44-v3")
        )

    def inspect(self, image: str) -> dict[str, object]:
        """Observe only the requested immutable image."""
        return {
            "Id": image,
            "RootFS": {
                "Type": "layers",
                "Layers": ["sha256:" + "b" * 64, "sha256:" + "d" * 64],
            },
            "Architecture": "amd64",
            "Os": "linux",
            "Config": {
                "Labels": {
                    "org.opencontainers.image.revision": "worktree",
                    "org.opencontainers.image.version": "43.1",
                    "io.gow.full-x86.cpu-variant": "generic",
                    "io.gow.full-x86.display-backend": "xwayland-openbox",
                    "io.gow.full-x86.experimental": "true",
                    "io.gow.full-x86.input.sha256": "c" * 64,
                    "io.gow.full-x86.source.kind": "worktree",
                    "io.gow.full-x86.build-id": self.build_id,
                    **(
                        {INTEGRATION_MANIFEST_LABEL: self.integration_label}
                        if self.integration_label is not None
                        else {}
                    ),
                }
            },
        }

    def save(self, image: str, destination: Path, timeout: float) -> None:
        """Write harmless archive bytes through the local process boundary."""
        assert image == "sha256:" + "a" * 64
        assert 0 < timeout <= 300
        self.saves += 1
        destination.write_bytes(
            gzip.compress(b"synthetic docker-save archive", compresslevel=1, mtime=0)
        )


class Target:
    """Model exact images and independently owned state at the transport seam."""

    target_kind = "ssh"
    target = "test-target"
    target_identity: Mapping[str, str] | None = None

    def __init__(
        self,
        *,
        present: bool = False,
        failure: str = "",
        images: LocalImages | None = None,
    ) -> None:
        """Retain independent foreign state and injected boundary failures."""
        self.present: bool = present
        self.images: LocalImages = Images() if images is None else images
        self.failure: str = failure
        self.states: dict[str, str] = {"foreign-state": "foreign-owner"}
        self.actions: list[str] = []
        self.loads: int = 0
        self.preflight_protected: list[object] = []

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Expose state and integrity results independently of host sequencing."""
        assert timeout > 0
        action = text(value["action"])
        self.actions.append(action)
        if action in ("preflight", "image_preflight"):
            self.preflight_protected.append(value["protected"])
            return {"wolf_id": "f" * 64, "root_pin": [1, 2, 3, 4, 5]}
        if action == "image_capacity":
            return {
                "observations": {"fixture": "external-capacity"},
                "admission": {"phases": value["storage_phases"]},
            }
        if action == "snapshot":
            return {
                "health": {
                    "wolf_id": "f" * 64,
                    "wolf_started": "fixture-start",
                    "wolf_running": self.failure != "busy",
                    "pulse_socket": True,
                    "pulse_audio": audio_health(),
                },
                "session_count": 1 if self.failure == "busy" else 0,
                "lobbies": [],
                "containers": [],
            }
        if action == "image_status":
            return {
                "present": self.present,
                "image": value["image"],
                "identity": native_images.image_identity(
                    self.images.inspect(text(value["image"]))
                ),
            }
        return self._owned_request(value, action)

    def _owned_request(
        self, value: dict[str, object], action: str
    ) -> dict[str, object]:
        """Model only owner-validated transfer and disposable-state operations."""
        name = text(value["case_id"])
        owner = text(value["token"])
        if action == "image_allocate":
            if name in self.states:
                msg = "Owned allocation already exists"
                raise NativeError(msg)
            self.states[name] = owner
            if self.failure == "lost-allocation" or (
                self.failure == "lost-transfer-allocation"
                and name != "native-session-reservation"
            ):
                msg = "Allocation response lost after remote creation"
                raise NativeError(msg)
            return {"pin": {"owner": owner}}
        if self.states.get(name) != owner:
            msg = "Foreign state must survive"
            raise NativeError(msg)
        if action == "image_remove_state" and value.get("receipt_only") is True:
            return {"entered": False}
        if action == "image_remove_state":
            if (
                self.failure in ("cleanup", "pipeline-cleanup")
                and name != "native-session-reservation"
            ):
                msg = "Owned cleanup unresolved"
                raise NativeError(msg)
            del self.states[name]
            return {"removed": True}
        msg = "Unexpected preparation effect"
        raise AssertionError(msg)

    def stream_image(
        self, images: LocalImages, value: dict[str, object], timeout: float
    ) -> dict[str, object]:
        """Model the expensive stream only for session ownership decisions."""
        assert timeout > 0
        assert images.inspect(text(value["image"]))["Id"] == value["image"]
        self.actions.append("image_stream")
        if self.failure in ("pipeline", "pipeline-cleanup"):
            message = "Transfer interrupted after allocation"
            raise NativeError(message)
        self.loads += 1
        self.present = True
        return {
            "image": "sha256:" + "e" * 64
            if self.failure == "identity"
            else value["image"],
            "identity": native_images.image_identity(
                self.images.inspect(text(value["image"]))
            ),
        }


@pytest.fixture
def session_inputs(
    tmp_path: Path,
) -> tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts]:
    """Create matching real local provenance and explicit borrowed dependencies."""
    root = tmp_path / "checkout"
    for relative in (
        "src/batocera_gow/runtime",
        "build-assets/runtime",
        "tests/assets/input",
    ):
        (root / relative).mkdir(parents=True)
    for name in INPUT_FILES:
        (root / name).write_text("synthetic", encoding="utf-8")
    stage = root / "output/runtime"
    stage.mkdir(parents=True)
    image = "sha256:" + "a" * 64
    images = Images()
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
                "image_id": image,
                "adapter_revision": "worktree",
                "input_sha256": "c" * 64,
            }
        ),
        encoding="utf-8",
    )
    producer = json.loads(manifest.read_text(encoding="utf-8"))
    producer["base"] = {
        "layers": ["sha256:" + "b" * 64],
        "physical_layers": [{"bytes": 10240}],
    }
    producer["preservation"] = {
        "result": {
            "layers": ["sha256:" + "b" * 64, "sha256:" + "d" * 64],
            "archive_metadata": {
                "schema": 1,
                "path_grammar": "canonical-posix-4096-128-v1",
                "image": image,
                "build_id": "f" * 32,
                "diff_ids": ["sha256:" + "d" * 64],
                "layers": [
                    {
                        "retained_name_bytes": 1,
                        "retained_positions": 1,
                        "charged_objects": 1,
                        "max_path_bytes": 1,
                        "max_path_parts": 1,
                        "archive_bytes": 10240,
                    }
                ],
            },
        }
    }
    (stage.parent / "build-manifest.json").write_text(
        json.dumps(producer), encoding="utf-8"
    )
    (stage.parent / "stock-manifest.json").write_text(
        json.dumps({"entries": {"/": {"type": 16384}}}), encoding="utf-8"
    )
    snapshot = BuildSnapshot.verify(root, manifest, stage, images)
    config = NativeConfig(
        image,
        "worktree",
        "c" * 64,
        ContentRoots("/srv/roms", "/srv/bios"),
        {
            "/opt/gow-full-x86/example.py": {
                "type": 32768,
                "mode": 0o644,
                "uid": 0,
                "gid": 0,
                "mtime_ns": 0,
                "xattrs": {},
                "size": 1,
            }
        },
        "/dev/dri/renderD128",
        "caps",
        project_root=Path.cwd(),
        catalog=load_catalog(),
        target_kind="ssh",
        target="test-target",
        target_identity=None,
        image_selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
        build_id="f" * 32,
    )
    artifacts = Artifacts(tmp_path / "evidence", "a" * 32)
    return snapshot, config, images, artifacts
