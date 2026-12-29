"""Bound private reference-observation failures and their shareable operations."""

import errno
import os
from pathlib import Path

_LOCAL_VISIBILITY_OPERATIONS = frozenset(
    {
        "reference path visibility",
        "invalid mount visibility",
        "restricted process inventory",
        "process link visibility",
        "process argument visibility",
        "process descriptor visibility",
        "process mapping visibility",
        "process state visibility",
        "invalid process mapping visibility",
        "mount namespace visibility",
        "mount visibility",
        "thread inventory visibility",
        "loop device inventory visibility",
        "loop backing visibility",
        "host mount visibility",
        "empty host mount visibility",
        "process inventory visibility",
        "empty process inventory",
        "invalid visibility request",
        "retention descriptor visibility",
        "reference inode visibility",
        "shared process visibility",
        "process identity changed",
    }
)


class ReferenceVisibilityError(Exception):
    """Separate a shareable operation from bounded private syscall facts."""

    def __init__(self, operation: str, *, permission_denied: bool = False) -> None:
        """Identify the failed observation without publishing syscall operands."""
        super().__init__(operation)
        self.operation = operation
        self.permission_denied = permission_denied
        self.path: Path | None = None
        self.process: Path | None = None
        self.original_identity: tuple[int, int, int] | None = None

    def private_facts(self) -> dict[str, object]:
        """Retain bounded obtained syscall facts, never a guessed failing actor."""
        cause = self.__cause__
        facts: dict[str, object] = {"operation": self.operation}
        if self.path is not None:
            facts["path"] = str(self.path)[:4096]
        if self.process is not None:
            facts["process"] = str(self.process)[:4096]
            facts["original_identity"] = (
                list(self.original_identity)
                if self.original_identity is not None
                else None
            )
        if isinstance(cause, OSError):
            facts.update(
                error_class=type(cause).__name__,
                errno=cause.errno,
                filename=os.fsdecode(cause.filename)[:4096]
                if cause.filename is not None
                else None,
                strerror=cause.strerror[:1024] if cause.strerror is not None else None,
            )
        return facts


def visibility_error(
    operation: str, error: OSError, *, path: Path | None = None
) -> ReferenceVisibilityError:
    """Preserve bounded private syscall facts for the original operation."""
    if error.errno is not None:
        operation = f"{operation} (errno {error.errno})"
    result = ReferenceVisibilityError(
        operation, permission_denied=error.errno in {errno.EACCES, errno.EPERM}
    )
    result.path = path
    return result


def safe_visibility_operation(raw: object) -> str | None:
    """Admit only maintained private-safe visibility operation names."""
    if not isinstance(raw, str):
        return None
    base, separator, number = raw.partition(" (errno ")
    if base not in _LOCAL_VISIBILITY_OPERATIONS:
        return None
    if separator and (
        not number.endswith(")") or not number.removesuffix(")").isdecimal()
    ):
        return None
    return raw
