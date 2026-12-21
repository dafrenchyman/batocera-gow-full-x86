"""Stdlib SSH adapter for the maintained parent-input pytest suite."""

import base64
import fcntl
import json
import math
import os
import re
import secrets
import select
import selectors
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Generator, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, cast

from batocera_gow.host.development_remote import admit_snapshot_mounts
from batocera_gow.host.qualification_process import OwnedCommand, process_start_ticks

MAX_BYTES = 64 * 1024**2
MAX_FILES = 10000
SAMPLE_BYTES = 65536
QUERY_BYTES = 1024 * 1024
MAX_REQUEST_BYTES = 24 * 1024**2
ERROR_MESSAGE_BYTES = 8192
ERROR_CHAIN_LIMIT = 8
MAX_PARENT_CASES = 12
MAX_SCENARIO_SECONDS = 600
PRIVATE_DIRECTORY_MODE = 0o700
PRIVATE_FILE_MODE = 0o600
PARENT_PRODUCER_IMAGE = (
    "sha256:2baad5c315a7014abde52a4f0fbac18192254f4ee35df5d3156052131f63a9a5"
)
RESOURCE_GATE = (
    'printf "gow-parent-gate-ready\\n" && '
    'IFS= read -r gate && [ "$gate" = "gow-parent-resources" ] && exec "$@"'
)


def await_resource_gate(stream: IO[str], *, deadline: float) -> None:
    """Wait for the held child shell before inspecting its Docker identity.

    Read only the fixed readiness marker. The caller retains its original
    startup deadline and subsequent application output.
    """
    remaining = deadline - time.monotonic()
    if remaining <= 0 or not select.select([stream], [], [], remaining)[0]:
        msg = "Parent resource gate readiness deadline expired"
        raise RuntimeError(msg)
    if stream.readline() != "gow-parent-gate-ready\n":
        msg = "Parent resource gate readiness differs"
        raise RuntimeError(msg)


def resource_arguments(role: str) -> list[str]:
    """Bound only the maintained parent driver and its owned fixture containers."""
    if role not in ("driver", "producer", "consumer"):
        msg = "Invalid parent resource role"
        raise ValueError(msg)
    return [
        "--memory=4g",
        "--memory-swap=4g",
        "--cpus=" + ("2" if role == "driver" else "4"),
        "--pids-limit=512",
    ]


def validate_resources(
    proof: dict[str, object], *, role: str, name: str, image: str
) -> None:
    """Require matching Docker and effective kernel limits in retained parent proof."""
    prefixes = {"driver": "pytest", "producer": "source", "consumer": "consumer"}
    if role not in prefixes:
        msg = "Invalid parent resource role"
        raise RuntimeError(msg)
    prefix = "gow-parent-" + prefixes[role] + "-"
    owner = name.removeprefix(prefix) if role == "driver" else name
    docker = record(proof.get("docker"))
    kernel = record(proof.get("kernel"))
    expected = {
        "Memory": 4294967296,
        "MemorySwap": 4294967296,
        "NanoCpus": 2000000000 if role == "driver" else 4000000000,
        "PidsLimit": 512,
    }
    try:
        quota, period = str(kernel.get("cpu.max")).split()
        cpu_complete = int(period) > 0 and int(quota) == (
            2 if role == "driver" else 4
        ) * int(period)
    except ValueError:
        cpu_complete = False
    if (
        re.fullmatch(re.escape(prefix) + r"[0-9a-f]{32}", name) is None
        or proof.get("name") != name
        or proof.get("image") != image
        or proof.get("owner") != owner
        or proof.get("role") != role
        or re.fullmatch(r"[0-9a-f]{64}", str(proof.get("container"))) is None
        or type(proof.get("pid")) is not int
        or int(str(proof.get("pid"))) <= 0
        or any(
            type(docker.get(key)) is not int or docker[key] != value
            for key, value in expected.items()
        )
        or kernel.get("cgroup") != "0::/"
        or kernel.get("memory.max") != "4294967296"
        or kernel.get("memory.swap.max") != "0"
        or kernel.get("pids.max") != "512"
        or not cpu_complete
    ):
        msg = "Parent resource admission differs"
        raise RuntimeError(msg)


def _resource_inspection(rows: object) -> dict[str, object]:
    """Require one Docker inspection row before borrowing its identity or limits."""
    if not isinstance(rows, list) or len(rows) != 1:
        msg = "Parent resource identity ambiguous"
        raise RuntimeError(msg)
    return record(rows[0])


def admit_resources(
    docker: list[str],
    name: str,
    image: str,
    *,
    deadline: float,
    gate: IO[str] | Path | None = None,
) -> dict[str, object]:
    """Admit the exact named role before releasing any fixture input work.

    Role and owner derive from the already required owned-name convention.
    Docker/kernel checks still validate both against the observed container.
    """
    roles = {"pytest": "driver", "source": "producer", "consumer": "consumer"}
    role = roles.get(name.removeprefix("gow-parent-").split("-", 1)[0])
    if role is None:
        msg = "Invalid parent resource role"
        raise RuntimeError(msg)
    owner = name.removeprefix("gow-parent-pytest-")
    if gate is None and role != "driver":
        msg = "Parent resource gate unavailable"
        raise RuntimeError(msg)

    def query(arguments: list[str]) -> str:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            msg = "Parent resource admission deadline expired"
            raise RuntimeError(msg)
        return command(docker, arguments, timeout=min(30, remaining))

    def inspect(identifier: str) -> dict[str, object]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            message = "Parent resource admission deadline expired"
            raise TimeoutError(message)
        return _resource_inspection(
            _json_command(
                docker=docker,
                arguments=["inspect", identifier],
                timeout=min(30, remaining),
            )
        )

    before = inspect(name)
    identifier = str(before.get("Id"))
    state = record(before.get("State"))
    configuration = record(before.get("Config"))
    _admit_resource_owner(
        before,
        name=name,
        image=image,
        owner=owner,
        identifier=identifier,
    )
    observed = query(
        [
            "exec",
            identifier,
            "/bin/sh",
            "-c",
            (
                "cat /proc/self/cgroup /sys/fs/cgroup/memory.max "
                "/sys/fs/cgroup/memory.swap.max /sys/fs/cgroup/cpu.max "
                "/sys/fs/cgroup/pids.max"
            ),
        ]
    ).splitlines()
    kernel_fields = ("cgroup", "memory.max", "memory.swap.max", "cpu.max", "pids.max")
    if len(observed) != len(kernel_fields):
        msg = "Parent resource kernel observation incomplete"
        raise RuntimeError(msg)
    host = record(before.get("HostConfig"))
    proof: dict[str, object] = {
        "name": name,
        "image": image,
        "container": identifier,
        "owner": owner,
        "role": role,
        "pid": state.get("Pid"),
        "docker": {
            key: host.get(key)
            for key in ("Memory", "MemorySwap", "NanoCpus", "PidsLimit")
        },
        "kernel": dict(zip(kernel_fields, observed, strict=True)),
    }
    validate_resources(proof, role=role, name=name, image=image)
    after = inspect(identifier)
    if (
        after.get("Id") != identifier
        or after.get("Image") != image
        or after.get("Config") != configuration
        or after.get("HostConfig") != before.get("HostConfig")
        or record(after.get("State")).get("Pid") != state.get("Pid")
        or record(after.get("State")).get("Running") is not True
        or time.monotonic() >= deadline
    ):
        msg = "Parent resource identity changed before admission"
        raise RuntimeError(msg)
    _release_resource_gate(gate)
    proof["gate_released"] = True
    return proof


def _release_resource_gate(gate: IO[str] | Path | None) -> None:
    if isinstance(gate, Path):
        # Publish the consumer's file gate only after both inspections agree.
        pending = gate.with_name(gate.name + ".pending")
        with pending.open("xb") as stream:
            stream.write(b"gow-parent-resources\n")
        pending.replace(gate)
    elif gate is not None:
        gate.write("gow-parent-resources\n")
        gate.flush()


def _admit_resource_owner(
    before: dict[str, object],
    *,
    name: str,
    image: str,
    owner: str,
    identifier: str,
) -> None:
    """Check the named container before borrowing its kernel resource identity."""
    if (
        before.get("Name") != "/" + name
        or before.get("Image") != image
        or record(before.get("State")).get("Running") is not True
        or record(record(before.get("Config")).get("Labels")).get(
            "io.gow.parent-input.owner"
        )
        != owner
        or re.fullmatch(r"[0-9a-f]{64}", identifier) is None
    ):
        message = "Parent resource container ownership differs"
        raise RuntimeError(message)


def record(value: object) -> dict[str, object]:
    """Require a JSON object at the ephemeral request boundary."""
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Object required"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def strings(value: object) -> list[str]:
    """Require explicit string arguments without shell interpretation."""
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        message = "String sequence required"
        raise ValueError(message)
    return [str(item) for item in value]


def relative_path(name: str) -> Path:
    """Reject traversal and noncanonical paths before extracting trusted files."""
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or not path.parts or str(path) != name:
        message = "Invalid relative file"
        raise ValueError(message)
    return path


def install_files(root: Path, files: dict[str, object]) -> None:
    """Install bounded regular driver/dependency files into the exclusive root."""
    if not files or len(files) > MAX_FILES:
        message = "Invalid driver file count"
        raise ValueError(message)
    total = 0
    for name, encoded in files.items():
        relative = relative_path(name)
        if relative.parts[0] not in ("src", "deps", "tests") or not isinstance(
            encoded, str
        ):
            message = "Invalid driver file"
            raise ValueError(message)
        data = base64.b64decode(encoded, validate=True)
        total += len(data)
        if total > MAX_BYTES:
            message = "Driver bundle exceeds bound"
            raise ValueError(message)
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        parent = target.parent
        while parent != root:
            parent.chmod(0o755)
            parent = parent.parent
        with target.open("xb") as stream:
            stream.write(data)
        # The enclosing root remains private; the explicitly mounted diagnostic
        # source files must also be readable after the receiver drops to UID 1000.
        target.chmod(0o644)


@dataclass(frozen=True)
class ProcessResult:
    """Bounded private bytes and independently observed process facts."""

    stdout: bytes
    stderr: bytes
    facts: dict[str, object]


def _private_facts(result: ProcessResult) -> dict[str, object]:
    """Sample original bytes once and disclose when the retained stdout is clipped."""
    stdout = result.stdout
    if len(stdout) > SAMPLE_BYTES:
        stdout = stdout[: SAMPLE_BYTES // 2] + stdout[-SAMPLE_BYTES // 2 :]
    return {
        **result.facts,
        "stdout_truncated": result.facts.get("stdout_truncated") is True
        or len(result.stdout) > SAMPLE_BYTES,
        "private_output": {
            "stdout": base64.b64encode(stdout).decode("ascii"),
            "stderr": base64.b64encode(result.stderr).decode("ascii"),
        },
    }


class ParentOperationError(RuntimeError):
    """Retain private operation evidence without putting it in a public message."""

    def __init__(self, operation: str, facts: dict[str, object]) -> None:
        """Keep typed original causes on the normal exception chain."""
        super().__init__("Parent-input operation failed")
        self.operation = operation
        self.facts = facts


def failure_record(error: BaseException, *, operation: str) -> dict[str, object]:
    """Serialize bounded original errors, including implicit nested exceptions."""

    def describe(value: BaseException) -> dict[str, object]:
        message = str(value)
        operands: dict[str, object] = {}
        if isinstance(value, OSError):
            for key, path in (
                ("filename", value.filename),
                ("filename2", value.filename2),
            ):
                if path is not None:
                    operands[key] = os.fsdecode(path)[:4096]
        if isinstance(value, subprocess.CalledProcessError):
            operands.update(command=value.cmd, returncode=value.returncode)
        facts = getattr(value, "facts", None)
        return {
            "class": type(value).__name__,
            "message": message[:ERROR_MESSAGE_BYTES],
            "message_truncated": len(message) > ERROR_MESSAGE_BYTES,
            "errno": value.errno if isinstance(value, OSError) else None,
            "operation": getattr(value, "operation", operation),
            "operands": operands,
            "details": {key: item for key, item in facts.items() if key != "files"}
            if isinstance(facts, dict)
            else {},
        }

    result = describe(error)
    seen = {id(error)}
    chain: list[dict[str, object]] = []
    current = error.__cause__ or (
        error.__context__ if not error.__suppress_context__ else None
    )
    while (
        current is not None
        and len(chain) < ERROR_CHAIN_LIMIT
        and id(current) not in seen
    ):
        seen.add(id(current))
        chain.append(describe(current))
        current = current.__cause__ or (
            current.__context__ if not current.__suppress_context__ else None
        )
    result.update(causes=chain, cause_chain_truncated=current is not None)
    return result


@dataclass
class _ParentPipes:
    """Keep the sole readers and their bounded observations together."""

    stdout_limit: int
    facts: dict[str, object]
    buffers: dict[str, bytearray]
    totals: dict[str, int]
    failure: Exception | None = None
    cleanup_deadline: float | None = None

    def drain(self, ready: selectors.BaseSelector, limit: float) -> None:
        """Consume ready bytes without confusing truncation with pipe EOF."""
        for key, _events in ready.select(limit):
            role = str(key.data)
            try:
                chunk = os.read(key.fd, 65536)
            except BlockingIOError:
                continue
            if not chunk:
                ready.unregister(key.fileobj)
                self.facts[role + "_eof"] = True
                continue
            self.totals[role] += len(chunk)
            buffer = self.buffers[role]
            buffer.extend(chunk)
            bound = self.stdout_limit if role == "stdout" else SAMPLE_BYTES
            if len(buffer) > bound:
                del buffer[bound // 2 : -(bound - bound // 2)]
            if (
                role == "stdout"
                and self.totals[role] > self.stdout_limit
                and self.failure is None
            ):
                self.failure = ValueError(
                    "Parent operation stdout exceeds finite bound"
                )

    def poll(self, owned: OwnedCommand) -> int | None:
        """Preserve the first observation failure while still draining owned pipes."""
        try:
            code = owned.poll()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            if self.failure is None:
                self.failure = error
            return None
        if code is not None:
            self.facts.update(exit_observed=True, returncode=code)
        return code

    def result(self) -> ProcessResult:
        """Freeze retained bytes after the owned readers and cleanup have settled."""
        for role, buffer in self.buffers.items():
            self.facts[role + "_bytes"] = self.totals[role]
            self.facts[role + "_truncated"] = self.totals[role] > len(buffer)
        return ProcessResult(
            stdout=bytes(self.buffers["stdout"]),
            stderr=bytes(self.buffers["stderr"]),
            facts=self.facts,
        )


def _register_parent_pipes(ready: selectors.BaseSelector, owned: OwnedCommand) -> None:
    for role, stream in (("stdout", owned.stdout), ("stderr", owned.stderr)):
        if stream is None:
            message = "Parent operation pipe unavailable"
            raise RuntimeError(message)
        os.set_blocking(stream.fileno(), False)
        ready.register(stream, selectors.EVENT_READ, role)


def _drain_parent(
    owned: OwnedCommand,
    *,
    capture: _ParentPipes,
    deadline: float,
) -> None:
    """Drain until original completion or the separate five-second cleanup budget."""
    with selectors.DefaultSelector() as ready:
        _register_parent_pipes(ready, owned)
        while True:
            now = time.monotonic()
            if capture.failure is None and now >= deadline:
                capture.failure = TimeoutError("Parent operation deadline expired")
                capture.facts["timed_out"] = True
            if capture.failure is not None and capture.cleanup_deadline is None:
                capture.cleanup_deadline = now + 5
                owned.request_cleanup()
            limit = (
                capture.cleanup_deadline
                if capture.cleanup_deadline is not None
                else deadline
            )
            if now >= limit:
                break
            capture.drain(ready, min(0.05, limit - now))
            code = capture.poll(owned)
            if not ready.get_map() and (
                code is not None or owned.process.poll() is not None
            ):
                break


def supervise(
    argv: list[str],
    *,
    timeout: float,
    operation: str,
    stdout_limit: int,
) -> ProcessResult:
    """Own sole pipe readers through bounded execution and descendant cleanup.

    The remote payload already packages OwnedCommand. native_request depends on
    native_remote, which is deliberately absent from this standalone payload.
    Cleanup has its own five-second budget, never more application runtime.
    """
    started = time.monotonic()
    deadline = started + timeout
    facts: dict[str, object] = {
        "operation": operation,
        "operands": {"argv": argv},
        "clock_domain": "remote-host-monotonic",
        "started": started,
        "deadline": deadline,
        "deadline_owner": operation,
        "last_entered": operation,
        "last_completed": None,
        "payload_received": False,
        "exit_observed": False,
        "stdout_eof": False,
        "stderr_eof": False,
        "settled": False,
        "timed_out": False,
    }
    capture = _ParentPipes(
        stdout_limit=stdout_limit,
        facts=facts,
        buffers={"stdout": bytearray(), "stderr": bytearray()},
        totals={"stdout": 0, "stderr": 0},
    )
    owned: OwnedCommand | None = None
    try:
        owned = OwnedCommand(argv, input_pipe=False)
        facts["supervisor_role"] = {"pid": owned.process.pid}
        _drain_parent(owned, capture=capture, deadline=deadline)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        if capture.failure is None:
            capture.failure = error
    finally:
        if owned is not None:
            settlement = owned.settle(
                timeout=max(0.001, capture.cleanup_deadline - time.monotonic())
                if capture.cleanup_deadline is not None
                else 5,
            )
            facts["settlement"] = settlement
            facts["settled"] = (
                settlement.get("cleanup_complete") is True
                and settlement.get("supervisor_exit") == 0
            )
            if type(settlement.get("returncode")) is int:
                facts.update(exit_observed=True, returncode=settlement["returncode"])
        facts["remaining"] = max(0, deadline - time.monotonic())
    if capture.failure is None and facts["settled"] is True:
        facts["last_completed"] = operation
    result = capture.result()
    if capture.failure is not None or facts["settled"] is not True:
        raise ParentOperationError(
            operation, _private_facts(result)
        ) from capture.failure
    return result


def _command_result(
    docker: list[str],
    arguments: list[str],
    *,
    timeout: float,
) -> ProcessResult:
    """Retain the same sole-reader result through text or JSON interpretation."""
    operation = "docker." + ".".join(arguments[:2])
    result = supervise(
        argv=[*docker, *arguments],
        timeout=timeout,
        operation=operation,
        stdout_limit=QUERY_BYTES,
    )
    if result.facts.get("returncode") != 0:
        code = result.facts.get("returncode")
        cause = subprocess.CalledProcessError(
            returncode=code if isinstance(code, int) else 125,
            cmd=[*docker, *arguments],
        )
        raise ParentOperationError(operation, _private_facts(result)) from cause
    return result


def _json_command(
    docker: list[str],
    arguments: list[str],
    *,
    timeout: float = 30,
) -> object:
    """Preserve original protocol bytes when a completed Docker query is malformed."""
    result = _command_result(docker=docker, arguments=arguments, timeout=timeout)
    try:
        value: object = json.loads(result.stdout)
    except ValueError as error:
        raise ParentOperationError(
            str(result.facts["operation"]), _private_facts(result)
        ) from error
    return value


def command(docker: list[str], arguments: list[str], *, timeout: float = 30) -> str:
    """Bound one Docker query and retain original operands, exit and private bytes."""
    result = _command_result(docker=docker, arguments=arguments, timeout=timeout)
    try:
        return result.stdout.decode("utf-8")
    except UnicodeError as error:
        raise ParentOperationError(
            str(result.facts["operation"]), _private_facts(result)
        ) from error


def installed_driver(docker: list[str], wolf_name: str) -> Path:
    """Resolve the one live Wolf-selected installed driver volume."""
    inspected = _json_command(docker, ["inspect", wolf_name])
    if not isinstance(inspected, list) or len(inspected) != 1:
        message = "Ambiguous native Wolf"
        raise ValueError(message)
    wolf = record(inspected[0])
    if record(wolf.get("State")).get("Running") is not True:
        message = "Native Wolf is not running"
        raise ValueError(message)
    environment = dict(
        value.split("=", 1)
        for value in strings(record(wolf.get("Config")).get("Env"))
        if "=" in value
    )
    volume_name = environment.get("NVIDIA_DRIVER_VOLUME_NAME", "")
    if re.fullmatch(r"[A-Za-z0-9_.-]+", volume_name) is None:
        message = "Installed NVIDIA driver volume missing"
        raise ValueError(message)
    volumes = _json_command(docker, ["volume", "inspect", volume_name])
    if not isinstance(volumes, list) or len(volumes) != 1:
        message = "Ambiguous installed NVIDIA driver volume"
        raise ValueError(message)
    driver_source = Path(str(record(volumes[0]).get("Mountpoint", "")))
    if not driver_source.is_absolute() or not driver_source.is_dir():
        message = "Installed NVIDIA driver source missing"
        raise ValueError(message)
    return driver_source


def native_arguments(docker: list[str], request: dict[str, object]) -> list[str]:
    """Derive only the selected GPU pair, installed driver and normal fake-udev bind."""
    render = Path(str(request.get("render_node", "")))
    host_root = Path(str(request.get("host_root", "")))
    wolf_name = str(request.get("wolf_container", ""))
    if (
        re.fullmatch(r"/dev/dri/renderD[0-9]+", str(render)) is None
        or not host_root.is_absolute()
        or ".." in host_root.parts
        or re.fullmatch(r"[A-Za-z0-9_.-]+", wolf_name) is None
        or not stat.S_ISCHR(render.stat().st_mode)
    ):
        message = "Invalid selected native target"
        raise ValueError(message)
    device = (Path("/sys/class/drm") / render.name / "device").resolve(strict=True)
    cards = [
        Path("/dev/dri") / path.name
        for path in Path("/sys/class/drm").glob("card[0-9]*")
        if re.fullmatch(r"card[0-9]+", path.name)
        and (path / "device").resolve(strict=True) == device
    ]
    if len(cards) != 1 or not stat.S_ISCHR(cards[0].stat().st_mode):
        message = "Selected primary/render GPU pair missing"
        raise ValueError(message)
    driver_source = installed_driver(docker, wolf_name)
    fake_udev = host_root / "fake-udev"
    if not fake_udev.is_file():
        message = "Installed fake-udev missing"
        raise ValueError(message)
    arguments: list[str] = []
    nodes = [*cards, render, *sorted(Path("/dev").glob("nvidia*"))]
    for node in nodes:
        if (
            node in cards
            or node == render
            or re.fullmatch(r"nvidia(?:[0-9]+|ctl|-modeset|-uvm(?:-tools)?)", node.name)
        ):
            if not stat.S_ISCHR(node.stat().st_mode):
                message = "Native GPU node is not a character device"
                raise ValueError(message)
            arguments.extend(["--device", str(node)])
    arguments.extend(
        [
            "--mount",
            f"type=bind,src={driver_source},dst=/usr/nvidia,readonly",
            "--mount",
            f"type=bind,src={fake_udev},dst=/usr/bin/fake-udev,readonly",
        ]
    )
    return arguments


def parent_development_arguments(environment: Mapping[str, str]) -> list[str]:
    """Build consumer-only code arguments from the admitted driver environment."""
    mode = environment.get("GOW_PARENT_INPUT_MODE", "packaged")
    identifier = environment.get("GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT", "")
    value = json.loads(environment.get("GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS", "[]"))
    if not isinstance(value, list) or mode not in ("packaged", "development"):
        message = "Invalid parent development configuration"
        raise ValueError(message)
    arguments = ["-e", "GOW_INTEGRATION_MODE=" + mode]
    if mode == "packaged":
        if value or identifier:
            message = "Packaged parent execution refuses development source"
            raise ValueError(message)
        return arguments
    if re.fullmatch(r"[a-f0-9]{32}", identifier) is None or not value:
        message = "Explicit parent development snapshot required"
        raise ValueError(message)
    for item in value:
        mount = record(item)
        source, destination = mount.get("source"), mount.get("destination")
        if (
            not isinstance(source, str)
            or not isinstance(destination, str)
            or mount.get("mode") != "ro"
            or not Path(source).is_absolute()
            or Path(destination).parent != Path("/opt/gow-full-x86")
            or any(char in source + destination for char in (",", ":", "\n", "\x00"))
        ):
            message = "Unsafe parent development mount"
            raise ValueError(message)
        arguments.extend(
            ("--mount", "type=bind,src=" + source + ",dst=" + destination + ",readonly")
        )
    arguments.extend(("-e", "GOW_DEVELOPMENT_SNAPSHOT=" + identifier))
    return arguments


def validate_parent_development(
    container: Mapping[str, object], environment: Mapping[str, str]
) -> None:
    """Admit actual readonly consumer code mounts before any input actions."""
    parent_development_arguments(environment)
    expected = json.loads(environment.get("GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS", "[]"))
    raw_mounts = container.get("Mounts")
    if not isinstance(raw_mounts, list):
        message = "Actual parent mount visibility is unavailable"
        # Missing serialized observation is malformed data, not API type misuse.
        raise ValueError(message)  # noqa: TRY004
    mounts = [
        record(value)
        for value in raw_mounts
        if Path(str(record(value).get("Destination", "/"))).is_relative_to(
            "/opt/gow-full-x86"
        )
        or Path(str(record(value).get("Destination", "/"))) == Path("/opt")
    ]
    if len(mounts) != len(expected) or any(
        not any(
            mount.get("Type") == "bind"
            and mount.get("RW") is False
            and mount.get("Source") == item["source"]
            and mount.get("Destination") == item["destination"]
            for mount in mounts
        )
        for item in expected
    ):
        message = "Actual parent consumer code mounts differ from coherent snapshot"
        raise ValueError(message)


def collect_files(root: Path) -> dict[str, str]:
    """Return bounded regular observations, never sockets, binaries or dependencies."""
    result: dict[str, str] = {}
    total = 0
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def traversal_error(error: OSError) -> None:
        raise error

    try:
        # CPython fwalk is a generator that closes its owned directory FDs.
        # The stdlib annotation exposes only Iterator, omitting close().
        tree = cast(
            "Generator[tuple[str, list[str], list[str], int], None, None]",
            os.fwalk(
                ".", dir_fd=descriptor, follow_symlinks=False, onerror=traversal_error
            ),
        )
        with closing(tree):
            for directory, directories, filenames, directory_fd in tree:
                directories.sort()
                for name in sorted(filenames):
                    if Path(name).suffix not in (
                        ".json",
                        ".xml",
                        ".png",
                        ".log",
                        ".stdout",
                        ".stderr",
                    ):
                        continue
                    observed = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                    if not stat.S_ISREG(observed.st_mode):
                        continue
                    if len(result) >= MAX_FILES:
                        message = "Parent-input evidence exceeds bound"
                        raise ValueError(message)
                    file_descriptor = os.open(
                        name,
                        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                        dir_fd=directory_fd,
                    )
                    with os.fdopen(file_descriptor, "rb") as stream:
                        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                            message = "Parent-input evidence is not regular"
                            raise ValueError(message)
                        data = stream.read(MAX_BYTES - total + 1)
                    total += len(data)
                    if total > MAX_BYTES:
                        message = "Parent-input evidence exceeds bound"
                        raise ValueError(message)
                    result[(Path(directory) / name).as_posix()] = base64.b64encode(
                        data
                    ).decode()
    finally:
        os.close(descriptor)
    return result


def children_absent(docker: list[str], evidence: Path, required: int) -> bool:
    """Independently query every recorded exact producer/consumer identity."""
    deadline = time.monotonic() + 30
    candidates = list((evidence / "cases").rglob("candidate.json"))
    if len(candidates) != required:
        return False
    for candidate in candidates:
        for kind in ("producer", "consumer"):
            path = candidate.with_name(kind + "-cleanup.json")
            if path.is_symlink() or not path.is_file():
                return False
            receipt = record(json.loads(path.read_bytes()))
            name = str(receipt.get("name", ""))
            if (
                re.fullmatch(r"gow-parent-[a-z0-9-]+", name) is None
                or receipt.get("absent") is not True
                or type(receipt.get("returncode")) is not int
                or time.monotonic() >= deadline
                or command(
                    docker=docker,
                    arguments=["ps", "-aq", "--filter", "name=^/" + name + "$"],
                    timeout=max(0.001, deadline - time.monotonic()),
                ).strip()
            ):
                return False
    return True


def driver_docker() -> str:
    """Pin the existing native root daemon and an absolute Nix CLI closure.

    Other endpoints/closures are unsupported, not silently redirected to the
    default socket or a different image. The driver alone binds /nix/store.
    """
    if any(
        os.environ.get(key)
        for key in (
            "DOCKER_HOST",
            "DOCKER_CONTEXT",
            "DOCKER_TLS_VERIFY",
            "DOCKER_CERT_PATH",
        )
    ):
        message = "Native parent-input Docker endpoint override unsupported"
        raise ValueError(message)
    configured = shlex.split(os.environ.get("DOCKER", "docker"))
    prefix = configured[2:] if configured[:2] == ["sudo", "-n"] else configured
    found = shutil.which("docker")
    if len(prefix) != 1 or found is None:
        message = "Native default Docker prefix unavailable"
        raise ValueError(message)
    executable = Path(found).resolve(strict=True)
    selected = shutil.which(prefix[0])
    if (
        selected is None
        or Path(selected).resolve(strict=True) != executable
        or not executable.is_relative_to("/nix/store")
    ):
        message = "Native parent-input Docker CLI closure unsupported"
        raise ValueError(message)
    command([str(executable)], ["--version"])
    return str(executable)


def candidate_identity(request: dict[str, object]) -> tuple[str, str, str, int]:
    """Reject malformed identity before opening any Docker resource."""
    owner = str(request.get("owner", ""))
    image = str(request.get("image", ""))
    build_id = str(request.get("build_id", ""))
    required = request.get("required_cases")
    if (
        re.fullmatch(r"[a-f0-9]{32}", owner) is None
        or re.fullmatch(r"sha256:[a-f0-9]{64}", image) is None
        or re.fullmatch(r"[a-f0-9]{32}", build_id) is None
        or type(required) is not int
        or not isinstance(required, int)
        or not 1 <= required <= MAX_PARENT_CASES
    ):
        message = "Invalid parent-input identity"
        raise ValueError(message)
    return owner, image, build_id, required


def require_candidate(docker: list[str], image: str, build_id: str) -> None:
    """Check the exact immutable candidate and its normal selected runtime labels."""
    inspection = _json_command(docker, ["image", "inspect", image])
    if not isinstance(inspection, list) or len(inspection) != 1:
        message = "Exact native candidate missing"
        raise ValueError(message)
    observed = record(inspection[0])
    labels = record(record(observed.get("Config")).get("Labels"))
    expected = {
        "org.opencontainers.image.version": "44",
        "io.gow.full-x86.cpu-variant": "v3",
        "io.gow.full-x86.display-backend": "stock-labwc",
        "io.gow.full-x86.build-id": build_id,
    }
    if observed.get("Id") != image or any(
        labels.get(key) != value for key, value in expected.items()
    ):
        message = "Wrong native parent-input candidate"
        raise ValueError(message)


def cleanup_driver(docker: list[str], *, name: str, image: str, owner: str) -> bool:
    """Stop only a freshly inspected exact-image, exact-label owned driver."""
    deadline = time.monotonic() + 30

    def query(arguments: list[str]) -> str:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            message = "Driver cleanup deadline expired"
            raise TimeoutError(message)
        return command(docker=docker, arguments=arguments, timeout=remaining)

    def inspect(identifier: str) -> dict[str, object]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            message = "Driver cleanup deadline expired"
            raise TimeoutError(message)
        return _resource_inspection(
            _json_command(
                docker=docker,
                arguments=["inspect", identifier],
                timeout=remaining,
            )
        )

    if not query(["ps", "-aq", "--filter", "name=^/" + name + "$"]).strip():
        return True
    driver = inspect(name)
    identifier = str(driver.get("Id", ""))
    if (
        driver.get("Name") != "/" + name
        or driver.get("Image") != image
        or re.fullmatch(r"[0-9a-f]{64}", identifier) is None
        or record(record(driver.get("Config")).get("Labels")).get(
            "io.gow.parent-input.owner"
        )
        != owner
    ):
        message = "Driver cleanup ownership changed"
        raise RuntimeError(message)
    pinned = inspect(identifier)
    if (
        pinned.get("Id") != identifier
        or pinned.get("Image") != image
        or pinned.get("Config") != driver.get("Config")
    ):
        message = "Driver cleanup identity changed"
        raise RuntimeError(message)
    query(["stop", "--time", "2", identifier])
    return not query(["ps", "-aq", "--filter", "name=^/" + name + "$"]).strip()


def private_write(path: Path, payload: bytes) -> None:
    """Publish once without following a fixture-created link or replacing evidence."""
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)


def pin_parent_run_root(
    root: Path,
    *,
    owner: str,
    image: str,
    build_id: str,
    required: int,
) -> dict[str, object]:
    """Create the original private capability before installing or starting a driver."""
    observed = root.stat()
    pin: dict[str, object] = {
        "schema": 1,
        "root": str(root),
        "device": observed.st_dev,
        "inode": observed.st_ino,
        "uid": os.geteuid(),
        "token": secrets.token_hex(32),
        "owner": owner,
        "image": image,
        "build_id": build_id,
        "required_cases": required,
        "creator_pid": os.getpid(),
        "creator_start": process_start_ticks(os.getpid()),
        "boot_id": Path("/proc/sys/kernel/random/boot_id")
        .read_text(encoding="utf-8")
        .strip(),
    }
    private_write(
        root / ".parent-owner.json", json.dumps(pin, sort_keys=True).encode() + b"\n"
    )
    private_write(root / ".parent-lock", b"")
    return pin


def _private_json(path: Path) -> dict[str, object]:
    """Read one bounded regular record, refusing links at every owned path component."""
    for ancestor in (path, *path.parents):
        if ancestor.is_symlink():
            message = "Parent recovery evidence traverses a link"
            raise ValueError(message)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as stream:
        observed = os.fstat(stream.fileno())
        if not stat.S_ISREG(observed.st_mode) or observed.st_size > QUERY_BYTES:
            message = "Parent recovery record is not bounded regular evidence"
            raise ValueError(message)
        payload = stream.read(QUERY_BYTES + 1)
    if len(payload) > QUERY_BYTES:
        message = "Parent recovery record exceeds finite bound"
        raise ValueError(message)
    return record(json.loads(payload))


@contextmanager
def _retained_root(
    request: dict[str, object],
) -> Iterator[tuple[Path, dict[str, object]]]:
    """Borrow only the original private root capability under exclusive recovery use."""
    owner, image, build_id, required = candidate_identity(request)
    pin = record(request.get("root_pin"))
    root = Path(str(request.get("retained_remote_root", "")))
    if (
        # Original-root validation, not path creation.
        re.fullmatch(r"/tmp/gp-[A-Za-z0-9_-]+", str(root)) is None  # noqa: S108
        or pin.get("root") != str(root)
        or re.fullmatch(r"[0-9a-f]{64}", str(pin.get("token", ""))) is None
        or any(
            pin.get(key) != value
            for key, value in {
                "schema": 1,
                "owner": owner,
                "image": image,
                "build_id": build_id,
                "required_cases": required,
            }.items()
        )
        or any(
            type(pin.get(key)) is not int
            for key in ("device", "inode", "uid", "creator_pid")
        )
    ):
        message = "Original parent root capability required"
        raise ValueError(message)
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    lock: int | None = None
    try:
        observed = os.fstat(descriptor)
        if (
            (observed.st_dev, observed.st_ino, observed.st_uid)
            != (pin["device"], pin["inode"], pin["uid"])
            or observed.st_uid != os.geteuid()
            or stat.S_IMODE(observed.st_mode) != PRIVATE_DIRECTORY_MODE
        ):
            message = "Original parent root identity changed"
            raise RuntimeError(message)
        marker = os.stat(".parent-owner.json", dir_fd=descriptor, follow_symlinks=False)
        if (
            not stat.S_ISREG(marker.st_mode)
            or marker.st_uid != os.geteuid()
            or stat.S_IMODE(marker.st_mode) != PRIVATE_FILE_MODE
            or marker.st_nlink != 1
            or _private_json(root / ".parent-owner.json") != pin
        ):
            message = "Original parent root capability changed"
            raise RuntimeError(message)
        lock = os.open(".parent-lock", os.O_RDWR | os.O_NOFOLLOW, dir_fd=descriptor)
        lock_identity = os.fstat(lock)
        if (
            not stat.S_ISREG(lock_identity.st_mode)
            or lock_identity.st_uid != os.geteuid()
            or stat.S_IMODE(lock_identity.st_mode) != PRIVATE_FILE_MODE
            or lock_identity.st_nlink != 1
        ):
            message = "Original parent recovery lock changed"
            raise RuntimeError(message)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        boot = (
            Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
        )
        creator = pin["creator_pid"]
        if not isinstance(creator, int) or creator <= 0:
            message = "Original parent creator identity required"
            raise ValueError(message)
        if pin.get("boot_id") == boot and process_start_ticks(creator) == pin.get(
            "creator_start"
        ):
            message = "Original parent driver request is still in use"
            raise RuntimeError(message)
        yield root, pin
    finally:
        if lock is not None:
            os.close(lock)
        os.close(descriptor)


def _recovery_remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        message = "Parent saved-state operation deadline expired"
        raise TimeoutError(message)
    return min(30, remaining)


def _root_container_users(
    docker: list[str],
    root: Path,
    *,
    deadline: float,
) -> list[dict[str, object]]:
    """Inspect all current containers, not a name prefix or a saved absence claim."""
    identifiers = command(
        docker=docker,
        arguments=["ps", "-aq", "--no-trunc"],
        timeout=_recovery_remaining(deadline),
    ).split()
    if any(re.fullmatch(r"[0-9a-f]{64}", item) is None for item in identifiers):
        message = "Parent recovery container inventory malformed"
        raise ValueError(message)
    if not identifiers:
        return []
    # Discover mount users without retaining unrelated Docker configuration.
    rows = command(
        docker=docker,
        arguments=[
            "inspect",
            "--format",
            '{"Id":{{json .Id}},"Mounts":{{json .Mounts}}}',
            *identifiers,
        ],
        timeout=_recovery_remaining(deadline),
    ).splitlines()
    if len(rows) != len(identifiers):
        message = "Parent recovery container inventory incomplete"
        raise ValueError(message)
    projected = [record(json.loads(value)) for value in rows]
    if {str(value.get("Id", "")) for value in projected} != set(identifiers):
        message = "Parent recovery container inventory identities differ"
        raise ValueError(message)
    users: list[dict[str, object]] = []
    for row in projected:
        if _container_uses_root(row, root):
            admitted = _resource_inspection(
                _json_command(
                    docker=docker,
                    arguments=["inspect", str(row["Id"])],
                    timeout=_recovery_remaining(deadline),
                )
            )
            if admitted.get("Id") != row["Id"] or not _container_uses_root(
                admitted, root
            ):
                message = "Parent recovery mount user changed during inspection"
                raise ValueError(message)
            users.append(admitted)
    return users


def _container_uses_root(row: dict[str, object], root: Path) -> bool:
    """Admit mount visibility before deciding whether an actor uses this root."""
    mounts = row.get("Mounts")
    if not isinstance(mounts, list):
        message = "Parent recovery mount observation unavailable"
        # Missing serialized observation is malformed data, not API type misuse.
        raise ValueError(message)  # noqa: TRY004
    for value in mounts:
        mount = record(value)
        source = Path(str(mount.get("Source", "")))
        if mount.get("Type") in ("bind", "volume") and not source.is_absolute():
            message = "Parent recovery host mount source unavailable"
            raise ValueError(message)
        if source.is_absolute():
            source = source.resolve(strict=False)
        if source.is_absolute() and (
            source.is_relative_to(root) or root.is_relative_to(source)
        ):
            return True
    return False


def _recovery_roles(root: Path, pin: dict[str, object]) -> dict[str, dict[str, object]]:
    """Admit saved resource receipts without creating any recovery roles."""
    roles: dict[str, dict[str, object]] = {}
    count = 0
    for path in root.rglob("*-resources.json"):
        count += 1
        if count > MAX_FILES:
            message = "Parent recovery receipt inventory exceeds finite bound"
            raise ValueError(message)
        role = path.name.removesuffix("-resources.json")
        if role not in ("driver", "producer", "consumer"):
            continue
        proof = _private_json(path)
        name = str(proof.get("name", ""))
        image = PARENT_PRODUCER_IMAGE if role == "producer" else str(pin["image"])
        validate_resources(proof=proof, role=role, name=name, image=image)
        if role == "driver" and name != "gow-parent-pytest-" + str(pin["owner"]):
            message = "Parent recovery driver receipt owner differs"
            raise RuntimeError(message)
        identifier = str(proof["container"])
        previous = roles.get(identifier)
        if previous is not None and any(
            previous.get(key) != proof.get(key)
            for key in ("name", "image", "owner", "pid", "role", "docker")
        ):
            message = "Parent recovery resource receipts disagree"
            raise RuntimeError(message)
        roles[identifier] = proof
    return roles


def _admit_recovery_role(row: dict[str, object], proof: dict[str, object]) -> None:
    """Bind a saved receipt to the exact freshly observed actor before any stop."""
    configuration = record(row.get("Config"))
    state = record(row.get("State"))
    host = record(row.get("HostConfig"))
    if (
        row.get("Id") != proof.get("container")
        or row.get("Name") != "/" + str(proof.get("name"))
        or row.get("Image") != proof.get("image")
        or record(configuration.get("Labels")).get("io.gow.parent-input.owner")
        != proof.get("owner")
        or any(host.get(key) != value for key, value in record(proof["docker"]).items())
        or (state.get("Running") is True and state.get("Pid") != proof.get("pid"))
        or type(state.get("Running")) is not bool
    ):
        failed_operation = "admit-parent-recovery-role"
        raise ParentOperationError(
            failed_operation, {"expected": proof, "observed": row}
        )


@dataclass
class _ParentFailures:
    """Keep the first failure distinct from later collection and cleanup errors."""

    operation: str
    original: Exception | None = None
    secondary: list[dict[str, object]] = field(default_factory=list)

    def record(self, error: Exception, *, operation: str) -> None:
        """Retain original exception identity and operation before later failures."""
        if self.original is None:
            self.original = error
            self.operation = operation
        else:
            self.secondary.append(failure_record(error, operation=operation))


def _remove_original_root(
    root: Path,
    identity: tuple[int, int],
    *,
    message: str,
    follow_symlinks: bool,
    deadline: float | None = None,
) -> None:
    """Recheck the original inode immediately before retiring its unused root."""
    observed = root.stat(follow_symlinks=follow_symlinks)
    if (observed.st_dev, observed.st_ino) != identity:
        raise RuntimeError(message)
    if deadline is not None:
        _recovery_remaining(deadline)
    shutil.rmtree(root)


def _cleanup_recovery_role(
    docker: list[str],
    identifier: str,
    *,
    proof: dict[str, object],
    deadline: float,
) -> None:
    """Stop and remove one freshly admitted exact saved actor, never a name match."""

    def query(arguments: list[str]) -> str:
        return command(
            docker=docker,
            arguments=arguments,
            timeout=_recovery_remaining(deadline),
        )

    def inspect(identifier: str) -> dict[str, object]:
        return _resource_inspection(
            _json_command(
                docker=docker,
                arguments=["inspect", identifier],
                timeout=_recovery_remaining(deadline),
            )
        )

    if not query(["ps", "-aq", "--filter", "id=" + identifier]).strip():
        return
    fresh = inspect(identifier)
    _admit_recovery_role(fresh, proof)
    state = record(fresh["State"])
    if state["Running"] is True:
        query(["stop", "--time", "2", identifier])
    if query(["ps", "-aq", "--filter", "id=" + identifier]).strip():
        fresh = inspect(identifier)
        _admit_recovery_role(fresh, proof)
        if record(fresh["State"])["Running"] is not False:
            message = "Parent recovery actor did not stop"
            raise RuntimeError(message)
        query(["rm", identifier])


def _admit_saved_users(
    users: list[dict[str, object]],
    *,
    root: Path,
    pin: dict[str, object],
    operation: object,
) -> dict[str, dict[str, object]]:
    """Require complete saved receipts before any recovery actor can be stopped."""
    if len(users) > 3 * int(str(pin["required_cases"])) + 1:
        message = "Parent saved-state role inventory exceeds selected cases"
        raise ValueError(message)
    if operation == "collect" and users:
        failed_operation = "collect-parent-root"
        raise ParentOperationError(
            failed_operation,
            {
                "root_pin": pin,
                "retained_remote_root": str(root),
                "observed": users,
                "cleanup_complete": False,
            },
        )
    roles = _recovery_roles(root, pin) if users else {}
    for row in users:
        proof = roles.get(str(row.get("Id", "")))
        if proof is None:
            failed_operation = "admit-parent-recovery-role"
            raise ParentOperationError(
                failed_operation,
                {
                    "root_pin": pin,
                    "retained_remote_root": str(root),
                    "observed": row,
                    "cleanup_complete": False,
                },
            )
        _admit_recovery_role(row, proof)
    return roles


def _collect_parent_evidence(
    root: Path,
    *,
    files: dict[str, str],
    failures: _ParentFailures,
    operation: str,
) -> None:
    """Keep available original files without hiding later collection failures."""
    try:
        files.update(collect_files(root / "evidence"))
    except (OSError, ValueError) as error:
        failures.record(error, operation=operation)


def _saved_recovery_timeout(request: dict[str, object]) -> float:
    """Honor a tighter explicit cleanup budget without changing ordinary limits."""
    recovery = request.get("timeout")
    if recovery is None:
        return 90
    if (
        request.get("operation") != "cleanup"
        or isinstance(recovery, bool)
        or not isinstance(recovery, (float, int))
        or not 0 < recovery < math.inf
    ):
        message = "Invalid parent saved-state recovery timeout"
        raise ValueError(message)
    return min(90, recovery)


def recover(request: dict[str, object]) -> dict[str, object]:
    """Collect or clean saved state without launching or granting input."""
    operation = request.get("operation")
    if operation not in ("collect", "cleanup"):
        message = "Parent recovery requires explicit collect or cleanup"
        raise ValueError(message)
    docker = [driver_docker()]
    deadline = time.monotonic() + _saved_recovery_timeout(request)

    with _retained_root(request) as (root, pin):
        users = _root_container_users(docker=docker, root=root, deadline=deadline)
        roles = _admit_saved_users(users, root=root, pin=pin, operation=operation)
        files: dict[str, str] = {}
        failures = _ParentFailures("parent-" + str(operation))
        _collect_parent_evidence(
            root=root,
            files=files,
            failures=failures,
            operation="parent-" + str(operation),
        )
        if operation == "cleanup":
            for row in sorted(
                users,
                key=lambda item: {
                    "consumer": 0,
                    "producer": 1,
                    "driver": 2,
                }[str(roles[str(item["Id"])]["role"])],
            ):
                try:
                    identifier = str(row["Id"])
                    _cleanup_recovery_role(
                        docker=docker,
                        identifier=identifier,
                        proof=roles[identifier],
                        deadline=deadline,
                    )
                except (
                    OSError,
                    ValueError,
                    RuntimeError,
                    subprocess.SubprocessError,
                ) as error:
                    failures.record(error, operation="cleanup-parent-role")
        remaining: list[dict[str, object]] | None = None
        try:
            remaining = _root_container_users(
                docker=docker, root=root, deadline=deadline
            )
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            failures.record(error, operation="observe-parent-root-nonuse")
        complete = remaining is not None and not remaining
        if complete:
            # Finalizers publish original bytes after consumer exit.
            _collect_parent_evidence(
                root=root,
                files=files,
                failures=failures,
                operation="collect-settled-parent-evidence",
            )
        if failures.original is not None or failures.secondary or not complete:
            raise ParentOperationError(
                "parent-" + str(operation),
                {
                    "root_pin": pin,
                    "retained_remote_root": str(root),
                    "files": files,
                    "cleanup_complete": False,
                    "secondary_failures": failures.secondary,
                    "original_failure": failure_record(
                        failures.original, operation="parent-" + str(operation)
                    )
                    if failures.original is not None
                    else None,
                    "observed": remaining,
                },
            ) from failures.original
        if operation == "cleanup":
            try:
                _remove_original_root(
                    root=root,
                    identity=(int(str(pin["device"])), int(str(pin["inode"]))),
                    message="Parent recovery root identity changed before removal",
                    follow_symlinks=False,
                    deadline=deadline if "timeout" in request else None,
                )
            except (OSError, RuntimeError) as error:
                failed_operation = "remove-retained-parent-root"
                raise ParentOperationError(
                    failed_operation,
                    {
                        "root_pin": pin,
                        "retained_remote_root": str(root),
                        "files": files,
                        "cleanup_complete": False,
                    },
                ) from error
        return {
            "operation": operation,
            "files": files,
            "root_pin": pin,
            "cleanup_complete": True,
            "runner": {
                "name": "gow-parent-pytest-" + str(pin["owner"]),
                "image": pin["image"],
                "build_id": pin["build_id"],
                "absent": True,
                "root_pin": pin,
            },
            "retained_remote_root": None if operation == "cleanup" else str(root),
        }


def _run_selection(
    request: dict[str, object],
    required: int,
) -> tuple[list[str], str, int | float]:
    """Validate the exact finite scenario selection before acquiring resources."""
    selected = strings(request.get("selected_cases", []))
    if (
        len(selected) != required
        or len(set(selected)) != required
        or any(
            re.fullmatch(r"test_parent_[a-z_]+\[(?:wayland|x11)\]", name) is None
            for name in selected
        )
    ):
        message = "Exact finite parent-input case selection required"
        raise ValueError(message)
    debug = request.get("debug")
    if debug not in ("0", "1"):
        message = "Parent integration debug requires literal 0 or 1"
        raise ValueError(message)
    duration = request.get("scenario_seconds", 600)
    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or not 0 < duration <= MAX_SCENARIO_SECONDS
    ):
        message = "Finite parent scenario duration exceeds its original ceiling"
        raise ValueError(message)
    return selected, str(debug), duration


def _retain_parent_driver(
    observed: ProcessResult | None,
    *,
    evidence: Path,
    failures: _ParentFailures,
) -> ProcessResult | None:
    """Retain original driver output, payload and settlement independently."""
    if observed is None and isinstance(failures.original, ParentOperationError):
        output = record(failures.original.facts.get("private_output", {}))
        observed = ProcessResult(
            stdout=base64.b64decode(str(output.get("stdout", ""))),
            stderr=base64.b64decode(str(output.get("stderr", ""))),
            facts={
                key: value
                for key, value in failures.original.facts.items()
                if key != "private_output"
            },
        )
    if observed is not None:
        # XML is an actual application payload. Driver exit or a successful SSH
        # envelope cannot substitute for receiving it.
        settlement = {
            **observed.facts,
            "payload_received": (evidence / "parent-input.xml").is_file()
            and not (evidence / "parent-input.xml").is_symlink(),
            "source_role": "owned-parent-driver",
        }
        observed = ProcessResult(
            stdout=observed.stdout,
            stderr=observed.stderr,
            facts=settlement,
        )
        for filename, payload in (
            ("pytest.stdout", observed.stdout),
            ("pytest.stderr", observed.stderr),
            (
                "parent-driver-settlement.json",
                json.dumps(settlement, sort_keys=True).encode() + b"\n",
            ),
        ):
            try:
                private_write(evidence / filename, payload)
            except (OSError, ValueError) as error:
                failures.record(error, operation="publish-parent-driver")
    return observed


def _prepare_parent_driver(
    request: dict[str, object],
    *,
    image: str,
    build_id: str,
) -> tuple[list[str], list[dict[str, str]], list[str]]:
    """Admit the exact daemon, image, source mounts and native prerequisites."""
    try:
        executable = driver_docker()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        failed_operation = "resolve-parent-docker"
        raise ParentOperationError(failed_operation, {}) from error
    docker = [executable]
    require_candidate(docker, image, build_id)
    development = admit_snapshot_mounts(
        host_root=Path(str(request.get("host_root", ""))),
        mode=request.get("execution_mode", "packaged"),
        identifier=request.get("development_snapshot"),
        mounts=request.get("development_mounts", []),
    )
    try:
        arguments = native_arguments(docker, request)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        failed_operation = "derive-parent-native-arguments"
        raise ParentOperationError(
            failed_operation,
            {
                "operands": {
                    key: request.get(key)
                    for key in ("render_node", "host_root", "wolf_container")
                },
            },
        ) from error
    return docker, development, arguments


def _create_parent_root(
    *,
    owner: str,
    image: str,
    build_id: str,
    required: int,
) -> tuple[Path, os.stat_result, dict[str, object]]:
    """Allocate the short private root and pin it before installing driver files."""
    root = Path(tempfile.mkdtemp(prefix="gp-", dir="/tmp"))
    identity = root.stat()
    root_pin = pin_parent_run_root(
        root=root,
        owner=owner,
        image=image,
        build_id=build_id,
        required=required,
    )
    return root, identity, root_pin


def run(request: dict[str, object]) -> dict[str, object]:
    """Execute the maintained suite in an exact-image networkless driver container."""
    owner, image, build_id, required = candidate_identity(request)
    selected, debug, duration = _run_selection(request, required)
    docker, development, arguments = _prepare_parent_driver(
        request,
        image=image,
        build_id=build_id,
    )
    executable = docker[0]
    root, identity, root_pin = _create_parent_root(
        owner=owner,
        image=image,
        build_id=build_id,
        required=required,
    )
    name = "gow-parent-pytest-" + owner
    evidence = root / "evidence"
    evidence.mkdir(mode=0o700)
    cleanup = False
    returncode = 125
    attempted = False
    failures = _ParentFailures("install-parent-driver")
    observed: ProcessResult | None = None
    absent = False
    try:
        install_files(root, record(request.get("files")))
        deadline = time.monotonic() + duration
        argv = [
            *docker,
            "run",
            *resource_arguments("driver"),
            "--rm",
            "--pull",
            "never",
            "--name",
            name,
            "--label",
            "io.gow.parent-input.owner=" + owner,
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            # Retain private UID1000 evidence before restoring root ownership.
            "--cap-add",
            "CHOWN",
            "--cap-add",
            "DAC_OVERRIDE",
            "--security-opt",
            "no-new-privileges",
            "--workdir",
            str(root),
            "--mount",
            f"type=bind,src={root},dst={root}",
            "--mount",
            "type=bind,src=/var/run/docker.sock,dst=/var/run/docker.sock",
            "--mount",
            "type=bind,src=/nix/store,dst=/nix/store,readonly",
            "-e",
            f"PYTHONPATH={root}/src:{root}/deps",
            "-e",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
            "-e",
            "GOW_PARENT_INPUT_SHORT_ROOT=" + str(root),
            "-e",
            "GOW_PARENT_INPUT_DEBUG=" + debug,
            "-e",
            "GOW_PARENT_INPUT_MODE=" + str(request.get("execution_mode", "packaged")),
            "-e",
            "GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT="
            + str(request.get("development_snapshot") or ""),
            "-e",
            "GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS=" + json.dumps(development),
            "-e",
            "DOCKER=" + executable,
            "-e",
            "GOW_AUTHORIZE_PARENT_INPUT=1",
            "-e",
            "GOW_PARENT_INPUT_IMAGE=" + image,
            "-e",
            "GOW_PARENT_INPUT_BUILD_ID=" + build_id,
            "-e",
            "GOW_PARENT_INPUT_RENDER_NODE=" + str(request["render_node"]),
            "-e",
            "GOW_PARENT_INPUT_NATIVE_ARGS=" + json.dumps(arguments),
            "--entrypoint",
            "/usr/bin/python3",
            image,
            "-m",
            "batocera_gow.host.parent_input_driver",
            "--docker",
            executable,
            "--name",
            name,
            "--image",
            image,
            "--proof",
            str(evidence / "driver-resources.json"),
            "--deadline",
            str(deadline),
            "--",
            "-m",
            "pytest",
            "-c",
            "/dev/null",
            "--rootdir=" + str(root),
            "-q",
            "-o",
            "markers=runtime: owned runtime regression",
            "--junitxml=" + str(evidence / "parent-input.xml"),
            "--basetemp=" + str(evidence / "cases"),
            *(
                "tests/integration/runtime/test_parent_input.py::" + case
                for case in selected
            ),
        ]
        failures.operation = "parent-driver"
        attempted = True
        observed = supervise(
            argv=argv,
            timeout=max(0.001, deadline - time.monotonic()),
            operation=failures.operation,
            stdout_limit=SAMPLE_BYTES,
        )
        code = observed.facts.get("returncode")
        returncode = code if isinstance(code, int) else 125
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        failures.record(error, operation=failures.operation)
    finally:
        # Storage and publication are not cleanup prerequisites. A failed launch
        # can still have created its exact owned Docker container.
        if attempted:
            try:
                absent = cleanup_driver(docker, name=name, image=image, owner=owner)
                cleanup = absent and children_absent(docker, evidence, required)
            except (
                OSError,
                ValueError,
                RuntimeError,
                subprocess.SubprocessError,
            ) as error:
                failures.record(error, operation="cleanup-parent-driver")
    observed = _retain_parent_driver(observed, evidence=evidence, failures=failures)
    files: dict[str, str] = {}
    try:
        files = collect_files(evidence)
    except (OSError, ValueError) as error:
        failures.record(error, operation="collect-parent-driver")
    if failures.original is not None or failures.secondary:
        raise ParentOperationError(
            failures.operation,
            {
                "original_failure": failure_record(
                    failures.original, operation=failures.operation
                )
                if failures.original is not None
                else None,
                "secondary_failures": failures.secondary,
                "files": files,
                "cleanup_complete": cleanup,
                "retained_remote_root": str(root),
                "root_pin": root_pin,
                "process_settlement": observed.facts if observed is not None else None,
                "private_output": _private_facts(observed)["private_output"]
                if observed is not None
                else {},
                "runner": {
                    "image": image,
                    "build_id": build_id,
                    "name": name,
                    "absent": absent,
                    "root_pin": root_pin,
                },
            },
        ) from failures.original
    result: dict[str, object] = {
        "exit_code": returncode,
        "files": files,
        "cleanup_complete": cleanup,
        "retained_remote_root": None if cleanup else str(root),
        "root_pin": root_pin,
        "runner": {
            "image": image,
            "build_id": build_id,
            "name": name,
            "absent": absent,
            "root_pin": root_pin,
        },
    }
    if cleanup:
        try:
            _remove_original_root(
                root=root,
                identity=(identity.st_dev, identity.st_ino),
                message="Owned parent-input root identity changed",
                follow_symlinks=True,
            )
        except (OSError, RuntimeError) as error:
            failed_operation = "remove-parent-root"
            raise ParentOperationError(
                failed_operation,
                {
                    **result,
                    "cleanup_complete": False,
                    "retained_remote_root": str(root),
                    "process_settlement": observed.facts
                    if observed is not None
                    else None,
                    "private_output": _private_facts(observed)["private_output"]
                    if observed is not None
                    else {},
                },
            ) from error
    return result


def _request_result() -> dict[str, object]:
    """Parse and dispatch one bounded request without persisting its payload."""
    payload = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
    if len(payload) > MAX_REQUEST_BYTES:
        message = "Parent-input request exceeds finite byte bound"
        raise ValueError(message)
    request = record(json.loads(payload))
    operation = request.get("operation", "run")
    if operation in ("collect", "cleanup"):
        result = recover(request)
    elif operation == "run":
        result = run(request)
    else:
        message = "Unsupported parent-input operation"
        raise ValueError(message)
    return result


def main() -> int:
    """Use the existing SSHTransport JSON envelope without persisting requests."""
    try:
        result = _request_result()
        json.dump({"ok": True, "result": result}, sys.stdout)
    except Exception as error:  # noqa: BLE001  # CLI preserves original private failures.
        private_failure = failure_record(error, operation="parent-input-request")
        if isinstance(error, ParentOperationError):
            for key in (
                "files",
                "cleanup_complete",
                "retained_remote_root",
                "runner",
                "private_output",
                "process_settlement",
                "root_pin",
            ):
                if key in error.facts:
                    private_failure[key] = error.facts[key]
        json.dump({"ok": False, "private_failure": private_failure}, sys.stdout)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
