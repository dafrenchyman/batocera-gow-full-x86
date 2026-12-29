"""Exact parent container and effective-kernel resource admission."""

import re
import select
import time
from pathlib import Path
from typing import IO

from batocera_gow.host.qualification.parent.contracts import (
    record,
)
from batocera_gow.host.qualification.parent.process import (
    command,
    json_command,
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


def resource_inspection(rows: object) -> dict[str, object]:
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
        return resource_inspection(
            json_command(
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
