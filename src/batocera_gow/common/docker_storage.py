"""Authenticated Docker writer and consuming-filesystem admission context."""

import json
import os
import subprocess
import time
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path

from batocera_gow.common.files import identity
from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.common.storage import (
    StorageAdmissionError,
    admit_storage,
    available_memory,
    storage_observation,
)

UNIX_SOCKET_FIELDS = 8
PROCESS_CREDENTIAL_FIELDS = 4


class DockerStorage:
    """Own one bounded daemon/storage observation with a borrowed state resolver."""

    def __init__(
        self, request: dict[str, object], state_path: Callable[[], Path]
    ) -> None:
        """Keep the original deadline and environment for the configured invocation."""
        self.request = request
        self.deadline = time.monotonic() + number(request.get("timeout"))
        self.environment: Mapping[str, str] = dict(os.environ)
        self.state_path = state_path

    def remaining(self) -> float:
        """Return the invocation's remaining finite call budget."""
        result = self.deadline - time.monotonic()
        if result <= 0:
            msg = "Remote operation deadline expired"
            raise NativeError(msg)
        return result

    def command_result(
        self, argv: list[str], data: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Retain bounded output privately for exact operation-specific admission."""
        try:
            completed = subprocess.run(  # noqa: S603 - checked argv boundary; no shell and arbitrary stderr is discarded.
                argv,
                input=data,
                text=True,
                capture_output=True,
                timeout=self.remaining(),
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            msg = "Bounded external operation unavailable or timed out"
            raise NativeError(msg) from error
        if len(completed.stdout) > 24 * 1024 * 1024:
            msg = "External response exceeded limit"
            raise NativeError(msg)
        return completed

    def command(self, argv: list[str], data: str | None = None) -> str:
        """Execute argv without a shell and never expose arbitrary stderr."""
        completed = self.command_result(argv, data)
        if completed.returncode:
            message = "External operation failed: " + argv[0]
            raise NativeError(message)
        return completed.stdout

    def docker(self, *args: str) -> str:
        """Use root Docker privileges inherited from the authorized SSH entry."""
        return self.command(["docker", *args])

    def _docker_endpoint(self) -> Path:
        """Resolve the CLI's actual local Unix endpoint, refusing remote contexts."""
        configured = (
            self.environment.get("DOCKER_HOST")
            if not self.environment.get("DOCKER_CONTEXT")
            else None
        )
        endpoint = configured or text(
            json.loads(
                self.docker(
                    "context", "inspect", "--format", "{{json .Endpoints.docker.Host}}"
                )
            )
        )
        if not endpoint.startswith("unix:///"):
            message = "Docker consuming storage is not on this observed host"
            raise NativeError(message)
        path = Path(endpoint.removeprefix("unix://")).resolve(strict=True)
        if not path.is_socket():
            message = "Docker endpoint is not an observed Unix socket"
            raise NativeError(message)
        return path

    def _require_daemon_endpoint(self, daemon: Path) -> None:
        """Bind storage inspection to the actual daemon owning the selected socket."""
        endpoint = self._docker_endpoint()
        before = endpoint.stat()
        inodes: set[str] = set()
        for line in (daemon / "net/unix").read_text(encoding="utf-8").splitlines()[1:]:
            fields = line.split(maxsplit=7)
            if (
                len(fields) == UNIX_SOCKET_FIELDS
                and Path(fields[7]).is_absolute()
                and Path(fields[7]).resolve() == endpoint
            ):
                inodes.add("socket:[" + fields[6] + "]")
        owned: set[str] = set()
        for descriptor in (daemon / "fd").iterdir():
            try:
                owned.add(str(descriptor.readlink()))
            except FileNotFoundError:
                continue
        if not inodes.intersection(owned) or identity(endpoint.stat()) != identity(
            before
        ):
            message = "Selected Docker daemon storage authority is unknown"
            raise NativeError(message)

    def _docker_daemon(self, info: Mapping[str, object]) -> tuple[Path, int]:
        """Authenticate the rootful daemon whose actual Unix endpoint was selected."""
        security = [text(value) for value in sequence(info.get("SecurityOptions"))]
        if any("rootless" in value or "userns" in value for value in security):
            message = "Docker mapped-writer storage allowance is unknown"
            raise NativeError(message)
        daemons: list[Path] = []
        for process in Path("/proc").iterdir():
            if not process.name.isdecimal():
                continue
            try:
                executable = (process / "exe").readlink()
            except FileNotFoundError:
                continue
            if executable.name == "dockerd":
                daemons.append(process)
        if len(daemons) != 1:
            message = "Docker daemon storage authority is ambiguous"
            raise NativeError(message)
        daemon = daemons[0]
        credentials = (daemon / "status").read_text(encoding="ascii").splitlines()
        uids = [line.split()[1:] for line in credentials if line.startswith("Uid:")]
        gids = [line.split()[1:] for line in credentials if line.startswith("Gid:")]
        if (
            len(uids) != 1
            or uids[0] != ["0"] * 4
            or len(gids) != 1
            or len(gids[0]) != PROCESS_CREDENTIAL_FIELDS
        ):
            message = "Docker effective writer credentials are unknown"
            raise NativeError(message)
        if identity((daemon / "ns/user").stat()) != identity(
            Path("/proc/self/ns/user").stat()
        ):
            message = "Docker writer namespace mapping is unknown"
            raise NativeError(message)
        self._require_daemon_endpoint(daemon)
        if (daemon / "ns/mnt").stat() != Path("/proc/self/ns/mnt").stat():
            message = "Docker daemon storage namespace is inaccessible"
            raise NativeError(message)
        return daemon, int(gids[0][1])

    @staticmethod
    def _observe_storage(role: str, path: Path) -> dict[str, object]:
        try:
            return storage_observation(path)
        except (NativeError, OSError, ValueError) as error:
            message = "Consuming storage observation is unavailable"
            raise StorageAdmissionError(
                message,
                {
                    "operation": "observe-storage",
                    "role": role,
                    "path": str(path),
                    "failure": {
                        "class": type(error).__name__,
                        "message": str(error),
                        "errno": error.errno if isinstance(error, OSError) else None,
                    },
                },
            ) from error

    def _daemon_storage(
        self, info: Mapping[str, object], daemon: Path
    ) -> dict[str, object]:
        """Observe daemon-owned allocations under the authenticated writer."""
        data = Path(text(info.get("DockerRootDir"))).resolve(strict=True)
        if info.get("Driver") not in ("overlay2", "overlayfs", "vfs"):
            message = "Docker storage backend is unknown"
            raise NativeError(message)
        environment = dict(
            entry.split(b"=", 1)
            for entry in (daemon / "environ").read_bytes().split(b"\0")
            if b"=" in entry
        )
        temporary = Path(
            os.fsdecode(environment.get(b"DOCKER_TMPDIR", os.fsencode(data / "tmp")))
        )
        if not temporary.is_absolute():
            message = "Docker temporary storage is not an absolute observed path"
            raise NativeError(message)
        paths = {"docker": data, "docker_tmp": temporary}
        status = [sequence(row) for row in sequence(info.get("DriverStatus") or [])]
        if info.get("Driver") == "overlayfs" or any(
            "io.containerd.snapshotter.v1" in str(row) for row in status
        ):
            paths["image_store"] = self._image_store_root(daemon)
        else:
            paths["image_store"] = data
        observations: dict[str, object] = {
            role: self._observe_storage(role, path) for role, path in paths.items()
        }
        self.remaining()
        return observations

    def image_storage(self) -> dict[str, object]:
        """Admit actual writer storage, namespace, quota and memory allowances."""
        phases = record(self.request.get("storage_phases"))
        roles = {role for phase in phases.values() for role in record(phase)}
        info = record(json.loads(self.docker("info", "--format", "{{json .}}")))
        daemon, daemon_gid = self._docker_daemon(info)
        memory = min(available_memory(), available_memory(process=daemon))
        observations: dict[str, object] = {}
        if roles != {"state"}:
            observations.update(self._daemon_storage(info, daemon))
        if "state" in roles:
            observations["state"] = self._observe_storage("state", self.state_path())
        try:
            admission = admit_storage(
                observations=observations, phases=phases, memory_available=memory
            )
        except StorageAdmissionError as error:
            observed = record(error.facts.get("observed", {}))
            device = observed.get("device")
            # Never retire images for independent Wolf state, temporary
            # storage, memory or unobservable capacity.
            error.facts["image_store_pressure"] = (
                error.facts.get("reason")
                in ("bytes-insufficient", "inodes-insufficient")
                and type(device) is int
                and any(
                    record(observations.get(role, {})).get("device") == device
                    for role in ("docker", "image_store")
                )
            )
            raise
        return {
            "observations": observations,
            "admission": admission,
            "writers": [
                {"role": "host", "uid": os.geteuid(), "gid": os.getegid()},
                {"role": "daemon", "uid": 0, "gid": daemon_gid},
                {"role": "container-root", "uid": 0, "gid": 0},
            ],
        }

    def _image_store_root(self, daemon: Path) -> Path:
        """Resolve the selected daemon child's declared containerd store root."""
        roots: list[Path] = []
        for process in Path("/proc").iterdir():
            if not process.name.isdecimal():
                continue
            try:
                if (process / "exe").readlink().name != "containerd":
                    continue
                arguments = (process / "cmdline").read_bytes().split(b"\0")
                parent = (
                    (process / "stat")
                    .read_text(encoding="ascii")
                    .rsplit(") ", 1)[1]
                    .split()[1]
                )
            except FileNotFoundError:
                continue
            if parent != daemon.name:
                continue
            for index, argument in enumerate(arguments[:-1]):
                if argument == b"--root":
                    roots.append(Path(os.fsdecode(arguments[index + 1])))
                elif argument == b"--config":
                    with Path(os.fsdecode(arguments[index + 1])).open(
                        "rb"
                    ) as configuration:
                        configured = tomllib.load(configuration).get("root")
                    roots.append(Path(text(configured)))
        if len(roots) != 1:
            message = "Separate Docker image store is unknown"
            raise NativeError(message)
        return roots[0]
