"""Bounded continuous Docker-save, gzip and SSH-load process ownership."""

import base64
import json
import os
import select
import subprocess
import sys
import time
import zlib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO, Protocol, runtime_checkable

from batocera_gow.host.native_freshness import LocalImages
from batocera_gow.host.native_image_archive import (
    PARSER_MEMORY_BYTES,
    ImageArchive,
    image_byte_limit,
    image_entry_limit,
)
from batocera_gow.host.native_remote import (
    MAX_IMAGE_BYTES,
    ImageDeliveryError,
    NativeError,
    Operations,
    StorageAdmissionError,
    admit_storage,
    available_memory,
    identity,
    number,
    record,
    sequence,
    storage_observation,
    text,
    text_number,
)
from batocera_gow.host.qualification_process import OwnedCommand, ProcessBoundaryError

_SAMPLE_BYTES = 65536
_BUFFER_BYTES = 1024**2
_CONTROL_BYTES = 24 * 1024**2
_TRANSFER_SECONDS = 900
_SETTLEMENT_POLL_SECONDS = 0.05
_SAVE_LOAD_SECONDS = 600
_SHORT_HOST_OPTION = 2


@runtime_checkable
class ImageTransport(Protocol):
    """Continuous delivery capability on the existing structured transport."""

    def stream_image(
        self, images: LocalImages, value: dict[str, object], timeout: float
    ) -> dict[str, object]:
        """Deliver one admitted image and retain all process terminal facts."""
        ...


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


class _LocalStorage(Operations):
    def __init__(
        self,
        command: Sequence[str],
        path: Path,
        environment: Mapping[str, str] | None,
        cwd: Path | None,
    ) -> None:
        super().__init__(
            {"action": "image_capacity", "timeout": 15, "host_root": str(path)}
        )
        self.prefix: tuple[str, ...] = tuple(command)
        self.state_root: Path = path
        self.environment: Mapping[str, str] = dict(
            os.environ if environment is None else environment
        )
        self.cwd: Path | None = cwd

    def _state_storage_path(self) -> Path:
        return self.state_root

    def _command_result(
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
        loader = Path(__file__).with_name("native_payload.py").resolve(strict=True)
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


class _Delivery:
    """Own the compression pump, sole pipe readers and both child lifetimes."""

    def __init__(self, timeout: float, control_prefix: bytes) -> None:
        started = time.monotonic()
        self.started_ns: int = time.monotonic_ns()
        self.deadline: float = started + min(number(timeout), _TRANSFER_SECONDS)
        self.save_deadline: float = min(self.deadline, started + _SAVE_LOAD_SECONDS)
        self.timing: dict[str, object] = {
            "clock_domain": "host-monotonic",
            "started_at": started,
            "save_deadline": self.save_deadline,
            "transfer_deadline": self.deadline,
        }
        self.stage_ns: dict[str, int] = {
            "save_read_wait": 0,
            "ssh_write_wait_gated_save": 0,
            "ssh_write_wait_after_save_eof": 0,
            "save_or_ssh_wait": 0,
            "settlement_wait": 0,
            "parse": 0,
            "gzip": 0,
        }
        self.facts: dict[str, object] = {
            "operation": "save-compress-ssh-load",
            "raw_bytes": 0,
            "wire_bytes": 0,
            "timing": self.timing,
            "stage_ns": self.stage_ns,
            "terminal_phase": "open",
        }
        self.children: dict[str, OwnedCommand] = {}
        self.streams: dict[int, tuple[str, bytearray]] = {}
        self.compressor = zlib.compressobj(level=1, wbits=31)
        self.pending: bytearray = bytearray()
        self.header_remaining: int = 0
        self.pending_peak: int = 0
        self.control_prefix = control_prefix
        self.wire_sent: int = 0
        self.raw: int = 0
        self.wire: int = 0
        self.source_eof: bool = False
        self.byte_limit = MAX_IMAGE_BYTES
        self.archive: ImageArchive | None = None

    def _open(
        self,
        producer: Sequence[str],
        receiver: Sequence[str],
        request: dict[str, object],
    ) -> tuple[OwnedCommand, OwnedCommand, IO[bytes], int]:
        self.byte_limit = image_byte_limit(
            request.get("image_byte_limit", MAX_IMAGE_BYTES), ceiling=MAX_IMAGE_BYTES
        )
        self.facts["byte_limit"] = self.byte_limit
        layers = sequence(
            record(record(request.get("image_identity")).get("RootFS")).get("Layers")
        )
        self.archive = ImageArchive(
            layer_count=len(layers),
            entry_limit=image_entry_limit(request.get("image_entry_limit", 262144)),
            byte_limit=self.byte_limit,
            expected_layers=tuple(text(value) for value in layers),
        )
        sink = OwnedCommand(receiver, input_pipe=True)
        self.children["ssh"] = sink
        source = OwnedCommand(producer, input_pipe=False)
        self.children["save"] = source
        if (
            sink.stdin is None
            or sink.stdout is None
            or sink.stderr is None
            or source.stdout is None
            or source.stderr is None
        ):
            message = "Native delivery pipes unavailable"
            raise NativeError(message)
        for pipe in (
            sink.stdin,
            sink.stdout,
            sink.stderr,
            source.stdout,
            source.stderr,
        ):
            os.set_blocking(pipe.fileno(), False)
        self.streams = {
            sink.stdout.fileno(): ("ssh_stdout", bytearray()),
            sink.stderr.fileno(): ("ssh_stderr", bytearray()),
            source.stderr.fileno(): ("save_stderr", bytearray()),
        }
        header = dict(request)
        header["timeout"] = min(_SAVE_LOAD_SECONDS, self.deadline - time.monotonic())
        header_bytes = json.dumps(header, separators=(",", ":")).encode()
        self.pending = bytearray(
            self.control_prefix
            + b"GOWIMG1\n"
            + len(header_bytes).to_bytes(4, "big")
            + header_bytes
        )
        if len(self.pending) > _BUFFER_BYTES:
            message = "Native image request header exceeded limit"
            raise NativeError(message)
        self.header_remaining = len(self.pending)
        self.pending_peak = len(self.pending)
        return sink, source, sink.stdin, source.stdout.fileno()

    def _remaining(self) -> float:
        deadline = (
            self.save_deadline if "save_completed" not in self.facts else self.deadline
        )
        remaining = min(self.deadline, deadline) - time.monotonic()
        if remaining <= 0:
            message = "Native image delivery deadline expired"
            raise NativeError(message)
        return remaining

    def _compress(self, data: bytes) -> None:
        if data:
            if self.raw == 0:
                self.timing["first_source_byte_at"] = time.monotonic()
            self.raw += len(data)
            self.facts["raw_bytes"] = self.raw
            if self.raw > self.byte_limit:
                message = "Local image save exceeds bounded raw archive size"
                raise NativeError(message)
            if self.archive is None:
                message = "Image archive admission is unavailable"
                raise NativeError(message)
            self.facts["terminal_phase"] = "parse"
            started = time.monotonic_ns()
            try:
                self.archive.feed(data)
            finally:
                self.stage_ns["parse"] += time.monotonic_ns() - started
        else:
            self.source_eof = True
            self.facts["save_stdout_eof"] = True
            self.timing["source_eof_at"] = time.monotonic()
        self.facts["terminal_phase"] = "gzip"
        started = time.monotonic_ns()
        try:
            encoded = (
                self.compressor.compress(data) if data else self.compressor.flush()
            )
        finally:
            self.stage_ns["gzip"] += time.monotonic_ns() - started
        self.wire += len(encoded)
        self.facts["wire_bytes"] = self.wire
        if self.wire > self.byte_limit:
            message = "Compressed native image byte limit exceeded"
            raise NativeError(message)
        self.pending.extend(encoded)
        self.pending_peak = max(self.pending_peak, len(self.pending))

    def _output(self, descriptor: int, data: bytes) -> None:
        name, sample = self.streams[descriptor]
        limit = _BUFFER_BYTES if name == "ssh_stdout" else _SAMPLE_BYTES
        if data:
            if name == "ssh_stdout" and len(sample) + len(data) > limit:
                message = "Native image response exceeded limit"
                raise NativeError(message)
            self.facts[name + "_truncated"] = (
                self.facts.get(name + "_truncated") is True
                or len(sample) + len(data) > limit
            )
            sample.extend(data[: max(0, limit - len(sample))])
        else:
            self.facts[name] = base64.b64encode(sample).decode("ascii")
            self.facts[name + "_eof"] = True
            del self.streams[descriptor]

    def _write(self, stdin: IO[bytes]) -> None:
        self.facts["terminal_phase"] = "ssh_write"
        count = os.write(stdin.fileno(), self.pending)
        header_count = min(self.header_remaining, count)
        self.header_remaining -= header_count
        self.wire_sent += count - header_count
        self.facts["wire_bytes_sent"] = self.wire_sent
        del self.pending[:count]

    def _save_completed(self, source: OwnedCommand) -> None:
        if (
            "save_completed" not in self.facts
            and self.source_eof
            and source.poll() is not None
        ):
            completed = time.monotonic()
            if completed >= self.save_deadline:
                message = "Native image save deadline expired"
                raise NativeError(message)
            self.timing["save_completed_at"] = completed
            self.facts["save_completed"] = True

    def _complete_input(self, source: OwnedCommand, stdin: IO[bytes]) -> None:
        if not (
            self.facts.get("save_completed") is True
            and not self.pending
            and not stdin.closed
        ):
            return
        if source.poll() != 0:
            message = "Local image save failed"
            raise NativeError(message)
        if self.archive is None:
            message = "Image archive admission is unavailable"
            raise NativeError(message)
        self.facts["terminal_phase"] = "parse"
        started = time.monotonic_ns()
        try:
            self.facts["archive"] = self.archive.finish()
        finally:
            self.stage_ns["parse"] += time.monotonic_ns() - started
        stdin.close()
        self.facts["stdin_closed"] = True
        self.timing["input_closed_at"] = time.monotonic()

    def _wait_stage(self, *, can_read_source: bool, can_write_ssh: bool) -> str:
        if can_read_source:
            # The ready set at wakeup cannot attribute the wait when both
            # payload branches were eligible.
            return "save_or_ssh_wait" if can_write_ssh else "save_read_wait"
        if can_write_ssh:
            return (
                "ssh_write_wait_after_save_eof"
                if self.source_eof
                else "ssh_write_wait_gated_save"
            )
        return "settlement_wait"

    def _pump(self, source: OwnedCommand, stdin: IO[bytes], source_fd: int) -> None:
        while (
            self.streams
            or not self.source_eof
            or self.pending
            or not stdin.closed
            or any(child.poll() is None for child in self.children.values())
        ):
            # Observe the owned exit before waiting for receiver output. EOF can
            # precede supervisor settlement, which is independent of SSH response.
            self._save_completed(source)
            remaining = self._remaining()
            self._complete_input(source, stdin)
            reads = list(self.streams)
            can_read_source = not self.source_eof and len(self.pending) < _BUFFER_BYTES
            if can_read_source:
                reads.append(source_fd)
            writes = [stdin.fileno()] if self.pending and not stdin.closed else []
            stage = self._wait_stage(
                can_read_source=can_read_source, can_write_ssh=bool(writes)
            )
            self.facts["terminal_phase"] = stage
            if not reads and not writes:
                started = time.monotonic_ns()
                try:
                    for child in self.children.values():
                        child.wait(timeout=remaining)
                finally:
                    self.stage_ns[stage] += time.monotonic_ns() - started
                break
            interval = (
                min(remaining, _SETTLEMENT_POLL_SECONDS)
                if self.source_eof and not stdin.closed
                else remaining
            )
            started = time.monotonic_ns()
            try:
                ready, writable, _ = select.select(reads, writes, [], interval)
            finally:
                self.stage_ns[stage] += time.monotonic_ns() - started
            if not ready and not writable:
                if self.source_eof and not stdin.closed:
                    continue
                message = "Native image delivery deadline expired"
                raise NativeError(message)
            for descriptor in ready:
                data = os.read(descriptor, _SAMPLE_BYTES)
                if descriptor == source_fd:
                    self._compress(data)
                else:
                    self._output(descriptor, data)
            if writable:
                self._write(stdin)
            self._save_completed(source)

    def _result(self, stdin: IO[bytes]) -> dict[str, object]:
        self.facts["terminal_phase"] = "result"
        for name, child in self.children.items():
            self.facts[name + "_exit"] = child.wait(
                timeout=max(0.001, self.deadline - time.monotonic())
            )
        if time.monotonic() >= self.deadline:
            message = "Native image delivery deadline expired"
            raise NativeError(message)
        self.facts["stdin_closed"] = stdin.closed
        if (
            not self.source_eof
            or self.pending
            or not stdin.closed
            or self.header_remaining
            or self.wire_sent != self.wire
        ):
            message = "Native image input settlement is incomplete"
            raise NativeError(message)
        if self.raw == 0:
            message = "Native image save was empty"
            raise NativeError(message)
        response = self._response()
        if "delivery_failure" in response:
            self.facts["remote_failure"] = record(response["delivery_failure"])
        if (
            self.facts.get("save_exit") != 0
            or self.facts.get("ssh_exit") != 0
            or response.get("ok") is not True
        ):
            message = "Native image delivery pipeline failed"
            raise NativeError(message)
        result = record(response.get("result"))
        self._validate_remote(record(result.get("pipeline")))
        result["local_pipeline"] = self.facts
        return result

    def _validate_remote(self, remote: dict[str, object]) -> None:
        if (
            remote.get("load_exit") != 0
            or remote.get("stdin_eof") is not True
            or remote.get("stdout_eof") is not True
            or remote.get("byte_limit") != self.byte_limit
            or remote.get("archive") != self.facts.get("archive")
            or remote.get("stderr_eof") is not True
            or remote.get("load_descendants_settled") is not True
            or remote.get("wire_bytes") != self.wire_sent
            or remote.get("raw_bytes") != self.raw
        ):
            message = "Native image receiver terminal receipt is incomplete"
            raise NativeError(message)

    def _response(self) -> dict[str, object]:
        return record(
            json.loads(
                base64.b64decode(str(self.facts.get("ssh_stdout", "")), validate=True)
            )
        )

    def _settle(self, original: BaseException | None) -> None:
        for name, sample in self.streams.values():
            self.facts[name] = base64.b64encode(sample).decode("ascii")
            self.facts[name + "_eof"] = False
        failures: list[object] = []
        for child in self.children.values():
            child.request_cleanup()
        for name, child in self.children.items():
            outcome = child.settle()
            self.facts[name + "_exit"] = outcome.get("returncode")
            self.facts[name + "_descendants_settled"] = (
                outcome.get("cleanup_complete") is True
            )
            if outcome.get("cleanup_complete") is not True:
                failures.append({"process": name, **outcome})
        self.facts["cleanup_failures"] = failures
        if original is not None:
            self._retain_remote_failure()
        if failures and original is None:
            message = "Native image delivery settlement failed"
            raise ImageDeliveryError(message, self.facts)

    def _retain_remote_failure(self) -> None:
        try:
            response = self._response()
            for key, target in (
                ("delivery_failure", "remote_failure"),
                ("storage_failure", "remote_storage_failure"),
            ):
                if key in response:
                    self.facts[target] = record(response[key])
        except (NativeError, ValueError):
            return

    def run(
        self,
        producer: Sequence[str],
        receiver: Sequence[str],
        request: dict[str, object],
    ) -> dict[str, object]:
        """Preserve the primary failure while independently settling both children."""
        original: BaseException | None = None
        try:
            _, source, stdin, source_fd = self._open(
                producer=producer, receiver=receiver, request=request
            )
            self._pump(source=source, stdin=stdin, source_fd=source_fd)
            result = self._result(stdin)
        except (
            NativeError,
            OSError,
            ValueError,
            zlib.error,
            subprocess.SubprocessError,
        ) as error:
            original = error
            self.timing["failure_at"] = time.monotonic()
            self.facts["pending_bytes"] = len(self.pending)
            self.facts["header_remaining"] = self.header_remaining
            self.facts["failure"] = {
                "class": type(error).__name__,
                "message": str(error),
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if isinstance(error, ProcessBoundaryError):
                self.facts["process_failure"] = error.facts
            message = "Native image delivery failed"
            raise ImageDeliveryError(message, self.facts) from error
        else:
            return result
        finally:
            self.facts.update(
                elapsed_ns=time.monotonic_ns() - self.started_ns,
                pending_peak_bytes=self.pending_peak,
            )
            self._settle(original)


def deliver_image(
    producer: Sequence[str],
    receiver: Sequence[str],
    request: dict[str, object],
    timeout: float,
    control_prefix: bytes = b"",
) -> dict[str, object]:
    """Stream exact save bytes with bounded backpressure and independent settlement.

    The caller has already admitted storage and owns the remote pinned transfer
    state. Neither child receives a local archive pathname. Save/compression and
    remote load each have a 600-second cap inside the unchanged 900-second
    transfer ceiling. Every pipe is drained by this owner alone.
    """
    return _Delivery(timeout, control_prefix).run(
        producer=producer, receiver=receiver, request=request
    )
