"""One stdlib compare-and-activate transaction for local and remote callers."""

import os
import stat
import tempfile
from collections.abc import Callable
from pathlib import Path


class ActivationError(RuntimeError):
    """Refuse a changed source before overwriting or restarting Wolf."""


def _source_key(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _require_source(
    *,
    path: Path,
    data: bytes,
    metadata: os.stat_result,
    attributes: dict[str, bytes],
) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        current = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(current.st_mode)
            or _source_key(current) != _source_key(metadata)
            or stream.read(len(data) + 1) != data
            or {
                name: os.getxattr(stream.fileno(), name)
                for name in os.listxattr(stream.fileno())
            }
            != attributes
            or _source_key(path.stat()) != _source_key(metadata)
        ):
            message = "source config changed; no overwrite or restart"
            raise ActivationError(message)


def activate_config(  # noqa: PLR0913, PLR0917  # Three transaction inputs and three independent effect callbacks.
    config_path: Path,
    expected_config: str,
    text: str,
    idle: Callable[[], None],
    restart: Callable[[], object],
    ownership: Callable[[bool], object],
    *,
    retry_restart: bool = False,
    backup: Callable[[], object] | None = None,
) -> bool:
    """Compare and check preconditions twice, replace atomically, then restart Wolf.

    Args:
        config_path: Canonical config destination, already ownership-validated.
        expected_config: Exact original configuration used for transformation.
        text: Complete intended configuration. Never saved to a backup.
        idle: Recheck caller-owned activity and freshness policy before mutation.
        restart: Restart Wolf, propagating failure without false activation.
        ownership: Persist false after replacement, true after successful restart.
        retry_restart: Retry an earlier failed restart even if bytes match.
        backup: Optional source backup, called only immediately before replacement.

    Returns:
        Whether the configuration bytes changed.

    Raises:
        ActivationError: If the source changes before replacement.
        OSError: If config or transaction storage cannot be accessed.
    """
    metadata = config_path.stat()
    attributes = {
        name: os.getxattr(config_path, name) for name in os.listxattr(config_path)
    }
    expected = expected_config.encode()

    def unchanged() -> None:
        _require_source(
            path=config_path,
            data=expected,
            metadata=metadata,
            attributes=attributes,
        )

    unchanged()
    idle()
    unchanged()
    data = text.encode()
    idle()
    unchanged()
    changed = expected != data
    if changed:
        descriptor, temporary = tempfile.mkstemp(
            prefix=".gow-full-x86-", dir=config_path.parent
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                os.fchown(stream.fileno(), metadata.st_uid, metadata.st_gid)
                os.fchmod(stream.fileno(), stat.S_IMODE(metadata.st_mode))
                for name, value in attributes.items():
                    os.setxattr(stream.fileno(), name, value)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            unchanged()
            if backup is not None:
                backup()
                unchanged()
            Path(temporary).replace(config_path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        directory = os.open(config_path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        ownership(False)  # noqa: FBT003  # Callable[[bool], object] persists activation state.
    if changed or retry_restart:
        restart()
        ownership(True)  # noqa: FBT003  # Callable[[bool], object] persists activation state.
    return changed
