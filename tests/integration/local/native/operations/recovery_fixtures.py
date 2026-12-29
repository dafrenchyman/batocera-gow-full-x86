"""Owned-state recovery transport with only the unavailable daemon inventory modeled."""

from pathlib import Path

from batocera_gow.common.files import identity
from batocera_gow.host.remote_payload.native.target import Operations


class FilesystemOperations(Operations):
    """Control only the unavailable external Docker inventory, not state safety."""

    def inspect_all(self) -> list[dict[str, object]]:
        """Observe an empty external inventory without replacing filesystem checks."""
        return []


class FilesystemTransport:
    """Use actual remote owned-state operations with an independent empty daemon."""

    target_kind: str = "ssh"
    target: str = "test-target"
    target_identity: dict[str, str] | None = None

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch owned-state requests against the real private test directory."""
        request = {**value, "timeout": timeout}
        if request["action"] == "image_preflight":
            return {"root_pin": identity(Path(str(request["host_root"])).stat())}
        return FilesystemOperations(request).dispatch()
