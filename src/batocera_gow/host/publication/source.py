"""Read-only selected source directions and preserved notice admission."""

import hashlib
import re
import stat
from pathlib import Path
from urllib.parse import urlsplit

from batocera_gow.builder.inventory.records import INVENTORY_SCHEMA
from batocera_gow.builder.inventory.saved import STOCK_LAYER_BYTES
from batocera_gow.builder.stock.layers import STOCK_BASE_FORMAT
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.policy import (
    STOCK_BASE_REPOSITORY,
    fingerprint,
    provenance,
)
from batocera_gow.host.remote_payload.contracts import SOURCE_URL
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.runtime.selection import ImageSelection


def source_preflight(
    *,
    paths: ProjectPaths,
    producer: dict[str, Json],
    stock: dict[str, Json],
    dependency_recipe: Path | None = None,
) -> dict[str, Json]:
    """Check selected directions and inventory-bound notices without network access.

    Preserved stock proof establishes notice presence, not universal licensing
    clearance. URLs are directions, not a claim that remote source bodies were
    downloaded or that the official binary revision is known.
    """
    role = producer.get("role", "application")
    if role not in {"stock-base", "application"}:
        message = "Unsupported publication source role"
        raise ValueError(message)
    selection = ImageSelection.from_record(
        record(producer.get("selection")) if role == "stock-base" else producer
    )
    input_sha256 = text(producer.get("input_sha256"))
    policy = record(
        decode(
            paths.assert_local("build-assets/publication-sources.json").read_text(
                encoding="utf-8"
            )
        )
    )
    if policy.get("schema") != 1:
        message = "Unsupported publication source directions"
        raise ValueError(message)
    selected = record(record(policy.get("selections")).get(selection.profile))
    if selected.get("input_sha256") != input_sha256:
        message = "Source directions do not identify the selected official input"
        raise ValueError(message)
    guide, instructions = _directions_file(
        paths=paths, reference=text(selected.get("recipient_directions"))
    )
    for field in ("source_tree", "build_directions"):
        url = urlsplit(text(selected.get(field)))
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            message = "Selected source/build directions require public HTTPS URLs"
            raise ValueError(message)
    if selected.get("exact_binary_revision_known") is not False:
        message = "Official binary source revision must retain its unknown limit"
        raise ValueError(message)
    notices = _preserved_notices(stock=stock, selected=selected)
    dependency: dict[str, Json] = {}
    if role == "application":
        reference = text(selected.get("dependency_directions"))
        _, dependency_instructions = _directions_file(paths=paths, reference=reference)
        dependency = {
            "dependency_directions": reference,
            "dependency_instructions": dependency_instructions,
        }
        if dependency_recipe is not None:
            _, recipe = _directions_file(
                paths=paths, reference=str(dependency_recipe.relative_to(paths.root))
            )
            archive_url = text(selected.get("dependency_archive_url"))
            if re.findall(r'url\s*=\s*"(https://[^"\s]+)"\s*;', recipe) != [
                archive_url
            ]:
                message = "Selected dependency source recipe disagrees with directions"
                raise ValueError(message)
            dependency["dependency_archive_url"] = archive_url
            dependency["dependency_recipe"] = str(
                dependency_recipe.relative_to(paths.root)
            )
    return {
        **dependency,
        "recipient_instructions": instructions,
        "recipient_directions": str(guide.relative_to(paths.root)),
        "source_tree": selected["source_tree"],
        "build_directions": selected["build_directions"],
        "preserved_notices": notices,
        "exact_binary_revision_known": False,
        "availability": "directions-only-not-downloaded",
        "license_clearance": "not-universal",
    }


def base_preflight(
    *,
    paths: ProjectPaths,
    selected: Path,
    working_tree: bool | None = None,
) -> dict[str, Json]:
    """Admit retained base metadata and physical sizes, never pull or read layers.

    Original stock-only producers bind official input, assembly, preservation and
    OCI identity. They do not acquire invented application-source provenance.
    """
    selected = paths.assert_local(selected)
    base = record(decode(selected.read_text(encoding="utf-8")))
    selection = ImageSelection.from_record(record(base.get("selection")))
    build_id = text(base.get("build_id"))
    if (
        base.get("schema") != 1
        or type(base.get("schema")) is not int
        or base.get("role") != "stock-base"
        or base.get("assembly_format") != STOCK_BASE_FORMAT
        or base.get("inventory_schema") != INVENTORY_SCHEMA
        or not re.fullmatch("[0-9a-f]{32}", build_id)
    ):
        message = "Unsupported stock-base publication producer record"
        raise ValueError(message)
    generation = paths.assert_local(
        f"output/gow-full-x86/stock-bases/{selection.profile}/build-{build_id}"
    )
    original = record(
        decode((generation / "base-verification.json").read_text(encoding="utf-8"))
    )
    if original != base:
        message = "Selected stock base differs from its original producer record"
        raise ValueError(message)
    layers = sequence(base.get("layers"))
    if not layers or any(fingerprint(item, prefixed=True) != item for item in layers):
        message = "Stock-base ordered layer identities are missing"
        raise ValueError(message)
    if base.get("local_image") != "batocera-gow-stock-base:" + selection.immutable_tag(
        build_id
    ):
        message = "Stock-base immutable local tag disagrees"
        raise ValueError(message)
    config, labels, proof = _base_configuration(
        paths=paths, base=base, selection=selection, generation=generation
    )
    stock = _base_preservation(paths=paths, base=base, selection=selection, proof=proof)
    _physical_layers(paths=paths, base=base)
    source = source_preflight(
        paths=paths,
        producer=base,
        stock=stock,
    )
    source_fields = {"source_kind", "adapter_revision"} & base.keys()
    if source_fields:
        provenance(base)
        if labels.get("io.gow.full-x86.source.kind") != base.get(
            "source_kind"
        ) or labels.get("org.opencontainers.image.revision") != base.get(
            "adapter_revision"
        ):
            message = "Stock-base producer source labels disagree"
            raise ValueError(message)
        if working_tree is not None and base["source_kind"] != (
            "worktree" if working_tree else "git"
        ):
            message = "Stock-base producer source mode does not match publication"
            raise ValueError(message)
    return {
        "role": "stock-base",
        "immutable_reference": STOCK_BASE_REPOSITORY
        + ":"
        + selection.immutable_tag(build_id),
        "producer": base,
        "source": source,
        "configuration": config,
        "consumer_route": "verified-stock-base-build-input",
        "producer_source_metadata": "recorded"
        if source_fields
        else "unavailable-original-stock-producer",
        "registry": "not-contacted",
        "public_visibility": "unverified",
        "anonymous_exact_digest": "unverified",
        "upload_timeout_seconds": 600,
    }


def _preserved_notices(
    *, stock: dict[str, Json], selected: dict[str, Json]
) -> list[Json]:
    """Require concrete notices in the selected preserved stock inventory."""
    notices = sequence(selected.get("preserved_notices"))
    entries = record(stock.get("entries"))
    if not notices:
        message = "Selected stock notices are missing"
        raise ValueError(message)
    for name in notices:
        notice = record(entries.get(text(name)))
        size = notice.get("size")
        if notice.get("type") != stat.S_IFREG or type(size) is not int or size <= 0:
            message = "Selected stock notice is absent from preserved inventory"
            raise ValueError(message)
    return notices


def _base_configuration(
    *,
    paths: ProjectPaths,
    base: dict[str, Json],
    selection: ImageSelection,
    generation: Path,
) -> tuple[dict[str, Json], dict[str, Json], dict[str, Json]]:
    """Bind original stock proof to exact saved configuration and ordered layers."""
    build_id = text(base["build_id"])
    image = fingerprint(base.get("image_id"), prefixed=True)
    layers = sequence(base["layers"])
    proof_path = paths.assert_local(text(base.get("verification")))
    if proof_path.parent != generation / "verification":
        message = "Stock-base proof belongs to a different producer"
        raise ValueError(message)
    proof = record(decode(proof_path.read_text(encoding="utf-8")))
    configuration = proof_path.with_name("image-config.json").read_bytes()
    config = record(decode(configuration.decode("utf-8")))
    labels = record(record(config.get("config")).get("Labels"))
    expected_labels: dict[str, Json] = {
        "org.opencontainers.image.source": SOURCE_URL,
        "io.gow.full-x86.role": "stock-base",
        "io.gow.full-x86.base-format": str(STOCK_BASE_FORMAT),
        "io.gow.full-x86.build-id": build_id,
        "org.opencontainers.image.version": selection.release,
        "io.gow.full-x86.input.sha256": base.get("input_sha256"),
        "io.gow.full-x86.input.md5": base.get("input_md5"),
    }
    if (
        "sha256:" + hashlib.sha256(configuration).hexdigest() != image
        or proof.get("image") != image
        or proof.get("layers") != layers
        or proof.get("share_verified") is not True
        or record(config.get("rootfs")).get("diff_ids") != layers
        or config.get("architecture") != "amd64"
        or config.get("os") != "linux"
        or record(config.get("config")).get("Entrypoint") != []
        or record(config.get("config")).get("Cmd") != []
        or any(labels.get(key) != value for key, value in expected_labels.items())
    ):
        message = "Stock-base configuration/proof/ordered layers disagree"
        raise ValueError(message)
    return config, labels, proof


def _base_preservation(
    *,
    paths: ProjectPaths,
    base: dict[str, Json],
    selection: ImageSelection,
    proof: dict[str, Json],
) -> dict[str, Json]:
    """Bind preserved stock and SHARE to the selected official assembly input."""
    release_file = (
        "release.json" if selection.release == "43.1" else "release-v44-v3.json"
    )
    release = record(
        decode((paths.root / "build-assets" / release_file).read_text(encoding="utf-8"))
    )
    if (
        base.get("input_sha256") != release.get("compressed_sha256")
        or base.get("input_md5") != release.get("compressed_md5")
        or ImageSelection.from_record(release) != selection
    ):
        message = "Stock-base official input selection disagrees"
        raise ValueError(message)
    stock = record(
        decode(paths.assert_local(text(base.get("stock"))).read_text(encoding="utf-8"))
    )
    assembly = record(
        decode(
            paths.assert_local(text(base.get("assembly"))).read_text(encoding="utf-8")
        )
    )
    share = record(
        decode(paths.assert_local(text(base.get("share"))).read_text(encoding="utf-8"))
    )
    if (
        assembly.get("input_sha256") != base.get("input_sha256")
        or assembly.get("input_md5") != base.get("input_md5")
        or ImageSelection.from_record(assembly) != selection
        or share.get("schema") != INVENTORY_SCHEMA
        or not record(share.get("entries"))
    ):
        message = "Stock-base assembly/SHARE provenance disagrees"
        raise ValueError(message)
    if stock.get("schema") != INVENTORY_SCHEMA or proof.get(
        "verified_stock_paths"
    ) != len(record(stock.get("entries"))):
        message = "Stock-base preservation inventory disagrees"
        raise ValueError(message)
    return stock


def _physical_layers(*, paths: ProjectPaths, base: dict[str, Json]) -> None:
    """Observe actual physical layer sizes without reading their bodies."""
    layers = sequence(base["layers"])
    physical = sequence(base.get("physical_layers"))
    if (
        len(physical) != len(layers)
        or base.get("physical_layer_limit_bytes") != STOCK_LAYER_BYTES
    ):
        message = "Stock-base physical layer layout disagrees"
        raise ValueError(message)
    for raw in physical:
        layer = record(raw)
        raw_path = paths.root / text(layer.get("path"))
        path = paths.assert_local(raw_path)
        size = layer.get("bytes")
        if (
            raw_path != path
            or not path.is_file()
            or type(size) is not int
            or not 0 < size <= STOCK_LAYER_BYTES
            or path.stat().st_size != size
        ):
            message = "Physical stock layer is missing, changed or exceeds upload limit"
            raise ValueError(message)


def _directions_file(*, paths: ProjectPaths, reference: str) -> tuple[Path, str]:
    """Read a contained bounded recipient guide and validate an optional heading."""
    filename, _, fragment = reference.partition("#")
    raw = paths.root / filename
    guide = paths.assert_local(raw)
    if raw != guide or not guide.is_file():
        message = "Selected recipient source directions are unavailable"
        raise ValueError(message)
    with guide.open("rb") as stream:
        data = stream.read(64 * 1024 + 1)
    if len(data) > 64 * 1024 or not data.strip():
        message = "Selected source directions are empty or exceed their bound"
        raise ValueError(message)
    instructions = data.decode("utf-8")
    headings = {
        re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-")
        for heading in re.findall(r"^#+ (.+)$", instructions, re.MULTILINE)
    }
    if fragment and fragment not in headings:
        message = "Selected dependency source heading is unavailable"
        raise ValueError(message)
    return guide, instructions
