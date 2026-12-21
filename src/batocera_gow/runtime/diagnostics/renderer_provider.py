"""Read-only host acquisition for the original DuckStation game actor.

Callers supply an already authenticated owned container init and its inspected
injected mounts. This module grants no privilege, discovers no global named
actor and launches no application. Every file/object observation is metadata.
"""

import json
import os
import re
import select
import stat
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

from .renderer_provider_contract import (
    PROVIDER_CONTRACT_VERSION,
    ProviderError,
    integer,
    provider_failure,
    record,
    rows,
    validate_actor_receipt,
    validate_sample,
)

_MAX_PROC_BYTES = 1024 * 1024
_MAX_OBJECTS = 512
_MAX_FDS = 4096
_MAX_SOURCE_ENTRIES = 16384
_MAX_LINKS = 40
_STAT_START = 19
_MAP_FIELDS = 6
_PRIVATE_MODE = 0o600
_RECEIPT_BYTES = 65536
_LIMITS = [
    "non-atomic",
    "loaded-objects-not-exclusive-execution",
    "transients-not-excluded",
]
_CANDIDATE = re.compile(
    r"(?:lib(?:EGL|GL|OpenGL|GLES|GLX|vulkan|nvidia|gbm)|/(?:dri|gbm)/|/qt[56]/plugins/platforms/)"
)


def _read(path: Path, maximum: int = _MAX_PROC_BYTES) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        message = "Provider observation exceeds its finite byte bound"
        raise ProviderError(message)
    return data


def _pair(info: os.stat_result) -> list[int]:
    return [info.st_dev, info.st_ino]


def clock_record() -> dict[str, object]:
    """Name the kernel monotonic clock and actual boot/time namespace."""
    return {
        "name": "CLOCK_MONOTONIC",
        "boot_id": _read(Path("/proc/sys/kernel/random/boot_id"), 128)
        .decode("ascii")
        .strip(),
        "time_namespace": _pair(Path("/proc/self/ns/time").stat()),
    }


def _process(pid: int) -> dict[str, object]:
    root = Path(f"/proc/{pid}")
    raw = _read(root / "stat", 8192)
    fields = raw[raw.rindex(b")") + 2 :].split()
    if len(fields) <= _STAT_START or fields[0] in (b"Z", b"X", b"x"):
        message = "Original provider actor is not live"
        raise ProcessLookupError(message)
    return {
        "pid": pid,
        "parent": int(fields[1]),
        "start": int(fields[_STAT_START]),
        "pid_namespace": _pair((root / "ns/pid").stat()),
        "mount_namespace": _pair((root / "ns/mnt").stat()),
        "executable": _pair((root / "exe").stat()),
    }


def _argv(pid: int) -> list[str]:
    raw = _read(Path(f"/proc/{pid}/cmdline"), 65536)
    if not raw.endswith(b"\0"):
        message = "Provider process arguments are incomplete"
        raise ProviderError(message)
    return [os.fsdecode(item) for item in raw[:-1].split(b"\0")]


def actor_receipt(  # noqa: PLR0913 - keep independently pinned actor, creator, media, renderer and release operands explicit.
    *,
    pid: int,
    launcher: int,
    media: str,
    media_identity: str,
    renderer: str,
    legacy: bool,
) -> dict[str, object]:
    """Capture the early game pin before metadata helpers or rendering work.

    The caller retains its original pidfd. Native44 additionally reads the
    existing stock-dispatched root gameStart receipt. Legacy43 uses actual
    configgen invocation and its direct stock ELF child, not a native receipt.
    """
    actor = _process(pid)
    creator = _process(launcher)
    game_start: object = None
    if not legacy:
        game_start = json.loads(
            _read(Path("/run/gow-full-x86-native/stock-game-stop.json"), 65536)
        )
    value: dict[str, object] = {
        "schema": PROVIDER_CONTRACT_VERSION,
        "actor": actor,
        "launcher": creator,
        "argv": _argv(pid),
        "launcher_argv": _argv(launcher),
        "media": media,
        "media_identity": media_identity,
        "renderer": renderer,
        "clock": clock_record(),
        "observed_ns": time.monotonic_ns(),
        "launch_route": "stock-configgen" if legacy else "stock-batocera-launch",
        "game_start": game_start,
    }
    if actor != _process(pid) or creator != _process(launcher):
        message = "Provider game ancestry changed during acquisition"
        raise ProviderError(message)
    return validate_actor_receipt(value)


def namespace_path(root: Path, path: str) -> Path:
    """Resolve aliases component by component inside an actor's root.

    Absolute links restart at that root, never the host root. Broken optional
    aliases remain caller-visible ENOENT; missing mapped objects remain errors.
    """
    if not path.startswith("/"):
        message = "Provider namespace path is not absolute"
        raise ProviderError(message)
    pending = list(PurePosixPath(path).parts[1:])
    parts: list[str] = []
    links = 0
    while pending:
        part = pending.pop(0)
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        candidate = root.joinpath(*parts, part)
        info = candidate.lstat()
        if stat.S_ISLNK(info.st_mode):
            links += 1
            if links > _MAX_LINKS:
                message = "Provider namespace alias loop"
                raise ProviderError(message)
            target = str(candidate.readlink())
            if target.startswith("/"):
                parts.clear()
            pending = [
                *PurePosixPath(target).parts[(1 if target.startswith("/") else 0) :],
                *pending,
            ]
        else:
            parts.append(part)
    return root.joinpath(*parts)


@dataclass(frozen=True)
class SourceView:
    """Actual Docker-inspected injected source and actor namespace destination."""

    source: Path
    destination: str


@dataclass(frozen=True)
class Mount:
    """Kernel mount provenance, not a source inferred from a library filename."""

    id: int
    root: str
    point: str
    filesystem: str
    source: str

    def record(self) -> dict[str, object]:
        """Return private complete mount operands."""
        return {
            "id": self.id,
            "root": self.root,
            "point": self.point,
            "filesystem": self.filesystem,
            "source": self.source,
        }


def _unescape(value: str) -> str:
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)


def _mounts(pid: int) -> list[Mount]:
    result: list[Mount] = []
    for line in _read(Path(f"/proc/{pid}/mountinfo")).decode("utf-8").splitlines():
        left, right = line.split(" - ", 1)
        fields, backend = left.split(), right.split()
        result.append(
            Mount(
                id=int(fields[0]),
                root=_unescape(fields[3]),
                point=_unescape(fields[4]),
                filesystem=backend[0],
                source=_unescape(backend[1]),
            )
        )
    return result


def _mount_for(path: str, mounts: Sequence[Mount]) -> Mount:
    candidates = [
        mount for mount in mounts if PurePosixPath(path).is_relative_to(mount.point)
    ]
    if not candidates:
        message = "Mapped provider has no kernel mount provenance"
        raise ProviderError(message)
    return max(candidates, key=lambda mount: len(mount.point))


def _walk_error(error: OSError) -> None:
    raise error


def _source_index(
    views: Sequence[SourceView], root: Path
) -> tuple[dict[tuple[int, int], dict[str, object]], list[dict[str, object]]]:
    index: dict[tuple[int, int], dict[str, object]] = {}
    aliases: list[dict[str, object]] = []
    entries = 0
    for view in views:
        source_info = view.source.stat()
        if not stat.S_ISDIR(source_info.st_mode) or not view.destination.startswith(
            "/"
        ):
            message = "Injected provider source view is unavailable"
            raise ProviderError(message)
        for directory, subdirectories, files in os.walk(
            view.source, followlinks=False, onerror=_walk_error
        ):
            entries += len(subdirectories) + len(files)
            if entries > _MAX_SOURCE_ENTRIES:
                message = "Injected provider index exceeds its finite bound"
                raise ProviderError(message)
            for name in [*subdirectories, *files]:
                source = Path(directory) / name
                info = source.lstat()
                relative = source.relative_to(view.source)
                target = str(PurePosixPath(view.destination) / relative.as_posix())
                if stat.S_ISREG(info.st_mode):
                    key = info.st_dev, info.st_ino
                    index[key] = {
                        "kind": "injected",
                        "identity": list(key),
                        "path": str(source),
                        "destination": target,
                        "root_identity": _pair(source_info),
                    }
                elif stat.S_ISLNK(info.st_mode):
                    alias: dict[str, object] = {
                        "path": target,
                        "target": str(source.readlink()),
                    }
                    try:
                        alias["resolved_identity"] = _pair(
                            namespace_path(root, target).stat()
                        )
                    except (OSError, ProviderError) as error:
                        alias["status"] = "unresolved-optional-alias"
                        alias["failure"] = provider_failure(
                            "resolve-optional-source-alias", error
                        )
                    aliases.append(alias)
    return index, aliases


def _gpu(device: int) -> dict[str, object] | None:
    major, minor = os.major(device), os.minor(device)
    node = Path(f"/sys/dev/char/{major}:{minor}")
    if not node.exists():
        return None
    subsystem = (node / "subsystem").resolve(strict=True).name
    if subsystem != "drm":
        return None
    uevent = dict(
        line.split("=", 1)
        for line in _read(node / "uevent", 4096).decode("ascii").splitlines()
        if "=" in line
    )
    if not uevent.get("DEVNAME", "").startswith("dri/renderD"):
        return None
    if uevent.get("MAJOR") != str(major) or uevent.get("MINOR") != str(minor):
        message = "Actor render FD differs from host sysfs dev_t"
        raise ProviderError(message)
    pci = (node / "device").resolve(strict=True)
    facts: dict[str, object] = {
        "major": major,
        "minor": minor,
        "subsystem": subsystem,
        "device_path": str(pci),
        "pci_slot": pci.name,
        "driver": (pci / "driver").resolve(strict=True).name,
    }
    for attribute in (
        "vendor",
        "device",
        "subsystem_vendor",
        "subsystem_device",
        "class",
    ):
        facts[attribute] = _read(pci / attribute, 4096).decode("ascii").strip()
    kernel: dict[str, object] = {"release": os.uname().release}
    if facts["driver"] == "nvidia":
        kernel["driver_version"] = _read(
            Path("/proc/driver/nvidia/version"), 8192
        ).decode("utf-8")
        kernel["firmware"] = _read(
            Path("/proc/driver/nvidia/gpus") / pci.name / "information", 8192
        ).decode("utf-8")
    return {"major": major, "minor": minor, "sysfs": facts, "kernel": kernel}


def provider_prerequisites(
    *,
    render_node: Path,
    sources: Sequence[SourceView],
) -> dict[str, object]:
    """Observe required host GPU, source and map_files access before actions."""
    info = render_node.stat()
    if not stat.S_ISCHR(info.st_mode):
        message = "Provider render prerequisite is not a character device"
        raise ProviderError(message)
    device = _gpu(info.st_rdev)
    if device is None:
        message = "Provider render prerequisite is not a host DRM render node"
        raise ProviderError(message)
    mapped = next(Path("/proc/self/map_files").iterdir())
    if not stat.S_ISREG(mapped.stat().st_mode):
        message = "Provider mapped backing access is unavailable"
        raise ProviderError(message)
    source_records: list[dict[str, object]] = []
    for view in sources:
        source_info = view.source.stat()
        if not stat.S_ISDIR(source_info.st_mode):
            message = "Provider selected source is not a directory"
            raise ProviderError(message)
        with os.scandir(view.source) as entries:
            next(entries, None)
        source_records.append(
            {
                "source": str(view.source),
                "destination": view.destination,
                "identity": _pair(source_info),
            }
        )
    if not source_records:
        message = "Provider selected injected source is unavailable"
        raise ProviderError(message)
    return {"device": device, "sources": source_records, "clock": clock_record()}


class _MapRangeWithdrawnError(ProviderError):
    """The exact range disappeared between two procfs observations."""


def _map_file(backing: Path, maps: Path) -> tuple[os.stat_result, str]:
    try:
        return backing.stat(), str(backing.readlink())
    except FileNotFoundError as error:
        # An unchanged address range does not establish a benign race.
        if any(
            line.partition(" ")[0] == backing.name
            for line in _read(maps).decode("utf-8").splitlines()
        ):
            raise
        message = "Provider map_files range withdrew during acquisition"
        raise _MapRangeWithdrawnError(message) from error


def _mapped_objects(  # noqa: C901 - keep maps/map_files/root/source joins in one bounded acquisition.
    *,
    pid: int,
    root: Path,
    source_index: Mapping[tuple[int, int], dict[str, object]],
    views: Sequence[SourceView],
    mounts: Sequence[Mount],
) -> list[dict[str, object]]:
    mapped: dict[tuple[int, int], dict[str, object]] = {}
    maps = Path(f"/proc/{pid}/maps")
    for line in _read(maps).decode("utf-8").splitlines():
        fields = line.split(maxsplit=5)
        if (
            len(fields) != _MAP_FIELDS
            or not fields[5].startswith("/")
            or not _CANDIDATE.search(fields[5])
        ):
            continue
        major, minor = (int(part, 16) for part in fields[3].split(":"))
        key = os.makedev(major, minor), int(fields[4])
        if key in mapped:
            continue
        if len(mapped) >= _MAX_OBJECTS:
            message = "Provider mapped-object count exceeds acquisition bound"
            raise ProviderError(message)
        path = fields[5]
        backing = Path(f"/proc/{pid}/map_files") / fields[0]
        mapped_info, target = _map_file(backing, maps)
        resolved = namespace_path(root, path)
        root_info = resolved.stat()
        if (
            not stat.S_ISREG(mapped_info.st_mode)
            or not stat.S_ISREG(root_info.st_mode)
            or key != (mapped_info.st_dev, mapped_info.st_ino)
            or key != (root_info.st_dev, root_info.st_ino)
        ):
            message = "Mapped provider backing/root/source identity changed"
            raise ProviderError(message)
        source = source_index.get(key)
        mount = _mount_for(path, mounts)
        if source is None:
            if any(
                PurePosixPath(path).is_relative_to(view.destination) for view in views
            ):
                message = "Mapped injected provider has no selected source identity"
                raise ProviderError(message)
            source = {"kind": "image", "identity": list(key), "path": path}
        else:
            if _pair(Path(str(source["path"])).stat()) != list(key):
                message = "Selected injected source changed after indexing"
                raise ProviderError(message)
            destination = str(source["destination"])
            source_mount = _mount_for(destination, mounts)
            if source_mount.id != mount.id:
                message = "Mapped injected object belongs to another source mount"
                raise ProviderError(message)
            if _pair(namespace_path(root, destination).stat()) != list(key):
                message = "Actor injected-source namespace backing differs"
                raise ProviderError(message)
        mapped[key] = {
            "path": path,
            "map_files_target": target,
            "maps_identity": list(key),
            "map_files_identity": _pair(mapped_info),
            "actor_root_identity": _pair(root_info),
            "mount": mount.record(),
            "source": source,
        }
    return list(mapped.values())


def mapped_objects(
    *, pid: int, pidfd: int, start: int, sources: Sequence[SourceView]
) -> list[dict[str, object]]:
    """Join real mapped objects for a caller-owned process lifetime.

    This lower-level observation establishes object metadata only. It cannot
    qualify a DuckStation actor, active renderer, GPU or lifecycle by itself.
    """
    before = _process(pid)
    fdinfo = _read(Path(f"/proc/self/fdinfo/{pidfd}"), 4096).decode("ascii")
    pid_line = next(
        (line.split()[1] for line in fdinfo.splitlines() if line.startswith("Pid:")),
        None,
    )
    if (
        pid_line != str(pid)
        or before["start"] != start
        or select.select([pidfd], [], [], 0)[0]
    ):
        message = "Mapped-object observer lost its original owned lifetime"
        raise ProviderError(message)
    root = Path(f"/proc/{pid}/root")
    index, _aliases = _source_index(sources, root)
    result = _mapped_objects(
        pid=pid, root=root, source_index=index, views=sources, mounts=_mounts(pid)
    )
    if _process(pid) != before or select.select([pidfd], [], [], 0)[0]:
        message = "Mapped-object actor changed during acquisition"
        raise ProviderError(message)
    return result


class ProviderCollector:
    """Borrow an authenticated owned init pidfd and pin one original game lifetime."""

    def __init__(
        self,
        *,
        init_pid: int,
        init_start: int,
        receipt: Mapping[str, object],
        sources: Sequence[SourceView],
    ) -> None:
        """Admit the original namespace, actual stock game argv and source mounts."""
        self.receipt: dict[str, object] = validate_actor_receipt(dict(receipt))
        self.init: dict[str, object] = _process(init_pid)
        if (
            self.init["start"] != init_start
            or self.init["pid_namespace"] != record(receipt["actor"])["pid_namespace"]
        ):
            message = "Provider actor is outside the owned container lifetime"
            raise ProviderError(message)
        if clock_record() != receipt["clock"]:
            message = "Provider host and actor clock domains differ"
            raise ProviderError(message)
        self.init_fd: int = os.pidfd_open(init_pid)
        self.fd: int = -1
        self.views: tuple[SourceView, ...] = tuple(sources)
        try:
            self.pid: int = self._find_actor()
            self.fd = os.pidfd_open(self.pid)
            self.host_actor: dict[str, object] = _process(self.pid)
            self._check()
            self.root: Path = Path(f"/proc/{self.pid}/root")
            self.mounts: list[Mount] = _mounts(self.pid)
            self.sources: dict[tuple[int, int], dict[str, object]]
            self.aliases: list[dict[str, object]]
            self.sources, self.aliases = _source_index(sources, self.root)
            if not self.sources:
                message = (
                    "Selected injected provider source contains no regular objects"
                )
                raise ProviderError(message)  # noqa: TRY301 - close the original pidfds on failed source admission.
            self._check()
        except BaseException:
            self.close()
            raise

    def _find_actor(self) -> int:
        expected = record(self.receipt["actor"])
        candidates: list[int] = []
        for path in Path("/proc").iterdir():
            if not path.name.isdecimal():
                continue
            try:
                if _pair((path / "ns/pid").stat()) != expected["pid_namespace"]:
                    continue
                status = _read(path / "status", 16384).decode("ascii")
                ns = next(
                    (
                        line.split()[1:]
                        for line in status.splitlines()
                        if line.startswith("NSpid:")
                    ),
                    [],
                )
                if ns and int(ns[-1]) == expected["pid"]:
                    candidates.append(int(path.name))
            except (FileNotFoundError, ProcessLookupError):
                continue
        if len(candidates) != 1:
            message = "Original owned provider actor is absent or ambiguous"
            raise ProviderError(message)
        return candidates[0]

    def _check(self) -> None:
        if select.select([self.init_fd, self.fd], [], [], 0)[0]:
            message = "Original provider actor or owned init exited"
            raise ProcessLookupError(message)
        current = _process(self.pid)
        expected = record(self.receipt["actor"])
        if (
            any(
                current[key] != expected[key]
                for key in ("start", "executable", "pid_namespace", "mount_namespace")
            )
            or _argv(self.pid) != self.receipt["argv"]
        ):
            message = "Original provider actor changed"
            raise ProviderError(message)
        creator = _process(integer(current["parent"], minimum=1))
        expected_creator = record(self.receipt["launcher"])
        if (
            any(
                creator[key] != expected_creator[key]
                for key in ("start", "executable", "pid_namespace", "mount_namespace")
            )
            or _argv(integer(current["parent"], minimum=1))
            != self.receipt["launcher_argv"]
        ):
            message = "Original provider stock launcher ancestry changed"
            raise ProviderError(message)
        if (
            _pair(
                namespace_path(
                    Path(f"/proc/{self.pid}/root"), "/usr/bin/duckstation-qt"
                ).stat()
            )
            != expected["executable"]
        ):
            message = "Original provider actor is not the image stock executable"
            raise ProviderError(message)
        if _process(integer(self.init["pid"], minimum=1)) != self.init:
            message = "Original provider owned init changed"
            raise ProviderError(message)

    def sample(self) -> dict[str, object]:
        """Take one complete live sample; partial acquisition never counts."""
        started = time.monotonic_ns()
        self._check()
        try:
            mapped = _mapped_objects(
                pid=self.pid,
                root=self.root,
                source_index=self.sources,
                views=self.views,
                mounts=self.mounts,
            )
        except _MapRangeWithdrawnError:
            # A vanished range alone cannot distinguish mmap churn from exit.
            self._check()
            raise
        devices: dict[int, dict[str, object]] = {}
        descriptors = list(Path(f"/proc/{self.pid}/fd").iterdir())
        if len(descriptors) > _MAX_FDS:
            message = "Actor descriptor list exceeds acquisition bound"
            raise ProviderError(message)
        for descriptor in descriptors:
            try:
                info = descriptor.stat()
            except FileNotFoundError:
                continue
            if not stat.S_ISCHR(info.st_mode):
                continue
            device = devices.get(info.st_rdev)
            if device is None:
                device = _gpu(info.st_rdev)
                if device is None:
                    continue
                device["fds"] = []
                devices[info.st_rdev] = device
            fds = device["fds"]
            if not isinstance(fds, list):
                message = "Provider device descriptor record changed"
                raise ProviderError(message)
            fds.append(int(descriptor.name))
            if descriptor.stat().st_rdev != info.st_rdev:
                message = "Actor render FD changed during acquisition"
                raise ProviderError(message)
        self._check()
        return {
            "actor": self.receipt["actor"],
            "host_actor": self.host_actor,
            "clock": self.receipt["clock"],
            "started_ns": started,
            "ended_ns": time.monotonic_ns(),
            "live": True,
            "objects": mapped,
            "devices": list(devices.values()),
        }

    def close(self) -> None:
        """Close only observer pidfds, never signal or hold the observed actors."""
        for name in ("fd", "init_fd"):
            descriptor = getattr(self, name, -1)
            if descriptor >= 0:
                os.close(descriptor)
                setattr(self, name, -1)


def _publication(path: Path) -> tuple[list[int], dict[str, object]] | None:
    try:
        descriptor = os.open(
            path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        )
    except FileNotFoundError:
        return None
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != _PRIVATE_MODE
        ):
            message = "Unsafe provider boundary publication"
            raise ProviderError(message)
        data = os.read(descriptor, 65537)
        if len(data) > _RECEIPT_BYTES or _pair(path.lstat()) != _pair(before):
            message = "Provider boundary publication changed or exceeds bound"
            raise ProviderError(message)
        return _pair(before), record(json.loads(data))
    finally:
        os.close(descriptor)


class _BracketSampler(Protocol):
    """Supply the pinned actor receipt, source aliases and successive samples."""

    @property
    def receipt(self) -> dict[str, object]: ...

    @property
    def aliases(self) -> list[dict[str, object]]: ...

    def sample(self) -> dict[str, object]: ...


def collect_bracket(  # noqa: C901 - keep complete samples, publication and timeout checks together.
    *, collector: _BracketSampler, boundary: Path, deadline: float
) -> dict[str, object]:
    """Passively retain the last prepublication and first postpublication sample.

    The absolute host deadline is borrowed from the existing scenario. No input,
    acknowledgement, clock reset, grace interval or actor-lifetime hold exists.
    """
    proof: dict[str, object] = {
        "schema": PROVIDER_CONTRACT_VERSION,
        "status": "failed",
        "coverage": "missed",
        "receipt": collector.receipt,
        "limits": _LIMITS,
        "aliases": collector.aliases,
    }
    try:
        while time.monotonic() < deadline:
            before = _publication(boundary)
            try:
                sample = collector.sample()
            except _MapRangeWithdrawnError as error:
                proof["last_withdrawn_range"] = provider_failure(
                    "acquire-provider-sample", error
                )
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    time.sleep(min(0.025, remaining))
                continue
            after = _publication(boundary)
            if time.monotonic() >= deadline:
                proof["last_incomplete_sample"] = sample
                message = "Provider sample exceeded the original scenario deadline"
                raise TimeoutError(message)
            objects = rows(sample["objects"])
            if not sample["devices"] or not any(
                record(record(item)["source"])["kind"] == "injected" for item in objects
            ):
                proof["last_incomplete_sample"] = sample
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    time.sleep(min(0.025, remaining))
                continue
            validate_sample(sample, collector.receipt)
            sample["publication_before"] = before[0] if before else None
            sample["publication_after"] = after[0] if after else None
            if before is None and after is None:
                proof["before"] = sample
            elif before is not None and after is not None and before == after:
                proof["after"] = sample
                proof["boundary_identity"], proof["boundary"] = after
                if "before" not in proof:
                    message = "Provider observer missed the live prepublication sample"
                    raise ProviderError(message)  # noqa: TRY301 - retain failed prepublication operands in the partial proof.
                proof.update(status="complete", coverage="observed")
                return proof
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(0.025, remaining))
        message = "Required provider bracket missed the original scenario deadline"
        raise TimeoutError(message)
    except (OSError, ProviderError, ValueError) as error:
        proof["coverage"] = (
            "unavailable" if not isinstance(error, ProcessLookupError) else "missed"
        )
        proof["failure"] = provider_failure("acquire-provider-bracket", error)
        return proof
