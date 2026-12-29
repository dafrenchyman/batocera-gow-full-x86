"""Admit ordered additions while retaining one protected stock namespace."""

import stat
import tarfile
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from batocera_gow.builder.inventory.additive_headers import (
    addition_name,
    additive_archive_metadata,
    read_additive_headers,
    snapshot_parent_metadata,
    tar_parent_metadata,
)
from batocera_gow.builder.inventory.records import (
    INVENTORY_SCHEMA,
    Entry,
    read_snapshot,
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
            name = addition_name(member)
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
            target = addition_name(link)
        resolved.update(chain)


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
                tar_parent_metadata(previous)
                if previous is not None
                else snapshot_parent_metadata(protected[name])
            )
            if tar_parent_metadata(member) != metadata:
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
        current, archive_bytes = read_additive_headers(layer)
        new_names = _preserve_additive_paths(
            current=current,
            protected=protected,
            share=share,
            admitted=admitted,
            protected_names=protected_names,
        )
        _addition_hardlinks(current=current, admitted=admitted)
        archive_metadata.append(
            additive_archive_metadata(current=current, archive_bytes=archive_bytes)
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
