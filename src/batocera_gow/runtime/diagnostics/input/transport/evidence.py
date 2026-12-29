"""Publish the single diagnostic owner's exact root receipts."""

import json
import os
import stat
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.admission import read_root_control_file
from batocera_gow.runtime.input.requests import HOME, filesystem_identity
from batocera_gow.runtime.input.sources import node_identity

from .contracts import MAX_RECEIPT, PRIVATE_FILE_MODE, RECEIPT_NAME
from .legacy import LegacyDiagnosticOwner

if TYPE_CHECKING:
    from .transaction import TransportTransaction


class TransportEvidence:
    """Borrow one TransportDiagnostic; never copy its mutable lifetime."""

    def __init__(self, diagnostic: "TransportTransaction") -> None:
        """Borrow the diagnostic until its own close and final publication finish."""
        self.diagnostic = diagnostic

    def observer(self) -> dict[str, object]:
        """Describe the original compositor or retained legacy Worker."""
        diagnostic = self.diagnostic
        if isinstance(diagnostic.service, LegacyDiagnosticOwner):
            return {
                "backend": "x11",
                "release": "43.1",
                "observer_kind": "worker-xtest",
                "admission_observation": "prepare-retained",
                "worker": diagnostic.compositor,
                "native_subfacts": {
                    "wayland": "not-applicable",
                    "labwc_admission": "not-applicable",
                    "labwc_removal_log": "not-applicable",
                },
            }
        return {"compositor": diagnostic.compositor}

    def publish(self) -> None:
        """Publish one exact root receipt and its owned durable copy."""
        diagnostic = self.diagnostic
        value = {
            "schema": 1,
            "binding": diagnostic.binding,
            "status": diagnostic.status,
            "peer": diagnostic.peer_identity,
            "final": diagnostic.final,
            **diagnostic.evidence.observer(),
            "shortcut": diagnostic.shortcut,
            "admission": diagnostic.admission,
            "cases": diagnostic.cases,
            "removals": diagnostic.removals,
            "error": diagnostic.error,
            "preparation": diagnostic.preparation,
        }
        payload = json.dumps(value, separators=(",", ":")).encode("utf-8")
        if len(payload) > MAX_RECEIPT:
            message = "Transport root receipt exceeded its bound"
            raise RuntimeError(message)
        staged = diagnostic.service.root / ".transport-diagnostic.tmp"
        descriptor = os.open(
            staged,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
        )
        try:
            if os.write(descriptor, payload) != len(payload):
                message = "Truncated transport root receipt"
                raise OSError(message)
            os.fchmod(descriptor, 0o644)
            staged.replace(diagnostic.service.root / RECEIPT_NAME)
        finally:
            os.close(descriptor)
            with suppress(FileNotFoundError):
                staged.unlink()
        diagnostic.evidence.publish_durable(payload)

    def publish_durable(self, payload: bytes) -> None:
        """Retain the exact receipt after the ordinary session runtime is gone."""
        diagnostic = self.diagnostic
        directory = os.open(
            HOME / ".native-control",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
        )
        try:
            if (
                filesystem_identity(os.fstat(directory))
                != diagnostic.binding["control"]
            ):
                message = "Transport result control directory changed"
                raise PermissionError(message)
            path = Path(f"/proc/self/fd/{directory}/transport-result.json")
            if os.path.lexists(path):
                if (
                    diagnostic.durable_identity is None
                    or node_identity(path.lstat()) != diagnostic.durable_identity
                ):
                    message = "Transport result already belongs to another run"
                    raise PermissionError(message)
                old, info = read_root_control_file(path, MAX_RECEIPT)
                if (
                    old != diagnostic.durable_payload
                    or stat.S_IMODE(info.st_mode) != PRIVATE_FILE_MODE
                ):
                    message = "Owned transport result bytes or mode changed"
                    raise PermissionError(message)
            staged = Path(f"/proc/self/fd/{directory}/.transport-result.tmp")
            descriptor = os.open(
                staged,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
            )
            try:
                if os.write(descriptor, payload) != len(payload):
                    message = "Truncated durable transport receipt"
                    raise OSError(message)
                os.fchmod(descriptor, 0o600)
                identity = node_identity(os.fstat(descriptor))
                staged.replace(path)
                diagnostic.durable_identity = identity
                diagnostic.durable_payload = payload
            finally:
                os.close(descriptor)
                with suppress(FileNotFoundError):
                    staged.unlink()
        finally:
            os.close(directory)
