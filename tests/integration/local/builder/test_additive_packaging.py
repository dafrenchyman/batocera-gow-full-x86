"""Tiny real archives exercise ordinary additive packaging and stable reuse."""

import io
import json
import os
import tarfile
from pathlib import Path

from batocera_gow.builder.additions.commands import package_command
from batocera_gow.builder.additions.packaging import package_additions
from batocera_gow.runtime.selection import profile_selection


def write_tar(path: Path, files: dict[str, bytes], *, parents: bool = False) -> None:
    """Create bounded inputs with deliberately nondefault retained metadata."""
    with tarfile.open(path, "w", format=tarfile.PAX_FORMAT) as archive:
        if parents:
            for name in (".", "opt", "opt/gow-full-x86"):
                member = tarfile.TarInfo(name)
                member.type = tarfile.DIRTYPE
                member.mode = 0o755
                member.mtime = 1234567
                member.pax_headers = {
                    "mtime": "1234567.125",
                    "SCHILY.xattr.user.fixture": "base",
                }
                archive.addfile(member)
        for name, data in files.items():
            member = tarfile.TarInfo(name)
            member.uid, member.gid = os.getuid(), os.getgid()
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))


def staged_inputs(directory: Path) -> tuple[Path, Path, Path]:
    """Stage a legacy runtime without invoking any native compiler."""
    runtime = directory / "runtime"
    runtime.mkdir()
    (runtime / "image-selection.json").write_text(
        json.dumps(profile_selection("batocera-v43.1-generic").record()),
        encoding="utf-8",
    )
    for name in (
        "windows-support/observer.c",
        "windows-support/NOTICE",
        "batocera_gow/runtime/fresh_module.py",
        ".build-inputs/build.sh",
        "runtime-inputs.json",
    ):
        path = runtime / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding="utf-8")
    bridge = directory / "bridge.tar"
    write_tar(bridge, {"nix/store/fixture/bin/tool": b"closure"})
    base = directory / "base-share.tar"
    write_tar(base, {"opt/gow-full-x86/stock-share.tar": b"seed"}, parents=True)
    return runtime, bridge, base


def test_public_package_partitions_stable_trees_and_retains_parent_metadata(
    tmp_path: Path,
) -> None:
    """Public CLI emits only additions and discovers freshly staged modules."""
    runtime, bridge, base = staged_inputs(tmp_path)
    output = tmp_path / "output"
    output.mkdir()
    result = package_command(
        [
            "--inside",
            "--runtime",
            str(runtime),
            "--bridge",
            str(bridge),
            "--base-share-layer",
            str(base),
            "--output",
            str(output),
        ],
        project_root=tmp_path,
        docker=[],
    )
    assert result["input_inodes"] == len([runtime, *runtime.rglob("*")])
    assert result["input_bytes"] == sum(
        path.stat().st_size for path in runtime.rglob("*") if path.is_file()
    )
    with tarfile.open(base) as archive:
        parents = {member.name: member for member in archive if member.isdir()}
    for name in ("dependency.tar", "compiled.tar", "project.tar"):
        with tarfile.open(output / name) as archive:
            members = {member.name: member for member in archive}
            assert not any("stock-share.tar" in member for member in members)
            for parent, original in parents.items():
                if name == "dependency.tar" and parent != ".":
                    assert parent not in members
                    continue
                actual = members[parent]
                assert (
                    actual.mode,
                    actual.uid,
                    actual.gid,
                    actual.mtime,
                    actual.pax_headers,
                ) == (
                    original.mode,
                    original.uid,
                    original.gid,
                    original.mtime,
                    original.pax_headers,
                )
            if name == "compiled.tar":
                assert "opt/gow-full-x86/windows-support/NOTICE" in members
            if name == "project.tar":
                assert (
                    "opt/gow-full-x86/batocera_gow/runtime/fresh_module.py" in members
                )
                assert not any("windows-support" in member for member in members)
                assert "opt/gow-full-x86/.build-inputs/build.sh" in members


def test_exact_stable_reuse_skips_native_hooks_and_dependency_extraction(
    tmp_path: Path,
) -> None:
    """Invalid compiler inputs and closure remain untouched during exact reuse."""
    runtime, bridge, base = staged_inputs(tmp_path)
    first = tmp_path / "first"
    first.mkdir()
    package_additions(
        runtime=runtime, bridge=bridge, base_share_layer=base, output=first
    )
    (runtime / "image-selection.json").write_text(
        json.dumps(profile_selection("batocera-v44-v3").record()), encoding="utf-8"
    )
    for name in ("native-parent-input", "parent-input"):
        (runtime / name).mkdir()
        (runtime / name / "unbuilt.c").write_text(
            "not compiler input", encoding="utf-8"
        )
    bridge.write_bytes(b"not an archive")
    second = tmp_path / "second"
    second.mkdir()
    result = package_additions(
        runtime=runtime,
        bridge=bridge,
        base_share_layer=base,
        output=second,
        compiled_layer=first / "compiled.tar",
        dependency_layer=first / "dependency.tar",
    )
    for name in ("compiled.tar", "dependency.tar"):
        assert result[name.removesuffix(".tar") + "_layer"] == str(first / name)
        assert not (second / name).exists()
    with tarfile.open(second / "project.tar") as archive:
        assert not any(
            any(
                tree in member.name
                for tree in ("windows-support", "native-parent-input", "parent-input")
            )
            for member in archive
        )
