"""Independent exact stock-base records for both existing profile parameters."""

import hashlib
import json
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.remote_payload.json_data import Json, record
from batocera_gow.runtime.selection import profile_selection

from .fixtures import save


@pytest.fixture(params=["batocera-v43.1-generic", "batocera-v44-v3"])
def base_input(
    tmp_path: Path, request: pytest.FixtureRequest
) -> tuple[ProjectPaths, Path, Path]:
    """Supply exact stock-only config, original proof and physical files."""
    (tmp_path / ".git").mkdir()
    selection = profile_selection(str(request.param))
    build_id = "8" * 32
    generation = (
        tmp_path
        / "output/gow-full-x86/stock-bases"
        / selection.profile
        / ("build-" + build_id)
    )
    layer = generation / "layers/stock.tar"
    layer.parent.mkdir(parents=True)
    layer.write_bytes(b"owned physical stock layer")
    diffid = "sha256:" + hashlib.sha256(layer.read_bytes()).hexdigest()
    labels: dict[str, Json] = {
        "org.opencontainers.image.source": "https://github.com/dafrenchyman/batocera-gow-full-x86",
        "io.gow.full-x86.role": "stock-base",
        "io.gow.full-x86.base-format": "2",
        "io.gow.full-x86.build-id": build_id,
        "org.opencontainers.image.version": selection.release,
        "io.gow.full-x86.input.sha256": "4" * 64,
        "io.gow.full-x86.input.md5": "5" * 32,
    }
    configuration: dict[str, Json] = {
        "architecture": "amd64",
        "os": "linux",
        "config": {
            "User": "0",
            "WorkingDir": "/",
            "Env": [
                "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
            ],
            "Entrypoint": [],
            "Cmd": [],
            "Labels": labels,
        },
        "rootfs": {"type": "layers", "diff_ids": [diffid]},
    }
    encoded = json.dumps(configuration, sort_keys=True, separators=(",", ":")).encode()
    image = "sha256:" + hashlib.sha256(encoded).hexdigest()
    verification = generation / "verification/inventory-verification.json"
    save(
        verification,
        {
            "image": image,
            "layers": [diffid],
            "share_verified": True,
            "verified_stock_paths": 1,
        },
    )
    verification.with_name("image-config.json").write_bytes(encoded)
    stock = generation / "stock-manifest.json"
    save(stock, {"schema": 2, "entries": {"/NOTICE": {"type": 32768, "size": 12}}})
    assembly = generation / "assembly-manifest.json"
    save(
        assembly,
        {
            **selection.record(),
            "input_sha256": "4" * 64,
            "input_md5": "5" * 32,
        },
    )
    share = generation / "share-manifest.json"
    save(share, {"schema": 2, "entries": {"/": {"type": 16384}}})
    base: dict[str, Json] = {
        "schema": 1,
        "role": "stock-base",
        "build_id": build_id,
        "assembly_format": 2,
        "inventory_schema": 2,
        "selection": record(selection.record()),
        "input_sha256": "4" * 64,
        "input_md5": "5" * 32,
        "image_id": image,
        "layers": [diffid],
        "local_image": "batocera-gow-stock-base:" + selection.immutable_tag(build_id),
        "verification": str(verification.relative_to(tmp_path)),
        "stock": str(stock.relative_to(tmp_path)),
        "assembly": str(assembly.relative_to(tmp_path)),
        "share": str(share.relative_to(tmp_path)),
        "physical_layers": [
            {"path": str(layer.relative_to(tmp_path)), "bytes": layer.stat().st_size}
        ],
        "physical_layer_limit_bytes": 9_000_000_000,
    }
    selected = generation / "base-verification.json"
    save(selected, base)
    release_file = (
        "release.json" if selection.release == "43.1" else "release-v44-v3.json"
    )
    save(
        tmp_path / "build-assets" / release_file,
        {
            **selection.record(),
            "compressed_sha256": "4" * 64,
            "compressed_md5": "5" * 32,
        },
    )
    (tmp_path / "SOURCE.md").write_text(
        "Recipient source and build directions.\n", encoding="utf-8"
    )
    save(
        tmp_path / "build-assets/publication-sources.json",
        {
            "schema": 1,
            "selections": {
                selection.profile: {
                    "input_sha256": "4" * 64,
                    "recipient_directions": "SOURCE.md",
                    "source_tree": "https://example.invalid/source",
                    "build_directions": "https://example.invalid/build",
                    "exact_binary_revision_known": False,
                    "preserved_notices": ["/NOTICE"],
                }
            },
        },
    )
    state = tmp_path / "remote-model.json"
    save(
        state,
        {
            "registry": {},
            "images": {image: image},
            "calls": [],
            "digest": "sha256:" + "c" * 64,
            "base_configuration": configuration,
            "base_registry_manifest": {
                "schemaVersion": 2,
                "config": {"digest": image},
                "layers": [{"digest": "sha256:" + "d" * 64, "size": 42}],
            },
            "allow_anonymous": True,
            "package_metadata": {
                "name": "batocera-gow-stock-base",
                "package_type": "container",
                "visibility": "public",
            },
        },
    )
    return ProjectPaths(tmp_path), selected, state
