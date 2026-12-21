"""Admit real additive TARs without extracting or reading protected payloads."""

import base64
import hashlib
import io
import json
import os
import stat
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder.assemble import extract_archive
from batocera_gow.builder.inventory import (
    admit_additive_layers,
    verify_derived_archive,
)
from batocera_gow.host.native_image_archive import (
    ImageArchive,
    ImageArchiveError,
    admit_producer_metadata,
)


def directory(name: str) -> tarfile.TarInfo:
    """Create independently specified parent metadata with nanosecond precision."""
    member = tarfile.TarInfo(name)
    member.type = tarfile.DIRTYPE
    member.mode = 0o755
    member.uid = 123
    member.gid = 456
    member.mtime = 17
    member.pax_headers = {"mtime": "17.123456789"}
    return member


def regular(name: str) -> tarfile.TarInfo:
    """Create a tiny regular addition."""
    member = tarfile.TarInfo(name)
    member.mode = 0o644
    member.size = 3
    return member


def link(name: str, target: str, *, hard: bool = False) -> tarfile.TarInfo:
    """Create a real TAR link header rather than an extracted filesystem link."""
    member = regular(name)
    member.type = tarfile.LNKTYPE if hard else tarfile.SYMTYPE
    member.size = 0
    member.linkname = target
    return member


def write_tar(path: Path, members: list[tarfile.TarInfo]) -> Path:
    """Write small real archives, retaining hostile header spelling."""
    with tarfile.open(path, "w", format=tarfile.PAX_FORMAT) as archive:
        for member in members:
            archive.addfile(member, io.BytesIO(b"new") if member.isfile() else None)
    return path


@pytest.fixture
def protected(tmp_path: Path) -> tuple[Path, Path]:
    """Retain the original snapshot and a header-readable SHARE layer."""
    parent = {
        "type": stat.S_IFDIR,
        "mode": 0o755,
        "uid": 123,
        "gid": 456,
        "mtime_ns": 17_123_456_789,
        "xattrs": {},
    }
    stock_file = {
        "type": stat.S_IFREG,
        "mode": 0o644,
        "uid": 0,
        "gid": 0,
        "mtime_ns": 0,
        "xattrs": {},
        "size": 5,
    }
    stock = tmp_path / "stock-manifest.json"
    stock.write_text(
        json.dumps(
            {
                "schema": 2,
                "entries": {
                    "/": parent,
                    "/opt": parent,
                    "/usr": parent,
                    "/usr/stock": stock_file,
                },
            }
        ),
        encoding="utf-8",
    )
    share = write_tar(
        tmp_path / "stock-share-layer.tar",
        [
            directory("."),
            directory("opt"),
            directory("opt/gow-full-x86"),
            regular("opt/gow-full-x86/stock-share.tar"),
        ],
    )
    return stock, share


def project_members() -> list[tarfile.TarInfo]:
    """Supply only the necessary unchanged parents and a project file."""
    return [
        directory("."),
        directory("opt"),
        directory("opt/gow-full-x86"),
        regular("opt/gow-full-x86/runtime.py"),
    ]


def test_additions_and_cross_layer_hardlinks_preserve_protected_paths(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """Separate dependency/project layers add files without touching stock."""
    first = write_tar(
        tmp_path / "dependency.tar",
        [
            directory("."),
            directory("nix"),
            directory("nix/store"),
            regular("nix/store/dependency"),
        ],
    )
    second = write_tar(
        tmp_path / "project.tar",
        [
            *project_members(),
            link(
                "opt/gow-full-x86/dependency",
                "nix/store/dependency",
                hard=True,
            ),
        ],
    )
    report = admit_additive_layers(
        layers=[first, second], stock=protected[0], base_share_layer=protected[1]
    )
    assert report["protected_paths"] == 6
    assert report["additions"] == 5
    assert report["layers_verified"] == 2
    assert report["verified_stock_paths"] == 4
    assert not (tmp_path / "nix").exists()


def test_archive_metadata_keeps_protected_and_implied_layer_positions(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """Repeated parents, UTF-8 names and link headers cannot shrink the budget."""
    payload = regular("nix/store/é/data")
    payload.pax_headers = {"SCHILY.xattr.user.example": "metadata", "mtime": "0.25"}
    first = write_tar(
        tmp_path / "first.tar",
        [
            directory("."),
            directory("nix"),
            directory("nix/store"),
            directory("nix/store/é"),
            payload,
            link("nix/store/é/s", "data"),
            link("nix/store/é/h", "nix/store/é/data", hard=True),
        ],
    )
    second = write_tar(
        tmp_path / "second.tar",
        [
            directory("."),
            regular("nix/store/é/next"),
            link("nix/store/é/t", "data"),
            link("nix/store/é/u", "nix/store/é/data", hard=True),
            directory("nix/store/é"),
        ],
    )
    report = admit_additive_layers(
        layers=[first, second], stock=protected[0], base_share_layer=protected[1]
    )
    assert report["added_paths"] == 9
    assert report["archive_metadata"] == {
        "schema": 1,
        "path_grammar": "canonical-posix-4096-128-v1",
        "layers": [
            {
                "archive_bytes": 20480,
                "retained_name_bytes": 70,
                "retained_positions": 7,
                "charged_objects": 7,
                "max_path_bytes": 17,
                "max_path_parts": 4,
            },
            {
                "archive_bytes": 10240,
                "retained_name_bytes": 70,
                "retained_positions": 7,
                "charged_objects": 8,
                "max_path_bytes": 17,
                "max_path_parts": 4,
            },
        ],
    }
    archive = tmp_path / "image.tar"
    image, identities = saved_image(
        archive,
        layers=[protected[1].read_bytes(), first.read_bytes(), second.read_bytes()],
    )
    output = tmp_path / "verification"
    output.mkdir()
    verified = verify_derived_archive(
        archive=archive,
        output=output,
        expected_image=image,
        expected_layers=identities,
        base_layers=identities[:1],
        stock=protected[0],
        base_share_layer=protected[1],
    )
    metadata = verified["archive_metadata"]
    assert isinstance(metadata, dict)
    metadata["build_id"] = "1" * 32
    build: dict[str, object] = {
        "image_id": image,
        "build_id": "1" * 32,
        "base": {
            "layers": identities[:1],
            "physical_layers": [{"bytes": 10240}],
        },
        "preservation": {"result": verified},
    }
    stock = json.loads(protected[0].read_text(encoding="utf-8"))
    projected = admit_producer_metadata(
        build=build, stock=stock, expected_layers=identities
    )
    parser = ImageArchive(layer_count=3, entry_limit=projected["charged_objects"])
    parser.feed(archive.read_bytes())
    measured = parser.finish()
    assert measured["entries"] == 19
    assert projected["charged_objects"] >= 19
    assert projected["retained_name_bytes"] >= 280 + 65536
    assert projected["retained_positions"] >= 28 + 1024
    assert projected["archive_bytes_upper"] >= archive.stat().st_size
    metadata["diff_ids"] = list(reversed(identities[1:]))
    with pytest.raises(ImageArchiveError):
        admit_producer_metadata(build=build, stock=stock, expected_layers=identities)
    metadata["diff_ids"] = identities[1:]
    layer_metadata = metadata["layers"]
    assert isinstance(layer_metadata, list)
    first_metadata = layer_metadata[0]
    assert isinstance(first_metadata, dict)
    first_metadata["charged_objects"] = False
    with pytest.raises(ImageArchiveError):
        admit_producer_metadata(build=build, stock=stock, expected_layers=identities)


@pytest.mark.parametrize("limit", ["bytes", "components"])
def test_archive_metadata_refuses_paths_outside_delivery_grammar(
    tmp_path: Path, protected: tuple[Path, Path], limit: str
) -> None:
    """A producer cannot promise delivery for names outside its recorded grammar."""
    members = [directory("."), directory("nix"), directory("nix/store")]
    if limit == "bytes":
        members.append(regular("nix/store/" + "a" * 4087))
    else:
        members.extend(
            directory("nix/store/" + "/".join(["p"] * count)) for count in range(1, 127)
        )
        members.append(regular("nix/store/" + "/".join(["p"] * 127)))
    layer = write_tar(tmp_path / "outside-grammar.tar", members)
    with pytest.raises(ValueError, match="stream admission grammar"):
        admit_additive_layers(
            layers=[layer], stock=protected[0], base_share_layer=protected[1]
        )


def test_header_only_admission_still_refuses_truncated_payload(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """Seeking past bodies must retain the physical envelope check."""
    layer = write_tar(tmp_path / "truncated.tar", project_members())
    with tarfile.open(layer, "r:") as archive:
        member = archive.getmember("opt/gow-full-x86/runtime.py")
    with layer.open("r+b") as stream:
        stream.truncate(member.offset_data + 2)
    with pytest.raises(ValueError, match="truncated additive layer"):
        admit_additive_layers(
            layers=[layer], stock=protected[0], base_share_layer=protected[1]
        )


@pytest.mark.parametrize(
    "name",
    [
        "/opt/gow-full-x86/escape",
        "opt/gow-full-x86/../escape",
        "opt//gow-full-x86/escape",
        "opt/gow-full-x86/./escape",
        "opt/gow-full-x86/.wh.runtime.py",
        "opt/gow-full-x86/.wh..wh..opq/escape",
        "usr/addition",
        "nix/unapproved",
        "opt/gow-full-x86/stock-share.tar",
        "usr/stock",
    ],
)
def test_unsafe_or_protected_writes_are_rejected(
    tmp_path: Path, protected: tuple[Path, Path], name: str
) -> None:
    """Canonical spelling, explicit addition roots and the seed are protected."""
    layer = write_tar(tmp_path / "hostile.tar", [*project_members(), regular(name)])
    with pytest.raises(
        ValueError,
        match=(
            r"unsafe or noncanonical additive path|unapproved additive path|"
            r"additive overwrite or unnecessary protected parent"
        ),
    ):
        admit_additive_layers(
            layers=[layer], stock=protected[0], base_share_layer=protected[1]
        )


@pytest.mark.parametrize("field", ["uid", "gid", "mode", "mtime", "xattrs", "acl"])
def test_changed_required_parent_metadata_is_rejected(
    tmp_path: Path, protected: tuple[Path, Path], field: str
) -> None:
    """Every owner/mode/time/ACL/xattr field matters for protected parents."""
    members = project_members()
    parent = members[1]
    if field in {"uid", "gid", "mode"}:
        setattr(parent, field, getattr(parent, field) + 1)
    elif field == "mtime":
        parent.pax_headers = {**parent.pax_headers, "mtime": "17.123456788"}
    elif field == "xattrs":
        parent.pax_headers = {
            **parent.pax_headers,
            "SCHILY.xattr.user.changed": "changed",
        }
    else:
        parent.pax_headers = {
            **parent.pax_headers,
            "SCHILY.acl.access": (
                "user::rwx,user:123:r-x,group::r-x,mask::r-x,other::r-x"
            ),
        }
    layer = write_tar(tmp_path / "metadata.tar", members)
    with pytest.raises(ValueError, match="metadata"):
        admit_additive_layers(
            layers=[layer], stock=protected[0], base_share_layer=protected[1]
        )


def test_fractional_mtime_is_compared_without_float_rounding(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """One nanosecond remains observable even above float's exact precision."""
    document = json.loads(protected[0].read_text(encoding="utf-8"))
    document["entries"]["/nix"] = {
        "type": stat.S_IFDIR,
        "mode": 0o755,
        "uid": 123,
        "gid": 456,
        "mtime_ns": 1_700_000_000_123_456_789,
        "xattrs": {},
    }
    protected[0].write_text(json.dumps(document), encoding="utf-8")
    parent = directory("nix")
    parent.pax_headers = {**parent.pax_headers, "mtime": "1700000000.123456788"}
    layer = write_tar(
        tmp_path / "precision.tar",
        [parent, directory("nix/store"), regular("nix/store/package")],
    )
    with pytest.raises(ValueError, match="metadata"):
        admit_additive_layers(
            layers=[layer], stock=protected[0], base_share_layer=protected[1]
        )


def test_snapshot_xattrs_are_compared_to_real_pax_headers(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """Snapshot base64 and TAR binary xattrs share one exact comparison."""
    document = json.loads(protected[0].read_text(encoding="utf-8"))
    document["entries"]["/nix"] = {
        "type": stat.S_IFDIR,
        "mode": 0o755,
        "uid": 123,
        "gid": 456,
        "mtime_ns": 17_123_456_789,
        "xattrs": {"user.binary": base64.b64encode(b"\xff\x00").decode("ascii")},
    }
    protected[0].write_text(json.dumps(document), encoding="utf-8")
    parent = directory("nix")
    parent.pax_headers = {
        **parent.pax_headers,
        "SCHILY.xattr.user.binary": "\udcff\x00",
    }
    layer = write_tar(
        tmp_path / "xattrs.tar",
        [directory("."), parent, directory("nix/store"), regular("nix/store/package")],
    )
    report = admit_additive_layers(
        layers=[layer], stock=protected[0], base_share_layer=protected[1]
    )
    assert report["additions"] == 2


@pytest.mark.parametrize(
    "members",
    [
        [directory("usr")],
        [directory("opt"), directory("usr"), regular("opt/gow-full-x86/new")],
        [regular("opt/gow-full-x86/new"), regular("opt/gow-full-x86/new")],
        [link("opt/gow-full-x86/link", "usr/stock", hard=True)],
        [link("opt/gow-full-x86/link", "opt/gow-full-x86/stock-share.tar", hard=True)],
        [link("opt/gow-full-x86/link", "opt/gow-full-x86/missing", hard=True)],
        [link("opt/gow-full-x86/link", "../usr/stock", hard=True)],
        [
            link("opt/gow-full-x86/a", "opt/gow-full-x86/b", hard=True),
            link("opt/gow-full-x86/b", "opt/gow-full-x86/a", hard=True),
        ],
        [
            link("opt/gow-full-x86/link", "/usr"),
            regular("opt/gow-full-x86/link/stock"),
        ],
        [regular("opt/gow-full-x86/file"), regular("opt/gow-full-x86/file/child")],
        [link("nix", "/usr")],
    ],
)
def test_parent_masking_duplicates_and_link_attacks_are_rejected(
    tmp_path: Path,
    protected: tuple[Path, Path],
    members: list[tarfile.TarInfo],
) -> None:
    """No header can hide stock, duplicate a write or traverse a link."""
    layer = write_tar(tmp_path / "links.tar", members)
    with pytest.raises(
        ValueError,
        match=(
            r"additive overwrite or unnecessary protected parent|"
            r"duplicate additive write|"
            r"additive hardlink does not name an addition file|"
            r"unsafe or noncanonical additive path|additive hardlink cycle|"
            r"additive path traverses non-directory|unapproved additive path: /nix$"
        ),
    ):
        admit_additive_layers(
            layers=[layer], stock=protected[0], base_share_layer=protected[1]
        )


@pytest.mark.parametrize("kind", [tarfile.CHRTYPE, tarfile.BLKTYPE, tarfile.FIFOTYPE])
def test_special_entries_are_rejected(
    tmp_path: Path, protected: tuple[Path, Path], kind: bytes
) -> None:
    """Even allowed prefixes cannot introduce devices, FIFOs or whiteout devices."""
    special = regular("opt/gow-full-x86/special")
    special.type = kind
    special.size = 0
    layer = write_tar(tmp_path / "special.tar", [special])
    with pytest.raises(ValueError, match="special additive entry is forbidden"):
        admit_additive_layers(
            layers=[layer], stock=protected[0], base_share_layer=protected[1]
        )


@pytest.mark.parametrize("replacement", ["child", "overwrite", "mask", "metadata"])
def test_cross_layer_masking_and_duplicate_writes_are_rejected(
    tmp_path: Path, protected: tuple[Path, Path], replacement: str
) -> None:
    """The admitted namespace includes all preceding layers, not just this TAR."""
    previous = link("opt/gow-full-x86/redirect", "/usr")
    next_member = regular("opt/gow-full-x86/redirect/stock")
    if replacement == "overwrite":
        next_member = regular("opt/gow-full-x86/redirect")
    elif replacement in {"mask", "metadata"}:
        previous = directory("opt/gow-full-x86/redirect")
        next_member = regular("opt/gow-full-x86/redirect")
        if replacement == "metadata":
            next_member = directory("opt/gow-full-x86/redirect")
            next_member.mode = 0o700
    first = write_tar(tmp_path / "first.tar", [*project_members()[:3], previous])
    fresh = regular(
        "opt/gow-full-x86/redirect/fresh"
        if replacement == "metadata"
        else "opt/gow-full-x86/fresh"
    )
    second = write_tar(
        tmp_path / "second.tar", [*project_members()[:3], next_member, fresh]
    )
    with pytest.raises(
        ValueError,
        match=(
            r"additive path traverses non-directory|"
            r"additive overwrite or unnecessary protected parent|"
            r"additive parent metadata changed"
        ),
    ):
        admit_additive_layers(
            layers=[first, second], stock=protected[0], base_share_layer=protected[1]
        )


def saved_image(
    path: Path, *, layers: list[bytes], config_changes: dict[str, object] | None = None
) -> tuple[str, list[str]]:
    """Build a real save whose base identity deliberately differs from its body."""
    identities = ["sha256:" + hashlib.sha256(layer).hexdigest() for layer in layers]
    identities[0] = "sha256:" + "0" * 64
    startup: dict[str, object] = {
        "User": "0",
        "WorkingDir": "/",
        "Env": [
            "GOW_FULL_X86_EXPERIMENT=1",
            "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        ],
        "Entrypoint": [
            "/usr/bin/python3",
            "/opt/gow-full-x86/startup.py",
            "--",
            "/opt/gow-full-x86/entrypoint.sh",
        ],
        "Cmd": ["/opt/gow-full-x86/frontend.sh"],
    }
    startup.update(config_changes or {})
    config = json.dumps(
        {
            "architecture": "amd64",
            "os": "linux",
            "config": startup,
            "rootfs": {"type": "layers", "diff_ids": identities},
        }
    ).encode()
    manifest = json.dumps(
        [
            {
                "Config": "config.json",
                "Layers": [f"layer-{index}/layer.tar" for index in range(len(layers))],
            }
        ]
    ).encode()
    with tarfile.open(path, "w") as archive:
        for name, content in [
            ("config.json", config),
            ("manifest.json", manifest),
            *(
                (f"layer-{index}/layer.tar", layer)
                for index, layer in enumerate(layers)
            ),
        ]:
            member = tarfile.TarInfo(name)
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))
    return "sha256:" + hashlib.sha256(config).hexdigest(), identities


def test_derived_save_reads_only_added_bodies_and_saves_actual_evidence(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """A non-TAR base body is never extracted or admitted again."""
    added = write_tar(tmp_path / "added.tar", project_members()).read_bytes()
    archive = tmp_path / "image.tar"
    image, identities = saved_image(archive, layers=[b"already proven base", added])
    output = tmp_path / "verification"
    output.mkdir()
    report = verify_derived_archive(
        archive=archive,
        output=output,
        expected_image=image,
        expected_layers=identities,
        base_layers=identities[:1],
        stock=protected[0],
        base_share_layer=protected[1],
    )
    assert report["image"] == image
    assert report["layers"] == identities
    assert report["layers_verified"] == 1
    assert report["protected_paths"] == 6
    assert report["archive_metadata"] == {
        "schema": 1,
        "path_grammar": "canonical-posix-4096-128-v1",
        "image": image,
        "diff_ids": identities[1:],
        "layers": [
            {
                "archive_bytes": 10240,
                "retained_name_bytes": 47,
                "retained_positions": 4,
                "charged_objects": 4,
                "max_path_bytes": 27,
                "max_path_parts": 3,
            },
        ],
    }
    assert json.loads((output / "inventory-verification.json").read_text()) == report
    assert (
        json.loads((output / "image-config.json").read_text())["rootfs"]["diff_ids"]
        == identities
    )
    assert sorted(path.name for path in output.glob("*.tar")) == [
        "filesystem-layer-001.tar"
    ]
    assert (output / "filesystem-layer-001.tar").read_bytes() == added


@pytest.mark.parametrize("prefix", [[], ["sha256:wrong"], ["all"]])
def test_derived_save_requires_exact_nonempty_base_prefix(
    tmp_path: Path, protected: tuple[Path, Path], prefix: list[str]
) -> None:
    """Base proof cannot be applied to a different or incomplete composition."""
    added = write_tar(tmp_path / "added.tar", project_members()).read_bytes()
    archive = tmp_path / "image.tar"
    image, identities = saved_image(archive, layers=[b"proven", added])
    output = tmp_path / "verification"
    output.mkdir()
    with pytest.raises(ValueError, match="prefix"):
        verify_derived_archive(
            archive=archive,
            output=output,
            expected_image=image,
            expected_layers=identities,
            base_layers=identities if prefix == ["all"] else prefix,
            stock=protected[0],
            base_share_layer=protected[1],
        )
    assert not list(output.iterdir())


@pytest.mark.parametrize(
    "change",
    [
        {"Entrypoint": []},
        {"Cmd": ["/bin/sh"]},
        {"User": "1000"},
        # Serialized abnormal config only; this creates no host temporary path.
        {"WorkingDir": "/tmp"},  # noqa: S108
        {"Volumes": {"/usr": {}}},
        {"Env": ["PATH=/untrusted"]},
    ],
)
def test_derived_save_refuses_abnormal_startup_config(
    tmp_path: Path, protected: tuple[Path, Path], change: dict[str, object]
) -> None:
    """An exact config digest alone does not establish normal application startup."""
    added = write_tar(tmp_path / "added.tar", project_members()).read_bytes()
    archive = tmp_path / "image.tar"
    image, identities = saved_image(
        archive, layers=[b"proven", added], config_changes=change
    )
    output = tmp_path / "verification"
    output.mkdir()
    with pytest.raises(ValueError, match="config"):
        verify_derived_archive(
            archive=archive,
            output=output,
            expected_image=image,
            expected_layers=identities,
            base_layers=identities[:1],
            stock=protected[0],
            base_share_layer=protected[1],
        )
    assert not (output / "inventory-verification.json").exists()


def test_forward_hardlink_chains_resolve_to_addition_files(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """Forward chains are safe when they end at a new regular file."""
    layer = write_tar(
        tmp_path / "forward.tar",
        [
            *project_members()[:3],
            link("opt/gow-full-x86/a", "opt/gow-full-x86/b", hard=True),
            link("opt/gow-full-x86/b", "opt/gow-full-x86/c", hard=True),
            regular("opt/gow-full-x86/c"),
        ],
    )
    report = admit_additive_layers(
        layers=[layer], stock=protected[0], base_share_layer=protected[1]
    )
    assert report["additions"] == 3


def test_cross_layer_hardlinks_cannot_follow_symlinks(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """A symlink to a file is not a regular-file hardlink destination."""
    first = write_tar(
        tmp_path / "first.tar",
        [
            *project_members()[:3],
            regular("opt/gow-full-x86/file"),
            link("opt/gow-full-x86/symlink", "file"),
        ],
    )
    second = write_tar(
        tmp_path / "second.tar",
        [
            *project_members()[:3],
            link("opt/gow-full-x86/hardlink", "opt/gow-full-x86/symlink", hard=True),
        ],
    )
    with pytest.raises(ValueError, match="hardlink"):
        admit_additive_layers(
            layers=[first, second], stock=protected[0], base_share_layer=protected[1]
        )


def test_only_necessary_unchanged_addition_parents_can_repeat(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """Two real layers may repeat a directory to add a different child."""
    first = write_tar(
        tmp_path / "first.tar",
        [
            *project_members()[:3],
            directory("opt/gow-full-x86/package"),
            regular("opt/gow-full-x86/package/first"),
        ],
    )
    second = write_tar(
        tmp_path / "second.tar",
        [
            *project_members()[:3],
            directory("opt/gow-full-x86/package"),
            regular("opt/gow-full-x86/package/second"),
        ],
    )
    report = admit_additive_layers(
        layers=[first, second], stock=protected[0], base_share_layer=protected[1]
    )
    assert report["additions"] == 3


def test_numeric_acl_headers_preserve_snapshot_acl_bytes(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """A numeric named-user ACL equals its original Linux xattr representation."""
    acl = bytes.fromhex(
        "02000000"
        "01000700ffffffff"
        "020005007b000000"
        "04000500ffffffff"
        "10000500ffffffff"
        "20000500ffffffff"
    )
    document = json.loads(protected[0].read_text(encoding="utf-8"))
    document["entries"]["/nix"] = {
        "type": stat.S_IFDIR,
        "mode": 0o755,
        "uid": 123,
        "gid": 456,
        "mtime_ns": 17_123_456_789,
        "xattrs": {"system.posix_acl_access": base64.b64encode(acl).decode("ascii")},
    }
    protected[0].write_text(json.dumps(document), encoding="utf-8")
    parent = directory("nix")
    parent.pax_headers = {
        **parent.pax_headers,
        "SCHILY.acl.access": "user::rwx,user:123:r-x,group::r-x,mask::r-x,other::r-x",
    }
    layer = write_tar(
        tmp_path / "acl.tar",
        [directory("."), parent, directory("nix/store"), regular("nix/store/file")],
    )
    report = admit_additive_layers(
        layers=[layer], stock=protected[0], base_share_layer=protected[1]
    )
    assert report["additions"] == 2


@pytest.mark.parametrize("mismatch", ["image", "order", "bytes", "physical-size"])
def test_actual_saved_config_order_added_bytes_and_physical_bounds_are_checked(
    tmp_path: Path, protected: tuple[Path, Path], mismatch: str
) -> None:
    """Intent cannot replace actual saved config, diff IDs or bounded layers."""
    added = write_tar(tmp_path / "added.tar", project_members()).read_bytes()
    archive = tmp_path / "image.tar"
    image, identities = saved_image(archive, layers=[b"proven", added])
    if mismatch == "image":
        image = "sha256:" + "f" * 64
    elif mismatch == "order":
        identities[1] = "sha256:" + "f" * 64
    else:
        with tarfile.open(archive, "r:") as saved:
            member = saved.getmember("layer-1/layer.tar")
        with archive.open("r+b") as stream:
            if mismatch == "bytes":
                stream.seek(member.offset_data)
                stream.write(b"X")
            else:
                # Only the header changes. The fixture stays a tiny real file.
                member.size = 9_000_000_001
                stream.seek(member.offset)
                stream.write(member.tobuf())
    output = tmp_path / "verification"
    output.mkdir()
    with pytest.raises(
        ValueError,
        match=(
            r"saved image configuration identity mismatch|"
            r"saved image ordered layer identity mismatch|"
            r"saved image ordered layer bytes mismatch|"
            r"saved physical layer is invalid or exceeds publication limit"
        ),
    ):
        verify_derived_archive(
            archive=archive,
            output=output,
            expected_image=image,
            expected_layers=identities,
            base_layers=identities[:1],
            stock=protected[0],
            base_share_layer=protected[1],
        )
    assert not (output / "inventory-verification.json").exists()


def test_posix_backslash_names_and_links_preserve_declared_dependencies(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """Systemd's escaped unit names use literal backslashes, not POSIX separators."""
    name = r"nix/store/fixture/system-systemd\x2dmute\x2dconsole.slice"
    layer = write_tar(
        tmp_path / "escaped.tar",
        [
            directory("."),
            directory("nix"),
            directory("nix/store"),
            directory("nix/store/fixture"),
            regular(name),
            link(r"nix/store/fixture/symbolic\x2dlink", name.rsplit("/", 1)[1]),
            link(r"nix/store/fixture/hard\x2dlink", name, hard=True),
        ],
    )
    report = admit_additive_layers(
        layers=[layer], stock=protected[0], base_share_layer=protected[1]
    )
    assert report["added_paths"] == 6


def test_omitted_protected_parent_really_changes_metadata_and_is_refused(
    tmp_path: Path, protected: tuple[Path, Path]
) -> None:
    """A new child without a parent record changes that existing directory's time."""
    root = tmp_path / "consumer"
    parent = root / "opt/gow-full-x86"
    parent.mkdir(parents=True)
    os.utime(parent, ns=(17_123_456_789, 17_123_456_789))
    member = regular("opt/gow-full-x86/fresh")
    member.uid, member.gid = os.getuid(), os.getgid()
    layer = write_tar(tmp_path / "missing-parent.tar", [member])
    extract_archive(layer, root)
    assert parent.stat().st_mtime_ns != 17_123_456_789
    with pytest.raises(ValueError, match="omits protected parent metadata"):
        admit_additive_layers(
            layers=[layer], stock=protected[0], base_share_layer=protected[1]
        )
