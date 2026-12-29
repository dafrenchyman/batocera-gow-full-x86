"""Read bounded additive headers and compare their exact PAX metadata."""

import base64
import os
import struct
import tarfile
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath

from batocera_gow.builder.inventory.records import Entry, integer

_ADDITION_PATH_BYTES = 4096
_ADDITION_PATH_PARTS = 128
_ACL_ENTRY_FIELDS = 3
_ACL_NUMERIC_FIELDS = 4
_ACL_UNDEFINED_ID = 0xFFFFFFFF
_TAR_PERMISSION_BITS = 0o7777


def addition_name(member: tarfile.TarInfo) -> str:
    """Accept canonical relative TAR paths, including GNU's leading './'."""
    raw = member.name
    if raw in (".", "./") and member.isdir():
        return "/"
    name = raw.removeprefix("./")
    if member.isdir():
        name = name.removesuffix("/")
    parts = name.split("/")
    if (
        not name
        or any(part in ("", ".", "..") or part.startswith(".wh.") for part in parts)
        or "\0" in name
    ):
        message = f"unsafe or noncanonical additive path: {raw}"
        raise ValueError(message)
    return "/" + name


def _acl_xattr(text: str) -> bytes:
    """Translate numeric SCHILY ACL records into Linux's exact xattr encoding."""
    tags = {"user": 2, "group": 8, "mask": 16, "other": 32}
    records = bytearray(struct.pack("<I", 2))
    for record in text.split(","):
        fields = record.split(":")
        if (
            len(fields) not in (_ACL_ENTRY_FIELDS, _ACL_NUMERIC_FIELDS)
            or fields[0] not in tags
        ):
            message = "unsupported additive ACL metadata"
            raise ValueError(message)
        kind, identifier, permissions = fields[:3]
        if len(permissions) != len("rwx") or any(
            actual not in (expected, "-")
            for actual, expected in zip(permissions, "rwx", strict=True)
        ):
            message = "invalid additive ACL permissions"
            raise ValueError(message)
        tag = tags[kind]
        identity = _ACL_UNDEFINED_ID
        if identifier:
            identity = int(
                fields[3] if len(fields) == _ACL_NUMERIC_FIELDS else identifier
            )
            if kind not in ("user", "group") or not 0 <= identity < _ACL_UNDEFINED_ID:
                message = "invalid additive ACL identity"
                raise ValueError(message)
        elif kind in ("user", "group"):
            tag //= 2
        permission = sum(
            bit
            for actual, bit in zip(permissions, (4, 2, 1), strict=True)
            if actual != "-"
        )
        records.extend(struct.pack("<HHI", tag, permission, identity))
    return bytes(records)


def tar_parent_metadata(
    member: tarfile.TarInfo,
) -> tuple[int, int, int, Decimal, dict[str, bytes]]:
    """Keep PAX timestamps decimal and compare ACL/xattrs without extraction."""
    try:
        mtime = Decimal(member.pax_headers.get("mtime", str(member.mtime)))
    except InvalidOperation as error:
        message = "invalid additive timestamp metadata"
        raise ValueError(message) from error
    if not mtime.is_finite():
        message = "invalid additive timestamp metadata"
        raise ValueError(message)
    xattrs: dict[str, bytes] = {}
    ordinary = {
        "path",
        "linkpath",
        "size",
        "uid",
        "gid",
        "uname",
        "gname",
        "mtime",
        "atime",
        "ctime",
        "hdrcharset",
    }
    for key, value in member.pax_headers.items():
        if key.startswith("SCHILY.xattr."):
            name = key.removeprefix("SCHILY.xattr.")
            if name.startswith(("trusted.overlay.", "user.overlay.")):
                message = "additive overlay masking metadata is forbidden"
                raise ValueError(message)
            xattrs[name] = value.encode("utf-8", errors="surrogateescape")
        elif key not in ordinary and key not in (
            "SCHILY.acl.access",
            "SCHILY.acl.default",
        ):
            message = f"unsupported additive metadata: {key}"
            raise ValueError(message)
    for kind in ("access", "default"):
        acl = member.pax_headers.get(f"SCHILY.acl.{kind}")
        if acl is not None:
            name = f"system.posix_acl_{kind}"
            encoded = _acl_xattr(acl)
            if name in xattrs and xattrs[name] != encoded:
                message = "conflicting additive ACL metadata"
                raise ValueError(message)
            xattrs[name] = encoded
    return member.uid, member.gid, member.mode, mtime, xattrs


def snapshot_parent_metadata(
    entry: Entry,
) -> tuple[int, int, int, Decimal, dict[str, bytes]]:
    """Decode stock xattrs and retain its exact nanosecond timestamp."""
    return (
        entry["uid"],
        entry["gid"],
        entry["mode"],
        Decimal(integer(entry.get("mtime_ns"))) / 1_000_000_000,
        {
            name: base64.b64decode(value, validate=True)
            for name, value in entry["xattrs"].items()
        },
    )


def additive_archive_metadata(
    *, current: dict[str, tarfile.TarInfo], archive_bytes: int
) -> dict[str, int]:
    """Count layer-local names and object charges used by stream admission.

    Keep protected parent headers and ancestors implied by an earlier layer.
    A later explicit directory header still charges an object even when its
    name was already implied. PAX/GNU extension headers retain no path position.
    """
    names: set[str] = set()
    name_bytes = 0
    objects = 0
    max_bytes = 0
    max_parts = 0
    for absolute in current:
        name = "." if absolute == "/" else absolute[1:]
        encoded_bytes = len(name.encode("utf-8", errors="surrogateescape"))
        parts = name.split("/")
        if encoded_bytes > _ADDITION_PATH_BYTES or len(parts) > _ADDITION_PATH_PARTS:
            message = "additive path exceeds the stream admission grammar"
            raise ValueError(message)
        max_bytes = max(max_bytes, encoded_bytes)
        max_parts = max(max_parts, len(parts))
        for count in range(1, len(parts)):
            parent = "/".join(parts[:count])
            if parent not in names:
                names.add(parent)
                name_bytes += len(parent.encode("utf-8", errors="surrogateescape"))
                objects += 1
        objects += 1
        if name not in names:
            names.add(name)
            name_bytes += encoded_bytes
    return {
        "archive_bytes": archive_bytes,
        "retained_name_bytes": name_bytes,
        "retained_positions": len(names),
        "charged_objects": objects,
        "max_path_bytes": max_bytes,
        "max_path_parts": max_parts,
    }


def _admit_additive_header(
    member: tarfile.TarInfo, current: dict[str, tarfile.TarInfo]
) -> str:
    """Reject duplicate, special and unsafe link headers before retaining them."""
    name = addition_name(member)
    if name in current:
        message = f"duplicate additive write: {name}"
        raise ValueError(message)
    if (
        member.type
        not in (
            tarfile.REGTYPE,
            tarfile.AREGTYPE,
            tarfile.DIRTYPE,
            tarfile.SYMTYPE,
            tarfile.LNKTYPE,
        )
        or member.sparse is not None
        or member.mode < 0
        or member.mode > _TAR_PERMISSION_BITS
        or (not member.isfile() and member.size != 0)
    ):
        message = f"special additive entry is forbidden: {name}"
        raise ValueError(message)
    tar_parent_metadata(member)
    if member.issym() and (
        not member.linkname
        or "\0" in member.linkname
        or any(part.startswith(".wh.") for part in PurePosixPath(member.linkname).parts)
    ):
        message = f"unsafe additive symlink: {name}"
        raise ValueError(message)
    return name


def read_additive_headers(layer: Path) -> tuple[dict[str, tarfile.TarInfo], int]:
    """Read each header once and seek over its physically bounded payload."""
    current: dict[str, tarfile.TarInfo] = {}
    with (
        layer.open("rb", buffering=0) as source,
        tarfile.open(fileobj=source, mode="r:") as archive,
    ):
        archive_bytes = os.fstat(source.fileno()).st_size
        for member in archive:
            name = _admit_additive_header(member, current)
            current[name] = member
            if archive.offset > archive_bytes:
                message = "truncated additive layer payload or padding"
                raise ValueError(message)
            # Admission reads headers, never the final payload/padding byte
            # that TarFile.next otherwise reads when skipping a body.
            archive.fileobj.seek(archive.offset)
    return current, archive_bytes
