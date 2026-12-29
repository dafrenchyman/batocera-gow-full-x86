"""Original foreground locks, captured configuration and fresh recovery authority."""

import fcntl
import json
import math
import os
import re
import stat
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.contracts import Transport
from batocera_gow.host.native.reports.probe import configuration_from_record
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION

CONTEXT_SCHEMA = 2


MAX_CONTEXTS = 1024


_LOCAL_ROOT_PREFIX = "/tmp/gow-native-"  # noqa: S108 - Protocol path, not allocation.


def context_paths(directory: Path) -> list[Path]:
    """Follow only previously committed case directories, never directory scans."""
    result = [directory / "run-context.json"]
    context = record(json.loads(read_private_artifact(result[0])))
    for value in sequence(context.get("case_directories", [])):
        relative = Path(text(value))
        if re.fullmatch(r"[a-f0-9]{32}", str(value)) is None:
            message = "Saved case context escapes its original run"
            raise NativeError(message)
        result.extend(context_paths(directory / relative))
        if len(result) > MAX_CONTEXTS:
            message = "Saved foreground context inventory exceeds its bound"
            raise NativeError(message)
    return result


def lock_context(stack: ExitStack, path: Path) -> dict[str, object]:
    """Read a supported original context and hold its private foreground lock."""
    context = record(json.loads(read_private_artifact(path)))
    if (
        context.get("schema") != CONTEXT_SCHEMA
        or context.get("manifest_version") != MANIFEST_VERSION
    ):
        message = "Unsupported saved foreground context"
        raise NativeError(message)
    descriptor = os.open(path.parent / ".foreground-owner", os.O_RDWR | os.O_NOFOLLOW)
    stack.callback(os.close, descriptor)
    metadata = os.fstat(descriptor)
    if (
        not stat.S_ISREG(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or metadata.st_mode & 0o077
        or metadata.st_nlink != 1
    ):
        message = "Unsafe foreground owner lock"
        raise NativeError(message)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        message = "Foreground owner is still active; reconciliation refused"
        raise NativeError(message) from error
    return context


def target_boundary(transport: Transport, target: str) -> dict[str, object]:
    """Authenticate the current transport boundary, not just its target string."""
    kind = getattr(transport, "target_kind", None)
    identity = getattr(transport, "target_identity", None)
    if kind not in ("ssh", "local") or getattr(transport, "target", None) != target:
        message = "Fresh target transport boundary is unavailable"
        raise NativeError(message)
    if kind == "local":
        if (
            target != "local"
            or not isinstance(identity, dict)
            or set(identity) != {"machine_id"}
            or not isinstance(identity["machine_id"], str)
            or re.fullmatch(r"[a-f0-9]{32}", identity["machine_id"]) is None
        ):
            message = "Fresh local target machine identity is unavailable"
            raise NativeError(message)
    elif identity is not None:
        message = "SSH target unexpectedly carries a local machine identity"
        raise NativeError(message)
    return {"target": target, "target_kind": kind, "target_identity": identity}


def saved_boundary(
    context: dict[str, object],
    boundary: dict[str, object],
    host_root: str,
) -> None:
    """Require saved target and root values to match the fresh authority."""
    if context.get("host_root") != host_root or any(
        key not in context or context[key] != value for key, value in boundary.items()
    ):
        message = "Fresh authority differs from saved target boundary/resource"
        raise NativeError(message)


def saved_namespace(
    context: dict[str, object],
    boundary: dict[str, object],
    host_root: str,
) -> dict[str, object] | None:
    """Admit only the original machine-bound local namespace description."""
    namespace = context.get("local_namespace")
    if boundary["target_kind"] != "local":
        if namespace is not None:
            message = "SSH target cannot reconcile a local namespace"
            raise NativeError(message)
        return None
    namespace = record(namespace)
    run_id = namespace.get("run_id")
    if (
        not isinstance(run_id, str)
        or re.fullmatch(r"[a-f0-9]{32}", run_id) is None
        or namespace.get("root") != host_root
        or host_root != _LOCAL_ROOT_PREFIX + run_id
        or namespace.get("target_identity") != boundary["target_identity"]
        or namespace.get("image") != context.get("image")
        or namespace.get("build_id") != context.get("build_id")
    ):
        message = "Saved local target namespace differs from fresh authority"
        raise NativeError(message)
    return namespace


def saved_configuration(
    owner: dict[str, object],
    context: dict[str, object],
    boundary: dict[str, object],
    namespace: dict[str, object] | None,
) -> NativeConfig:
    """Restore captured resource settings after checking their original bindings."""
    captured = record(owner.get("configuration"))
    if any(captured.get(key) != value for key, value in boundary.items()):
        message = "Saved resource target boundary differs from original run"
        raise NativeError(message)
    config = configuration_from_record(captured)
    if boundary["target_kind"] == "local" and config.local_namespace != namespace:
        message = "Saved resource local namespace differs from original run"
        raise NativeError(message)
    if (
        config.host_root != context.get("host_root")
        or config.image != context.get("image")
        or config.build_id != context.get("build_id")
    ):
        message = "Saved resource configuration differs from original run"
        raise NativeError(message)
    return config


def original_history_root(context: dict[str, object], directory: Path) -> Path:
    """Require the saved evidence history root to contain the original run."""
    root = Path(text(context.get("history_root")))
    if (
        not root.is_absolute()
        or ".." in root.parts
        or not directory.is_relative_to(root)
    ):
        message = "Saved evidence history root differs from original run"
        raise NativeError(message)
    return root


def staging_settled(context: dict[str, object]) -> bool:
    """Recognize only finite terminal context settlement with completed cleanup."""
    ended = context.get("ended_utc")
    return (
        context.get("cleanup_complete") is True
        and context.get("status")
        in ("passed", "failed", "blocked", "visual review pending")
        and not isinstance(ended, bool)
        and isinstance(ended, (int, float))
        and math.isfinite(ended)
    )
