"""Protect output through visible process, mount and container references."""

import errno
import json
import os
import select
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.integration.local.output.reference_fixtures import (
    FIXTURE,
    container,
    scanner,
    synthetic_proc,
)


@pytest.mark.parametrize("source", ["mounts", "binds"])
def test_stopped_container_bind_protects_ancestors_and_descendants(
    tmp_path: Path, source: str
) -> None:
    """Stopped binds protect both their payload and enclosing deletion tree."""
    generation = tmp_path / "output/attempt-old"
    generation.mkdir(parents=True)
    archive = generation / "image.tar"
    archive.write_bytes(b"archive")
    other = tmp_path / "output/attempt-other"
    other.mkdir()
    proc, system = synthetic_proc(tmp_path)
    record = container(
        mounts=[{"Type": "bind", "Source": str(archive)}] if source == "mounts" else [],
        binds=[f"{archive}:/data:ro"] if source == "binds" else None,
    )
    protected = scanner(tmp_path, proc, system, [record]).protected(
        [generation, archive, other]
    )
    assert set(protected) == {generation, archive}
    assert all("container" in reason for reason in protected.values())
    assert archive.read_bytes() == b"archive"


@pytest.mark.parametrize(
    "reference",
    [
        "fd",
        "cwd",
        "exe",
        "root",
        "maps",
        "mount-root",
        "mountpoint",
        "overlay",
        "loop",
        "argument",
    ],
)
def test_each_visible_reference_protects_only_the_related_output(
    tmp_path: Path, reference: str
) -> None:
    """Kernel, mount, loop and argument references defer the containing tree."""
    generation = tmp_path / "output/attempt-old"
    generation.mkdir(parents=True)
    archive = generation / "image.tar"
    archive.write_bytes(b"owned bytes")
    unrelated = tmp_path / "output/attempt-unrelated"
    unrelated.mkdir()
    proc, system = synthetic_proc(tmp_path)
    process = proc / "123"
    if reference == "fd":
        (process / "fd/4").symlink_to(archive)
    elif reference in {"cwd", "exe", "root"}:
        (process / reference).unlink()
        (process / reference).symlink_to(generation if reference != "exe" else archive)
    elif reference == "maps":
        (process / "maps").write_text(
            f"1000-2000 r--p 00000000 08:01 1 {archive}\n", encoding="utf-8"
        )
    elif reference in {"mount-root", "mountpoint"}:
        mount_root = archive if reference == "mount-root" else Path("/")
        mountpoint = archive if reference == "mountpoint" else Path("/mnt/fixture")
        (process / "mountinfo").write_text(
            f"2 1 8:1 {mount_root} {mountpoint} rw - ext4 /dev/root rw\n",
            encoding="utf-8",
        )
    elif reference == "overlay":
        (process / "mountinfo").write_text(
            f"2 1 0:9 / /mnt/fixture rw - overlay overlay rw,lowerdir={generation}\n",
            encoding="utf-8",
        )
    elif reference == "loop":
        loop = system / "block/loop3/loop"
        loop.mkdir(parents=True)
        (loop / "backing_file").write_text(str(archive) + "\n", encoding="utf-8")
    else:
        (process / "cmdline").write_bytes(
            b"fixture\0--input=" + os.fsencode(generation) + b"\0"
        )
    protected = scanner(tmp_path, proc, system, []).protected(
        [generation, archive, unrelated]
    )
    assert set(protected) == {generation, archive}
    assert all(not reason.startswith("unknown") for reason in protected.values())
    assert archive.read_bytes() == b"owned bytes"


def test_mount_namespace_on_separate_filesystem_maps_to_host_output(
    tmp_path: Path,
) -> None:
    """Filesystem-relative namespace roots are translated through host mounts."""
    candidate = tmp_path / "output/attempt-old"
    candidate.mkdir(parents=True)
    proc, system = synthetic_proc(tmp_path)
    host = proc / "124"
    shutil.copytree(proc / "123", host, symlinks=True)
    (proc / "self").unlink()
    (proc / "self").symlink_to("124", target_is_directory=True)
    (host / "mountinfo").write_text(
        f"1 0 8:2 / {tmp_path} rw - ext4 /dev/data rw\n", encoding="utf-8"
    )
    (proc / "123/mountinfo").write_text(
        "2 0 8:2 /output/attempt-old /data rw - ext4 /dev/data rw\n",
        encoding="utf-8",
    )
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {
        candidate: "mount namespace 123"
    }


def test_checkout_cwd_and_ordinary_root_mount_do_not_protect_descendants(
    tmp_path: Path,
) -> None:
    """Merely running from the checkout does not make every output busy."""
    candidate = tmp_path / "output/unused"
    candidate.mkdir(parents=True)
    proc, system = synthetic_proc(tmp_path, cwd=tmp_path)
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {}


@pytest.mark.parametrize(
    ("use", "reason"),
    [
        ("visibility", None),
        ("alias", "mount namespace 123"),
        ("artifact", "mount namespace 123"),
        ("subtree", "mount namespace 123"),
        ("open-file", "process 123 open file"),
        ("cwd", "process 123 cwd"),
        ("stopped-bind", "container bind"),
    ],
)
def test_same_path_namespace_visibility_keeps_specific_reference_guards(
    tmp_path: Path, use: str, reason: str | None
) -> None:
    """Ordinary namespace visibility is not use; actual artifact references are."""
    generation = tmp_path / "output/attempt-old"
    generation.mkdir(parents=True)
    archive = generation / "image.tar"
    archive.write_bytes(b"owned payload")
    proc, system = synthetic_proc(tmp_path)
    process = proc / "123"
    source = tmp_path
    target = tmp_path
    if use == "alias":
        target = Path("/visible")
    elif use == "artifact":
        source = archive
        target = archive
    elif use == "subtree":
        source = generation / "mounted-child"
        source.mkdir()
        target = source
    elif use == "open-file":
        (process / "fd/4").symlink_to(archive)
    elif use == "cwd":
        (process / "cwd").unlink()
        (process / "cwd").symlink_to(generation, target_is_directory=True)
    (process / "mountinfo").write_text(
        f"2 1 8:1 {source} {target} rw - ext4 /dev/root rw\n",
        encoding="utf-8",
    )
    containers = (
        [container(mounts=[{"Type": "bind", "Source": str(archive)}], binds=None)]
        if use == "stopped-bind"
        else []
    )
    protected = scanner(tmp_path, proc, system, containers).protected([generation])
    assert protected == ({} if reason is None else {generation: reason})
    assert archive.read_bytes() == b"owned payload"


def test_symlink_aliases_match_without_replacing_returned_candidate(
    tmp_path: Path,
) -> None:
    """Matching aliases never grants deletion permission or rewrites keys."""
    outside = tmp_path / "operator"
    outside.mkdir()
    archive = outside / "image.tar"
    archive.write_bytes(b"operator bytes")
    (tmp_path / "output").mkdir()
    alias = tmp_path / "output/alias"
    alias.symlink_to(outside, target_is_directory=True)
    proc, system = synthetic_proc(tmp_path)
    (proc / "123/fd/4").symlink_to(archive)
    protected = scanner(tmp_path, proc, system, []).protected([alias])
    assert set(protected) == {alias}
    assert protected[alias] == "process 123 open file"
    assert alias.is_symlink()
    assert archive.read_bytes() == b"operator bytes"


@pytest.mark.parametrize("kind", ["open", "cwd", "mmap", "proc-file"])
def test_owned_child_actual_open_cwd_and_mmap_survive(
    tmp_path: Path, kind: str
) -> None:
    """A real owned child holds bytes whose path never appears in its cmdline."""
    candidate = tmp_path / "output/owned"
    candidate.mkdir(parents=True)
    archive = candidate / "image.tar"
    archive.write_bytes(b"real mapped bytes")
    proc, system = synthetic_proc(tmp_path)
    with subprocess.Popen(  # noqa: S603  # Maintained stdlib-only fixture.
        [sys.executable, "-S", str(FIXTURE), "hold"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        try:
            assert child.stdin is not None
            assert child.stdout is not None
            child.stdin.write(
                json.dumps(
                    {"kind": kind, "path": str(candidate if kind == "cwd" else archive)}
                )
                + "\n"
            )
            child.stdin.flush()
            readable, _, _ = select.select([child.stdout], [], [], 5)
            assert readable, "Owned reference child did not become ready"
            assert child.stdout.readline() == "ready\n"
            (proc / str(child.pid)).symlink_to(
                Path("/proc") / str(child.pid), target_is_directory=True
            )
            protected = scanner(tmp_path, proc, system, []).protected([candidate])
            assert set(protected) == {candidate}
            assert protected[candidate].startswith(f"process {child.pid} ")
            assert archive.read_bytes() == b"real mapped bytes"
        finally:
            child.communicate(input="\n", timeout=5)
    assert child.returncode == 0


def test_current_process_open_descriptor_is_not_excluded(tmp_path: Path) -> None:
    """The scanner's process can itself hold an operator reference."""
    candidate = tmp_path / "output/image.tar"
    candidate.parent.mkdir()
    candidate.write_bytes(b"current process bytes")
    proc, system = synthetic_proc(tmp_path)
    (proc / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    with candidate.open("rb"):
        protected = scanner(tmp_path, proc, system, []).protected([candidate])
    assert protected == {candidate: f"process {os.getpid()} open file"}


def test_nonleader_thread_mount_namespace_protects_output(tmp_path: Path) -> None:
    """A task's unshared namespace must not be hidden by its leader's mounts."""
    candidate = tmp_path / "output/thread-held"
    candidate.mkdir(parents=True)
    proc, system = synthetic_proc(tmp_path)
    shutil.copytree(proc / "123", proc / "124", symlinks=True)
    task = proc / "123/task/456"
    shutil.copytree(proc / "124", task, symlinks=True)
    (task / "mountinfo").write_text(
        f"2 1 8:1 {candidate} /data rw - ext4 /dev/root rw\n", encoding="utf-8"
    )
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {
        candidate: "mount namespace 456"
    }


def test_escaped_mount_path_and_relative_argument_match_owned_output(
    tmp_path: Path,
) -> None:
    """Kernel octal paths and direct relative arguments match the same tree."""
    candidate = tmp_path / "output/space here"
    candidate.mkdir(parents=True)
    proc, system = synthetic_proc(tmp_path)
    escaped = str(candidate).replace(" ", r"\040")
    (proc / "123/mountinfo").write_text(
        f"2 1 8:1 {escaped} /data rw - ext4 /dev/root rw\n", encoding="utf-8"
    )
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {
        candidate: "mount namespace 123"
    }
    (proc / "123/mountinfo").write_text(
        "1 0 8:1 / / rw - ext4 /dev/root rw\n", encoding="utf-8"
    )
    (proc / "123/cmdline").write_bytes(b"fixture\0--input=output/space here\0")
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {
        candidate: "process 123 argument"
    }


def test_unrelated_cwd_with_explicit_output_argument_protects_ancestor(
    tmp_path: Path,
) -> None:
    """An explicit future output argument protects it before any file opens."""
    generation = tmp_path / "output/attempt-in-progress"
    archive = generation / "not-created-yet.tar"
    proc, system = synthetic_proc(tmp_path, cwd=tmp_path)
    (proc / "123/cmdline").write_bytes(
        b"fixture\0--destination\0" + os.fsencode(archive) + b"\0"
    )
    assert scanner(tmp_path, proc, system, []).protected([generation]) == {
        generation: "process 123 argument"
    }


def test_container_project_bind_protects_all_candidates(tmp_path: Path) -> None:
    """An explicit project bind is use, unlike a process's incidental cwd."""
    candidates = [tmp_path / "output/a", tmp_path / "output/b"]
    proc, system = synthetic_proc(tmp_path)
    record = container(mounts=[], binds=[f"{tmp_path}:/project:ro"])
    assert scanner(tmp_path, proc, system, [record]).protected(
        candidates
    ) == dict.fromkeys(candidates, "container bind")


def test_incomplete_container_inspection_defers_all_candidates(tmp_path: Path) -> None:
    """Missing bind metadata cannot be silently interpreted as no references."""
    candidates = [tmp_path / "output/a", tmp_path / "output/b"]
    proc, system = synthetic_proc(tmp_path)
    incomplete: dict[str, object] = {"Id": "a" * 64, "Mounts": []}
    protected = scanner(tmp_path, proc, system, [incomplete]).protected(candidates)
    assert set(protected) == set(candidates)
    assert all("unknown use:" in reason for reason in protected.values())


def test_namespace_pseudo_root_is_valid_without_masking_output_mounts(
    tmp_path: Path,
) -> None:
    """Linux nsfs uses a namespace identity, not an absolute filesystem root."""
    candidate = tmp_path / "output/mounted"
    candidate.mkdir(parents=True)
    proc, system = synthetic_proc(tmp_path)
    (proc / "123/mountinfo").write_text(
        "1 0 8:1 / / rw - ext4 /dev/root rw\n"
        "2 1 0:4 net:[4026531840] /run/netns/owned rw shared:8 - nsfs nsfs rw\n"
        f"3 1 8:1 {candidate} /data rw - ext4 /dev/root rw\n",
        encoding="utf-8",
    )
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {
        candidate: "mount namespace 123"
    }


@pytest.mark.parametrize(
    ("root_field", "filesystem"),
    [
        ("relative-root", "ext4"),
        ("net:[not-a-number]", "nsfs"),
        ("net:[4026531840]", "ext4"),
        ("unrecognized:[4026531840]", "nsfs"),
    ],
)
def test_invalid_nonpath_mount_root_remains_unknown(
    tmp_path: Path, root_field: str, filesystem: str
) -> None:
    """Supporting namespace identities does not admit malformed mount records."""
    candidate = tmp_path / "output/unknown"
    proc, system = synthetic_proc(tmp_path)
    (proc / "123/mountinfo").write_text(
        f"2 1 0:4 {root_field} /mnt/fixture rw - {filesystem} source rw\n",
        encoding="utf-8",
    )
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {
        candidate: "unknown use: invalid mount visibility"
    }


def test_kernel_canonical_references_do_not_touch_unrelated_filesystems(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Kernel-resolved paths need no second lookup on unavailable filesystems."""
    candidate = tmp_path / "output/unused"
    proc, system = synthetic_proc(tmp_path)
    unrelated = Path("/unavailable-network/operator-file")
    (proc / "123/fd/8").symlink_to(unrelated)
    original = Path.resolve

    def resolve(path: Path, *, strict: bool = False) -> Path:
        if path == unrelated:
            raise PermissionError(errno.EACCES, "private unavailable filesystem")
        return original(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve)
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {}


def test_thread_unshared_descriptor_is_not_skipped_with_shared_mappings(
    tmp_path: Path,
) -> None:
    """A thread can own a separate fd table despite mandatory shared memory."""
    candidate = tmp_path / "output/thread-open"
    candidate.mkdir(parents=True)
    proc, system = synthetic_proc(tmp_path)
    shutil.copytree(proc / "123", proc / "124", symlinks=True)
    task = proc / "123/task/456"
    shutil.copytree(proc / "124", task, symlinks=True)
    (task / "fd/8").symlink_to(candidate)
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {
        candidate: "process 456 open file"
    }


def test_foreign_filesystem_root_is_not_a_host_path_reference(tmp_path: Path) -> None:
    """A private tmpfs root can share a name without sharing the host's files."""
    candidate = tmp_path / "output/unused"
    proc, system = synthetic_proc(tmp_path)
    (proc / "123/mountinfo").write_text(
        "1 0 8:1 / / rw - ext4 /dev/root rw\n"
        f"2 1 0:31 {candidate} /private/tmp rw - tmpfs tmpfs rw\n",
        encoding="utf-8",
    )
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {}
