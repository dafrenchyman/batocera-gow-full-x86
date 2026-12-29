"""Native capacity envelopes and authenticated local export admission."""

import json
import os
import select
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.common.docker_storage import DockerStorage
from batocera_gow.common.files import identity
from batocera_gow.common.records import NativeError, record, sequence, text, text_number
from batocera_gow.common.storage import (
    StorageAdmissionError,
    admit_storage,
    available_memory,
    storage_observation,
)
from batocera_gow.host.native.delivery.archive import (
    PARSER_MEMORY_BYTES,
    image_byte_limit,
    image_entry_limit,
)
from batocera_gow.host.native.transport.sources import local_loader
from batocera_gow.host.qualification.process import OwnedCommand

MAX_IMAGE_BYTES = 32 * 1024**3
_SAMPLE_BYTES = 65536
_CONTROL_BYTES = 24 * 1024**2
_SHORT_HOST_OPTION = 2


def case_storage_phases() -> dict[str, object]:
    """Declare existing serial case state, collection and bounded tmpfs coexistence."""
    return {
        "case-collection": {
            "state": {
                "bytes": 8 * 1024**3 + 256 * 1024**2,
                "inodes": 262144,
                "memory_bytes": 64 * 1024**2,
            },
        },
    }


def image_load_phases(byte_limit: int, entry_limit: int) -> dict[str, object]:
    """Keep load/archive factors and charge file rounding plus metadata blocks."""
    limit = image_byte_limit(byte_limit)
    entries = image_entry_limit(entry_limit)
    phases = case_storage_phases()
    phases["load"] = {
        "state": {
            "bytes": 1024**2,
            "inodes": 32,
            "memory_bytes": PARSER_MEMORY_BYTES,
        },
        "docker": {"bytes": limit, "inodes": 4096, "allocation_units": 8192},
        "image_store": {
            "bytes": 2 * limit,
            "inodes": entries,
            "allocation_units": 4 * entries,
        },
        "docker_tmp": {
            "bytes": limit,
            "inodes": entries,
            "allocation_units": 2 * entries,
        },
    }
    return phases


def local_evidence_admission(path: Path) -> dict[str, object]:
    """Reserve retained evidence plus temporary publication overlap locally."""
    observation = storage_observation(path)
    return {
        "observation": observation,
        "admission": admit_storage(
            {"evidence": observation},
            {"collection": {"evidence": {"bytes": 2 * 1024**3, "inodes": 16384}}},
        ),
    }


class _LocalStorage(DockerStorage):
    def __init__(
        self,
        command: Sequence[str],
        path: Path,
        environment: Mapping[str, str] | None,
        cwd: Path | None,
    ) -> None:
        super().__init__(
            {"action": "image_capacity", "timeout": 15, "host_root": str(path)},
            state_path=self._state_storage_path,
        )
        self.prefix: tuple[str, ...] = tuple(command)
        self.state_root: Path = path
        self.environment: Mapping[str, str] = dict(
            os.environ if environment is None else environment
        )
        self.cwd: Path | None = cwd

    def _state_storage_path(self) -> Path:
        return self.state_root

    def command_result(
        self, argv: list[str], data: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(  # noqa: S603 - configured Docker argv, no shell or request-supplied executable.
            argv,
            input=data,
            text=True,
            capture_output=True,
            timeout=self.remaining(),
            check=False,
            env=self.environment,
            cwd=self.cwd,
        )
        if len(result.stdout) > _CONTROL_BYTES or len(result.stderr) > _SAMPLE_BYTES:
            message = "Local storage discovery output exceeded limit"
            raise NativeError(message)
        return result

    def docker(self, *args: str) -> str:
        return self.command([*self.prefix, *args])

    @staticmethod
    def _unix_endpoint(endpoint: str) -> Path:
        if not endpoint.startswith("unix:///"):
            message = "Local Docker export storage endpoint is unknown"
            raise NativeError(message)
        path = Path(endpoint.removeprefix("unix://")).resolve(strict=True)
        if not path.is_socket():
            message = "Local Docker export endpoint is not a Unix socket"
            raise NativeError(message)
        return path

    def _docker_endpoint(self) -> Path:
        hosts: list[str] = []
        for index, argument in enumerate(self.prefix):
            if argument in ("-H", "--host") and index + 1 < len(self.prefix):
                hosts.append(self.prefix[index + 1])
            elif argument.startswith("--host="):
                hosts.append(argument.removeprefix("--host="))
            elif argument.startswith("-H") and len(argument) > _SHORT_HOST_OPTION:
                hosts.append(argument[_SHORT_HOST_OPTION:])
        if hosts:
            if len(hosts) != 1:
                message = "Local Docker export storage endpoint is unknown"
                raise NativeError(message)
            return self._unix_endpoint(hosts[0])
        if any(
            argument in ("--context", "-c") or argument.startswith(("--context=", "-c"))
            for argument in self.prefix
        ):
            endpoint = text(
                json.loads(
                    self.docker(
                        "context",
                        "inspect",
                        "--format",
                        "{{json .Endpoints.docker.Host}}",
                    )
                )
            )
            return self._unix_endpoint(endpoint)
        return super()._docker_endpoint()

    def _privileged_storage(self, info: Mapping[str, object]) -> dict[str, object]:
        """Borrow root visibility without forwarding the configured command."""
        endpoint = self._docker_endpoint()
        request = {
            "endpoint": str(endpoint),
            "endpoint_pin": identity(endpoint.stat()),
            "info": {
                key: info.get(key)
                for key in (
                    "ID",
                    "DockerRootDir",
                    "Driver",
                    "DriverStatus",
                    "SecurityOptions",
                )
            },
            "timeout": self.remaining(),
            "namespaces": {
                name: identity(Path("/proc/self/ns", name).stat())
                for name in ("mnt", "user")
            },
        }
        interpreter = Path(sys.executable).resolve(strict=True)
        loader = local_loader()
        if not interpreter.is_file() or not os.access(interpreter, os.X_OK):
            message = "Qualified local storage interpreter is unavailable"
            raise NativeError(message)
        child = OwnedCommand(
            [
                "sudo",
                "-n",
                str(interpreter),
                "-I",
                "-B",
                str(loader),
                "--local-storage",
            ],
            input_pipe=True,
            environment=self.environment,
            cwd=self.cwd,
        )
        primary: BaseException | None = None
        try:
            return self._probe_result(child, json.dumps(request).encode())
        except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
            primary = error
            if isinstance(error, NativeError):
                raise
            message = "Read-only root storage inspection unavailable"
            raise NativeError(message) from error
        finally:
            outcome = child.settle()
            if outcome.get("cleanup_complete") is not True:
                message = "Read-only root storage helper settlement unresolved"
                raise StorageAdmissionError(
                    message,
                    {
                        "operation": "observe-storage",
                        "failure": {
                            "class": type(primary).__name__,
                            "message": str(primary),
                        }
                        if primary is not None
                        else None,
                        "cleanup_failure": outcome,
                    },
                )

    def _probe_result(self, child: OwnedCommand, data: bytes) -> dict[str, object]:
        stdout, _ = self._probe_output(child, data)
        if child.wait(timeout=self.remaining()) != 0:
            message = "Read-only root storage inspection unavailable"
            raise NativeError(message)
        response = record(json.loads(stdout))
        if response.get("ok") is not True:
            message = "Read-only root storage inspection refused"
            raise StorageAdmissionError(
                message,
                {"operation": "observe-storage", "failure": response.get("failure")},
            )
        return record(response.get("result"))

    def _probe_output(self, child: OwnedCommand, data: bytes) -> tuple[bytes, bytes]:
        """Drain the sole readers while enforcing limits before accumulation."""
        if child.stdin is None or child.stdout is None or child.stderr is None:
            message = "Local storage helper pipes unavailable"
            raise NativeError(message)
        outputs = {
            child.stdout.fileno(): bytearray(),
            child.stderr.fileno(): bytearray(),
        }
        samples = list(outputs.values())
        for pipe in (child.stdin, child.stdout, child.stderr):
            os.set_blocking(pipe.fileno(), False)
        pending = memoryview(data)
        while outputs or not child.stdin.closed:
            reads, writes, _ = select.select(
                list(outputs),
                [child.stdin.fileno()] if not child.stdin.closed else [],
                [],
                self.remaining(),
            )
            if not reads and not writes:
                message = "Local storage inspection deadline expired"
                raise NativeError(message)
            for descriptor in reads:
                chunk = os.read(descriptor, _SAMPLE_BYTES)
                if not chunk:
                    del outputs[descriptor]
                    continue
                sample = outputs[descriptor]
                limit = _CONTROL_BYTES if sample is samples[0] else _SAMPLE_BYTES
                if len(sample) + len(chunk) > limit:
                    message = "Local storage helper output exceeded limit"
                    raise NativeError(message)
                sample.extend(chunk)
            if writes:
                pending = pending[os.write(child.stdin.fileno(), pending) :]
                if not pending:
                    child.stdin.close()
        return bytes(samples[0]), bytes(samples[1])

    def image_storage(self) -> dict[str, object]:
        """Keep caller-owned state allowance separate from root daemon visibility."""
        info = record(json.loads(self.docker("info", "--format", "{{json .}}")))
        # Preserve mapped-writer refusal even before entering privileged inspection.
        security = info.get("SecurityOptions")
        if not isinstance(security, list) or any(
            "rootless" in str(value) or "userns" in str(value) for value in security
        ):
            message = "Docker mapped-writer storage allowance is unknown"
            raise NativeError(message)
        phases = record(self.request.get("storage_phases"))
        roles = {role for phase in phases.values() for role in record(phase)}
        observations: dict[str, object] = {}
        if "state" in roles:
            observations["state"] = self._observe_storage("state", self.state_root)
        memory = available_memory()
        observed: dict[str, object]
        if os.geteuid() != 0:
            observed = self._privileged_storage(info)
        else:
            daemon, gid = self._docker_daemon(info)
            observed = {
                "observations": self._daemon_storage(info, daemon),
                "available_memory": available_memory(process=daemon),
                "writers": [
                    {"role": "daemon", "uid": 0, "gid": gid},
                    {"role": "container-root", "uid": 0, "gid": 0},
                ],
            }
        observations.update(record(observed["observations"]))
        return {
            "observations": observations,
            "admission": admit_storage(
                observations=observations,
                phases=phases,
                memory_available=min(memory, text_number(observed["available_memory"])),
            ),
            "writers": [
                {"role": "host", "uid": os.geteuid(), "gid": os.getegid()},
                *sequence(observed["writers"]),
            ],
        }


def local_storage_admission(
    *,
    command: Sequence[str],
    state_root: Path,
    phases: Mapping[str, object],
    environment: Mapping[str, str] | None = None,
    cwd: Path | None = None,
) -> dict[str, object]:
    """Admit grouped local build/export peaks using the selected Docker context.

    Roles are state, docker, docker_tmp and image_store. State is the supplied
    existing consuming path, never an inferred temporary child. Enabled or
    inaccessible quota policy, mapped daemon writers and unknown storage refuse.
    """
    operations = _LocalStorage(
        command=command, path=state_root, environment=environment, cwd=cwd
    )
    operations.request["storage_phases"] = dict(phases)
    return operations.image_storage()


def local_export_admission(
    command: Sequence[str], path: Path, byte_limit: int = MAX_IMAGE_BYTES
) -> dict[str, object]:
    """Inspect the local daemon's real export temporaries before starting save."""
    limit = image_byte_limit(byte_limit)
    phases: dict[str, object] = {
        "export": {
            "state": {
                "bytes": 2 * 1024**3,
                "inodes": 16384,
                "memory_bytes": PARSER_MEMORY_BYTES,
            },
            "docker": {"bytes": limit, "inodes": 4096},
            "docker_tmp": {"bytes": limit, "inodes": 4096},
        }
    }
    return local_storage_admission(command=command, state_root=path, phases=phases)
