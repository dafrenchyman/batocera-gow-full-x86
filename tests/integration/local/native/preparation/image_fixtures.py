"""Selected local image identities and a complete synthetic build selection."""

import json
from pathlib import Path

import pytest

from batocera_gow.provenance import INPUT_FILES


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
