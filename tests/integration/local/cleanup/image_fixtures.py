"""Tiny original image records and isolated cleanup protocol fixtures."""

import copy
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.output.image_target import object_record, read_record
from batocera_gow.host.output.images import ImageCleanup
from batocera_gow.host.output.records import atomic_record
from batocera_gow.host.output.retention import OutputRetention
from tests.integration.local.output.reference_fixtures import scanner, synthetic_proc


class ImageStore:
    """A bounded daemon protocol fixture, not actual image qualification."""

    def __init__(self) -> None:
        """Start an empty isolated image/reference protocol."""
        self.images: dict[str, dict[str, object]] = {}
        self.containers: list[dict[str, object]] = []
        self.configured: dict[str, str] = {}
        self.complete = True
        self.failure = False
        self.intent: Path | None = None
        self.binding: dict[str, object] = {
            "docker_id": "isolated-daemon",
            "daemon_start": 1,
        }

    def observe(self) -> dict[str, object]:
        """Publish complete fixture observations, including a stable target lifetime."""
        return copy.deepcopy(
            {
                "complete": self.complete,
                "images": list(self.images.values()),
                "containers": self.containers,
                "configured_images": self.configured,
                "target_binding": self.binding,
            }
        )

    def remove(self, expected: Mapping[str, object]) -> dict[str, object]:
        """Require durable intent before simulating an ordinary daemon outcome."""
        assert self.intent is not None
        assert self.intent.is_file()
        identifier = str(expected["Id"])
        if self.failure:
            return {"status": "partial", "available": True}
        del self.images[identifier]
        return {"status": "retired", "available": False}


def image_build(
    root: Path, *, ordinal: str, selection: str = "44"
) -> dict[str, object]:
    """Make tiny original config/composition/preservation records, no fake pass run."""
    identifier = "sha256:" + ordinal * 64
    build_id = ordinal * 32
    directory = root / "output/gow-full-x86" / ("attempt-" + build_id)
    directory.mkdir(parents=True, mode=0o700)
    verification = directory / "verification-tiny"
    verification.mkdir(mode=0o700)
    layers = ["sha256:" + "e" * 64, "sha256:" + ordinal * 64]
    variant, backend = (
        ("v3", "stock-labwc") if selection == "44" else ("generic", "xwayland-openbox")
    )
    config: dict[str, object] = {
        "Cmd": ["/opt/gow-full-x86/frontend.sh"],
        "Entrypoint": [
            "/usr/bin/python3",
            "/opt/gow-full-x86/startup.py",
            "--",
            "/opt/gow-full-x86/entrypoint.sh",
        ],
        "Labels": {
            "org.opencontainers.image.source": "https://github.com/dafrenchyman/batocera-gow-full-x86",
            "org.opencontainers.image.revision": "worktree",
            "org.opencontainers.image.version": selection,
            "io.gow.full-x86.experimental": "true",
            "io.gow.full-x86.build-id": build_id,
            "io.gow.full-x86.source.kind": "worktree",
            "io.gow.full-x86.cpu-variant": variant,
            "io.gow.full-x86.display-backend": backend,
            "io.gow.full-x86.input.sha256": "1" * 64,
            "io.gow.full-x86.input.md5": "1" * 32,
        },
    }
    atomic_record(
        verification / "image-config.json",
        {
            "architecture": "amd64",
            "os": "linux",
            "config": config,
            "rootfs": {"type": "layers", "diff_ids": layers},
        },
    )
    proof = {
        "image": identifier,
        "configuration_verified": True,
        "protected_content_preserved": True,
        "layers": layers,
        "base_image": "sha256:" + "f" * 64,
    }
    atomic_record(verification / "inventory-verification.json", proof)
    manifest: dict[str, object] = {
        "schema": 2,
        "status": "success",
        "image_id": identifier,
        "build_id": build_id,
        "inventory_verified": True,
        "source_kind": "worktree",
        "adapter_revision": "worktree",
        "release": selection,
        "cpu_variant": variant,
        "display_backend": backend,
        "input_sha256": "1" * 64,
        "input_md5": "1" * 32,
        "local_image": "project:build-" + build_id,
        "evidence_root": str(directory.relative_to(root)),
        "preservation": {
            "image": identifier,
            "build_id": build_id,
            "report": "verification-tiny/inventory-verification.json",
            "result": proof,
        },
        "base": {"image_id": "sha256:" + "f" * 64, "layers": layers[:1]},
        "composition": {
            "layers": layers,
            "archives": [],
            "dependency_layer": str((directory / "dependency.tar").relative_to(root)),
            "compiled_layer": str((directory / "compiled.tar").relative_to(root)),
        },
    }
    atomic_record(directory / "build-manifest.json", manifest)
    indexes = root / "output/gow-full-x86/images"
    indexes.mkdir(exist_ok=True)
    atomic_record(indexes / (ordinal * 64 + ".json"), manifest)
    return manifest


def actual_image(root: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    """Read the original tiny producer payload, not an actual Docker image."""
    directory = (
        root / str(manifest["evidence_root"])
        if "evidence_root" in manifest
        else (root / str(manifest["verification"])).parent.parent
    )
    verification = (
        directory / "verification-tiny"
        if "evidence_root" in manifest
        else directory / "verification"
    )
    configuration = read_record(verification / "image-config.json")
    return {
        "Id": manifest["image_id"],
        "Config": configuration["config"],
        "RootFS": {
            "Type": "layers",
            "Layers": object_record(configuration["rootfs"])["diff_ids"],
        },
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [manifest["local_image"]],
        "RepoDigests": [],
        "logical_size": 17,
    }


def image_cleanup(
    root: Path,
    store: ImageStore,
    *,
    history_root: Path | None = None,
    upload_image_id: str | None = None,
) -> ImageCleanup:
    """Supply isolated process/container visibility to the real cleanup policy."""
    output = OutputRetention(root=root, docker=[], environment={})
    visibility = root / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    output.references = scanner(
        root=visibility, proc=proc, system=system, containers=[]
    )
    return ImageCleanup(
        output=output,
        endpoint=store,
        history_root=history_root,
        upload_image_id=upload_image_id,
    )


def stock_base(root: Path, *, ordinal: str) -> dict[str, object]:
    """Retain format2 base producer payloads, without claiming stock qualification."""
    identifier = "sha256:" + ordinal * 64
    build_id = ordinal * 32
    profile = root / "output/gow-full-x86/stock-bases/batocera-v44-v3"
    directory = profile / ("build-" + build_id)
    verification = directory / "verification"
    verification.mkdir(parents=True, mode=0o700)
    layers = ["sha256:" + ordinal * 64, "sha256:" + "e" * 64]
    labels = {
        "org.opencontainers.image.source": "https://github.com/dafrenchyman/batocera-gow-full-x86",
        "org.opencontainers.image.version": "44",
        "io.gow.full-x86.role": "stock-base",
        "io.gow.full-x86.base-format": "2",
        "io.gow.full-x86.build-id": build_id,
        "io.gow.full-x86.input.sha256": "1" * 64,
        "io.gow.full-x86.input.md5": "1" * 32,
    }
    atomic_record(
        verification / "image-config.json",
        {
            "architecture": "amd64",
            "os": "linux",
            "config": {"Labels": labels},
            "rootfs": {"type": "layers", "diff_ids": layers},
        },
    )
    atomic_record(
        verification / "inventory-verification.json",
        {
            "verified_stock_paths": 1,
            "added_paths": 2,
            "image": identifier,
            "layers": layers,
            "share_verified": True,
        },
    )
    relative = directory.relative_to(root)
    manifest: dict[str, object] = {
        "schema": 1,
        "role": "stock-base",
        "build_id": build_id,
        "assembly_format": 2,
        "inventory_schema": 2,
        "selection": {
            "release": "44",
            "cpu_variant": "v3",
            "display_backend": "stock-labwc",
        },
        "input_sha256": "1" * 64,
        "input_md5": "1" * 32,
        "image_id": identifier,
        "layers": layers,
        "local_image": "batocera-gow-stock-base:batocera-v44-v3-build-" + build_id,
        "builder": "sha256:" + "d" * 64,
        "verification": str(relative / "verification/inventory-verification.json"),
        "assembly": str(relative / "assembly/assembly-manifest.json"),
        "stock": str(relative / "assembly/stock-manifest.json"),
        "share": str(relative / "assembly/share-manifest.json"),
        "physical_layers": [
            {"path": str(relative / "layers/stock-000.tar"), "bytes": 10240},
            {"path": str(relative / "layers/stock-share.tar"), "bytes": 10240},
        ],
        "physical_layer_limit_bytes": 9000000000,
    }
    atomic_record(directory / "base-verification.json", manifest)
    return manifest
