"""Bounded native failures observation."""

import base64
import json
import os
import subprocess

from batocera_gow.common.records import (
    NativeError,
    record,
)
from batocera_gow.host.qualification.parent.process import ParentOperationError

LINUX_MAX_ERRNO = 4095


_MAX_ERROR_CHAIN = 9


PRIVATE_ERROR_OUTPUT_BYTES = 65536


OPERATION_FAILURES = {
    "Remote image load settlement is unknown; retain owned state": (
        "image-load-settlement-unknown"
    ),
    "Remote image load settlement is unresolved; retain owned state": (
        "image-load-settlement-unresolved"
    ),
    "Image transfer control identity changed": "image-transfer-control-changed",
    "Container may still use disposable state": "state-consumer-present",
    "External operation failed: docker": "docker-command",
    "Bounded external operation unavailable or timed out": "external-unavailable",
    "Owned container is absent or ambiguous": "owned-container-unresolved",
    "Owned container identity mismatch": "owned-container-identity",
    "Control directory changed before lease update": "lease-control-identity",
    "Remote operation deadline expired": "deadline",
    "Native operation deadline expired": "deadline",
    "Native owned container init binding failed": "native-init-binding",
    "Native owned container init changed": "native-init-changed",
    "Legacy required hotkeys process visibility failed": "legacy-role-visibility",
    "Legacy required hotkeys process binding failed": "legacy-role-binding",
    "Legacy required hotkeys process ambiguous": "legacy-role-ambiguous",
    "Legacy required hotkeys process changed": "legacy-role-changed",
    "Legacy required hotkeys installed binding failed": "legacy-role-installed-binding",
}


INSPECTION_FAILURES = {
    "Diagnostic object missing": "diagnostic-object-missing",
    "Invalid inventory inspection path": "invalid-inventory-path",
    "Installed inventory path is not a file": "inventory-path-not-file",
    "Additive package is writable or has ACLs": "package-writable-or-acl",
    "Userdata is not confined to the native disposable home": "userdata-not-confined",
    "App real/effective/saved identity differs": "app-identity-mismatch",
    "Capability-free non-root app ancestry not observed": "app-ancestry-missing",
    "Supervisor PID/app identity is not established": "supervisor-identity-missing",
    "Effective container seccomp filter missing": "seccomp-missing",
    "Native uinput device missing": "uinput-not-character-device",
    "Native app cannot read/write uinput": "app-uinput-access",
    "Native final source is not unique": "native-final-source-not-unique",
    "Native display/input roots are not established": "native-roots-not-established",
    "Native process is outside owned app ancestry": "native-app-ancestry",
    "Native app retains supplementary root group": "native-root-group",
    "Native application has raw UInput node authority": "native-uinput-authority",
    "Native final event node is absent": "native-final-node-missing",
    "Native compositor has no final input descriptor": "native-final-fd-missing",
    "Native display/input root identity changed": "native-root-identity-changed",
    "Native display/input roots are no longer live": "native-roots-not-live",
    "Native application identity was not pinned": "native-app-unpinned",
    "Stock service lacks its sole retained creator": "native-creator-missing",
    "Non-service native process retained UInput": "native-creator-inherited",
    "Native app identity changed during inspection": "native-app-identity-changed",
    "Native owned init identity is not established": "native-init-identity",
    "Native owned init identity changed during inspection": "native-init-changed",
    "Native owned init source is not established": "native-init-source",
    "Native keyboard source observation refused": "native-keyboard-source",
    "Native shortcut creator observation refused": "native-shortcut-creator",
}


INSPECTION_EXCEPTION_CLASSES = (
    "OSError",
    "FileNotFoundError",
    "PermissionError",
    "NotADirectoryError",
    "IsADirectoryError",
    "ValueError",
    "TypeError",
    "KeyError",
    "RuntimeError",
    "ImportError",
    "ModuleNotFoundError",
    "SyntaxError",
    "AttributeError",
    "Exception",
)


def private_error(
    operation: str,
    error: BaseException,
    operands: dict[str, object] | None = None,
    *,
    operations: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Retain bounded original errors on the private SSH/evidence channel."""
    chain: list[dict[str, object]] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while (
        current is not None
        and len(chain) < _MAX_ERROR_CHAIN
        and id(current) not in seen
    ):
        seen.add(id(current))
        message = str(current)
        maximum = PRIVATE_ERROR_OUTPUT_BYTES if not chain else 8192
        facts: dict[str, object] = {
            "class": type(current).__name__,
            "message": message[:maximum],
            "message_truncated": len(message) > maximum,
            "errno": current.errno if isinstance(current, OSError) else None,
        }
        if isinstance(current, OSError):
            facts["filename"] = (
                os.fsdecode(current.filename)[:4096]
                if current.filename is not None
                else None
            )
            facts["filename2"] = (
                os.fsdecode(current.filename2)[:4096]
                if current.filename2 is not None
                else None
            )
        if isinstance(current, ParentOperationError):
            facts["process"] = current.facts
        if isinstance(current, subprocess.CalledProcessError):
            facts["returncode"] = current.returncode
            facts["command"] = current.cmd
            for stream_name, output in (
                ("stdout", current.output),
                ("stderr", current.stderr),
            ):
                if isinstance(output, bytes):
                    facts[stream_name + "_base64"] = base64.b64encode(
                        output[:PRIVATE_ERROR_OUTPUT_BYTES]
                    ).decode("ascii")
                    facts[stream_name + "_truncated"] = (
                        len(output) > PRIVATE_ERROR_OUTPUT_BYTES
                    )
        chain.append(facts)
        current = current.__cause__ or (
            current.__context__ if not current.__suppress_context__ else None
        )
    result = chain[0]
    result.update(
        operation=operation,
        operands=dict(operands or {}),
        causes=chain[1:],
        cause_chain_truncated=current is not None,
        cause_chain_cycle=current is not None and id(current) in seen,
    )
    if operations:
        # Fixed handlers issue finitely many bounded command/inspection receipts.
        # Detach before cleanup can append or mutate the private journal.
        result["operations"] = json.loads(json.dumps(operations))
    return result


class InspectionError(NativeError):
    """Carry only validated inspection codes across both helper boundaries."""

    def __init__(self, failure: dict[str, object]) -> None:
        """Accept only fixed inspection categories and bounded platform errno."""
        code = failure.get("code")
        if not isinstance(code, str) or code not in (
            *INSPECTION_FAILURES.values(),
            "unknown-diagnostic",
            "os-error",
            "unexpected-exception",
            "response-too-large",
        ):
            msg = "Invalid inspection failure category"
            raise NativeError(msg)
        self.failure: dict[str, object] = {"code": code}
        message = "Packaged inspection failed: " + code
        if code in ("os-error", "unexpected-exception"):
            kind = failure.get("exception_class")
            if not isinstance(kind, str) or kind not in INSPECTION_EXCEPTION_CLASSES:
                msg = "Invalid inspection exception category"
                raise NativeError(msg)
            self.failure["exception_class"] = kind
            message += "; " + kind
            errno = failure.get("errno")
            if (
                code == "os-error"
                and type(errno) is int
                and 0 < errno <= LINUX_MAX_ERRNO
            ):
                self.failure["errno"] = errno
                message += "; errno=" + str(errno)
        super().__init__(message)


def operation_failure(value: object) -> dict[str, object]:
    """Accept only fixed failure categories and numeric errno, never messages."""
    failure = record(value)
    errno_value = failure.get("errno")
    if (
        set(failure) != {"category", "code", "errno"}
        or failure["category"] not in ("native", "os", "value", "subprocess")
        or failure["code"] not in (*OPERATION_FAILURES.values(), "unclassified")
        or (
            errno_value is not None
            and (
                type(errno_value) is not int or not 1 <= errno_value <= LINUX_MAX_ERRNO
            )
        )
    ):
        msg = "Invalid delivered operation failure"
        raise NativeError(msg)
    return failure
