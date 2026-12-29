"""Compare exact additive parent metadata and retain physical archive budgets."""

import base64
import json
import stat
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder.inventory.additive import admit_additive_layers
from batocera_gow.builder.inventory.verification import verify_derived_archive
from batocera_gow.host.native.delivery.archive import ImageArchive, ImageArchiveError
from batocera_gow.host.native.delivery.producer import admit_producer_metadata
from tests.integration.local.builder.inventory.fixtures import (
    directory,
    link,
    project_members,
    regular,
    saved_image,
    write_tar,
)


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
