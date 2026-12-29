"""Preserve the protected namespace across additive paths and link graphs."""

import os
import tarfile
from pathlib import Path

import pytest

from batocera_gow.builder.inventory.additive import admit_additive_layers
from batocera_gow.builder.stock.layers import extract_archive
from tests.integration.local.builder.inventory.fixtures import (
    directory,
    link,
    project_members,
    regular,
    write_tar,
)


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
