"""Filesystem staging transport with only external container inventory modeled."""

import traceback

import batocera_gow.host.remote_payload.native.state as native_state
from batocera_gow.common.records import NativeError
from tests.integration.local.native.operations.recovery_fixtures import (
    FilesystemOperations,
    FilesystemTransport,
)


class StagingOperations(FilesystemOperations):
    """Model only the external all-container daemon response."""

    def __init__(
        self, request: dict[str, object], containers: list[dict[str, object]]
    ) -> None:
        """Borrow fixture containers for maintained filesystem operations."""
        super().__init__(request)
        self.containers = containers

    def inspect_all(self) -> list[dict[str, object]]:
        """Return the complete fixture running and stopped container inventory."""
        return self.containers


class StagingTransport(FilesystemTransport):
    """Execute the actual checked state/retention inspector on tiny resources."""

    def __init__(self) -> None:
        """Start with no fixture containers and no implicit external endpoint."""
        self.containers: list[dict[str, object]] = []

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch maintained native operations over isolated filesystem facts."""
        if value["action"] == "image_preflight":
            return {
                **super().request(value, timeout),
                "retention_target_identity": native_state.retention_target_identity(),
            }
        try:
            return StagingOperations(
                {**value, "timeout": timeout}, self.containers
            ).dispatch()
        except NativeError as error:
            error.add_note("".join(traceback.format_exception(error)))
            raise
