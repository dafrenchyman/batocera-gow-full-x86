"""Incrementally admit legacy Docker saves without hidden layer expansion.

Only ordinary uncompressed TAR layers are admitted. Validation precedes forwarding
of each input chunk. No archive is extracted, retained, hashed or read twice.
"""

import json
import stat
import sys
import tarfile

_BLOCK = 512
_END_BLOCKS = 2
IMAGE_BYTE_CEILING = 32 * 1024**3
_METADATA_LIMIT = 1024**2
MIN_IMAGE_INODES = 262144
_MAX_PATH_BYTES = 4096
_MAX_PATH_PARTS = 128
_MAX_IMAGE_LAYERS = 128
_NAME_MEMORY_BYTES = 64 * 1024**2
_TRACKED_NAME_POSITIONS = 1024**2
# Four bytes per encoded-name byte, 256 bytes per retained container position,
# and 128MiB for parser/PAX/control/compression temporaries on 64-bit CPython.
PARSER_MEMORY_BYTES = 640 * 1024**2
_PAX_FIELDS = {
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


class ImageArchiveError(ValueError):
    """The stream cannot establish the admitted uncompressed growth bound."""


def image_byte_limit(value: object, *, ceiling: int = IMAGE_BYTE_CEILING) -> int:
    """Require a positive integer byte envelope without coercion or ceiling growth."""
    if type(value) is not int or not 0 < value <= min(ceiling, IMAGE_BYTE_CEILING):
        message = "Image byte envelope must be a positive integer at most 32GiB"
        raise ImageArchiveError(message)
    return value


def image_entry_limit(value: object) -> int:
    """Keep the existing 262144-inode floor and a raw-header-derived finite cap."""
    if (
        type(value) is not int
        or not MIN_IMAGE_INODES <= value <= IMAGE_BYTE_CEILING // _BLOCK
    ):
        message = "Image entry allowance is invalid"
        raise ImageArchiveError(message)
    return value


def _canonical_name(name: str, *, directory: bool) -> str:
    if directory and name in (".", "./"):
        return "."
    canonical = name.removeprefix("./")
    if directory:
        canonical = canonical.removesuffix("/")
    parts = canonical.split("/")
    if (
        not canonical
        or "\0" in canonical
        or len(canonical.encode("utf-8", errors="surrogateescape")) > _MAX_PATH_BYTES
        or len(parts) > _MAX_PATH_PARTS
        or any(part in ("", ".", "..") for part in parts)
    ):
        message = "Image TAR path is outside the canonical POSIX subset"
        raise ImageArchiveError(message)
    return canonical


class _Names:
    """Bound retained name bytes and container positions before every insertion."""

    def __init__(self) -> None:
        self.bytes = 0
        self.positions = 0
        self.tree: dict[str, bool] = {}

    def retain(self, name: str) -> None:
        size = len(name.encode("utf-8", errors="surrogateescape"))
        if (
            self.bytes + size > _NAME_MEMORY_BYTES
            or self.positions + 1 > _TRACKED_NAME_POSITIONS
        ):
            message = "Image TAR retained metadata memory allowance exceeded"
            raise ImageArchiveError(message)
        self.bytes += size
        self.positions += 1


class _Tar:
    def __init__(
        self, *, layer: bool, entry_limit: int, byte_limit: int, names: _Names
    ) -> None:
        self.layer = layer
        self.entry_limit = entry_limit
        self.byte_limit = byte_limit
        self.name_budget = names
        self.nodes: dict[str, bool] = {}
        self.header = bytearray()
        self.metadata = bytearray()
        self.member: tarfile.TarInfo | None = None
        self.remaining = 0
        self.padding = 0
        self.zeros = 0
        self.pax: dict[str, str] = {}
        self.longname: str | None = None
        self.pax_seen = False
        self.longlink = False
        self.layers: list[_Tar] = []
        self.inner: _Tar | None = None
        self.entries = 0
        self.file_bytes = 0
        self.allocated_file_bytes = 0
        self.extended_bytes = 0
        self.blob_layers: set[str] = set()
        self.layer_names: list[str] = []
        self.manifest: list[str] | None = None
        self.config_name: str | None = None

    def _pax(self) -> None:
        if self.pax_seen:
            message = "Repeated PAX headers are outside the admitted TAR subset"
            raise ImageArchiveError(message)
        self.pax_seen = True
        offset = 0
        data = bytes(self.metadata)
        while offset < len(data):
            separator = data.find(b" ", offset)
            if separator < 0:
                message = "Malformed image TAR extended record"
                raise ImageArchiveError(message)
            try:
                length = int(data[offset:separator])
            except ValueError as error:
                message = "Malformed image TAR extended length"
                raise ImageArchiveError(message) from error
            end = offset + length
            if (
                length <= separator - offset + 2
                or end > len(data)
                or data[end - 1 : end] != b"\n"
            ):
                message = "Malformed image TAR extended boundary"
                raise ImageArchiveError(message)
            key, equals, value = data[separator + 1 : end - 1].partition(b"=")
            if not equals:
                message = "Malformed image TAR extended field"
                raise ImageArchiveError(message)
            name = key.decode("utf-8", errors="strict")
            if name not in _PAX_FIELDS and not name.startswith(
                ("SCHILY.xattr.", "SCHILY.acl.")
            ):
                message = "Unsupported or sparse image TAR extension"
                raise ImageArchiveError(message)
            self.pax[name] = value.decode("utf-8", errors="surrogateescape")
            offset = end
        if (self.longname is not None and "path" in self.pax) or (
            self.longlink and "linkpath" in self.pax
        ):
            message = "Conflicting GNU and PAX name extensions are forbidden"
            raise ImageArchiveError(message)

    def _complete(self) -> None:
        member = self.member
        if member is None:
            return
        if member.type == tarfile.XHDTYPE:
            self._pax()
        elif member.type == tarfile.GNUTYPE_LONGNAME:
            if self.longname is not None or "path" in self.pax:
                message = "Conflicting or repeated GNU/PAX names are forbidden"
                raise ImageArchiveError(message)
            self.longname = self.metadata.rstrip(b"\0").decode("utf-8", errors="strict")
        elif member.type == tarfile.GNUTYPE_LONGLINK:
            if self.longlink or "linkpath" in self.pax:
                message = "Conflicting or repeated GNU/PAX links are forbidden"
                raise ImageArchiveError(message)
            self.longlink = True
        elif not self.layer and member.name.removeprefix("./") == "manifest.json":
            self._manifest()
        if self.inner is not None:
            self.inner.finish()
            self.inner.nodes.clear()
            self.layers.append(self.inner)
            self.inner = None
        self.member = None
        self.metadata.clear()

    def _manifest(self) -> None:
        value = json.loads(self.metadata)
        if (
            not isinstance(value, list)
            or len(value) != 1
            or not isinstance(value[0], dict)
        ):
            message = "Legacy image archive requires exactly one manifest"
            raise ImageArchiveError(message)
        layers = value[0].get("Layers")
        config = value[0].get("Config")
        if (
            not isinstance(layers, list)
            or not all(isinstance(name, str) for name in layers)
            or not isinstance(config, str)
            or value[0].get("RepoTags") not in (None, [])
        ):
            message = "Legacy manifest paths or immutable delivery tags are invalid"
            raise ImageArchiveError(message)
        for name in [config, *layers]:
            if _canonical_name(name, directory=False) != name:
                message = "Legacy manifest paths must already be canonical"
                raise ImageArchiveError(message)
        self.config_name = config
        self.manifest = layers

    def _start(self, header: bytes) -> None:
        if header == b"\0" * _BLOCK:
            self.zeros += 1
            return
        if self.zeros:
            message = "Nonzero image TAR data after terminator"
            raise ImageArchiveError(message)
        try:
            member = tarfile.TarInfo.frombuf(header, "utf-8", "surrogateescape")
        except tarfile.HeaderError as error:
            message = "Image layer is not an ordinary uncompressed TAR"
            raise ImageArchiveError(message) from error
        if member.size < 0:
            message = "Negative image TAR member size"
            raise ImageArchiveError(message)
        extension = member.type in (
            tarfile.XHDTYPE,
            tarfile.GNUTYPE_LONGNAME,
            tarfile.GNUTYPE_LONGLINK,
        )
        if extension:
            self.extended_bytes += member.size
            if self.extended_bytes > _METADATA_LIMIT:
                message = "Image TAR extended metadata exceeds limit"
                raise ImageArchiveError(message)
        else:
            self._apply_metadata(member)
            self._admit(member)
        if member.size > self.byte_limit:
            message = "Image TAR member exceeds invocation byte allowance"
            raise ImageArchiveError(message)
        self.member = member
        self.remaining = member.size
        self.padding = (-member.size) % _BLOCK
        if not self.remaining:
            self._complete()

    def _apply_metadata(self, member: tarfile.TarInfo) -> None:
        if "size" in self.pax:
            try:
                member.size = int(self.pax["size"])
            except ValueError as error:
                message = "Invalid image TAR extended size"
                raise ImageArchiveError(message) from error
        member.name = self.pax.get("path", self.longname or member.name)
        self.pax.clear()
        self.longname = None
        self.pax_seen = False
        self.longlink = False
        self.extended_bytes = 0
        if member.size < 0:
            message = "Negative image TAR extended size"
            raise ImageArchiveError(message)

    def _admit(self, member: tarfile.TarInfo) -> None:
        if member.type not in (
            tarfile.REGTYPE,
            tarfile.AREGTYPE,
            tarfile.DIRTYPE,
            tarfile.LNKTYPE,
            tarfile.SYMTYPE,
            tarfile.CHRTYPE,
            tarfile.BLKTYPE,
            tarfile.FIFOTYPE,
        ):
            message = "Unsupported or sparse image TAR member"
            raise ImageArchiveError(message)
        member.name = _canonical_name(member.name, directory=member.isdir())
        self._account_path(member.name, directory=member.isdir())
        if self.layer:
            if not member.isfile() and member.size:
                message = "Non-file image TAR member carries payload"
                raise ImageArchiveError(message)
            if member.isfile():
                self.file_bytes += member.size
                self.allocated_file_bytes += ((member.size + 4095) // 4096) * 4096
            return
        self._admit_outer(member)

    def _entry(self) -> None:
        self.entries += 1
        if self.entries > self.entry_limit:
            message = "Image TAR object allowance exceeded"
            raise ImageArchiveError(message)

    def _remember(self, name: str, *, directory: bool) -> None:
        tree = self.name_budget.tree if self.layer else self.nodes
        if name in tree and tree[name] != directory:
            message = "Image TAR path masks or traverses a non-directory"
            raise ImageArchiveError(message)
        if name in self.nodes:
            if not directory:
                message = "Duplicate image TAR member"
                raise ImageArchiveError(message)
            return
        self.name_budget.retain(name)
        self.nodes[name] = directory
        if self.layer and name not in tree:
            self.name_budget.retain(name)
            tree[name] = directory

    def _account_path(self, name: str, *, directory: bool) -> None:
        parts = name.split("/")
        for count in range(1, len(parts)):
            parent = "/".join(parts[:count])
            if parent not in self.nodes:
                self._entry()
                self._remember(parent, directory=True)
            elif not self.nodes[parent]:
                message = "Image TAR path traverses a non-directory"
                raise ImageArchiveError(message)
        self._entry()
        self._remember(name, directory=directory)

    def admit_metadata(self, name: str, *, directory: bool) -> None:
        """Charge a compact verified producer path without reading its body."""
        self._account_path(name, directory=directory)

    def _admit_outer(self, member: tarfile.TarInfo) -> None:
        name = member.name
        if member.isdir():
            return
        if not member.isfile():
            message = "Legacy image archive requires regular members"
            raise ImageArchiveError(message)
        if name.endswith("/layer.tar") or name in self.blob_layers:
            self.layer_names.append(name)
            self.inner = _Tar(
                layer=True,
                entry_limit=self.entry_limit,
                byte_limit=self.byte_limit,
                names=self.name_budget,
            )
        elif (
            not (
                name in ("manifest.json", "repositories", "oci-layout")
                or name.endswith((".json", "/json", "/VERSION"))
                or name.startswith("blobs/sha256/")
            )
            or member.size > _METADATA_LIMIT
        ):
            message = "Unsupported legacy image archive member"
            raise ImageArchiveError(message)

    def feed(self, data: bytes | memoryview) -> None:
        view = memoryview(data)
        while view:
            if self.remaining:
                count = min(self.remaining, len(view))
                block = view[:count]
                if self.inner is not None:
                    self.inner.feed(block)
                elif self.member is not None and (
                    self.member.type
                    in (
                        tarfile.XHDTYPE,
                        tarfile.GNUTYPE_LONGNAME,
                        tarfile.GNUTYPE_LONGLINK,
                    )
                    or (
                        not self.layer
                        and self.member.name.removeprefix("./") == "manifest.json"
                    )
                ):
                    self.metadata.extend(block)
                self.remaining -= count
                view = view[count:]
                if not self.remaining:
                    self._complete()
            elif self.padding:
                count = min(self.padding, len(view))
                self.padding -= count
                view = view[count:]
            else:
                count = min(_BLOCK - len(self.header), len(view))
                self.header.extend(view[:count])
                view = view[count:]
                if len(self.header) == _BLOCK:
                    self._start(bytes(self.header))
                    self.header.clear()

    def finish(self) -> None:
        if (
            self.remaining
            or self.padding
            or self.header
            or self.zeros < _END_BLOCKS
            or self.pax
            or self.longname
            or self.pax_seen
            or self.longlink
            or self.extended_bytes
        ):
            message = "Incomplete image TAR or dangling extended metadata"
            raise ImageArchiveError(message)


class ImageArchive:
    """Admit one legacy save using bounded header state and no payload copies.

    Args:
        layer_count: Exact selected image's ordered RootFS layer count.
        entry_limit: Conservative per-layer inode allowance from storage admission.
    """

    def __init__(
        self,
        *,
        layer_count: int,
        entry_limit: int = 262144,
        byte_limit: int = IMAGE_BYTE_CEILING,
        expected_layers: tuple[str, ...] = (),
    ) -> None:
        """Own only bounded header state for this one selected image stream."""
        if (
            sys.implementation.name != "cpython"
            or sys.maxsize != (1 << 63) - 1
            or not (3, 12) <= sys.version_info[:2] <= (3, 14)
        ):
            message = "Image parser RAM bound requires supported 64-bit CPython"
            raise ImageArchiveError(message)
        if (
            type(layer_count) is not int
            or not 0 < layer_count <= _MAX_IMAGE_LAYERS
            or type(entry_limit) is not int
            or entry_limit <= 0
        ):
            message = "Positive image layer and entry allowances required"
            raise ImageArchiveError(message)
        self.layer_count = layer_count
        self.archive = _Tar(
            layer=False,
            entry_limit=entry_limit,
            byte_limit=image_byte_limit(byte_limit),
            names=_Names(),
        )
        self.archive.blob_layers = {
            "blobs/sha256/" + value.removeprefix("sha256:") for value in expected_layers
        }

    def feed(self, data: bytes) -> None:
        """Validate the chunk before its caller forwards any of these bytes."""
        self.archive.feed(data)
        if len(self.archive.layers) > self.layer_count:
            message = "Unexpected extra image layers"
            raise ImageArchiveError(message)
        entries = sum(layer.entries for layer in self.archive.layers)
        if self.archive.inner is not None:
            entries += self.archive.inner.entries
        if entries > self.archive.entry_limit:
            message = "Image TAR total entry allowance exceeded"
            raise ImageArchiveError(message)
        if self.archive.zeros >= _END_BLOCKS:
            self._admit_manifest()

    def _admit_manifest(self) -> None:
        manifest = self.archive.manifest
        if (
            manifest is None
            or len(manifest) != self.layer_count
            or len(set(manifest)) != self.layer_count
            or set(manifest) != set(self.archive.layer_names)
        ):
            message = "Legacy manifest does not name exactly the admitted layer TARs"
            raise ImageArchiveError(message)
        config = self.archive.config_name
        if (
            config is None
            or config not in self.archive.nodes
            or self.archive.nodes[config]
            or config in self.archive.layer_names
        ):
            message = "Legacy image config is not bounded ordinary metadata"
            raise ImageArchiveError(message)

    def finish(self) -> dict[str, object]:
        """Require complete framing and retain independently measured growth facts."""
        self.archive.finish()
        self._admit_manifest()
        layers = self.archive.layers
        if len(layers) != self.layer_count:
            message = "Legacy image archive layer count mismatch"
            raise ImageArchiveError(message)
        entries = sum(layer.entries for layer in layers)
        if entries > self.archive.entry_limit:
            message = "Image TAR total entry allowance exceeded"
            raise ImageArchiveError(message)
        return {
            "format": "legacy-uncompressed-sparse-free",
            "layers": len(layers),
            "entries": entries,
            "file_bytes": sum(layer.file_bytes for layer in layers),
            "allocated_file_bytes": sum(layer.allocated_file_bytes for layer in layers),
        }


def _metadata_record(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Missing or invalid producer archive metadata"
        raise ImageArchiveError(message)
    return value


def _metadata_integer(value: object, *, maximum: int) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        message = "Invalid producer archive metadata integer"
        raise ImageArchiveError(message)
    return value


def admit_producer_metadata(
    *, build: dict[str, object], stock: dict[str, object], expected_layers: list[str]
) -> dict[str, int]:
    """Admit durable producer name budgets without opening image archives.

    Args:
        build: Selected build with image-bound preservation archive metadata.
        stock: Its compact verified stock inventory.
        expected_layers: Actual inspected image's complete ordered DiffIDs.

    Returns:
        Conservative retained-name, object and physical-archive projections.

    Raises:
        ImageArchiveError: If evidence is missing, legacy, mismatched or exceeds
            the existing parser bounds. Resident reuse need not call this gate.
    """
    base = _metadata_record(build.get("base"))
    prefix = base.get("layers")
    result = _metadata_record(_metadata_record(build.get("preservation")).get("result"))
    metadata = _metadata_record(result.get("archive_metadata"))
    if (
        not isinstance(prefix, list)
        or not prefix
        or len(expected_layers) > _MAX_IMAGE_LAYERS
        or expected_layers[: len(prefix)] != prefix
        or result.get("layers") != expected_layers
        or type(metadata.get("schema")) is not int
        or metadata.get("schema") != 1
        or metadata.get("path_grammar") != "canonical-posix-4096-128-v1"
        or not isinstance(build.get("image_id"), str)
        or not isinstance(build.get("build_id"), str)
        or metadata.get("image") != build["image_id"]
        or metadata.get("build_id") != build["build_id"]
        or metadata.get("diff_ids") != expected_layers[len(prefix) :]
    ):
        message = "Producer archive metadata does not bind selected image layers"
        raise ImageArchiveError(message)
    added = metadata.get("layers")
    physical = base.get("physical_layers")
    if (
        not isinstance(added, list)
        or len(added) != len(expected_layers) - len(prefix)
        or not isinstance(physical, list)
        or len(physical) != len(prefix)
    ):
        message = "Producer archive metadata has incomplete physical layers"
        raise ImageArchiveError(message)
    names = _Names()
    entries = _metadata_record(stock.get("entries"))
    stock_headers: list[tuple[str, bool]] = []
    for raw_name, raw_entry in entries.items():
        entry = _metadata_record(raw_entry)
        kind = _metadata_integer(entry.get("type"), maximum=stat.S_IFMT(0xFFFF))
        name = raw_name.removeprefix("/").removesuffix("/") or "."
        directory = stat.S_ISDIR(kind)
        stock_headers.append((_canonical_name(name, directory=directory), directory))
    directories: list[tuple[str, bool]] = [
        (name, directory) for name, directory in stock_headers if directory
    ]
    stock_layers: list[list[tuple[str, bool]]] = [
        stock_headers,
        *([directories] * max(0, len(prefix) - 2)),
        [
            (".", True),
            ("opt", True),
            ("opt/gow-full-x86", True),
            ("opt/gow-full-x86/stock-share.tar", False),
        ],
    ]
    objects = 0
    for headers in stock_layers:
        parser = _Tar(
            layer=True,
            entry_limit=MIN_IMAGE_INODES,
            byte_limit=IMAGE_BYTE_CEILING,
            names=names,
        )
        for name, directory in headers:
            parser.admit_metadata(name, directory=directory)
        objects += parser.entries
    archive_bytes = sum(
        _metadata_integer(
            _metadata_record(layer).get("bytes"), maximum=IMAGE_BYTE_CEILING
        )
        for layer in physical
    )
    for raw_layer in added:
        layer = _metadata_record(raw_layer)
        positions = _metadata_integer(
            layer.get("retained_positions"), maximum=_TRACKED_NAME_POSITIONS
        )
        name_bytes = _metadata_integer(
            layer.get("retained_name_bytes"), maximum=_NAME_MEMORY_BYTES
        )
        charged = _metadata_integer(
            layer.get("charged_objects"), maximum=MIN_IMAGE_INODES
        )
        path_bytes = _metadata_integer(
            layer.get("max_path_bytes"), maximum=_MAX_PATH_BYTES
        )
        parts = _metadata_integer(layer.get("max_path_parts"), maximum=_MAX_PATH_PARTS)
        if (
            charged < positions
            or bool(positions) != bool(name_bytes)
            or bool(positions) != bool(path_bytes)
            or bool(positions) != bool(parts)
        ):
            message = "Inconsistent producer archive metadata counts"
            raise ImageArchiveError(message)
        names.bytes += 2 * name_bytes
        names.positions += 2 * positions
        objects += charged
        archive_bytes += _metadata_integer(
            layer.get("archive_bytes"), maximum=IMAGE_BYTE_CEILING
        )
    # Global paths are a subset of the union of layer-local paths. Charging
    # additions twice is conservative without retaining or trusting their names.
    outer_name_bytes = 65536
    outer_positions = 1024
    if (
        names.bytes + outer_name_bytes > _NAME_MEMORY_BYTES
        or names.positions + outer_positions > _TRACKED_NAME_POSITIONS
        or objects > MIN_IMAGE_INODES
    ):
        message = "Producer archive metadata exceeds parser admission allowance"
        raise ImageArchiveError(message)
    return {
        "retained_name_bytes": names.bytes + outer_name_bytes,
        "retained_positions": names.positions + outer_positions,
        "charged_objects": objects,
        "parser_memory_bytes": PARSER_MEMORY_BYTES,
        "archive_bytes_upper": (
            archive_bytes + _METADATA_LIMIT * (len(expected_layers) + 2)
        ),
    }
