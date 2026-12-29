"""Original owned publishers, reference observations and held-reader fixtures."""

import ctypes
import json
import os
import uuid
from pathlib import Path
from threading import Event, get_native_id

from batocera_gow.host.native.artifacts.creator import register_owner
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.quota import ArtifactLimits
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.retention.observation import UseObservation
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.native.retention.policy import RetentionPolicy
from tests.integration.local.output.reference_fixtures import scanner, synthetic_proc


def owned(
    root: Path, *, ended: bool = True, limits: ArtifactLimits | None = None
) -> Path:
    """Use the maintained publisher/checkpoints, never a handwritten pass row."""
    with Artifacts(
        root=root / "history", run_id=uuid.uuid4().hex, limits=limits
    ) as artifacts:
        register_owner(artifacts)
        context = RunContext(artifacts, {"mode": "packaged", "stage": "preparation"})
        artifacts.put("private.log", b"private failure observation")
        artifacts.put("second.log", b"another attributed failure observation")
        artifacts.put("original-private.json", b'{"raw":"private child bytes"}')
        context.failed("fixture-operation", OSError(5, "original private failure"))
        if ended:
            context.settled("failed", cleanup_complete=True)
        else:
            context.close()
        return artifacts.path


def owner_policy(
    root: Path,
    *,
    now: float,
    containers: list[dict[str, object]] | None = None,
    complete: bool = True,
) -> DiagnosticRetention:
    """Run actual filesystem and Docker-transcript reference inspection."""
    root.mkdir(parents=True, exist_ok=True)
    proc, system = synthetic_proc(root)
    references = scanner(
        root=root, proc=proc, system=system, containers=containers or []
    )
    return DiagnosticRetention(
        policy=RetentionPolicy(),
        references=references,
        observe=lambda _directory, _context: UseObservation(complete=complete),
        now=lambda: now,
    )


def last_activity(path: Path) -> float:
    """Read the original durable activity boundary used by the fake clock."""
    return float(
        json.loads((path / "run-context.json").read_bytes())["last_activity_utc"]
    )


def nested_owned(
    root: Path,
    *,
    limits: ArtifactLimits,
    parent_payloads: tuple[int, ...] = (),
    child_bytes: int = 16,
    sibling_bytes: int = 0,
) -> tuple[Path, Path]:
    """Exercise original shared budget owners through real nested publishers."""
    with Artifacts(root / "history", uuid.uuid4().hex, limits=limits) as parent:
        parent_context = RunContext(parent, {"mode": "packaged"})
        for index, size in enumerate(parent_payloads):
            parent.put("parent-" + str(index) + ".log", b"p" * size)
        child_path: Path | None = None
        for size in (child_bytes, sibling_bytes):
            if not size:
                continue
            with Artifacts(
                parent.path, uuid.uuid4().hex, parent=parent, case_id="owned-case"
            ) as child:
                context = RunContext(child, {"mode": "packaged"})
                child.put("private.log", b"c" * size)
                context.failed("case", OSError(5, "original owned case failure"))
                context.settled("failed", cleanup_complete=True)
                if child_path is None:
                    child_path = child.path
        parent_context.failed("session", OSError(5, "original owned session failure"))
        parent_context.settled("failed", cleanup_complete=True)
        assert child_path is not None
        return parent.path, child_path


def hold_unshared_reference(
    path: Path,
    publisher_descriptor: int,
    ready: Event,
    finish: Event,
    thread_ids: list[int],
) -> None:
    """Hold an actual reader in an independently owned task descriptor table."""
    libc = ctypes.CDLL(None, use_errno=True)
    close_range = libc.close_range
    close_range.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_uint]
    close_range.restype = ctypes.c_int
    try:
        # CLOSE_RANGE_UNSHARE copies this task's descriptor table
        # without dropping any actual descriptors.
        if close_range(0x7FFFFFFF, 0xFFFFFFFF, 2) != 0:
            raise OSError(ctypes.get_errno(), "thread FD unshare failed")
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.dup2(descriptor, publisher_descriptor)
        finally:
            os.close(descriptor)
        try:
            thread_ids.append(get_native_id())
            ready.set()
            if not finish.wait(5):
                message = "thread reference was not released"
                raise TimeoutError(message)
        finally:
            os.close(publisher_descriptor)
    finally:
        ready.set()
