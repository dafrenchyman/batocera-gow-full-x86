"""Read-only local-use discovery before retiring owned output payloads.

This is a visibility check, not an ownership or deletion API. A successful scan is
only a snapshot: callers still own serialization with their build lifecycle.
"""

import errno
import json
import math
import os
import re
import stat
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

_PROTOCOL_VERSION = 1
_RETENTION_PROTOCOL_VERSION = 2
_COMMAND_TIMEOUT = 15.0
_MAX_TIMEOUT = 60.0
_MOUNTINFO_MIN_FIELDS = 6
_MOUNTINFO_TAIL_FIELDS = 3
_MAPPING_HEADER_FIELDS = 5
_INSPECT_BATCH = 128
_RETENTION_BUNDLE_SIZE = 4
_MAX_RETENTION_DESCRIPTORS = 12
_MAX_RETENTION_RECORD_BYTES = 1024 * 1024
_MAX_FDINFO_BYTES = 4096
_FDINFO_LOCK_FIELDS = 9
_PROC_LOCK_FIELDS = 6
_PROC_START_FIELD = 19
_MAX_VISIBILITY_EVENTS = 64
_MAX_HELPER_REQUEST_BYTES = 64 * 1024
_OCTAL_ESCAPE = re.compile(r"\\([0-7]{3})")
_CONTAINER_ID = re.compile(r"[0-9a-f]{12,64}")
_REASON = re.compile(
    r"(?:process [0-9]+ (?:open file|cwd|exe|root|mapping|argument)"
    r"|mount namespace [0-9]+|loop device loop[0-9]+)"
)
_LOCAL_VISIBILITY_OPERATIONS = frozenset(
    {
        "reference path visibility",
        "invalid mount visibility",
        "restricted process inventory",
        "process link visibility",
        "process argument visibility",
        "process descriptor visibility",
        "process mapping visibility",
        "process state visibility",
        "invalid process mapping visibility",
        "mount namespace visibility",
        "mount visibility",
        "thread inventory visibility",
        "loop device inventory visibility",
        "loop backing visibility",
        "host mount visibility",
        "empty host mount visibility",
        "process inventory visibility",
        "empty process inventory",
        "invalid visibility request",
        "retention descriptor visibility",
        "reference inode visibility",
        "shared process visibility",
        "process identity changed",
    }
)

type _Mount = tuple[str, str, str, list[str]]


class ReferenceVisibilityError(Exception):
    """Separate a shareable operation from bounded private syscall facts."""

    def __init__(self, operation: str, *, permission_denied: bool = False) -> None:
        """Identify the failed observation without publishing syscall operands."""
        super().__init__(operation)
        self.operation = operation
        self.permission_denied = permission_denied
        self.path: Path | None = None
        self.process: Path | None = None
        self.original_identity: tuple[int, int, int] | None = None

    def private_facts(self) -> dict[str, object]:
        """Retain bounded obtained syscall facts, never a guessed failing actor."""
        cause = self.__cause__
        facts: dict[str, object] = {"operation": self.operation}
        if self.path is not None:
            facts["path"] = str(self.path)[:4096]
        if self.process is not None:
            facts["process"] = str(self.process)[:4096]
            facts["original_identity"] = (
                list(self.original_identity)
                if self.original_identity is not None
                else None
            )
        if isinstance(cause, OSError):
            facts.update(
                error_class=type(cause).__name__,
                errno=cause.errno,
                filename=os.fsdecode(cause.filename)[:4096]
                if cause.filename is not None
                else None,
                strerror=cause.strerror[:1024] if cause.strerror is not None else None,
            )
        return facts


def _visibility(
    operation: str, error: OSError, *, path: Path | None = None
) -> ReferenceVisibilityError:
    if error.errno is not None:
        operation = f"{operation} (errno {error.errno})"
    result = ReferenceVisibilityError(
        operation, permission_denied=error.errno in {errno.EACCES, errno.EPERM}
    )
    result.path = path
    return result


def _safe_visibility_operation(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    base, separator, number = raw.partition(" (errno ")
    if base not in _LOCAL_VISIBILITY_OPERATIONS:
        return None
    if separator and (
        not number.endswith(")") or not number.removesuffix(")").isdecimal()
    ):
        return None
    return raw


def _decode_path(value: str) -> str:
    return _OCTAL_ESCAPE.sub(lambda match: chr(int(match[1], 8)), value)


def _related(first: Path, second: Path) -> bool:
    return first.is_relative_to(second) or second.is_relative_to(first)


def _fd_pin(pid: int, descriptor: int) -> dict[str, object]:
    """Pin one actual directory/owner-lock handle and its creator lifetime."""
    process = Path("/proc") / str(pid)
    raw = (process / "stat").read_text(encoding="ascii")
    start = int(raw[raw.rfind(")") + 2 :].split()[19])
    namespace = (process / "ns/pid").stat()
    path = process / "fd" / str(descriptor)
    metadata = path.stat()
    owner_uid = process.stat().st_uid
    reference = str(path.readlink())
    if (
        metadata.st_uid != owner_uid
        or metadata.st_mode & 0o077
        or not (
            stat.S_ISDIR(metadata.st_mode)
            or (
                stat.S_ISREG(metadata.st_mode)
                and Path(reference).name in (".quota-lock", ".foreground-owner")
                and metadata.st_nlink == 1
            )
        )
    ):
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    return {
        "pid": pid,
        "descriptor": descriptor,
        "start_ticks": start,
        "uid": owner_uid,
        "boot_id": Path("/proc/sys/kernel/random/boot_id")
        .read_text(encoding="ascii")
        .strip(),
        "pid_namespace": [namespace.st_dev, namespace.st_ino],
        "device": metadata.st_dev,
        "inode": metadata.st_ino,
        "reference": reference,
    }


def _validate_descriptor_pins(pins: Sequence[Mapping[str, object]]) -> None:
    """Revalidate every exact descriptor before and after the bounded scan."""
    if len(pins) > _MAX_RETENTION_DESCRIPTORS:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    for pin in pins:
        pid, descriptor = pin.get("pid"), pin.get("descriptor")
        if (
            type(pid) is not int
            or type(descriptor) is not int
            or pid <= 0
            or descriptor < 0
        ):
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        if _fd_pin(pid, descriptor) != pin:
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)


def _retention_owner(
    directory: Mapping[str, object],
    history: Mapping[str, object],
    quota: Mapping[str, object],
    foreground: Mapping[str, object],
) -> None:
    """Read the pinned original owner through the exact caller directory handle."""
    pid, descriptor = directory.get("pid"), directory.get("descriptor")
    if type(pid) is not int or type(descriptor) is not int:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    owner_fd = os.open(
        f"/proc/{pid}/fd/{descriptor}/artifact-owner.json",
        os.O_RDONLY | os.O_NOFOLLOW,
    )
    try:
        info = os.fstat(owner_fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != directory.get("uid")
            or info.st_mode & 0o077
            or info.st_nlink != 1
        ):
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        data = os.read(owner_fd, _MAX_RETENTION_RECORD_BYTES + 1)
        if len(data) > _MAX_RETENTION_RECORD_BYTES:
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        owner: object = json.loads(data)
    finally:
        os.close(owner_fd)
    if not isinstance(owner, dict) or (
        type(owner.get("schema")) is not int
        or owner.get("schema") != _RETENTION_PROTOCOL_VERSION
        or owner.get("directory") != directory.get("reference")
        or owner.get("pin") != [directory.get("device"), directory.get("inode")]
        or owner.get("history_root") != history.get("reference")
        or owner.get("history_pin") != [history.get("device"), history.get("inode")]
        or owner.get("quota_pin") != [quota.get("device"), quota.get("inode")]
        or owner.get("foreground_pin")
        != [foreground.get("device"), foreground.get("inode")]
        or quota.get("reference")
        != str(Path(str(history.get("reference"))) / ".quota-lock")
        or foreground.get("reference")
        != str(Path(str(directory.get("reference"))) / ".foreground-owner")
    ):
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)


def _descriptor_lock(pin: Mapping[str, object], pid: int) -> None:
    """Require an exclusive flock on this exact open description, not its inode."""
    descriptor = pin.get("descriptor")
    if type(descriptor) is not int:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    with Path(f"/proc/{pid}/fdinfo/{descriptor}").open("rb") as stream:
        lock_info = stream.read(_MAX_FDINFO_BYTES + 1)
    if len(lock_info) > _MAX_FDINFO_BYTES:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    held = False
    for line in lock_info.decode("ascii").splitlines():
        fields = line.split()
        if (
            len(fields) < _FDINFO_LOCK_FIELDS
            or fields[0] != "lock:"
            or fields[2:5] != ["FLOCK", "ADVISORY", "WRITE"]
            or fields[5] != str(pid)
        ):
            continue
        major, minor, inode = fields[6].split(":")
        if (os.makedev(int(major, 16), int(minor, 16)), int(inode)) == (
            pin.get("device"),
            pin.get("inode"),
        ):
            held = True
    if not held:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)


def _process_locks(pid: int) -> set[tuple[int, int]]:
    """Read the independently visible locks for the exact descriptor owner."""
    observed: set[tuple[int, int]] = set()
    with Path("/proc/locks").open("rb") as stream:
        data = stream.read(_MAX_RETENTION_RECORD_BYTES + 1)
    if len(data) > _MAX_RETENTION_RECORD_BYTES:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    for line in data.decode("ascii").splitlines():
        fields = line.split()
        if (
            len(fields) < _PROC_LOCK_FIELDS
            or fields[1:4] != ["FLOCK", "ADVISORY", "WRITE"]
            or fields[4] != str(pid)
        ):
            continue
        major, minor, inode = fields[5].split(":")
        observed.add((os.makedev(int(major, 16), int(minor, 16)), int(inode)))
    return observed


def _validate_retention_bundle(pins: Sequence[Mapping[str, object]]) -> None:
    """Require exactly the registered run/history and both held exclusive locks."""
    if not pins:
        return
    if len(pins) in (_RETENTION_BUNDLE_SIZE * 2, _MAX_RETENTION_DESCRIPTORS):
        if any(pin.get("pid") != pins[0].get("pid") for pin in pins):
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        for start in range(0, len(pins), _RETENTION_BUNDLE_SIZE):
            _validate_retention_bundle(pins[start : start + _RETENTION_BUNDLE_SIZE])
        return
    if len(pins) != _RETENTION_BUNDLE_SIZE:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    directory, history, quota, foreground = pins
    pid = directory.get("pid")
    if type(pid) is not int or any(pin.get("pid") != pid for pin in pins):
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    _retention_owner(
        directory=directory, history=history, quota=quota, foreground=foreground
    )
    expected = {(pin.get("device"), pin.get("inode")) for pin in (quota, foreground)}
    for pin in (quota, foreground):
        _descriptor_lock(pin, pid)
    if not expected.issubset(_process_locks(pid)):
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)


def _caller_ancestors() -> set[int]:
    """Authenticate helper pin owners through the actual sudo/exec ancestry."""
    result: set[int] = set()
    pid = os.getppid()
    for _depth in range(16):
        if pid <= 1 or pid in result:
            break
        result.add(pid)
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        pid = int(raw[raw.rfind(")") + 2 :].split()[1])
    return result


class ReferenceMatches:
    """Resolve reference aliases without changing deletion candidate identities."""

    def __init__(
        self,
        root: Path,
        candidates: Sequence[Path],
        *,
        retention_pins: Sequence[Mapping[str, object]] = (),
    ) -> None:
        """Resolve candidate aliases and keep the caller's original path keys."""
        self.output = (root / "output").resolve()
        self._output_ancestors = frozenset(self.output.parents)
        self.candidates = {
            candidate: (
                candidate if candidate.is_absolute() else root / candidate
            ).resolve()
            for candidate in candidates
        }
        self.protected: dict[Path, str] = {}
        self._resolved_references: dict[Path, Path] = {}
        self._reference_matches: dict[tuple[str, bool, bool], tuple[Path, ...]] = {}
        self.retention_pins = retention_pins
        self.visibility_events: list[dict[str, object]] = []
        self.process: Path | None = None

    def ignores_descriptor(
        self, process: Path, descriptor: Path, reference: str
    ) -> bool:
        """Exempt only a freshly revalidated exact known-own retention handle."""
        for pin in self.retention_pins:
            if (
                str(pin["descriptor"]) != descriptor.name
                or pin["reference"] != reference
                # A task may unshare its FD table. Matching number/path/inode
                # does not prove the leader's open file description, even for
                # this process's own threads. Without that proof, protect it.
                or str(pin["pid"]) != process.name
            ):
                continue
            _validate_descriptor_pins((pin,))
            actual = descriptor.stat()
            if actual.st_dev != pin["device"] or actual.st_ino != pin["inode"]:
                operation = "retention descriptor visibility"
                raise ReferenceVisibilityError(operation)
            return True
        return False

    def add_descriptor(self, process: Path, descriptor: Path, reference: str) -> None:
        """Match an actual open handle and its canonical kernel pathname."""
        if not self.ignores_descriptor(
            process=process, descriptor=descriptor, reference=reference
        ):
            self.add(
                raw=reference,
                reason=f"process {process.name} open file",
                canonical=True,
            )

    def add(
        self, raw: str, reason: str, *, broad: bool = False, canonical: bool = False
    ) -> None:
        """Match aliases, excluding incidental roots/cwds above project output."""
        if raw.endswith(" (deleted)"):
            raw = raw.removesuffix(" (deleted)")
        if not raw.startswith("/"):
            return
        key = (raw, broad, canonical)
        targets = self._reference_matches.get(key)
        if targets is None:
            targets = self._targets(raw, broad=broad, canonical=canonical)
            self._reference_matches[key] = targets
        for candidate in targets:
            self.protected.setdefault(candidate, reason)

    def _targets(self, raw: str, *, broad: bool, canonical: bool) -> tuple[Path, ...]:
        reference = Path(raw)
        # Kernel d_path output already follows symlinks. Resolving it again
        # touches unrelated filesystems, including unavailable network mounts.
        # User-supplied Docker and command paths still need alias resolution.
        if not canonical:
            resolved_reference = self._resolved_references.get(reference)
            if resolved_reference is None:
                try:
                    resolved_reference = reference.resolve()
                except OSError as error:
                    operation = "reference path visibility"
                    raise _visibility(operation, error) from error
                self._resolved_references[reference] = resolved_reference
            reference = resolved_reference
        # Every process has a root and usually a checkout cwd. Neither says that
        # it is using every output. An output directory itself does count.
        if not broad and reference in self._output_ancestors:
            return ()
        return tuple(
            candidate
            for candidate, resolved in self.candidates.items()
            if _related(reference, resolved)
        )


@dataclass(frozen=True)
class _ReferenceMountView:
    """One actor's parsed table, reused only after fresh root/table equality."""

    process: Path
    root_identity: tuple[int, int]
    raw: bytes
    mounts: list[tuple[Path, str, str]]
    proc_devices: frozenset[str]

    def proc_parent(self, reference: Path, device: str) -> Path | None:
        """Keep overmount ambiguity checks even for an observed proc device."""
        if device not in self.proc_devices:
            return None
        deepest: tuple[Path, str, str] | None = None
        depth = -1
        ambiguous = False
        for row in self.mounts:
            mountpoint = row[0]
            if not reference.is_relative_to(mountpoint):
                continue
            current_depth = len(mountpoint.parts)
            if current_depth > depth:
                deepest, depth, ambiguous = row, current_depth, False
            elif current_depth == depth:
                ambiguous = True
        if deepest is None or ambiguous:
            return None
        mountpoint, actual_device, filesystem = deepest
        return (
            mountpoint.parent
            if filesystem == "proc" and actual_device == device
            else None
        )


class RetentionReferenceMatches(ReferenceMatches):
    """Apply maintained process checks to the original shared-root translation.

    Only the verified Wolf namespace's ordinary shared-root exposure is exempt.
    Its specific cwd, descriptors and mappings still protect disposable children.
    Other namespaces and additional root aliases remain ordinary consumers.
    """

    def __init__(
        self,
        *,
        root: Path,
        candidates: list[Path],
        inodes: dict[tuple[int, int], Path],
        shared: tuple[str, str, Path, Path] | None,
    ) -> None:
        """Bind original inodes and the verified shared mount to this scan."""
        super().__init__(root=root, candidates=candidates)
        if any(candidate.parent == Path("/tmp") for candidate in candidates):  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
            self._output_ancestors = self._output_ancestors | {Path("/tmp")}  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
        self.inodes = inodes
        self.shared = shared
        self._complete_inodes = set(inodes.values()) == set(self.candidates)
        self._protected_devices = frozenset(device for device, _ in inodes)
        self._reference_view: _ReferenceMountView | None = None

    def _shared_process(self, pid: str) -> bool:
        if self.shared is None:
            return False
        namespace, process_root, _host, _local = self.shared
        process = (
            self.process
            if self.process is not None and self.process.name == pid
            else Path("/proc") / pid
        )
        path = process / "root"
        try:
            root = path.stat()
            path = process / "ns/mnt"
            return (
                str(path.readlink()) == namespace
                and f"{root.st_dev}:{root.st_ino}" == process_root
            )
        except FileNotFoundError:
            return False
        except OSError as error:
            message = "shared process visibility"
            raise _visibility(message, error, path=path) from error

    def _inode(self, path: Path, reason: str) -> os.stat_result | None:
        try:
            observed = path.stat()
        except FileNotFoundError:
            return None
        except OSError as error:
            message = "reference inode visibility"
            raise _visibility(message, error, path=path) from error
        candidate = self.inodes.get((observed.st_dev, observed.st_ino))
        if candidate is not None:
            self.protected.setdefault(candidate, reason)
        return observed

    def _proc_reference_parent(
        self, process: Path, reference: Path, observed: os.stat_result | None
    ) -> tuple[Path, bytes, tuple[int, int]] | None:
        """Bound duplicate pathname probes by actual handle/filesystem provenance.

        A proc object cannot have an ordinary-filesystem inode ancestor within
        that proc mount. The mountpoint's containing ordinary ancestors still
        need probes. Text alone, incomplete original pins, other filesystems and
        an actual protected device never authorize avoiding an inode lookup.
        """
        if (
            observed is None
            or not reference.is_absolute()
            or not self._complete_inodes
            or observed.st_dev in self._protected_devices
        ):
            return None
        path = process / "root"
        try:
            root = path.stat()
            path = process / "mountinfo"
            raw = path.read_bytes()
        except OSError as error:
            operation = "mount visibility"
            raise _visibility(operation, error, path=path) from error
        if not raw:
            # Chroot can hide the containing mount, even when a direct proc
            # handle is visible. Its observer pathname cannot prove ancestry.
            failure = ReferenceVisibilityError("mount visibility")
            failure.path = path
            raise failure
        root_identity = (root.st_dev, root.st_ino)
        view = self._reference_view
        if (
            view is None
            or view.process is not process
            or view.root_identity != root_identity
            or view.raw != raw
        ):
            text = raw.decode("utf-8", errors="surrogateescape")
            rows = parse_mountinfo(text)
            mounts = [
                (Path(row[2]), row[0], line.partition(" - ")[2].split()[0])
                for row, line in zip(rows, text.splitlines(), strict=True)
            ]
            view = _ReferenceMountView(
                process=process,
                root_identity=root_identity,
                raw=raw,
                mounts=mounts,
                proc_devices=frozenset(
                    device
                    for _path, device, filesystem in mounts
                    if filesystem == "proc"
                ),
            )
            self._reference_view = view
        device = f"{os.major(observed.st_dev)}:{os.minor(observed.st_dev)}"
        parent = view.proc_parent(reference, device)
        return (parent, raw, root_identity) if parent is not None else None

    @staticmethod
    def _require_reference_view(
        process: Path, raw: bytes, root_identity: tuple[int, int]
    ) -> None:
        """Refuse changed roots/mount tables before or after the bounded probes."""
        path = process / "root"
        try:
            root = path.stat()
            path = process / "mountinfo"
            current = path.read_bytes()
        except OSError as error:
            operation = "mount visibility"
            raise _visibility(operation, error, path=path) from error
        if (root.st_dev, root.st_ino) != root_identity or current != raw:
            operation = "mount visibility"
            raise ReferenceVisibilityError(operation)

    def _inode_ancestors(
        self,
        *,
        reference: Path,
        reason: str,
        actor: Path | None,
        observed: os.stat_result | None,
    ) -> None:
        """Probe ordinary ancestors without reinterpreting a proven proc object."""
        view = (
            self._proc_reference_parent(
                process=actor, reference=reference, observed=observed
            )
            if actor is not None
            else None
        )
        first = reference
        if view is not None and actor is not None:
            first, raw, root_identity = view
            self._require_reference_view(
                process=actor, raw=raw, root_identity=root_identity
            )
        actor_root = actor / "root" if actor is not None else None
        for ancestor in (first, *first.parents):
            path = (
                actor_root / ancestor.relative_to("/")
                if actor_root is not None
                else ancestor
            )
            self._inode(path, reason)
        if view is not None and actor is not None:
            self._require_reference_view(
                process=actor, raw=view[1], root_identity=view[2]
            )

    def add_descriptor(self, process: Path, descriptor: Path, reference: str) -> None:
        """Keep direct inode checks while avoiding unrelated proc task lookups."""
        reason = f"process {process.name} open file"
        observed = self._inode(descriptor, reason)
        self.add(
            raw=reference,
            reason=reason,
            canonical=True,
            descriptor_info=observed,
        )

    def add(
        self,
        raw: str,
        reason: str,
        *,
        broad: bool = False,
        canonical: bool = False,
        descriptor_info: os.stat_result | None = None,
    ) -> None:
        """Match inode and mount aliases while respecting the shared-root exemption."""
        process = re.fullmatch(
            r"process ([0-9]+) (cwd|root|exe|open file|mapping)", reason
        )
        mount = re.fullmatch(r"mount namespace ([0-9]+)", reason)
        actor = (
            self.process
            if process is not None
            and self.process is not None
            and self.process.name == process[1]
            else Path("/proc") / process[1]
            if process is not None
            else None
        )
        if (
            process is not None
            and actor is not None
            and process[2] in {"cwd", "root", "exe"}
        ):
            descriptor_info = self._inode(actor / process[2], reason)
        reference = Path(raw.removesuffix(" (deleted)"))
        if reference.is_absolute() and (
            process is not None or reason == "container bind"
        ):
            # Probe actual process and bind references, not canonical mountinfo
            # backing names. Those filesystem-relative names may be inaccessible
            # here; maintained namespace/device translation checks their aliases.
            self._inode_ancestors(
                reference=reference,
                reason=reason,
                actor=actor,
                observed=descriptor_info,
            )
        pid = (
            process[1]
            if process is not None
            else mount[1]
            if mount is not None
            else None
        )
        if self.shared is not None and pid is not None and self._shared_process(pid):
            _namespace, _process_root, host, local = self.shared
            path = Path(raw.removesuffix(" (deleted)"))
            if process is not None and path.is_relative_to(local):
                raw = str(host / path.relative_to(local))
            elif mount is not None and canonical and path == host:
                broad = False
        super().add(raw, reason, broad=broad, canonical=canonical)


def _read_text(path: Path, operation: str) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="surrogateescape")
    except OSError as error:
        raise _visibility(operation, error, path=path) from error


def parse_mountinfo(text: str) -> list[_Mount]:
    """Return device, backing root, mountpoint and options for each proc row."""
    rows: list[_Mount] = []
    for line in text.splitlines():
        before, separator, after = line.partition(" - ")
        fields = before.split()
        tail = after.split()
        if (
            not separator
            or len(fields) < _MOUNTINFO_MIN_FIELDS
            or len(tail) != _MOUNTINFO_TAIL_FIELDS
        ):
            operation = "invalid mount visibility"
            raise ReferenceVisibilityError(operation)
        if (
            not fields[0].isdecimal()
            or not fields[1].isdecimal()
            or re.fullmatch(r"[0-9]+:[0-9]+", fields[2]) is None
            or not (
                fields[3].startswith("/")
                or (
                    tail[0] == "nsfs"
                    and re.fullmatch(
                        r"(?:net|mnt|uts|ipc|pid|user|cgroup|time):\[[0-9]+\]",
                        fields[3],
                    )
                    is not None
                )
            )
            or not fields[4].startswith("/")
        ):
            operation = "invalid mount visibility"
            raise ReferenceVisibilityError(operation)
        rows.append(
            (
                fields[2],
                _decode_path(fields[3]),
                _decode_path(fields[4]),
                [fields[5], *fields[6:], tail[2]],
            )
        )
    return rows


def _check_proc_inventory(proc_root: Path, host_mounts: list[_Mount]) -> None:
    # A foreign namespace can mount proc with hidepid without restricting our
    # own inventory. Only the mount supplying the selected proc root matters.
    resolved_proc = proc_root.resolve()
    covering = [
        mount for mount in host_mounts if resolved_proc.is_relative_to(mount[2])
    ]
    if not covering:
        return
    selected = max(covering, key=lambda mount: len(Path(mount[2]).parts))
    if any(
        option.startswith("hidepid=") and option not in {"hidepid=0", "hidepid=off"}
        for group in selected[3]
        for option in group.split(",")
    ):
        # UID zero inside a user namespace does not prove host PID visibility.
        operation = "restricted process inventory"
        raise ReferenceVisibilityError(operation, permission_denied=True)


def _scan_mounts(
    matches: ReferenceMatches,
    text: str,
    pid: str,
    host_mounts: Mapping[str, list[_Mount]],
) -> None:
    reason = f"mount namespace {pid}"
    for device, root, mountpoint, options in parse_mountinfo(text):
        matches.add(mountpoint, reason, canonical=True)
        # Roots are filesystem-relative, not host paths. Private tmpfs mounts
        # can have "/tmp" roots unrelated to the host's /tmp. Translate only
        # through host mounts of the same filesystem before matching sources.
        for _, host_root, host_point, _ in host_mounts.get(device, []):
            if Path(root).is_relative_to(host_root):
                translated = Path(host_point) / Path(root).relative_to(host_root)
                # A same-path ancestor mount only exposes the ordinary host
                # tree, like "/home" mounted at "/home". Aliased sources need
                # broad matching; mounts at/inside output still match directly.
                matches.add(
                    str(translated),
                    reason,
                    broad=root != host_root and translated != Path(mountpoint),
                    canonical=True,
                )
        for group in options:
            for option in group.split(","):
                name, separator, value = option.partition("=")
                if separator and name in {"lowerdir", "upperdir", "workdir"}:
                    for entry in value.split(":"):
                        matches.add(_decode_path(entry), reason)


def _read_link(path: Path, operation: str) -> str | None:
    try:
        return str(path.readlink())
    except FileNotFoundError:
        # Kernel threads have no executable/cwd, and descriptors may close
        # between listing and readlink. Neither is a permission failure.
        return None
    except OSError as error:
        raise _visibility(operation, error, path=path) from error


def _scan_arguments(matches: ReferenceMatches, process: Path, cwd: str | None) -> None:
    try:
        arguments = (process / "cmdline").read_bytes().split(b"\0")
    except OSError as error:
        operation = "process argument visibility"
        raise _visibility(operation, error, path=process / "cmdline") from error
    for argument in arguments:
        value = os.fsdecode(argument)
        if not value:
            continue
        # Accept a direct pathname or --option=pathname. Never parse a shell
        # program or expose the command line in diagnostics.
        if value.startswith("-"):
            _, separator, value = value.partition("=")
            if not separator:
                continue
        path = Path(value)
        if not path.is_absolute():
            if cwd is None:
                continue
            path = Path(cwd) / path
        matches.add(str(path), f"process {process.name} argument")


def _scan_open_files(
    matches: ReferenceMatches, process: Path, *, mappings: bool = True
) -> None:
    pid = process.name
    try:
        # Materializing closes scandir before inspecting this process's fds.
        descriptors = tuple((process / "fd").iterdir())
    except OSError as error:
        operation = "process descriptor visibility"
        raise _visibility(operation, error, path=process / "fd") from error
    for descriptor in descriptors:
        reference = _read_link(descriptor, "process descriptor visibility")
        if reference is not None:
            matches.add_descriptor(
                process=process, descriptor=descriptor, reference=reference
            )
    if not mappings:
        return
    text = _read_text(process / "maps", "process mapping visibility")
    for line in text.splitlines():
        fields = line.split(maxsplit=_MAPPING_HEADER_FIELDS)
        if len(fields) < _MAPPING_HEADER_FIELDS:
            operation = "invalid process mapping visibility"
            raise ReferenceVisibilityError(operation)
        if len(fields) > _MAPPING_HEADER_FIELDS:
            matches.add(
                _decode_path(fields[_MAPPING_HEADER_FIELDS]),
                f"process {pid} mapping",
                canonical=True,
            )


def _scan_process(
    matches: ReferenceMatches,
    process: Path,
    host_mounts: Mapping[str, list[_Mount]],
    seen_namespaces: set[tuple[str, str | None]],
    *,
    thread: bool = False,
) -> None:
    pid = process.name
    matches.process = process
    cwd: str | None = None
    process_root: str | None = None
    for name in ("cwd", "exe", "root"):
        reference = _read_link(process / name, "process link visibility")
        if name == "cwd":
            cwd = reference
        if name == "root":
            process_root = reference
        if reference is not None:
            matches.add(reference, f"process {pid} {name}", canonical=True)
    # A Linux thread group necessarily shares CLONE_VM, including mappings and
    # argument memory. Descriptor tables and filesystem roots can be unshared.
    _scan_open_files(matches, process, mappings=not thread)
    if not thread:
        _scan_arguments(matches, process, cwd)
    namespace = _read_link(process / "ns/mnt", "mount namespace visibility")
    namespace_key = (namespace, process_root)
    if namespace is None or namespace_key not in seen_namespaces:
        _scan_mounts(
            matches,
            _read_text(process / "mountinfo", "mount visibility"),
            pid,
            host_mounts,
        )
        if namespace is not None:
            # Chroot changes the visible mountinfo even within one namespace.
            seen_namespaces.add((namespace, process_root))


def _process_identity(process: Path) -> tuple[int, int, int]:
    """Observe the proc directory and kernel start epoch, not just its number."""
    try:
        info = process.stat()
    except OSError as error:
        operation = "process state visibility"
        raise _visibility(operation, error, path=process) from error
    if not stat.S_ISDIR(info.st_mode):
        operation = "process state visibility"
        raise ReferenceVisibilityError(operation)
    text = _read_text(process / "stat", "process state visibility")
    _, closer, fields = text.rpartition(")")
    state = fields.split()
    if (
        not closer
        or len(state) <= _PROC_START_FIELD
        or not state[_PROC_START_FIELD].isdecimal()
    ):
        operation = "process state visibility"
        raise ReferenceVisibilityError(operation)
    return info.st_dev, info.st_ino, int(state[_PROC_START_FIELD])


def _recheck_process_identity(
    process: Path, error: ReferenceVisibilityError
) -> tuple[int, int, int] | None:
    """Discharge only a proc-scoped failure followed by fresh directory absence."""
    cause = error.__cause__
    try:
        return _process_identity(process)
    except ReferenceVisibilityError as followup:
        if isinstance(followup.__cause__, OSError) and followup.__cause__.errno in {
            errno.ENOENT,
            errno.ESRCH,
        }:
            try:
                process.stat()
            except FileNotFoundError:
                return None
            except OSError:
                pass
        # Preserve the first syscall failure if disappearance cannot be proved.
        raise error from cause


def _process_disappeared(
    process: Path,
    error: ReferenceVisibilityError,
    original: tuple[int, int, int] | None,
) -> bool:
    cause = error.__cause__
    if not isinstance(cause, OSError) or error.path is None:
        return False
    # ESRCH is meaningful here only at this observed proc actor's I/O boundary.
    # An unrelated filesystem failure, permission error or live replacement is
    # never evidence that the actor released its references.
    if not error.path.is_relative_to(process):
        return False
    missing = cause.errno in {errno.ENOENT, errno.ESRCH}
    released_namespace = cause.errno == errno.EINVAL and error.operation.startswith(
        "mount visibility"
    )
    if not missing and not released_namespace:
        return False
    current = _recheck_process_identity(process, error)
    if current is None:
        return True
    if original is None or current != original or not released_namespace:
        return False
    # Linux returns EINVAL after an exited task has released its nsproxy.
    try:
        text = _read_text(process / "stat", "process state visibility")
    except ReferenceVisibilityError:
        raise error from cause
    _, closer, fields = text.rpartition(")")
    state = fields.split()
    return bool(closer and state and state[0] in {"Z", "X", "x"})


def _record_disappearance(
    matches: ReferenceMatches,
    process: Path,
    error: ReferenceVisibilityError,
    original: tuple[int, int, int] | None,
) -> bool:
    if error.process is None:
        error.process = process
        error.original_identity = original
    if not _process_disappeared(process, error, original):
        return False
    if len(matches.visibility_events) >= _MAX_VISIBILITY_EVENTS:
        return False
    matches.visibility_events.append(
        {
            **error.private_facts(),
            "disappeared_process": str(process)[:4096],
            "disappeared_identity": list(original) if original is not None else None,
            "disposition": "disappeared",
        }
    )
    return True


def _require_process_identity(process: Path, expected: tuple[int, int, int]) -> None:
    """Refuse a live replacement while preserving the original visibility reason."""
    if _process_identity(process) != expected:
        operation = "process identity changed"
        raise ReferenceVisibilityError(operation)


def _scan_process_family(
    matches: ReferenceMatches,
    process: Path,
    host_mounts: Mapping[str, list[_Mount]],
    seen_namespaces: set[tuple[str, str | None]],
) -> None:
    original: tuple[int, int, int] | None = None
    try:
        original = _process_identity(process)
        _scan_process(matches, process, host_mounts, seen_namespaces)
        try:
            tasks = tuple((process / "task").iterdir())
        except OSError as error:
            operation = "thread inventory visibility"
            raise _visibility(operation, error, path=process / "task") from error
        # A thread may unshare its filesystem, FD table or mount namespace.
        for task in tasks:
            if not task.name.isdecimal() or task.name == process.name:
                continue
            task_identity: tuple[int, int, int] | None = None
            try:
                task_identity = _process_identity(task)
                _scan_process(matches, task, host_mounts, seen_namespaces, thread=True)
                _require_process_identity(task, task_identity)
            except ReferenceVisibilityError as error:
                if not _record_disappearance(matches, task, error, task_identity):
                    raise
        _require_process_identity(process, original)
    except ReferenceVisibilityError as error:
        if not _record_disappearance(matches, process, error, original):
            raise


def _scan_loops(matches: ReferenceMatches, sys_root: Path) -> None:
    try:
        devices = tuple((sys_root / "block").iterdir())
    except OSError as error:
        operation = "loop device inventory visibility"
        raise _visibility(operation, error) from error
    for device in devices:
        if re.fullmatch(r"loop[0-9]+", device.name) is None:
            continue
        backing = device / "loop/backing_file"
        try:
            value = backing.read_text(
                encoding="utf-8", errors="surrogateescape"
            ).strip()
        except FileNotFoundError:
            # Unconfigured loop devices have no loop/backing_file attribute.
            continue
        except OSError as error:
            operation = "loop backing visibility"
            raise _visibility(operation, error) from error
        if value:
            matches.add(
                "/" + _decode_path(value).lstrip("/"),
                f"loop device {device.name}",
                canonical=True,
            )


def _legacy_bind_sources(binds: object) -> list[str]:
    if binds is None:
        return []
    if not isinstance(binds, list):
        operation = "invalid container bind visibility"
        raise ReferenceVisibilityError(operation)
    sources: list[str] = []
    for bind in binds:
        if not isinstance(bind, str) or ":" not in bind:
            operation = "invalid container bind visibility"
            raise ReferenceVisibilityError(operation)
        source = bind.split(":", 1)[0]
        if source.startswith("/"):
            sources.append(source)
    return sources


def container_bind_sources(record: Mapping[str, object]) -> list[str]:
    """Read declared bind sources, refusing incomplete container visibility."""
    mounts = record.get("Mounts")
    host = record.get("HostConfig")
    if not isinstance(mounts, list) or not isinstance(host, dict):
        operation = "incomplete container bind visibility"
        raise ReferenceVisibilityError(operation)
    sources: list[str] = []
    for mount in mounts:
        if not isinstance(mount, dict) or not isinstance(mount.get("Type"), str):
            operation = "invalid container mount visibility"
            raise ReferenceVisibilityError(operation)
        if mount["Type"] == "bind":
            source = mount.get("Source")
            if not isinstance(source, str) or not Path(source).is_absolute():
                operation = "invalid container bind visibility"
                raise ReferenceVisibilityError(operation)
            sources.append(source)
    if "Binds" not in host:
        operation = "incomplete container bind visibility"
        raise ReferenceVisibilityError(operation)
    sources.extend(_legacy_bind_sources(host["Binds"]))
    return sources


def scan_local(matches: ReferenceMatches, proc_root: Path, sys_root: Path) -> None:
    """Inspect bounded local proc/sys uses, without locks, queries or mutation.

    Mutates only the supplied in-memory matches. Incomplete visibility raises
    ReferenceVisibilityError; it is never interpreted as proof of non-use here.
    """
    host_mounts: dict[str, list[_Mount]] = {}
    host_rows = parse_mountinfo(
        _read_text(proc_root / "self/mountinfo", "host mount visibility")
    )
    _check_proc_inventory(proc_root, host_rows)
    for mount in host_rows:
        host_mounts.setdefault(mount[0], []).append(mount)
    if not host_mounts:
        operation = "empty host mount visibility"
        raise ReferenceVisibilityError(operation)
    try:
        processes = sorted(
            (path for path in proc_root.iterdir() if path.name.isdecimal()),
            key=lambda path: int(path.name),
        )
    except OSError as error:
        operation = "process inventory visibility"
        raise _visibility(operation, error) from error
    if not processes:
        operation = "empty process inventory"
        raise ReferenceVisibilityError(operation)
    seen_namespaces: set[tuple[str, str | None]] = set()
    for process in processes:
        _scan_process_family(matches, process, host_mounts, seen_namespaces)
    _scan_loops(matches, sys_root)


class ReferenceScanner:
    """Find live references without changing processes, containers or payloads.

    Permission failures alone permit one bounded, read-only ``sudo -n`` helper
    using this interpreter and this module file. Other visibility errors, Docker
    errors and unsuccessful escalation protect every candidate as unknown-use.
    """

    def __init__(  # noqa: PLR0913  # Explicit host dependencies and Linux test roots.
        self,
        root: Path,
        docker: list[str],
        environment: Mapping[str, str],
        *,
        proc_root: Path = Path("/proc"),
        sys_root: Path = Path("/sys"),
        timeout: float = _COMMAND_TIMEOUT,
    ) -> None:
        """Borrow configured Docker argv and snapshot subprocess environment.

        Args:
            root: Selected project root; candidates may be relative to it.
            docker: Configured Docker command prefix, including context/options.
            environment: Explicit environment for read-only subprocesses.
            proc_root: Linux procfs root, replaceable with an owned fixture.
            sys_root: Linux sysfs root for loop backing-file visibility.
            timeout: Maximum seconds for each Docker or visibility-helper child.
        """
        if not math.isfinite(timeout) or not 0 < timeout <= _MAX_TIMEOUT:
            message = "Reference scan timeout must be positive and at most 60 seconds"
            raise ValueError(message)
        self.root = root
        self.docker = list(docker)
        self.environment = dict(environment)
        self.proc_root = proc_root
        self.sys_root = sys_root
        self.timeout = timeout

    def _run(self, command: list[str], *, request: str | None = None) -> str:
        try:
            result = subprocess.run(  # noqa: S603  # Configured argv; never a shell.
                command,
                input=request,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="surrogateescape",
                env=self.environment,
                timeout=self.timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            operation = "read-only subprocess unavailable or timed out"
            raise ReferenceVisibilityError(operation) from error
        if result.returncode != 0:
            operation = "read-only subprocess failed"
            raise ReferenceVisibilityError(operation)
        return result.stdout

    def _scan_docker(self, matches: ReferenceMatches) -> None:
        if not self.docker:
            operation = "Docker command unavailable"
            raise ReferenceVisibilityError(operation)
        identifiers = self._run(
            [*self.docker, "container", "ls", "--all", "--quiet", "--no-trunc"]
        ).split()
        if any(
            _CONTAINER_ID.fullmatch(identifier) is None for identifier in identifiers
        ):
            operation = "invalid container inventory"
            raise ReferenceVisibilityError(operation)
        for start in range(0, len(identifiers), _INSPECT_BATCH):
            batch = identifiers[start : start + _INSPECT_BATCH]
            try:
                records: object = json.loads(
                    self._run([*self.docker, "container", "inspect", *batch])
                )
            except ValueError as error:
                operation = "invalid container inspection"
                raise ReferenceVisibilityError(operation) from error
            if not isinstance(records, list) or len(records) != len(batch):
                operation = "incomplete container inspection"
                raise ReferenceVisibilityError(operation)
            seen: set[str] = set()
            for record in records:
                if not isinstance(record, dict):
                    operation = "invalid container inspection"
                    raise ReferenceVisibilityError(operation)
                identifier = record.get("Id")
                if (
                    not isinstance(identifier, str)
                    or identifier not in batch
                    or identifier in seen
                ):
                    operation = "incomplete container inspection"
                    raise ReferenceVisibilityError(operation)
                seen.add(identifier)
                for source in container_bind_sources(record):
                    matches.add(source, "container bind", broad=True)

    def _privileged_scan(
        self,
        candidates: Sequence[Path],
        *,
        retention_pins: Sequence[Mapping[str, object]] = (),
    ) -> dict[Path, str]:
        protocol = _RETENTION_PROTOCOL_VERSION if retention_pins else _PROTOCOL_VERSION
        request = json.dumps(
            {
                "version": protocol,
                "root": str(self.root.resolve()),
                "candidates": [str(path) for path in candidates],
                "proc_root": str(self.proc_root.resolve()),
                "sys_root": str(self.sys_root.resolve()),
                **({"retention_pins": list(retention_pins)} if retention_pins else {}),
            }
        )
        raw = self._run(
            [
                "sudo",
                "-n",
                sys.executable,
                "-I",
                str(Path(__file__).resolve()),
                "--scan",
            ],
            request=request,
        )
        try:
            response: object = json.loads(raw)
        except ValueError as error:
            operation = "invalid privileged visibility response"
            raise ReferenceVisibilityError(operation) from error
        if (
            not isinstance(response, dict)
            or set(response) != {"version", "protected", "unknown"}
            or type(response["version"]) is not int
            or response["version"] != protocol
        ):
            operation = "invalid privileged visibility response"
            raise ReferenceVisibilityError(operation)
        unknown = response["unknown"]
        if unknown is not None:
            operation = "privileged process/mount/loop visibility incomplete"
            safe_operation = _safe_visibility_operation(unknown)
            if safe_operation is not None:
                operation = f"privileged {safe_operation}"
            raise ReferenceVisibilityError(operation)
        entries = response["protected"]
        if not isinstance(entries, list):
            operation = "invalid privileged visibility response"
            raise ReferenceVisibilityError(operation)
        protected: dict[Path, str] = {}
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {"index", "reason"}:
                operation = "invalid privileged visibility response"
                raise ReferenceVisibilityError(operation)
            index, reason = entry["index"], entry["reason"]
            if (
                type(index) is not int
                or not 0 <= index < len(candidates)
                or not isinstance(reason, str)
                or _REASON.fullmatch(reason) is None
            ):
                operation = "invalid privileged visibility response"
                raise ReferenceVisibilityError(operation)
            protected[candidates[index]] = reason
        return protected

    def _scan_candidates(
        self,
        candidates: Sequence[Path],
        retention_descriptors: Sequence[int],
    ) -> dict[Path, str]:
        """Inspect bounded original candidates, retaining the existing strict guards."""
        if len(retention_descriptors) > _MAX_RETENTION_DESCRIPTORS:
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        pins = [
            _fd_pin(os.getpid(), descriptor) for descriptor in retention_descriptors
        ]
        _validate_descriptor_pins(pins)
        if pins and Path(str(pins[0].get("reference"))) not in {
            path.absolute() for path in candidates
        }:
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        _validate_retention_bundle(pins)
        for start in range(_RETENTION_BUNDLE_SIZE, len(pins), _RETENTION_BUNDLE_SIZE):
            reference = Path(str(pins[start].get("reference")))
            if reference not in {path.absolute() for path in candidates} and any(
                reference.is_relative_to(path.absolute()) for path in candidates
            ):
                operation = "active retained consumer descriptor"
                raise ReferenceVisibilityError(operation)
        matches = ReferenceMatches(
            root=self.root, candidates=candidates, retention_pins=pins
        )
        self._scan_docker(matches)
        try:
            scan_local(matches, self.proc_root, self.sys_root)
        except ReferenceVisibilityError as error:
            if not error.permission_denied:
                raise
            matches.protected.update(
                self._privileged_scan(candidates, retention_pins=pins)
            )
        if pins:
            self._scan_docker(matches)
            _validate_descriptor_pins(pins)
            _validate_retention_bundle(pins)
        return matches.protected

    def protected(
        self,
        candidates: Sequence[Path],
        *,
        retention_descriptors: Sequence[int] = (),
    ) -> dict[Path, str]:
        """Return candidate-keyed reasons; incomplete visibility defers all.

        Matching resolves symlinks but the returned keys remain the original
        paths. The caller must separately prove ownership and refuse symlink
        deletion escapes. Diagnostics never contain command lines or environment.
        """
        if not candidates:
            return {}
        try:
            return self._scan_candidates(candidates, retention_descriptors)
        except ReferenceVisibilityError as error:
            return dict.fromkeys(candidates, f"unknown use: {error.operation}")
        except (OSError, RuntimeError, ValueError) as error:
            # Resolving aliases can itself fail through inaccessible directories
            # or symlink loops. No exception text or private path is reported.
            return dict.fromkeys(
                candidates, f"unknown use: path visibility ({type(error).__name__})"
            )


def _helper_request(
    request: object,
) -> tuple[Path, list[Path], Path, Path, list[Mapping[str, object]]]:
    if (
        not isinstance(request, dict)
        or type(request.get("version")) is not int
        or not (
            (
                request.get("version") == _PROTOCOL_VERSION
                and set(request)
                == {"version", "root", "candidates", "proc_root", "sys_root"}
            )
            or (
                request.get("version") == _RETENTION_PROTOCOL_VERSION
                and set(request)
                == {
                    "version",
                    "root",
                    "candidates",
                    "proc_root",
                    "sys_root",
                    "retention_pins",
                }
                and bool(request.get("retention_pins"))
            )
        )
    ):
        operation = "invalid visibility request"
        raise ReferenceVisibilityError(operation)
    root = request["root"]
    candidates = request["candidates"]
    proc = request["proc_root"]
    system = request["sys_root"]
    if (
        not isinstance(root, str)
        or not isinstance(proc, str)
        or not isinstance(system, str)
    ):
        operation = "invalid visibility request"
        raise ReferenceVisibilityError(operation)
    if not isinstance(candidates, list) or any(
        not isinstance(path, str) for path in candidates
    ):
        operation = "invalid visibility request"
        raise ReferenceVisibilityError(operation)
    paths = [Path(path) for path in candidates if isinstance(path, str)]
    raw_pins = request.get("retention_pins", [])
    if not isinstance(raw_pins, list) or len(raw_pins) > _MAX_RETENTION_DESCRIPTORS:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    pins: list[Mapping[str, object]] = []
    ancestors = _caller_ancestors() if raw_pins else set()
    for value in raw_pins:
        if (
            not isinstance(value, dict)
            or set(value)
            != {
                "pid",
                "descriptor",
                "start_ticks",
                "boot_id",
                "pid_namespace",
                "device",
                "inode",
                "reference",
                "uid",
            }
            or type(value.get("pid")) is not int
            or value["pid"] not in ancestors
        ):
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        pins.append(value)
    _validate_descriptor_pins(pins)
    if pins and Path(str(pins[0].get("reference"))) not in {
        path.absolute() for path in paths
    }:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    _validate_retention_bundle(pins)
    for start in range(_RETENTION_BUNDLE_SIZE, len(pins), _RETENTION_BUNDLE_SIZE):
        reference = Path(str(pins[start].get("reference")))
        if reference not in {path.absolute() for path in paths} and any(
            reference.is_relative_to(path.absolute()) for path in paths
        ):
            operation = "active retained consumer descriptor"
            raise ReferenceVisibilityError(operation)
    return Path(root), paths, Path(proc), Path(system), pins


def _read_helper_request() -> tuple[
    Path, list[Path], Path, Path, list[Mapping[str, object]]
]:
    request = sys.stdin.read(_MAX_HELPER_REQUEST_BYTES + 1)
    if len(request) > _MAX_HELPER_REQUEST_BYTES:
        operation = "invalid visibility request"
        raise ReferenceVisibilityError(operation)
    return _helper_request(json.loads(request))


def _helper_main() -> int:
    """Serve one versioned JSON request, scanning proc/sys without Docker."""
    protocol = _PROTOCOL_VERSION
    try:
        root, paths, proc, system, pins = _read_helper_request()
        protocol = _RETENTION_PROTOCOL_VERSION if pins else _PROTOCOL_VERSION
        matches = ReferenceMatches(root=root, candidates=paths, retention_pins=pins)
        scan_local(matches, proc, system)
        _validate_descriptor_pins(pins)
        _validate_retention_bundle(pins)
        response: dict[str, object] = {
            "version": protocol,
            "protected": [
                {"index": index, "reason": matches.protected[path]}
                for index, path in enumerate(paths)
                if path in matches.protected
            ],
            "unknown": None,
        }
    except ReferenceVisibilityError as error:
        response = {
            "version": protocol,
            "protected": [],
            "unknown": error.operation,
        }
    except (ValueError, OSError, RuntimeError):
        response = {
            "version": protocol,
            "protected": [],
            "unknown": "process/mount/loop visibility incomplete",
        }
    json.dump(response, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] != ["--scan"]:
        raise SystemExit(2)
    raise SystemExit(_helper_main())
