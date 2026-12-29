"""Stdlib consuming-filesystem and memory admission."""

import os
import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError, record, text_number

MOUNTINFO_PREFIX_FIELDS = 6
MOUNTINFO_BACKEND_FIELDS = 3
STORAGE_RESERVE_BYTES = 4 * 1024**3
STORAGE_RESERVE_INODES = 4096


class StorageAdmissionError(NativeError):
    """Retain actual private capacity operands when admission refuses."""

    def __init__(self, message: str, facts: dict[str, object]) -> None:
        """Keep phase, consuming storage and expected/observed allowance."""
        super().__init__(message)
        self.facts: dict[str, object] = facts


def storage_observation(path: Path) -> dict[str, object]:
    """Inspect an existing consuming filesystem, refusing unknown quota policy.

    Bytes and inodes use the effective writer's available allowance. Filesystems
    with quota accounting that cannot be established here refuse, never inherit
    a different mount's allowance.
    """
    canonical = path.resolve(strict=True)
    descriptor = open_directory(canonical)
    try:
        info, space = os.fstat(descriptor), os.fstatvfs(descriptor)
        candidates: list[tuple[Path, list[str], list[str]]] = []
        for line in (
            Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
        ):
            left, separator, right = line.partition(" - ")
            fields, backend = left.split(), right.split()
            if (
                not separator
                or len(fields) < MOUNTINFO_PREFIX_FIELDS
                or len(backend) < MOUNTINFO_BACKEND_FIELDS
            ):
                message = "Consuming mount identity is unknown"
                raise NativeError(message)
            mount = Path(
                re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4])
            )
            if canonical.is_relative_to(mount):
                candidates.append((mount, fields, backend))
        if not candidates:
            message = "Consuming mount identity is unknown"
            raise NativeError(message)
        mount, fields, backend = max(candidates, key=lambda row: len(row[0].parts))
        options = set(fields[5].split(",")) | set(backend[2].split(","))
        if (
            "ro" in options
            or backend[0] not in ("ext4", "xfs", "tmpfs", "overlay")
            or any("quota" in option and option != "noquota" for option in options)
        ):
            message = "Consuming filesystem quota or write allowance is unknown"
            raise NativeError(message)
        # Overlay statvfs alone cannot establish upperdir quotas or storage identity.
        if backend[0] == "overlay":
            uppers = [
                option.removeprefix("upperdir=")
                for option in options
                if option.startswith("upperdir=")
            ]
            if len(uppers) != 1:
                message = "Consuming overlay backing is unknown"
                raise NativeError(message)
            return storage_observation(Path(uppers[0]))
        if space.f_favail <= 0 or space.f_frsize <= 0:
            message = "Consuming filesystem inode allowance is unknown"
            raise NativeError(message)
        return {
            "path": str(canonical),
            "device": info.st_dev,
            "mount_id": fields[0],
            "mount": str(mount),
            "filesystem": backend[0],
            "available_bytes": space.f_bavail * space.f_frsize,
            "available_inodes": space.f_favail,
            "allocation_unit": max(space.f_frsize, space.f_bsize),
            "quota": "not-enabled",
            "writer_uid": os.geteuid(),
            "writer_gid": os.getegid(),
        }
    finally:
        os.close(descriptor)


def _admit_memory(memory: int, memory_available: int | None, phase: str) -> int | None:
    """Admit the phase's tmpfs memory against the effective host/cgroup allowance."""
    allowance = (
        available_memory() if memory and memory_available is None else memory_available
    )
    if memory and (allowance is None or memory + STORAGE_RESERVE_BYTES > allowance):
        message = "Insufficient memory for bounded tmpfs allocation"
        raise StorageAdmissionError(
            message,
            {
                "operation": "storage-admission",
                "phase": phase,
                "reason": "memory-insufficient",
                "memory_bytes": memory,
                "available_memory": allowance,
                "reserve": STORAGE_RESERVE_BYTES,
            },
        )
    return allowance


def _storage_demands(
    observations: Mapping[str, object],
    allocations: object,
    phase: str,
) -> tuple[dict[int, tuple[int, int, dict[str, object]]], int]:
    """Group one phase's simultaneous allocations by observed filesystem."""
    memory = 0
    grouped: dict[int, tuple[int, int, dict[str, object]]] = {}
    for consumer, allocation in record(allocations).items():
        observed = record(observations.get(consumer))
        demand = record(allocation)
        memory += text_number(demand.get("memory_bytes", 0))
        units = demand.get("allocation_units", 0)
        unit = observed.get("allocation_unit")
        size, inodes = demand.get("bytes"), demand.get("inodes")
        device = observed.get("device")
        available, inode_allowance = (
            observed.get("available_bytes"),
            observed.get("available_inodes"),
        )
        if (
            type(device) is not int
            or type(size) is not int
            or size < 0
            or type(inodes) is not int
            or inodes < 0
            or type(available) is not int
            or available < 0
            or type(inode_allowance) is not int
            or inode_allowance <= 0
            or observed.get("quota") != "not-enabled"
            or type(units) is not int
            or units < 0
            or (units > 0 and (type(unit) is not int or unit <= 0))
        ):
            message = "Consuming storage allowance is unknown"
            raise StorageAdmissionError(
                message,
                {
                    "operation": "storage-admission",
                    "phase": phase,
                    "consumer": consumer,
                    "reason": "allowance-unknown",
                    "observed": observed,
                    "demand": demand,
                },
            )
        if units:
            size += units * text_number(unit)
        prior_size, prior_inodes, prior = grouped.get(device, (0, 0, observed))
        combined = dict(observed)
        combined["available_bytes"] = min(
            available, text_number(prior["available_bytes"])
        )
        combined["available_inodes"] = min(
            inode_allowance, text_number(prior["available_inodes"])
        )
        grouped[device] = (prior_size + size, prior_inodes + inodes, combined)
    return grouped, memory


def admit_storage(
    observations: Mapping[str, object],
    phases: Mapping[str, object],
    *,
    memory_available: int | None = None,
) -> dict[str, object]:
    """Admit each phase's grouped byte/inode peak, including tmpfs memory.

    Each phase maps an observed consumer name to bytes/inodes. Distinct phases
    do not coexist; allocations within a phase do. Existing reserves apply to
    each physical filesystem, not each path alias.
    """
    admitted: dict[str, object] = {}
    if memory_available is not None:
        text_number(memory_available)
    if not phases:
        message = "Storage phases are unavailable"
        raise NativeError(message)
    for phase, value in phases.items():
        if not record(value):
            message = "Storage phase has no declared allocations"
            raise NativeError(message)
        grouped, memory = _storage_demands(
            observations=observations,
            allocations=value,
            phase=phase,
        )
        for size, inodes, observed in grouped.values():
            byte_reserve = (
                0 if observed.get("filesystem") == "tmpfs" else STORAGE_RESERVE_BYTES
            )
            inode_reserve = (
                0 if observed.get("filesystem") == "tmpfs" else STORAGE_RESERVE_INODES
            )
            if size + byte_reserve > text_number(
                observed["available_bytes"]
            ) or inodes + inode_reserve > text_number(observed["available_inodes"]):
                message = "Insufficient consuming filesystem bytes or inodes"
                raise StorageAdmissionError(
                    message,
                    {
                        "operation": "storage-admission",
                        "phase": phase,
                        "observed": observed,
                        "bytes": size,
                        "inodes": inodes,
                        "byte_reserve": byte_reserve,
                        "inode_reserve": inode_reserve,
                        "reason": "bytes-insufficient"
                        if size + byte_reserve
                        > text_number(observed["available_bytes"])
                        else "inodes-insufficient",
                    },
                )
            if observed.get("filesystem") == "tmpfs":
                memory += size
        allowance = _admit_memory(
            memory=memory, memory_available=memory_available, phase=phase
        )
        admitted[phase] = {
            "filesystems": len(grouped),
            "tmpfs_bytes": memory,
            "available_memory": allowance,
        }
    return admitted


def available_memory(*, process: Path = Path("/proc/self")) -> int:
    """Return host memory constrained by every enclosing cgroup-v2 allowance."""
    values = [
        int(line.split()[1]) * 1024
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines()
        if line.startswith("MemAvailable:")
    ]
    if len(values) != 1:
        message = "Available tmpfs memory is unknown"
        raise NativeError(message)
    groups = (process / "cgroup").read_text(encoding="ascii").splitlines()
    unified = [line.removeprefix("0::") for line in groups if line.startswith("0::")]
    if len(unified) != 1 or ".." in Path(unified[0]).parts:
        message = "Available cgroup memory is unknown"
        raise NativeError(message)
    root = Path("/sys/fs/cgroup")
    current = root / unified[0].lstrip("/")
    while True:
        try:
            maximum = (current / "memory.max").read_text(encoding="ascii").strip()
        except FileNotFoundError:
            if current != root:
                raise
            # The real cgroup-v2 root has no configurable memory.max.
            break
        if maximum != "max":
            used = int((current / "memory.current").read_text(encoding="ascii"))
            values.append(max(0, int(maximum) - used))
        if current == root:
            break
        if not current.is_relative_to(root):
            message = "Available cgroup memory is unknown"
            raise NativeError(message)
        current = current.parent
    return min(values)
