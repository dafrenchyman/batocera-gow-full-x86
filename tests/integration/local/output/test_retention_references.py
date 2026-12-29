"""Protect pinned original inodes and require current proc mount provenance."""

import errno
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.retention_matches import RetentionReferenceMatches
from batocera_gow.host.output.visibility import ReferenceVisibilityError
from tests.integration.local.output.output_reference_fixture import (
    owned_nested_proc_reference,
)
from tests.integration.local.output.reference_fixtures import synthetic_proc


@pytest.fixture(params=["proc", "proc-cwd"])
def nested_proc_reference(
    tmp_path: Path, request: pytest.FixtureRequest
) -> Iterator[tuple[subprocess.Popen[str], Path, Path, int]]:
    """Retain a genuine proc directory after its nested task, not its holder, exits."""
    proc, _system = synthetic_proc(tmp_path)
    with owned_nested_proc_reference(
        proc=proc, data=tmp_path / "data", kind=str(request.param)
    ) as held:
        yield held


def _ambiguous_proc_mount(text: str, provenance: str) -> str:
    lines = []
    for line in text.splitlines():
        replacement = line
        fields = line.split()
        if fields[4] == "/proc":
            if provenance == "wrong-filesystem":
                replacement = line.replace(" - proc ", " - tmpfs ")
            elif provenance == "wrong-device":
                fields[2] = "8:99"
                replacement = " ".join(fields)
            else:
                lines.append(line)
        lines.append(replacement)
    return "\n".join(lines) + "\n"


def _reference_mountinfo(raw: bytes, provenance: str, read_count: int) -> bytes:
    if provenance == "unknown-mount":
        return b""
    limit = {"changed-mount": 1, "post-change": 2}.get(provenance)
    if limit is not None and read_count > limit:
        return raw + b"999999 1 8:99 / /changed rw - ext4 /dev/new rw\n"
    if provenance in {"wrong-filesystem", "wrong-device", "stacked-mount"}:
        return _ambiguous_proc_mount(
            raw.decode("utf-8", errors="surrogateescape"), provenance
        ).encode("utf-8", errors="surrogateescape")
    return raw


@pytest.mark.parametrize(
    ("provenance", "expected_operation"),
    [
        ("conclusive", None),
        ("missing-pin", "reference inode visibility"),
        ("same-device", "reference inode visibility"),
        ("unknown-mount", "mount visibility"),
        ("changed-mount", "mount visibility"),
        ("changed-root", "mount visibility"),
        ("wrong-filesystem", "reference inode visibility"),
        ("wrong-device", "reference inode visibility"),
        ("stacked-mount", "reference inode visibility"),
        ("post-change", "mount visibility"),
    ],
)
def test_nested_proc_object_requires_conclusive_current_filesystem_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    nested_proc_reference: tuple[subprocess.Popen[str], Path, Path, int],
    provenance: str,
    expected_operation: str | None,
) -> None:
    """Only proved unrelated proc ancestry avoids the nested lifetime lookup."""
    child, process, reference, descriptor = nested_proc_reference
    candidate = tmp_path / "output/original"
    candidate.mkdir(parents=True)
    identity = candidate.stat()
    if provenance == "same-device":
        candidate = reference
        identity = os.fstat(descriptor)
    probe = process / "root" / reference.relative_to("/")
    stat_path, read_bytes = Path.stat, Path.read_bytes
    reads: list[bytes] = []
    probes: list[Path] = []

    def stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == probe:
            probes.append(path)
            # Real proc_fdinfo_permission returns ESRCH for the retained
            # directory's ended task, independently of the alive outer holder.
            return os.stat("0", dir_fd=descriptor)
        if provenance == "changed-root" and reads and path == process / "root":
            return stat_path(tmp_path)
        return stat_path(path, follow_symlinks=follow_symlinks)

    def mountinfo(path: Path) -> bytes:
        raw = read_bytes(path)
        if path == process / "mountinfo":
            reads.append(raw)
            return _reference_mountinfo(
                raw=raw, provenance=provenance, read_count=len(reads)
            )
        return raw

    monkeypatch.setattr(Path, "stat", stat)
    monkeypatch.setattr(Path, "read_bytes", mountinfo)
    matches = RetentionReferenceMatches(
        root=tmp_path,
        candidates=[candidate],
        inodes={}
        if provenance == "missing-pin"
        else {(identity.st_dev, identity.st_ino): candidate},
        shared=None,
    )
    if expected_operation is None:
        scan_local(matches=matches, proc_root=process.parent, sys_root=tmp_path / "sys")
        assert matches.protected == {}
        assert probes == []
    else:
        with pytest.raises(
            ReferenceVisibilityError, match=expected_operation
        ) as failure:
            scan_local(
                matches=matches, proc_root=process.parent, sys_root=tmp_path / "sys"
            )
        if expected_operation == "reference inode visibility":
            assert isinstance(failure.value.__cause__, ProcessLookupError)
            assert failure.value.__cause__.errno == errno.ESRCH
            assert probes == [probe]
        if provenance == "unknown-mount":
            assert failure.value.path == process / "mountinfo"
            assert probes == []
    assert child.poll() is None


@pytest.mark.parametrize(
    ("kind", "relation"),
    [
        ("fd", "direct"),
        ("fd", "ancestor"),
        ("cwd", "direct"),
        ("cwd", "ancestor"),
        ("exe", "direct"),
        ("exe", "ancestor"),
        ("root", "direct"),
    ],
)
def test_retention_original_inode_protects_ordinary_handle_and_ancestors(
    tmp_path: Path, kind: str, relation: str
) -> None:
    """Direct handles and ordinary ancestors protect original inodes through aliases."""
    generation = tmp_path / "output/original"
    generation.mkdir(parents=True)
    target = generation / "held"
    if kind in {"cwd", "root"}:
        target.mkdir()
    else:
        target.write_bytes(b"ordinary underlying bytes")
    candidate = target if relation == "direct" else generation
    info = candidate.stat()
    alias = tmp_path / "alias"
    alias.symlink_to(candidate, target_is_directory=candidate.is_dir())
    reference = alias if relation == "direct" else alias / target.name
    proc, system = synthetic_proc(tmp_path)
    process = proc / "123"
    link = process / "fd/9" if kind == "fd" else process / kind
    if kind != "fd":
        link.unlink()
    link.symlink_to(reference, target_is_directory=target.is_dir())
    if kind == "root":
        # Isolate the root handle from earlier cwd/exe ancestry in this view.
        (process / "cwd").unlink()
        (process / "exe").unlink()
    matches = RetentionReferenceMatches(
        root=tmp_path,
        candidates=[candidate],
        inodes={(info.st_dev, info.st_ino): candidate},
        shared=None,
    )
    scan_local(matches=matches, proc_root=proc, sys_root=system)
    reason = "open file" if kind == "fd" else kind
    assert matches.protected == {candidate: f"process 123 {reason}"}
    assert candidate.stat() == info


def test_changed_table_between_unrelated_descriptors_is_not_hidden_by_reuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reused parsing never turns a newly malformed actor mount view into non-use."""
    candidate = tmp_path / "output/original"
    candidate.mkdir(parents=True)
    info = candidate.stat()
    proc, system = synthetic_proc(tmp_path)
    process = proc / "123"
    for descriptor in ("1", "2"):
        (process / "fd" / descriptor).symlink_to("/dev/null")
    original_bytes = Path.read_bytes
    reads = 0

    def changed_table(path: Path) -> bytes:
        nonlocal reads
        if path == process / "mountinfo":
            reads += 1
            if reads == 2:
                return b"newly malformed actor mount view\n"
        return original_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", changed_table)
    matches = RetentionReferenceMatches(
        root=tmp_path,
        candidates=[candidate],
        inodes={(info.st_dev, info.st_ino): candidate},
        shared=None,
    )
    with pytest.raises(ReferenceVisibilityError, match="invalid mount visibility"):
        scan_local(matches=matches, proc_root=proc, sys_root=system)
    assert candidate.stat() == info
