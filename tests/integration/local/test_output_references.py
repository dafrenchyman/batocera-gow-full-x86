"""Protect output through the public read-only scanner boundary."""

import errno
import json
import os
import select
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

import pytest

from batocera_gow.host.output_references import (
    ReferenceScanner,
    ReferenceVisibilityError,
    RetentionReferenceMatches,
    scan_local,
)
from tests.integration.local.output_reference_fixture import owned_nested_proc_reference

FIXTURE = Path(__file__).with_name("output_reference_fixture.py")


def synthetic_proc(root: Path, *, cwd: Path | None = None) -> tuple[Path, Path]:
    """Create a visible synthetic process and an empty loop-device inventory."""
    proc = root / "proc"
    process = proc / "123"
    (process / "fd").mkdir(parents=True)
    (process / "task").mkdir()
    (process / "cwd").symlink_to(cwd or root, target_is_directory=True)
    (process / "exe").symlink_to(sys.executable)
    (process / "root").symlink_to("/", target_is_directory=True)
    (process / "maps").write_text("", encoding="utf-8")
    (process / "cmdline").write_bytes(b"fixture\0")
    (process / "stat").write_text(
        "123 (fixture) S " + "0 " * 18 + "1\n", encoding="ascii"
    )
    (process / "mountinfo").write_text(
        "1 0 8:1 / / rw - ext4 /dev/root rw\n", encoding="utf-8"
    )
    host_view = proc / "scanner"
    host_view.mkdir()
    shutil.copyfile(process / "mountinfo", host_view / "mountinfo")
    (proc / "self").symlink_to("scanner", target_is_directory=True)
    system = root / "sys"
    (system / "block").mkdir(parents=True)
    return proc, system


def scanner(
    root: Path,
    proc: Path,
    system: Path,
    containers: list[dict[str, object]],
    *,
    timeout: float = 5.0,
    **environment: str,
) -> ReferenceScanner:
    """Run a maintained Docker transcript executable, not a live daemon."""
    transcript = root / "containers.json"
    transcript.write_text(json.dumps(containers), encoding="utf-8")
    return ReferenceScanner(
        root,
        [sys.executable, "-S", str(FIXTURE), "docker"],
        {**os.environ, "REFERENCE_CONTAINERS": str(transcript), **environment},
        proc_root=proc,
        sys_root=system,
        timeout=timeout,
    )


def container(
    *, mounts: list[dict[str, str]], binds: list[str] | None
) -> dict[str, object]:
    """Describe a stopped container using Docker's inspect fields."""
    return {
        "Id": "a" * 64,
        "State": {"Running": False},
        "Mounts": mounts,
        "HostConfig": {"Binds": binds},
    }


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


@pytest.mark.parametrize(
    "failure", ["missing-proc", "missing-sys", "invalid-mount", "invalid-maps"]
)
def test_unknown_local_visibility_protects_all_without_private_details(
    tmp_path: Path, failure: str
) -> None:
    """Unreadable or malformed kernel inventories cannot mean unused."""
    candidates = [tmp_path / "output/a", tmp_path / "output/b"]
    proc, system = synthetic_proc(tmp_path)
    if failure == "missing-proc":
        proc = tmp_path / "missing-proc"
    elif failure == "missing-sys":
        system = tmp_path / "missing-sys"
    elif failure == "invalid-mount":
        (proc / "123/mountinfo").write_text("private raw data\n", encoding="utf-8")
    else:
        (proc / "123/maps").write_text("private raw data\n", encoding="utf-8")
    protected = scanner(tmp_path, proc, system, []).protected(candidates)
    assert set(protected) == set(candidates)
    assert all(reason.startswith("unknown use:") for reason in protected.values())
    assert all("private raw data" not in reason for reason in protected.values())


@pytest.mark.parametrize("failure", ["failed", "invalid", "hang"])
def test_docker_errors_and_timeout_defer_without_mutating_commands(
    tmp_path: Path, failure: str
) -> None:
    """Read-only Docker failure is bounded and never falls back to image actions."""
    candidate = tmp_path / "output/a"
    proc, system = synthetic_proc(tmp_path)
    log = tmp_path / "commands.jsonl"
    protected = scanner(
        tmp_path,
        proc,
        system,
        [],
        timeout=0.5,
        REFERENCE_DOCKER_MODE=failure,
        REFERENCE_COMMAND_LOG=str(log),
    ).protected([candidate])
    assert set(protected) == {candidate}
    assert protected[candidate].startswith("unknown use:")
    assert "private diagnostic" not in protected[candidate]
    commands = [
        json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
    ]
    assert commands == [["container", "ls", "--all", "--quiet", "--no-trunc"]]


def test_permission_failure_uses_precise_same_interpreter_read_only_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only insufficient local visibility needs the noninteractive helper."""
    candidate = tmp_path / "output/held"
    candidate.mkdir(parents=True)
    proc, system = synthetic_proc(tmp_path, cwd=candidate)
    install_sudo(tmp_path)
    deny_parent_maps(monkeypatch, proc / "123/maps")
    log = tmp_path / "commands.jsonl"
    protected = scanner(
        tmp_path,
        proc,
        system,
        [],
        PATH=str(tmp_path) + os.pathsep + os.environ.get("PATH", ""),
        REFERENCE_COMMAND_LOG=str(log),
    ).protected([candidate])
    assert protected == {candidate: "process 123 cwd"}
    commands = [
        json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
    ]
    assert len(commands) == 2
    assert commands[1][:4] == ["sudo", "-n", sys.executable, "-I"]
    assert Path(commands[1][4]).name == "output_references.py"
    assert commands[1][5:] == ["--scan"]
    assert str(candidate) not in commands[1]


def install_sudo(root: Path) -> None:
    """Install the maintained sudo fixture with this interpreter on PATH."""
    executable = root / "sudo"
    shutil.copyfile(FIXTURE, executable)
    executable.chmod(0o700)
    (root / "python3").symlink_to(sys.executable)


def deny_parent_maps(monkeypatch: pytest.MonkeyPatch, maps: Path) -> None:
    """Inject a permission fault at the proc read boundary, not scanner internals."""
    original = Path.read_text

    def read_text(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == maps:
            raise PermissionError(13, "fixture private denial")
        return original(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_text", read_text)


@pytest.mark.parametrize("mode", ["unavailable", "malformed", "incomplete", "hang"])
def test_failed_privileged_visibility_defers_every_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Sudo refusal, invalid protocol and timeout all preserve uncertain output."""
    candidates = [tmp_path / "output/a", tmp_path / "output/b"]
    proc, system = synthetic_proc(tmp_path)
    install_sudo(tmp_path)
    deny_parent_maps(monkeypatch, proc / "123/maps")
    protected = scanner(
        tmp_path,
        proc,
        system,
        [],
        timeout=0.5,
        PATH=str(tmp_path) + os.pathsep + os.environ.get("PATH", ""),
        REFERENCE_SUDO_MODE=mode,
    ).protected(candidates)
    assert set(protected) == set(candidates)
    assert all(reason.startswith("unknown use:") for reason in protected.values())
    assert all("fixture private denial" not in reason for reason in protected.values())


def test_complete_local_visibility_does_not_request_sudo(tmp_path: Path) -> None:
    """Ordinary unprivileged readable scans need no root grant."""
    proc, system = synthetic_proc(tmp_path)
    install_sudo(tmp_path)
    log = tmp_path / "commands.jsonl"
    candidate = tmp_path / "output/unused"
    assert (
        scanner(
            tmp_path,
            proc,
            system,
            [],
            PATH=str(tmp_path) + os.pathsep + os.environ.get("PATH", ""),
            REFERENCE_SUDO_MODE="unavailable",
            REFERENCE_COMMAND_LOG=str(log),
        ).protected([candidate])
        == {}
    )
    commands = [
        json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
    ]
    assert commands == [["container", "ls", "--all", "--quiet", "--no-trunc"]]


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


@pytest.mark.parametrize("timeout", [0.0, -1.0, float("inf"), float("nan"), 61.0])
def test_scan_timeout_cannot_disable_subprocess_bound(
    tmp_path: Path, timeout: float
) -> None:
    """A caller cannot accidentally turn visibility into an unbounded child."""
    with pytest.raises(ValueError, match="timeout"):
        ReferenceScanner(tmp_path, [], {}, timeout=timeout)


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


def test_foreign_hidepid_mount_does_not_restrict_host_inventory(
    tmp_path: Path,
) -> None:
    """Another proc mount's hidepid does not hide entries from selected proc."""
    candidate = tmp_path / "output/unused"
    proc, system = synthetic_proc(tmp_path)
    (proc / "123/mountinfo").write_text(
        "1 0 8:1 / / rw - ext4 /dev/root rw\n"
        "2 1 0:9 / /foreign/proc rw - proc proc rw,hidepid=2\n",
        encoding="utf-8",
    )
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {}


def test_selected_proc_hidepid_still_defers_after_helper(
    tmp_path: Path,
) -> None:
    """An actually hidden inventory remains unknown even after UID escalation."""
    candidate = tmp_path / "output/unknown"
    proc, system = synthetic_proc(tmp_path)
    (proc / "scanner/mountinfo").write_text(
        "1 0 8:1 / / rw - ext4 /dev/root rw\n"
        f"2 1 0:9 / {proc} rw - proc proc rw,hidepid=2\n",
        encoding="utf-8",
    )
    install_sudo(tmp_path)
    protected = scanner(
        tmp_path,
        proc,
        system,
        [],
        PATH=str(tmp_path) + os.pathsep + os.environ.get("PATH", ""),
    ).protected([candidate])
    assert protected == {
        candidate: "unknown use: privileged restricted process inventory"
    }


@pytest.mark.parametrize("state", ["Z", "X", "S"])
def test_released_mount_namespace_is_ignored_only_for_proven_dead_task(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    """EINVAL from dead nsproxy is harmless, but the same active-task error is not."""
    candidate = tmp_path / "output/unused"
    proc, system = synthetic_proc(tmp_path)
    process = proc / "124"
    shutil.copytree(proc / "123", process, symlinks=True)
    (process / "stat").write_text(
        f"124 (fixture with ) parentheses) {state} " + "0 " * 18 + "1\n",
        encoding="utf-8",
    )
    original = Path.read_text

    def read_text(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == process / "mountinfo":
            raise OSError(errno.EINVAL, "fixture private kernel failure")
        return original(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_text", read_text)
    protected = scanner(tmp_path, proc, system, []).protected([candidate])
    if state == "S":
        assert protected == {candidate: "unknown use: mount visibility (errno 22)"}
    else:
        assert protected == {}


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


def _fail_proc_io(
    *, process: Path, probe: Path, lifetime: str, faults: list[str]
) -> NoReturn:
    faults.append(str(probe))
    if lifetime == "gone":
        shutil.rmtree(process)
    elif lifetime == "replacement":
        # Keep the directory inode but change the kernel start epoch.
        (process / "stat").write_text(
            "123 (replacement) S " + "0 " * 18 + "2\n", encoding="ascii"
        )
    raise ProcessLookupError(errno.ESRCH, "private proc I/O failure", str(probe))


@pytest.mark.parametrize(
    "boundary", ["link", "maps", "cmdline", "fd", "task", "mountinfo"]
)
@pytest.mark.parametrize("lifetime", ["gone", "live", "replacement"])
def test_proc_io_esrch_requires_disappearance_not_a_reused_or_live_pid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
    lifetime: str,
) -> None:
    """Public scans use fresh proc identity rather than blanket ESRCH success."""
    candidate = tmp_path / "output/unused"
    proc, system = synthetic_proc(tmp_path)
    process = proc / "123"
    probe = (
        process
        / {
            "link": "cwd",
            "maps": "maps",
            "cmdline": "cmdline",
            "fd": "fd",
            "task": "task",
            "mountinfo": "mountinfo",
        }[boundary]
    )
    faults: list[str] = []

    original_link = Path.readlink
    original_text = Path.read_text
    original_bytes = Path.read_bytes
    original_iterdir = Path.iterdir

    def readlink(path: Path) -> Path:
        if boundary == "link" and path == probe and not faults:
            _fail_proc_io(
                process=process, probe=probe, lifetime=lifetime, faults=faults
            )
        return original_link(path)

    def read_text(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if boundary in {"maps", "mountinfo"} and path == probe and not faults:
            _fail_proc_io(
                process=process, probe=probe, lifetime=lifetime, faults=faults
            )
        return original_text(path, encoding=encoding, errors=errors)

    def read_bytes(path: Path) -> bytes:
        if boundary == "cmdline" and path == probe and not faults:
            _fail_proc_io(
                process=process, probe=probe, lifetime=lifetime, faults=faults
            )
        return original_bytes(path)

    def iterdir(path: Path) -> Iterator[Path]:
        if boundary in {"fd", "task"} and path == probe and not faults:
            _fail_proc_io(
                process=process, probe=probe, lifetime=lifetime, faults=faults
            )
        return original_iterdir(path)

    monkeypatch.setattr(Path, "readlink", readlink)
    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    monkeypatch.setattr(Path, "iterdir", iterdir)
    protected = scanner(tmp_path, proc, system, []).protected([candidate])
    assert faults == [str(probe)]
    if lifetime == "gone":
        assert protected == {}
    else:
        assert set(protected) == {candidate}
        assert protected[candidate].startswith("unknown use:")
        assert "(errno 3)" in protected[candidate]
        assert str(probe) not in protected[candidate]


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
