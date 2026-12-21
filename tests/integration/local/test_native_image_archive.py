"""Exercise delivery format admission with real bounded nested TAR archives."""

import io
import json
import tarfile
import zlib

import pytest

from batocera_gow.host import native_image_archive
from batocera_gow.host.native_image_archive import (
    ImageArchive,
    ImageArchiveError,
    admit_producer_metadata,
)


def image_archive_bytes(layer: bytes) -> bytes:
    """Wrap independently supplied bytes in the maintained legacy save layout."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        info = tarfile.TarInfo("layer/layer.tar")
        info.size = len(layer)
        archive.addfile(info, io.BytesIO(layer))
        config = tarfile.TarInfo("config.json")
        config.size = 2
        archive.addfile(config, io.BytesIO(b"{}"))
        manifest = json.dumps(
            [
                {
                    "Config": "config.json",
                    "RepoTags": [],
                    "Layers": ["layer/layer.tar"],
                }
            ]
        ).encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(manifest)
        archive.addfile(info, io.BytesIO(manifest))
    return output.getvalue()


@pytest.mark.parametrize("chunk_size", [1, 511, 65536])
def test_delivery_format_counts_real_uncompressed_pax_layer_growth(
    chunk_size: int,
) -> None:
    """Block rounding and inode charges include small files and extended paths."""
    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode="w", format=tarfile.PAX_FORMAT) as archive:
        info = tarfile.TarInfo("usr/" + "x" * 160)
        info.size = 3
        archive.addfile(info, io.BytesIO(b"abc"))
        link = tarfile.TarInfo("usr/link")
        link.type, link.linkname = tarfile.SYMTYPE, info.name
        archive.addfile(link)
    data = image_archive_bytes(layer.getvalue())
    admitted = ImageArchive(layer_count=1)
    for offset in range(0, len(data), chunk_size):
        admitted.feed(data[offset : offset + chunk_size])
    assert admitted.finish() == {
        "format": "legacy-uncompressed-sparse-free",
        "layers": 1,
        "entries": 3,
        "file_bytes": 3,
        "allocated_file_bytes": 4096,
    }


@pytest.mark.parametrize(
    "kind", ["compressed", "gnu-sparse", "pax-sparse", "truncated"]
)
def test_delivery_format_refuses_inner_expansion_and_incomplete_layers(
    kind: str,
) -> None:
    """The raw/wire envelope cannot admit sparse or compressed nested expansion."""
    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode="w", format=tarfile.PAX_FORMAT) as archive:
        info = tarfile.TarInfo("huge")
        if kind == "gnu-sparse":
            info.type = tarfile.GNUTYPE_SPARSE
        if kind == "pax-sparse":
            info.pax_headers = {"GNU.sparse.realsize": str(1024**4)}
        archive.addfile(info)
    raw = layer.getvalue()
    if kind == "compressed":
        raw = zlib.compress(raw)
    elif kind == "truncated":
        raw = raw[:512]
    admitted = ImageArchive(layer_count=1)

    def consume() -> None:
        admitted.feed(image_archive_bytes(raw))
        admitted.finish()

    with pytest.raises(ImageArchiveError):
        consume()


@pytest.mark.parametrize("compressed", [False, True])
def test_docker_save_blob_paths_admit_only_selected_uncompressed_layers(
    *,
    compressed: bool,
) -> None:
    """Modern Docker's legacy manifest can name exact uncompressed DiffID blobs."""
    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode="w") as archive:
        info = tarfile.TarInfo("file")
        info.size = 3
        archive.addfile(info, io.BytesIO(b"abc"))
    identity = "sha256:" + "a" * 64
    name = "blobs/sha256/" + "a" * 64
    raw = zlib.compress(layer.getvalue()) if compressed else layer.getvalue()
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        info = tarfile.TarInfo(name)
        info.size = len(raw)
        archive.addfile(info, io.BytesIO(raw))
        config = tarfile.TarInfo("config.json")
        config.size = 2
        archive.addfile(config, io.BytesIO(b"{}"))
        manifest = json.dumps(
            [
                {
                    "Config": "config.json",
                    "Layers": [name],
                }
            ]
        ).encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(manifest)
        archive.addfile(info, io.BytesIO(manifest))
    admitted = ImageArchive(layer_count=1, expected_layers=(identity,))
    if compressed:
        with pytest.raises(ImageArchiveError, match="Incomplete image TAR"):
            admitted.feed(output.getvalue())
    else:
        admitted.feed(output.getvalue())
        assert admitted.finish()["file_bytes"] == 3


def test_archive_manifest_refuses_unvalidated_compressed_metadata() -> None:
    """Even a small compressed blob cannot become a layer through a late manifest."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        compressed = zlib.compress(b"\0" * 100000)
        name = "blobs/sha256/" + "b" * 64
        info = tarfile.TarInfo(name)
        info.size = len(compressed)
        archive.addfile(info, io.BytesIO(compressed))
        config = tarfile.TarInfo("config.json")
        config.size = 2
        archive.addfile(config, io.BytesIO(b"{}"))
        manifest = json.dumps(
            [
                {
                    "Config": "config.json",
                    "Layers": [name],
                }
            ]
        ).encode()
        info = tarfile.TarInfo("manifest.json")
        info.size = len(manifest)
        archive.addfile(info, io.BytesIO(manifest))
    admitted = ImageArchive(layer_count=1, expected_layers=("sha256:" + "a" * 64,))
    with pytest.raises(ImageArchiveError, match="admitted layer TARs"):
        admitted.feed(output.getvalue())


def tar_record(name: str, data: bytes, kind: bytes = tarfile.REGTYPE) -> bytes:
    """Produce a complete actual GNU TAR record, including extended long names."""
    member = tarfile.TarInfo(name)
    member.size, member.type = len(data), kind
    return member.tobuf(format=tarfile.GNU_FORMAT) + data + b"\0" * (-len(data) % 512)


def pax_record(key: str, value: str) -> bytes:
    """Frame one real local PAX field independently of the admission parser."""
    payload = (key + "=" + value + "\n").encode()
    length = len(payload) + 2
    while len(str(length)) + 1 + len(payload) != length:
        length = len(str(length)) + 1 + len(payload)
    body = str(length).encode() + b" " + payload
    return tar_record("extended", body, tarfile.XHDTYPE)


def plain_layer(*names: str) -> bytes:
    """Write real zero-length files whose parents TAR extraction must materialize."""
    return b"".join(tar_record(name, b"") for name in names) + b"\0" * 1024


def saved_records(layer: bytes, extra: bytes = b"") -> bytes:
    """Keep a valid immutable manifest before adversarial replacement records."""
    manifest = json.dumps(
        [
            {
                "Config": "config.json",
                "Layers": ["layer/layer.tar"],
                "RepoTags": [],
            }
        ]
    ).encode()
    return (
        tar_record("config.json", b"{}")
        + tar_record("layer/layer.tar", layer)
        + tar_record("manifest.json", manifest)
        + extra
        + b"\0" * 1024
    )


@pytest.mark.parametrize(
    "alias", ["././manifest.json", "x/./manifest.json", ".//manifest.json"]
)
def test_consumer_normalized_manifest_alias_cannot_replace_admitted_manifest(
    alias: str,
) -> None:
    """Docker path cleaning cannot select a compressed JSON-labelled hidden layer."""
    replacement = json.dumps(
        [{"Config": "config.json", "Layers": ["compressed.json"]}]
    ).encode()
    extra = tar_record("compressed.json", zlib.compress(b"\0" * 4096))
    extra += tar_record(alias, replacement)
    admitted = ImageArchive(layer_count=1)
    with pytest.raises(ImageArchiveError):
        admitted.feed(saved_records(plain_layer("file"), extra))


@pytest.mark.parametrize("order", ["gnu-pax", "pax-gnu", "repeated-pax"])
def test_conflicting_extended_names_refuse_before_consumer_precedence_can_differ(
    order: str,
) -> None:
    """The admitted subset never guesses between Python and Go extension precedence."""
    gnu = tar_record("././@LongLink", b"manifest.json\0", tarfile.GNUTYPE_LONGNAME)
    pax = pax_record("path", "innocent.json")
    if order == "gnu-pax":
        extensions = gnu + pax
    elif order == "pax-gnu":
        extensions = pax + gnu
    else:
        extensions = pax + pax_record("uid", "1000")
    replacement = json.dumps(
        [{"Config": "config.json", "Layers": ["compressed.json"]}]
    ).encode()
    extra = tar_record("compressed.json", zlib.compress(b"\0" * 4096))
    extra += extensions + tar_record("manifest.json", replacement)
    admitted = ImageArchive(layer_count=1)
    with pytest.raises(ImageArchiveError):
        admitted.feed(saved_records(plain_layer("file"), extra))


def test_implied_parent_directories_are_charged_before_accepting_file_header() -> None:
    """Two headers needing six filesystem objects cannot fit a five-object grant."""
    admitted = ImageArchive(layer_count=1, entry_limit=5)
    with pytest.raises(ImageArchiveError):
        admitted.feed(saved_records(plain_layer("a0/b0/file", "a1/b1/file")))
    admitted = ImageArchive(layer_count=1)
    admitted.feed(saved_records(plain_layer("a/b/file")))
    assert admitted.finish()["entries"] == 3


def test_cumulative_retained_name_memory_is_bounded_before_insertion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Several individually small extended names still exhaust a finite global grant."""
    extra = b"".join(
        tar_record("m" * 100 + str(index) + ".json", b"{}") for index in range(4)
    )
    data = saved_records(plain_layer("leaf"), extra)
    monkeypatch.setattr(native_image_archive, "_NAME_MEMORY_BYTES", 512)
    admitted = ImageArchive(layer_count=1)
    admitted.feed(data)
    assert admitted.finish()["entries"] == 1
    monkeypatch.setattr(native_image_archive, "_NAME_MEMORY_BYTES", 256)
    admitted = ImageArchive(layer_count=1)
    with pytest.raises(ImageArchiveError):
        admitted.feed(data)


def test_retained_container_positions_are_bounded_even_for_short_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bound Python container overhead separately from retained string bytes."""
    monkeypatch.setattr(native_image_archive, "_TRACKED_NAME_POSITIONS", 8)
    admitted = ImageArchive(layer_count=1)
    admitted.feed(saved_records(plain_layer("leaf")))
    assert admitted.finish()["entries"] == 1
    admitted = ImageArchive(layer_count=1)
    with pytest.raises(ImageArchiveError):
        admitted.feed(saved_records(plain_layer("a/b/file")))


def test_literal_posix_backslash_and_single_leading_dot_remain_valid() -> None:
    """Canonical admission does not reinterpret legitimate Nix filename characters."""
    admitted = ImageArchive(layer_count=1)
    admitted.feed(saved_records(plain_layer(r"./nix/store/unit\\x2dname")))
    assert admitted.finish()["entries"] == 3


def test_representative_stock_dependency_and_runtime_paths_fit_normal_budget() -> None:
    """Repeated real TAR hierarchies charge shared parents once within each layer."""
    paths: list[str] = []
    for index in range(128):
        paths.extend(
            (
                f"usr/lib/python3.14/site-packages/package_{index}/module.py",
                f"nix/store/{'0' * 32}-package_{index}/lib/library.so",
                f"opt/gow-full-x86/batocera_gow/runtime/module_{index}.py",
                f"usr/share/locale/fr/LC_MESSAGES/catalogue_{index}.mo",
            )
        )
    admitted = ImageArchive(layer_count=1)
    admitted.feed(saved_records(plain_layer(*paths)))
    facts = admitted.finish()
    assert facts["entries"] == 910
    assert facts["file_bytes"] == facts["allocated_file_bytes"] == 0


@pytest.mark.parametrize("reverse", [False, True])
def test_cross_layer_non_directory_ancestors_cannot_hide_implied_growth(
    *,
    reverse: bool,
) -> None:
    """Physical order cannot permit creation through another layer's symlink."""
    link = tarfile.TarInfo("alias")
    link.type, link.linkname = tarfile.SYMTYPE, "target/deeper"
    first = link.tobuf(format=tarfile.GNU_FORMAT) + b"\0" * 1024
    layers = [("l0/layer.tar", first), ("l1/layer.tar", plain_layer("alias/file"))]
    if reverse:
        layers.reverse()
    manifest = json.dumps(
        [
            {
                "Config": "config.json",
                "Layers": ["l0/layer.tar", "l1/layer.tar"],
            }
        ]
    ).encode()
    raw = tar_record("config.json", b"{}")
    raw += b"".join(tar_record(name, data) for name, data in layers)
    raw += tar_record("manifest.json", manifest) + b"\0" * 1024
    admitted = ImageArchive(layer_count=2)
    with pytest.raises(ImageArchiveError):
        admitted.feed(raw)


@pytest.mark.parametrize("config", ["layer/layer.tar", "missing.json"])
def test_manifest_config_cannot_select_unbounded_layer_data_or_missing_metadata(
    config: str,
) -> None:
    """Docker's config reader receives only an actually parsed bounded metadata file."""
    manifest = json.dumps([{"Config": config, "Layers": ["layer/layer.tar"]}]).encode()
    raw = tar_record("layer/layer.tar", plain_layer("leaf"))
    raw += tar_record("manifest.json", manifest) + b"\0" * 1024
    admitted = ImageArchive(layer_count=1)
    with pytest.raises(ImageArchiveError):
        admitted.feed(raw)


def test_manifest_before_config_waits_until_all_members_are_checked() -> None:
    """Forward references remain safe because validation precedes the TAR terminator."""
    manifest = json.dumps(
        [{"Config": "config.json", "Layers": ["layer/layer.tar"]}]
    ).encode()
    raw = tar_record("manifest.json", manifest) + tar_record("config.json", b"{}")
    raw += tar_record("layer/layer.tar", plain_layer("leaf")) + b"\0" * 1024
    admitted = ImageArchive(layer_count=1)
    admitted.feed(raw)
    assert admitted.finish()["entries"] == 1


def test_immutable_image_delivery_cannot_overwrite_protected_mutable_tags() -> None:
    """Saving by exact image ID has no authority to move unrelated daemon tags."""
    manifest = json.dumps(
        [
            {
                "Config": "config.json",
                "Layers": ["layer/layer.tar"],
                "RepoTags": ["protected/current:keep"],
            }
        ]
    ).encode()
    raw = tar_record("config.json", b"{}") + tar_record(
        "layer/layer.tar", plain_layer("leaf")
    )
    raw += tar_record("manifest.json", manifest) + b"\0" * 1024
    admitted = ImageArchive(layer_count=1)
    with pytest.raises(ImageArchiveError):
        admitted.feed(raw)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema", True),
        ("diff_ids", ["sha256:" + "e" * 64]),
        ("layers", []),
        ("layers", [{"retained_positions": True}]),
        ("layer:retained_positions", True),
        ("layer:retained_name_bytes", -1),
        ("layer:charged_objects", 262145),
        ("layer:archive_bytes", "10240"),
        ("layer:max_path_parts", 129),
    ],
)
def test_producer_metadata_binds_ordered_additions_and_counts_parents(
    field: str,
    value: object,
) -> None:
    """Durable producer facts admit without opening any image archive."""
    build: dict[str, object] = {
        "image_id": "sha256:" + "a" * 64,
        "build_id": "b" * 32,
        "base": {
            "layers": ["sha256:" + "c" * 64],
            "physical_layers": [{"bytes": 10240}],
        },
        "preservation": {
            "result": {
                "layers": ["sha256:" + "c" * 64, "sha256:" + "d" * 64],
                "archive_metadata": {
                    "schema": 1,
                    "path_grammar": "canonical-posix-4096-128-v1",
                    "image": "sha256:" + "a" * 64,
                    "build_id": "b" * 32,
                    "diff_ids": ["sha256:" + "d" * 64],
                    "layers": [
                        {
                            "retained_name_bytes": 7,
                            "retained_positions": 2,
                            "charged_objects": 2,
                            "max_path_bytes": 5,
                            "max_path_parts": 2,
                            "archive_bytes": 10240,
                        }
                    ],
                },
            },
        },
    }
    stock: dict[str, object] = {
        "entries": {"/": {"type": 16384}, "/usr/file": {"type": 32768}},
    }
    admitted = admit_producer_metadata(
        build=build,
        stock=stock,
        expected_layers=[
            "sha256:" + "c" * 64,
            "sha256:" + "d" * 64,
        ],
    )
    assert admitted["parser_memory_bytes"] == 671088640
    assert admitted["charged_objects"] >= 4
    assert admitted["archive_bytes_upper"] >= 20480
    preservation = build["preservation"]
    assert isinstance(preservation, dict)
    result = preservation["result"]
    assert isinstance(result, dict)
    metadata = result["archive_metadata"]
    assert isinstance(metadata, dict)
    if field.startswith("layer:"):
        layers = metadata["layers"]
        assert isinstance(layers, list)
        layer = layers[0]
        assert isinstance(layer, dict)
        layer[field.removeprefix("layer:")] = value
    else:
        metadata[field] = value
    with pytest.raises(ImageArchiveError):
        admit_producer_metadata(
            build=build,
            stock=stock,
            expected_layers=[
                "sha256:" + "c" * 64,
                "sha256:" + "d" * 64,
            ],
        )
