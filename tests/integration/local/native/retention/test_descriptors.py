"""Only exact held retention descriptions are exempt from real reader scans."""

import fcntl
import json
import os
import select
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from threading import Event

from batocera_gow.host.native.artifacts.publisher import Artifacts
from tests.integration.local.native.retention.ownership_fixtures import (
    hold_unshared_reference,
    last_activity,
    owned,
    owner_policy,
)
from tests.integration.local.output.reference_fixtures import (
    FIXTURE,
    scanner,
    synthetic_proc,
)


def test_only_exact_owned_retention_descriptors_are_exempt_not_other_same_uid_child(
    tmp_path: Path,
) -> None:
    """Only exact held retention descriptions are exempt from live-use protection."""
    candidate = owned(tmp_path / "case")
    payload = candidate / "private.log"
    proc, system = synthetic_proc(tmp_path)
    (proc / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    references = scanner(root=tmp_path, proc=proc, system=system, containers=[])
    with Artifacts.reopen_retention(candidate) as artifacts:
        foreground = os.open(
            candidate / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW
        )
        try:
            fcntl.flock(foreground, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with artifacts.retention_transaction():
                descriptors = (
                    artifacts.descriptor,
                    artifacts.history_descriptor,
                    artifacts.quota_descriptor,
                    foreground,
                )
                assert candidate in references.protected((candidate,))
                assert (
                    references.protected(
                        (candidate,), retention_descriptors=descriptors
                    )
                    == {}
                )
                with payload.open("rb") as stream:
                    assert candidate in references.protected(
                        (candidate,), retention_descriptors=descriptors
                    )
                    refused = references.protected(
                        (candidate,), retention_descriptors=(stream.fileno(),)
                    )
                    assert refused[candidate].startswith("unknown use:")
                # Qualified interpreter and fixed maintained fixture; never a shell.
                with subprocess.Popen(  # noqa: S603
                    args=[sys.executable, "-S", str(FIXTURE), "hold"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                ) as child:
                    assert child.stdin is not None
                    assert child.stdout is not None
                    try:
                        child.stdin.write(
                            json.dumps({"path": str(payload), "kind": "open"}) + "\n"
                        )
                        child.stdin.flush()
                        assert child.stdout.readline().strip() == "ready"
                        (proc / str(child.pid)).symlink_to(
                            Path("/proc") / str(child.pid), target_is_directory=True
                        )
                        protected = references.protected(
                            (candidate,), retention_descriptors=descriptors
                        )
                        assert protected[candidate] == f"process {child.pid} open file"
                    finally:
                        child.communicate(input="\n", timeout=5)
                assert child.returncode == 0
        finally:
            os.close(foreground)


def test_reused_descriptor_during_real_scan_is_unknown_not_exempt(
    tmp_path: Path,
) -> None:
    """FD number reuse during an actual subprocess scan cannot exempt new data."""
    candidate = owned(tmp_path / "case")
    control = tmp_path / "control"
    control.mkdir(mode=0o700)
    os.mkfifo(control / "ready", 0o600)
    os.mkfifo(control / "continue", 0o600)
    proc, system = synthetic_proc(tmp_path)
    (proc / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    references = scanner(root=tmp_path, proc=proc, system=system, containers=[])
    fixture = Path(__file__).parent / "executable_fixtures" / "retention_process.py"
    references.docker = [sys.executable, str(fixture), "docker-gate"]
    references.environment["RETENTION_GATE_ROOT"] = str(control)
    with ExitStack() as stack:
        ready_fd = os.open(control / "ready", os.O_RDWR | os.O_NONBLOCK)
        stack.callback(os.close, ready_fd)
        continue_fd = os.open(control / "continue", os.O_RDWR | os.O_NONBLOCK)
        stack.callback(os.close, continue_fd)
        artifacts = stack.enter_context(Artifacts.reopen_retention(candidate))
        foreground = os.open(
            candidate / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW
        )
        stack.callback(os.close, foreground)
        fcntl.flock(foreground, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with (
            artifacts.retention_transaction(),
            ThreadPoolExecutor(max_workers=1) as workers,
        ):
            descriptors = (
                artifacts.descriptor,
                artifacts.history_descriptor,
                artifacts.quota_descriptor,
                foreground,
            )
            result = workers.submit(
                references.protected, (candidate,), retention_descriptors=descriptors
            )
            readable, _, _ = select.select([ready_fd], [], [], 5)
            assert readable
            assert os.read(ready_fd, 1) == b"r"
            replacement = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.dup2(replacement, artifacts.descriptor)
            finally:
                os.close(replacement)
            os.write(continue_fd, b"c")
            assert result.result(timeout=5)[candidate].startswith("unknown use:")


def test_only_the_held_open_description_can_be_exempted(tmp_path: Path) -> None:
    """An unheld same-inode lock descriptor cannot claim a held-description waiver."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    with ExitStack() as stack:
        artifacts = stack.enter_context(Artifacts.reopen_retention(path))
        held = os.open(path / ".foreground-owner", os.O_RDWR | os.O_NOFOLLOW)
        stack.callback(os.close, held)
        fcntl.flock(held, fcntl.LOCK_EX)
        unheld = os.open(path / ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW)
        stack.callback(os.close, unheld)
        with artifacts.retention_transaction():
            common = (
                artifacts.descriptor,
                artifacts.history_descriptor,
                artifacts.quota_descriptor,
            )
            refused = retention.references.protected(
                (path,), retention_descriptors=(*common, unheld)
            )
            assert path in refused
            assert "unknown use" in refused[path]
            assert (
                retention.references.protected(
                    (path,), retention_descriptors=(*common, held)
                )
                == {}
            )


def test_unshared_thread_same_descriptor_is_not_a_retention_exemption(
    tmp_path: Path,
) -> None:
    """An independently opened same-number directory remains an actual reader."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    ready, finish = Event(), Event()
    thread_ids: list[int] = []
    with ExitStack() as stack:
        artifacts = stack.enter_context(Artifacts.reopen_retention(path))
        held = os.open(path / ".foreground-owner", os.O_RDWR | os.O_NOFOLLOW)
        stack.callback(os.close, held)
        fcntl.flock(held, fcntl.LOCK_EX)

        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                hold_unshared_reference,
                path=path,
                publisher_descriptor=artifacts.descriptor,
                ready=ready,
                finish=finish,
                thread_ids=thread_ids,
            )
            try:
                assert ready.wait(5)
                if not thread_ids:
                    future.result(timeout=5)
                process = tmp_path / "visibility/proc/123"
                process.rename(process.with_name(str(os.getpid())))
                process = process.with_name(str(os.getpid()))
                task = process / "task" / str(thread_ids[0])
                shutil.copytree(
                    process,
                    task,
                    symlinks=True,
                    ignore=shutil.ignore_patterns("task", "fd"),
                )
                (task / "fd").symlink_to(f"/proc/self/task/{thread_ids[0]}/fd")
                with artifacts.retention_transaction():
                    protected = retention.references.protected(
                        (path,),
                        retention_descriptors=(
                            artifacts.descriptor,
                            artifacts.history_descriptor,
                            artifacts.quota_descriptor,
                            held,
                        ),
                    )
                assert path in protected
                assert "open file" in protected[path]
                assert (path / "private.log").is_file()
            finally:
                finish.set()
                future.result(timeout=5)
