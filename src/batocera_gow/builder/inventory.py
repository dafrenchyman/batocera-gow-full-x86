"""Capture complete stock metadata and verify exact Docker-save layers."""

import argparse
import base64
import hashlib
import json
import os
import shlex
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath
from typing import IO, NotRequired, TypedDict

from batocera_gow.provenance import project_mounts

BUILDER_PYTHON = "/opt/batocera-gow/bin/python"
INVENTORY_SCHEMA = 2
# Uncompressed stock layers leave room below GHCR's 10GB compressed-layer cap.
STOCK_LAYER_BYTES = 9_000_000_000
_ADDITION_PATH_BYTES = 4096
_ADDITION_PATH_PARTS = 128
_ACL_ENTRY_FIELDS = 3
_ACL_NUMERIC_FIELDS = 4
_ACL_UNDEFINED_ID = 0xFFFFFFFF
_TAR_PERMISSION_BITS = 0o7777


class Entry(TypedDict):
    """Metadata compared without following stock symlinks."""

    type: int
    mode: int
    uid: int
    gid: int
    mtime_ns: NotRequired[int]
    xattrs: dict[str, str]
    size: NotRequired[int]
    target: NotRequired[str]
    device: NotRequired[list[int]]
    hardlinks: NotRequired[list[str]]


class Snapshot(TypedDict):
    """Versioned inventory of absolute paths within one filesystem root."""

    schema: int
    entries: dict[str, Entry]


def mapping(value: object) -> dict[str, object]:
    """Validate an external JSON object's string keys.

    Raises:
        ValueError: If the value is not an object with string keys.
    """
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        message = "expected a JSON object"
        raise ValueError(message)
    return {key: item for key, item in value.items() if isinstance(key, str)}


def read_object(path: Path) -> dict[str, object]:
    """Read an explicit UTF-8 JSON object, rejecting non-object records."""
    return mapping(json.loads(path.read_text(encoding="utf-8")))


def integer(value: object) -> int:
    """Require an integer rather than silently accepting JSON booleans."""
    if not isinstance(value, int) or isinstance(value, bool):
        message = "expected an integer"
        # Invalid external JSON data is a domain value error, not caller misuse.
        raise ValueError(message)  # noqa: TRY004
    return value


def string(value: object) -> str:
    """Require a JSON string at a declared data boundary."""
    if not isinstance(value, str):
        message = "expected a string"
        # Invalid external JSON data is a domain value error, not caller misuse.
        raise ValueError(message)  # noqa: TRY004
    return value


def read_snapshot(path: Path) -> Snapshot:
    """Validate serialized inventory fields before metadata operations."""
    document = read_object(path)
    entries: dict[str, Entry] = {}
    for name, raw in mapping(document.get("entries")).items():
        data = mapping(raw)
        entry: Entry = {
            "type": integer(data.get("type")),
            "mode": integer(data.get("mode")),
            "uid": integer(data.get("uid")),
            "gid": integer(data.get("gid")),
            "mtime_ns": integer(data.get("mtime_ns")),
            "xattrs": {
                key: string(value) for key, value in mapping(data.get("xattrs")).items()
            },
        }
        if "size" in data:
            entry["size"] = integer(data["size"])
        if "target" in data:
            entry["target"] = string(data["target"])
        if "device" in data:
            device = data["device"]
            if not isinstance(device, list):
                message = "invalid device metadata"
                raise ValueError(message)
            entry["device"] = [integer(item) for item in device]
        if "hardlinks" in data:
            links = data["hardlinks"]
            if not isinstance(links, list):
                message = "invalid hardlink metadata"
                raise ValueError(message)
            entry["hardlinks"] = [string(item) for item in links]
        if set(data) != set(entry):
            message = "unsupported inventory fields"
            raise ValueError(message)
        entries[name] = entry
    return {"schema": integer(document.get("schema")), "entries": entries}


def _compare_streams(
    original: IO[bytes], candidate: IO[bytes], *, message: str
) -> None:
    """Compare file streams in bounded chunks, including trailing candidate bytes."""
    while True:
        block = original.read(4 * 1024 * 1024)
        if candidate.read(len(block) if block else 1) != block:
            raise ValueError(message)
        if not block:
            return


def compare_file(reference: Path, candidate: Path) -> None:
    """Compare original stock file bytes in bounded memory without following links."""
    if (
        not stat.S_ISREG(reference.lstat().st_mode)
        or not stat.S_ISREG(candidate.lstat().st_mode)
        or reference.stat().st_size != candidate.stat().st_size
    ):
        message = "changed stock content or file type"
        raise ValueError(message)
    with reference.open("rb") as original, candidate.open("rb") as actual:
        _compare_streams(original, actual, message="changed stock content")


def checked_local(path: Path, project_root: Path) -> Path:
    """Resolve an owned descendant and reject roots or symlink escapes."""
    resolved, root = path.resolve(), project_root.resolve()
    if resolved == root or not resolved.is_relative_to(root):
        message = f"path escapes independent project: {resolved}"
        raise ValueError(message)
    return resolved


def validate_tar(path: Path) -> None:
    """Reject traversal, duplicate entries and writes through archive symlinks."""
    entries: dict[str, tarfile.TarInfo] = {}
    with tarfile.open(path, "r:*") as archive:
        for member in archive:
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts:
                message = f"unsafe archive member: {member.name}"
                raise ValueError(message)
            normalized = str(name)
            if normalized in entries:
                message = f"duplicate archive member: {normalized}"
                raise ValueError(message)
            entries[normalized] = member
            if member.islnk():
                target = PurePosixPath(member.linkname)
                if target.is_absolute() or ".." in target.parts:
                    message = f"unsafe hardlink: {member.linkname}"
                    raise ValueError(message)
    _validate_tar_links(entries)


def _validate_tar_links(entries: dict[str, tarfile.TarInfo]) -> None:
    """Refuse archive writes through non-directories and dangling hardlinks."""
    for name, member in entries.items():
        for parent in PurePosixPath(name).parents:
            ancestor = entries.get(str(parent))
            if ancestor is not None and not ancestor.isdir():
                message = f"archive traverses non-directory: {name}"
                raise ValueError(message)
        if member.islnk():
            target_member = entries.get(str(PurePosixPath(member.linkname)))
            if target_member is None or not (
                target_member.isfile() or target_member.islnk()
            ):
                message = f"hardlink does not name a file: {name}"
                raise ValueError(message)


def _metadata(path: Path, info: os.stat_result, name: str) -> Entry:
    """Capture common lstat metadata and reject unarchivable live sockets."""
    if stat.S_ISSOCK(info.st_mode):
        message = f"cannot archive a live socket: {name}"
        raise ValueError(message)
    return {
        "type": stat.S_IFMT(info.st_mode),
        "mode": stat.S_IMODE(info.st_mode),
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mtime_ns": info.st_mtime_ns,
        "xattrs": {
            key: base64.b64encode(os.getxattr(path, key, follow_symlinks=False)).decode(
                "ascii"
            )
            for key in sorted(os.listxattr(path, follow_symlinks=False))
        },
    }


class Inventory:
    """Read a caller-selected root without following its symlinks."""

    def __init__(self, root: Path) -> None:
        """Borrow a root path; capture never changes its bytes or metadata."""
        self.root: Path = root

    def capture(self) -> Snapshot:
        """Capture ownership, nanosecond times, xattrs and link relationships."""
        entries: dict[str, Entry] = {}
        groups: dict[tuple[int, int], list[str]] = {}
        pending = [(self.root, "/")]
        while pending:
            path, name = pending.pop()
            info = path.lstat()
            entry = _metadata(path, info, name)
            if stat.S_ISREG(info.st_mode):
                inode = (info.st_dev, info.st_ino)
                entry["size"] = info.st_size
                groups.setdefault(inode, []).append(name)
            elif stat.S_ISLNK(info.st_mode):
                # Path.readlink normalizes spelling; stock target text is exact.
                entry["target"] = os.readlink(path)  # noqa: PTH115
            elif stat.S_ISDIR(info.st_mode):
                with os.scandir(path) as children:
                    names = sorted(child.name for child in children)
                pending.extend(
                    (path / child, name.rstrip("/") + "/" + child)
                    for child in reversed(names)
                )
            elif stat.S_ISCHR(info.st_mode) or stat.S_ISBLK(info.st_mode):
                entry["device"] = [os.major(info.st_rdev), os.minor(info.st_rdev)]
            entries[name] = entry
        for paths in groups.values():
            if len(paths) > 1:
                for name in paths:
                    entries[name]["hardlinks"] = sorted(paths)
        return {"schema": INVENTORY_SCHEMA, "entries": dict(sorted(entries.items()))}

    @staticmethod
    def compare(reference: Snapshot, candidate: Snapshot) -> dict[str, int]:
        """Refuse stock changes or additions outside isolated integration roots."""
        if (
            reference["schema"] != INVENTORY_SCHEMA
            or candidate["schema"] != INVENTORY_SCHEMA
        ):
            message = "unsupported inventory schema"
            raise ValueError(message)
        old, new = reference["entries"], candidate["entries"]
        errors = []
        for name, entry in old.items():
            if name not in new:
                errors.append(f"removed stock path: {name}")
            elif new[name] != entry:
                fields = sorted(
                    key
                    for key in entry.keys() | new[name].keys()
                    if entry.get(key) != new[name].get(key)
                )
                errors.append(f"changed stock path: {name}: {', '.join(fields)}")
        for name in new.keys() - old.keys():
            allowed = name in (
                "/opt",
                "/nix",
                "/nix/store",
                "/opt/gow-full-x86",
            ) or name.startswith(("/opt/gow-full-x86/", "/nix/store/"))
            if not allowed:
                errors.append(f"unapproved addition: {name}")
            elif (
                name in ("/opt", "/nix", "/nix/store", "/opt/gow-full-x86")
                and new[name]["type"] != stat.S_IFDIR
            ):
                errors.append(f"addition parent is not a directory: {name}")
        if errors:
            raise ValueError("\n".join(errors))
        return {"verified_stock_paths": len(old), "added_paths": len(new) - len(old)}

    @staticmethod
    def compare_archive(
        archive: Path, reference: Snapshot, root: Path
    ) -> dict[str, int]:
        """Compare all stock metadata and stream original file bytes directly.

        The assembly's original stock archive is the read-only reference until
        saved-image verification finishes. No duplicate reference tree is needed.
        Added project files are checked for allowed placement, not fingerprinted.
        """
        result = Inventory.compare(reference, Inventory(root).capture())
        seen: set[str] = set()
        with tarfile.open(archive, "r|*") as stock:
            for member in stock:
                name = "/" + str(PurePosixPath(member.name)).removeprefix("./")
                if name == "/.":
                    name = "/"
                if name not in reference["entries"]:
                    message = f"unexpected original archive path: {name}"
                    raise ValueError(message)
                if not member.isfile():
                    continue
                seen.add(name)
                original = stock.extractfile(member)
                if original is None:
                    message = f"original stock bytes missing: {name}"
                    raise ValueError(message)
                with original, (root / name.lstrip("/")).open("rb") as candidate:
                    _compare_streams(
                        original,
                        candidate,
                        message=f"changed stock content: {name}",
                    )
        regular = {
            name
            for name, entry in reference["entries"].items()
            if entry["type"] == stat.S_IFREG
        }
        # Hardlink records carry no payload; their canonical sibling does.
        for name in regular - seen:
            links = reference["entries"][name].get("hardlinks", [])
            if not any(link in seen for link in links):
                message = f"original stock bytes missing: {name}"
                raise ValueError(message)
        return result


def saved_image_layer(archive: Path, output: Path) -> Path:
    """Copy the sole Docker-save layer byte-for-byte without extracting it."""
    with tarfile.open(archive, "r:*") as saved:
        manifest_file = saved.extractfile("manifest.json")
        if manifest_file is None:
            message = "Docker save archive has no manifest"
            raise ValueError(message)
        with manifest_file:
            manifests = json.load(manifest_file)
        if not isinstance(manifests, list) or len(manifests) != 1:
            message = "inventory requires one flattened filesystem layer"
            raise ValueError(message)
        layers = mapping(manifests[0]).get("Layers")
        if not isinstance(layers, list) or len(layers) != 1:
            message = "inventory requires one flattened filesystem layer"
            raise ValueError(message)
        member = saved.getmember(string(layers[0]))
        if not member.isfile():
            message = "saved filesystem layer is not a regular file"
            raise ValueError(message)
        if shutil.disk_usage(output).free < member.size * 2:
            message = (
                f"inventory needs at least {member.size * 2} additional bytes "
                "for layer and unpack"
            )
            raise ValueError(message)
        source = saved.extractfile(member)
        if source is None:
            message = "saved filesystem layer is missing"
            raise ValueError(message)
        layer = output / "filesystem-layer.tar"
        with source, layer.open("xb") as destination:
            shutil.copyfileobj(source, destination, 8 * 1024 * 1024)
    return layer


# Each artifact, destination and configured execution boundary is independent.
def verify_image(  # noqa: PLR0913
    reference: Path,
    image: str,
    builder: str,
    output: Path,
    *,
    project_root: Path,
    docker: list[str],
    stock_root: Path,
    stock_share: Path | None = None,
) -> dict[str, object]:
    """Save an exact image and compare its sole layer in a networkless builder.

    Args:
        reference: Owned complete stock inventory.
        image: Local immutable image identity or selected local fixture tag.
        builder: Provisioned tools image with the installed package.
        output: Fresh owned verification destination.
        project_root: Explicit independent checkout root.
        docker: Configured Docker argv, borrowed from the command boundary.
        stock_root: Original stock archive retained by the current assembly.
        stock_share: Original SHARE archive when verifying a packaged image.

    Returns:
        Stock comparison counts and the verified image selector.
    """
    output = checked_local(output, project_root)
    reference = checked_local(reference, project_root)
    stock_root = checked_local(stock_root, project_root)
    share_mounts: list[str] = []
    share_arguments: list[str] = []
    if stock_share is not None:
        stock_share = checked_local(stock_share, project_root)
        share_mounts = [
            "--mount",
            f"type=bind,src={stock_share},dst=/inputs/stock-share.tar,readonly",
        ]
        share_arguments = ["--stock-share", "/inputs/stock-share.tar"]
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        message = "verification output must be fresh"
        raise ValueError(message)
    archive = output / "image-save.tar"
    with archive.open("xb") as stream:
        # Configured Docker argv and image data stay separate; no shell is used.
        subprocess.run(  # noqa: S603
            [*docker, "image", "save", image], stdout=stream, check=True
        )
    # Mounts come from declared inputs and checked owned destinations.
    subprocess.run(  # noqa: S603
        [
            *docker,
            "run",
            "--rm",
            "--network",
            "none",
            "--name",
            "batocera-gow-full-experiment-inventory-" + os.urandom(4).hex(),
            *project_mounts(project_root.resolve()),
            "--mount",
            f"type=bind,src={output},dst=/work",
            "--mount",
            f"type=bind,src={reference},dst=/inputs/reference.json,readonly",
            "--mount",
            f"type=bind,src={stock_root},dst=/inputs/stock-root.tar,readonly",
            *share_mounts,
            "--env",
            "PYTHONPATH=/project/src",
            "--entrypoint",
            BUILDER_PYTHON,
            builder,
            "-m",
            "batocera_gow.builder.inventory",
            "--project-root",
            "/project",
            "unpack-verify",
            "--archive",
            "/work/image-save.tar",
            "--saved-image",
            "--reference",
            "/inputs/reference.json",
            "--stock-root",
            "/inputs/stock-root.tar",
            *share_arguments,
            "--output",
            "/work",
        ],
        check=True,
    )
    result = read_object(output / "inventory-verification.json")
    result["image"] = image
    return result


def saved_image_layers(
    *, archive: Path, output: Path, expected_image: str, expected_layers: Sequence[str]
) -> list[Path]:
    """Read and verify the actual saved config and every ordered OCI diff ID.

    Only intrinsic image identities are calculated. A filename, tag or layer
    count cannot substitute for config and complete ordered-layer equality.
    """
    with tarfile.open(archive, "r:") as saved:
        config, layer_members = _saved_base_layout(
            saved=saved,
            expected_image=expected_image,
            expected_layers=expected_layers,
        )
        needed = sum(member.size for member in layer_members) * 2 + 1024**3
        if shutil.disk_usage(output).free < needed:
            message = f"saved base verification needs {needed} additional bytes"
            raise ValueError(message)
        (output / "image-config.json").write_bytes(config)
        result: list[Path] = []
        for index, (member, identity) in enumerate(
            zip(layer_members, expected_layers, strict=True)
        ):
            path = output / f"filesystem-layer-{index:03d}.tar"
            _copy_image_layer(saved=saved, member=member, path=path, identity=identity)
            result.append(path)
    return result


# Keep each independently owned archive, inventory, output and OCI identity explicit.
def verify_base_archive(  # noqa: PLR0913
    *,
    archive: Path,
    stock_root: Path,
    stock_share: Path,
    reference: Path,
    share_reference: Path,
    output: Path,
    expected_image: str,
    expected_layers: Sequence[str],
) -> dict[str, object]:
    """Verify complete saved stock/boot/SHARE bytes and metadata in isolation.

    The caller owns the fresh destination and retains the official extraction
    archives until this comparison succeeds. No application image is admitted
    as a base: the only additions are the complete SHARE seed and its parents.
    """
    if any(output.iterdir()):
        message = "base verification output must be fresh"
        raise ValueError(message)
    layers = saved_image_layers(
        archive=archive,
        output=output,
        expected_image=expected_image,
        expected_layers=expected_layers,
    )
    root = output / "unpacked"
    root.mkdir()
    entries: dict[str, tarfile.TarInfo] = {}
    for layer in layers:
        _admit_stock_layer(layer=layer, entries=entries)
        _extract_layer(archive=layer, root=root)
    stock = read_snapshot(reference)
    candidate = Inventory(root).capture()
    allowed = {"/opt", "/opt/gow-full-x86", "/opt/gow-full-x86/stock-share.tar"}
    if candidate["entries"].keys() - stock["entries"].keys() - allowed:
        message = "stock base contains non-stock project or dependency content"
        raise ValueError(message)
    result: dict[str, object] = dict(
        Inventory.compare_archive(
            archive=stock_root,
            reference=stock,
            root=root,
        )
    )
    seed = root / "opt/gow-full-x86/stock-share.tar"
    compare_file(stock_share, seed)
    seed_root = output / "share"
    seed_root.mkdir()
    validate_tar(seed)
    _extract_layer(archive=seed, root=seed_root)
    share = read_snapshot(share_reference)
    if Inventory(seed_root).capture() != share:
        message = "complete SHARE metadata changed"
        raise ValueError(message)
    Inventory.compare_archive(archive=stock_share, reference=share, root=seed_root)
    result.update(
        image=expected_image, layers=list(expected_layers), share_verified=True
    )
    (output / "inventory-verification.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    shutil.rmtree(root)
    shutil.rmtree(seed_root)
    for layer in layers:
        layer.unlink()
    return result


def _addition_name(member: tarfile.TarInfo) -> str:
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


def _tar_parent_metadata(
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


def _snapshot_parent_metadata(
    entry: Entry,
) -> tuple[int, int, int, Decimal, dict[str, bytes]]:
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


def _protected_additive_paths(
    *, stock: Path, base_share_layer: Path
) -> tuple[dict[str, Entry], dict[str, tarfile.TarInfo]]:
    """Read compact stock records and seek past the retained SHARE seed body."""
    snapshot = read_snapshot(stock)
    if snapshot["schema"] != INVENTORY_SCHEMA:
        message = "unsupported inventory schema"
        raise ValueError(message)
    entries = snapshot["entries"]
    for name in entries:
        if name != "/" and (
            not name.startswith("/")
            or str(PurePosixPath(name)) != name
            or ".." in PurePosixPath(name).parts
        ):
            message = "noncanonical protected inventory path"
            raise ValueError(message)
    headers: dict[str, tarfile.TarInfo] = {}
    with (
        base_share_layer.open("rb", buffering=0) as source,
        tarfile.open(fileobj=source, mode="r:") as archive,
    ):
        for member in archive:
            name = _addition_name(member)
            if name in headers or name not in (
                "/",
                "/opt",
                "/opt/gow-full-x86",
                "/opt/gow-full-x86/stock-share.tar",
            ):
                message = "invalid retained stock SHARE layer headers"
                raise ValueError(message)
            if (
                name == "/opt/gow-full-x86/stock-share.tar" and not member.isfile()
            ) or (name != "/opt/gow-full-x86/stock-share.tar" and not member.isdir()):
                message = "invalid retained stock SHARE layer entry type"
                raise ValueError(message)
            headers[name] = member
            # TarFile.next otherwise reads the last payload/padding byte while
            # skipping it. Seek explicitly, including when seed size is aligned.
            archive.fileobj.seek(archive.offset)
    if "/opt/gow-full-x86/stock-share.tar" not in headers or "/" not in entries:
        message = "incomplete retained stock SHARE protection"
        raise ValueError(message)
    return entries, headers


def _addition_hardlinks(
    *, current: dict[str, tarfile.TarInfo], admitted: dict[str, tarfile.TarInfo]
) -> None:
    """Resolve each hardlink chain once, refusing protected targets and cycles."""
    resolved: set[str] = set()
    for name, member in current.items():
        if not member.islnk():
            continue
        chain: set[str] = set()
        target = name
        while target not in resolved:
            if target in chain:
                message = f"additive hardlink cycle: {name}"
                raise ValueError(message)
            chain.add(target)
            destination = current.get(target, admitted.get(target))
            if destination is None or not (destination.isfile() or destination.islnk()):
                message = f"additive hardlink does not name an addition file: {name}"
                raise ValueError(message)
            if destination.isfile():
                break
            link = tarfile.TarInfo(destination.linkname)
            target = _addition_name(link)
        resolved.update(chain)


def _additive_archive_metadata(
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
    name = _addition_name(member)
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
    _tar_parent_metadata(member)
    if member.issym() and (
        not member.linkname
        or "\0" in member.linkname
        or any(part.startswith(".wh.") for part in PurePosixPath(member.linkname).parts)
    ):
        message = f"unsafe additive symlink: {name}"
        raise ValueError(message)
    return name


def _read_additive_headers(layer: Path) -> tuple[dict[str, tarfile.TarInfo], int]:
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


def _preserve_additive_paths(
    *,
    current: dict[str, tarfile.TarInfo],
    protected: dict[str, Entry],
    share: dict[str, tarfile.TarInfo],
    admitted: dict[str, tarfile.TarInfo],
    protected_names: set[str],
) -> set[str]:
    """Require unchanged necessary parents and directory-only ancestor traversal."""
    new_names = current.keys() - protected_names - admitted.keys()
    necessary = {
        str(parent) for name in new_names for parent in PurePosixPath(name).parents
    }
    for name, member in current.items():
        previous = admitted.get(name, share.get(name))
        original = protected.get(name)
        if name in protected_names or previous is not None:
            if (
                not member.isdir()
                or name not in necessary
                or (previous is not None and not previous.isdir())
                or (original is not None and original["type"] != stat.S_IFDIR)
            ):
                message = f"additive overwrite or unnecessary protected parent: {name}"
                raise ValueError(message)
            metadata = (
                _tar_parent_metadata(previous)
                if previous is not None
                else _snapshot_parent_metadata(protected[name])
            )
            if _tar_parent_metadata(member) != metadata:
                message = f"additive parent metadata changed: {name}"
                raise ValueError(message)
        elif not (
            name.startswith(("/nix/store/", "/opt/gow-full-x86/"))
            or (
                name in ("/nix", "/nix/store", "/opt", "/opt/gow-full-x86")
                and member.isdir()
                and name in necessary
            )
        ):
            message = f"unapproved additive path: {name}"
            raise ValueError(message)
        for parent in PurePosixPath(name).parents:
            ancestor_name = str(parent)
            ancestor = current.get(
                ancestor_name, admitted.get(ancestor_name, share.get(ancestor_name))
            )
            ancestor_stock = protected.get(ancestor_name)
            if (ancestor is not None and not ancestor.isdir()) or (
                ancestor is None
                and (ancestor_stock is None or ancestor_stock["type"] != stat.S_IFDIR)
            ):
                message = f"additive path traverses non-directory: {name}"
                raise ValueError(message)
    return new_names


def admit_additive_layers(
    *, layers: Sequence[Path], stock: Path, base_share_layer: Path
) -> dict[str, object]:
    """Admit headers only, preserving an already proven format2 stock base.

    Args:
        layers: Ordered new uncompressed layer TARs, never retained stock layers.
        stock: Original compact stock inventory.
        base_share_layer: Retained stock SHARE layer, read by seeking over bodies.

    Returns:
        Path/layer counts and versioned per-layer archive metadata. Name budgets
        include protected headers and implied ancestors, before global deduping.
        These statistics are not image proof until the caller binds them to its
        actual image and exact ordered added-layer DiffIDs.

    Raises:
        ValueError: If an addition changes protected content or metadata, masks
            another path, uses unsafe links, or leaves the declared addition roots.
    """
    protected, share = _protected_additive_paths(
        stock=stock, base_share_layer=base_share_layer
    )
    admitted: dict[str, tarfile.TarInfo] = {}
    protected_names = protected.keys() | share.keys()
    archive_metadata: list[dict[str, int]] = []
    for layer in layers:
        current, archive_bytes = _read_additive_headers(layer)
        new_names = _preserve_additive_paths(
            current=current,
            protected=protected,
            share=share,
            admitted=admitted,
            protected_names=protected_names,
        )
        _addition_hardlinks(current=current, admitted=admitted)
        archive_metadata.append(
            _additive_archive_metadata(current=current, archive_bytes=archive_bytes)
        )
        for name in new_names:
            for parent in PurePosixPath(name).parents:
                if str(parent) in protected_names and str(parent) not in current:
                    message = (
                        f"additive layer omits protected parent metadata: {parent}"
                    )
                    raise ValueError(message)
        admitted.update(
            (name, member)
            for name, member in current.items()
            if name not in protected_names
        )
    return {
        "verified_stock_paths": len(protected),
        "protected_paths": len(protected_names),
        "additions": len(admitted),
        "added_paths": len(admitted),
        "layers_verified": len(layers),
        "protected_content_preserved": True,
        "archive_metadata": {
            "schema": 1,
            "path_grammar": "canonical-posix-4096-128-v1",
            "layers": archive_metadata,
        },
    }


# Each path and intrinsic identity has an independent ownership boundary.
def verify_derived_archive(  # noqa: PLR0913
    *,
    archive: Path,
    output: Path,
    expected_image: str,
    expected_layers: Sequence[str],
    base_layers: Sequence[str],
    stock: Path,
    base_share_layer: Path,
) -> dict[str, object]:
    """Verify an actual Docker save while borrowing unchanged base-layer proof.

    Only added layer bodies are copied and hashed. The caller owns a fresh
    output directory and the saved archive; neither is extracted. Retained
    config and report bind admission to the complete ordered image identity.

    Raises:
        ValueError: If the exact base prefix, physical layout, added bytes,
            normal startup configuration or additive admission is invalid.
    """
    if (
        not base_layers
        or len(base_layers) >= len(expected_layers)
        or list(expected_layers[: len(base_layers)]) != list(base_layers)
    ):
        message = "derived image requires an exact nonempty base layer prefix"
        raise ValueError(message)
    if any(output.iterdir()):
        message = "derived verification output must be fresh"
        raise ValueError(message)
    with (
        archive.open("rb", buffering=0) as source,
        tarfile.open(fileobj=source, mode="r:") as saved,
    ):
        encoded, members = _saved_base_layout(
            saved=saved, expected_image=expected_image, expected_layers=expected_layers
        )
        config = mapping(json.loads(encoded))
        startup = mapping(config.get("config"))
        if (
            config.get("architecture") != "amd64"
            or config.get("os") != "linux"
            or mapping(config.get("rootfs")).get("type") != "layers"
            or startup.get("User") != "0"
            or startup.get("WorkingDir") != "/"
            or startup.get("Env")
            != [
                "GOW_FULL_X86_EXPERIMENT=1",
                "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            ]
            or startup.get("Entrypoint")
            != [
                "/usr/bin/python3",
                "/opt/gow-full-x86/startup.py",
                "--",
                "/opt/gow-full-x86/entrypoint.sh",
            ]
            or startup.get("Cmd") != ["/opt/gow-full-x86/frontend.sh"]
            or startup.get("Volumes")
            or startup.get("OnBuild")
        ):
            message = "derived image configuration does not preserve normal startup"
            raise ValueError(message)
        added = members[len(base_layers) :]
        needed = sum(member.size for member in added) + len(encoded) + 1024**2
        if shutil.disk_usage(output).free < needed:
            message = f"derived verification needs {needed} additional bytes"
            raise ValueError(message)
        layers: list[Path] = []
        for index in range(len(base_layers), len(members)):
            path = output / f"filesystem-layer-{index:03d}.tar"
            _copy_image_layer(
                saved=saved,
                member=members[index],
                path=path,
                identity=expected_layers[index],
            )
            layers.append(path)
    result = admit_additive_layers(
        layers=layers, stock=stock, base_share_layer=base_share_layer
    )
    metadata = mapping(result["archive_metadata"])
    metadata.update(
        image=expected_image, diff_ids=list(expected_layers[len(base_layers) :])
    )
    result["archive_metadata"] = metadata
    result.update(
        image=expected_image,
        layers=list(expected_layers),
        base_layers=list(base_layers),
    )
    (output / "image-config.json").write_bytes(encoded)
    (output / "inventory-verification.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    return result


def _saved_bytes(saved: tarfile.TarFile, name: str) -> bytes:
    member = saved.getmember(name)
    if not member.isfile() or member.size > 16 * 1024 * 1024:
        message = "invalid saved image configuration or manifest"
        raise ValueError(message)
    stream = saved.extractfile(member)
    if stream is None:
        message = "saved image configuration or manifest missing"
        raise ValueError(message)
    with stream:
        return stream.read()


def _saved_base_layout(
    *, saved: tarfile.TarFile, expected_image: str, expected_layers: Sequence[str]
) -> tuple[bytes, list[tarfile.TarInfo]]:
    members: list[tarfile.TarInfo] = []
    for member in saved:
        members.append(member)
        # Skip physical bodies without TarFile.next's trailing-byte read.
        saved.fileobj.seek(saved.offset)
    names = [member.name for member in members]
    if len(set(names)) != len(names):
        message = "duplicate saved image member"
        raise ValueError(message)
    for member in members:
        name = PurePosixPath(member.name)
        if name.is_absolute() or ".." in name.parts:
            message = "unsafe saved image path"
            raise ValueError(message)
    manifests: object = json.loads(_saved_bytes(saved, "manifest.json"))
    if not isinstance(manifests, list) or len(manifests) != 1:
        message = "base verification requires exactly one saved image"
        raise ValueError(message)
    manifest = mapping(manifests[0])
    encoded = _saved_bytes(saved, string(manifest.get("Config")))
    if "sha256:" + hashlib.sha256(encoded).hexdigest() != expected_image:
        message = "saved image configuration identity mismatch"
        raise ValueError(message)
    config = mapping(json.loads(encoded))
    identities = mapping(config.get("rootfs")).get("diff_ids")
    if not expected_layers or identities != list(expected_layers):
        message = "saved image ordered layer identity mismatch"
        raise ValueError(message)
    layers = manifest.get("Layers")
    if not isinstance(layers, list) or len(layers) != len(expected_layers):
        message = "saved image ordered layer count mismatch"
        raise ValueError(message)
    layer_members = [saved.getmember(string(name)) for name in layers]
    if any(
        not member.isfile() or member.size > STOCK_LAYER_BYTES
        for member in layer_members
    ):
        message = "saved physical layer is invalid or exceeds publication limit"
        raise ValueError(message)
    return encoded, layer_members


def _copy_image_layer(
    *, saved: tarfile.TarFile, member: tarfile.TarInfo, path: Path, identity: str
) -> None:
    source = saved.extractfile(member)
    if source is None:
        message = "saved image layer missing"
        raise ValueError(message)
    digest = hashlib.sha256()
    with source, path.open("xb") as destination:
        for block in iter(lambda: source.read(8 * 1024 * 1024), b""):
            digest.update(block)
            destination.write(block)
    if "sha256:" + digest.hexdigest() != identity:
        message = "saved image ordered layer bytes mismatch"
        raise ValueError(message)


def _stock_member_name(member: tarfile.TarInfo) -> str:
    name = PurePosixPath(member.name)
    if (
        name.is_absolute()
        or ".." in name.parts
        or any(part.startswith(".wh.") for part in name.parts)
    ):
        message = "unsafe stock base layer member"
        raise ValueError(message)
    if member.islnk():
        target = PurePosixPath(member.linkname)
        if target.is_absolute() or ".." in target.parts:
            message = "unsafe stock base hardlink"
            raise ValueError(message)
    return str(name)


def _admit_stock_layer(*, layer: Path, entries: dict[str, tarfile.TarInfo]) -> None:
    current: set[str] = set()
    with tarfile.open(layer, "r:") as tar:
        for member in tar:
            name = _stock_member_name(member)
            previous = entries.get(name)
            if name in current or (
                previous is not None and not (previous.isdir() and member.isdir())
            ):
                message = "stock base layer overwrites a protected path"
                raise ValueError(message)
            if previous is not None and any(
                getattr(previous, field) != getattr(member, field)
                for field in ("mode", "uid", "gid", "mtime", "pax_headers")
            ):
                message = "stock base parent metadata changed"
                raise ValueError(message)
            current.add(name)
            entries[name] = member
    _validate_tar_links(entries)


def _extract_layer(*, archive: Path, root: Path) -> None:
    subprocess.run(  # noqa: S603
        [
            "/usr/bin/env",
            "tar",
            "--extract",
            "--file",
            str(archive),
            "--directory",
            str(root),
            "--numeric-owner",
            "--same-owner",
            "--same-permissions",
            "--acls",
            "--xattrs",
            "--xattrs-include=*",
            "--delay-directory-restore",
        ],
        check=True,
    )


class BaseArguments(argparse.Namespace):
    """Explicit paths and intrinsic identities for isolated base verification."""

    archive: Path | None = None
    stock_root: Path | None = None
    stock_share: Path | None = None
    reference: Path | None = None
    share_reference: Path | None = None
    output: Path | None = None
    expected_image: str | None = None
    expected_layers: str | None = None


def verify_base_command(arguments: Sequence[str]) -> dict[str, object]:
    """Run saved stock-base verification through its maintained CLI."""
    parser = argparse.ArgumentParser(description=verify_base_archive.__doc__)
    for name in (
        "archive",
        "stock-root",
        "stock-share",
        "reference",
        "share-reference",
        "output",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--expected-image", required=True)
    parser.add_argument("--expected-layers", required=True)
    args = BaseArguments()
    parser.parse_args(arguments, namespace=args)
    if args.archive is None or args.stock_root is None or args.stock_share is None:
        parser.error("--archive, --stock-root and --stock-share are required")
    if args.reference is None or args.share_reference is None or args.output is None:
        parser.error("--reference, --share-reference and --output are required")
    if args.expected_image is None or args.expected_layers is None:
        parser.error("--expected-image and --expected-layers are required")
    layers: object = json.loads(args.expected_layers)
    if not isinstance(layers, list) or not all(
        isinstance(value, str) for value in layers
    ):
        parser.error("--expected-layers requires an ordered JSON array of OCI diff IDs")
    return verify_base_archive(
        archive=args.archive,
        stock_root=args.stock_root,
        stock_share=args.stock_share,
        reference=args.reference,
        share_reference=args.share_reference,
        output=args.output,
        expected_image=args.expected_image,
        expected_layers=[string(value) for value in layers],
    )


def main() -> None:
    """Run installed inventory capture or networkless archive comparison."""
    if len(sys.argv) > 1 and sys.argv[1] == "verify-base":
        sys.stdout.write(json.dumps(verify_base_command(sys.argv[2:]), indent=2) + "\n")
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("capture")
    capture.add_argument("--root", required=True, type=Path)
    capture.add_argument("--output", required=True, type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("--reference", required=True, type=Path)
    verify.add_argument("--stock-root", required=True, type=Path)
    verify.add_argument("--stock-share", type=Path)
    verify.add_argument("--image", required=True)
    verify.add_argument("--builder", required=True)
    verify.add_argument("--output", type=Path)
    verify.add_argument("--docker", default=os.environ.get("DOCKER", "docker"))
    unpack = commands.add_parser("unpack-verify")
    unpack.add_argument("--archive", required=True, type=Path)
    unpack.add_argument("--saved-image", action="store_true")
    unpack.add_argument("--reference", required=True, type=Path)
    unpack.add_argument("--stock-root", required=True, type=Path)
    unpack.add_argument("--stock-share", type=Path)
    unpack.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "capture":
        args.output.write_text(
            json.dumps(Inventory(args.root).capture(), indent=2) + "\n",
            encoding="utf-8",
        )
        return
    if args.command == "verify":
        project_root = args.project_root.resolve()
        output = (
            args.output
            if args.output is not None
            else project_root / "output/gow-full-x86/inventory-verification"
        )
        docker = shlex.split(args.docker)
        if not docker:
            parser.error("--docker requires a nonempty executable argv")
        sys.stdout.write(
            json.dumps(
                verify_image(
                    args.reference,
                    args.image,
                    args.builder,
                    output,
                    project_root=project_root,
                    docker=docker,
                    stock_root=args.stock_root,
                    stock_share=args.stock_share,
                ),
                indent=2,
            )
            + "\n"
        )
        return
    output = args.output
    root = output / "unpacked"
    root.mkdir()
    (output / "tmp").mkdir(exist_ok=True)
    archive = (
        saved_image_layer(args.archive, output) if args.saved_image else args.archive
    )
    validate_tar(archive)
    # Validated archive and owned extraction root are passed as separate argv.
    subprocess.run(  # noqa: S603
        [
            "/usr/bin/tar",
            "--extract",
            "--file",
            str(archive),
            "--directory",
            str(root),
            "--numeric-owner",
            "--same-owner",
            "--same-permissions",
            "--acls",
            "--xattrs",
            "--xattrs-include=*",
            "--delay-directory-restore",
        ],
        check=True,
    )
    result = Inventory.compare_archive(
        archive=args.stock_root, reference=read_snapshot(args.reference), root=root
    )
    if args.stock_share is not None:
        compare_file(args.stock_share, root / "opt/gow-full-x86/stock-share.tar")
        result["share_verified"] = True
    (output / "inventory-verification.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    shutil.rmtree(root)
    if args.saved_image:
        archive.unlink()
        args.archive.unlink()


if __name__ == "__main__":
    main()
