"""Fixed local read-only Docker storage capability with endpoint/namespace pins."""

import json
import os
from pathlib import Path

from batocera_gow.common.files import identity
from batocera_gow.common.records import NativeError, record, text
from batocera_gow.common.storage import available_memory
from batocera_gow.host.remote_payload.native.context import TargetContext


class LocalStorageProbe(TargetContext):
    """Read-only privileged observation of one selected local Unix daemon.

    Structured inputs select only the endpoint and expected identity. They never
    supply a command, source program, environment or operation dispatch action.
    Caller-owned state and caller memory remain outside this privileged probe.
    """

    def __init__(self, request: dict[str, object]) -> None:
        """Validate socket and namespace pins before any daemon observation."""
        if set(request) != {
            "endpoint",
            "endpoint_pin",
            "info",
            "timeout",
            "namespaces",
        }:
            message = "Invalid local storage probe request"
            raise NativeError(message)
        super().__init__({"action": "image_capacity", "timeout": request["timeout"]})
        self.probe: dict[str, object] = request
        self.endpoint: Path = Path(text(request["endpoint"])).resolve(strict=True)
        if (
            not self.endpoint.is_socket()
            or identity(self.endpoint.stat()) != request["endpoint_pin"]
        ):
            message = "Selected local Docker socket changed"
            raise NativeError(message)
        namespaces = record(request["namespaces"])
        if set(namespaces) != {"mnt", "user"} or any(
            identity(Path("/proc/self/ns", name).stat()) != pin
            for name, pin in namespaces.items()
        ):
            message = "Local storage helper namespace differs from caller"
            raise NativeError(message)

    def _docker_endpoint(self) -> Path:
        return self.endpoint

    def docker(self, *args: str) -> str:
        """Permit only a fixed read-only info command against the selected socket."""
        if args != ("info", "--format", "{{json .}}"):
            message = "Local storage probe permits only Docker info"
            raise NativeError(message)
        return self.command(["docker", "--host", "unix://" + str(self.endpoint), *args])

    def observe(self) -> dict[str, object]:
        """Authenticate selected daemon and return private root-writer facts."""
        if os.geteuid() != 0:
            message = "Local storage inspection requires read-only root capability"
            raise NativeError(message)
        info = record(json.loads(self.docker("info", "--format", "{{json .}}")))
        expected = record(self.probe["info"])
        keys = {"ID", "DockerRootDir", "Driver", "DriverStatus", "SecurityOptions"}
        if set(expected) != keys or expected != {key: info.get(key) for key in keys}:
            message = "Selected local Docker daemon identity changed"
            raise NativeError(message)
        daemon, gid = self._docker_daemon(info)
        observations = self._daemon_storage(info, daemon)
        if identity(self.endpoint.stat()) != self.probe["endpoint_pin"]:
            message = "Selected local Docker socket changed"
            raise NativeError(message)
        return {
            "observations": observations,
            "available_memory": min(
                available_memory(), available_memory(process=daemon)
            ),
            "writers": [
                {"role": "daemon", "uid": 0, "gid": gid},
                {"role": "container-root", "uid": 0, "gid": 0},
            ],
        }
