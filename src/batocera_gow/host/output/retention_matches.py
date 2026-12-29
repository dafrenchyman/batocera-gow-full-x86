"""Match pinned original inodes while preserving verified shared-root exemptions."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.host.output.mounts import parse_mountinfo
from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.output.visibility import (
    ReferenceVisibilityError,
    visibility_error,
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
            raise visibility_error(message, error, path=path) from error

    def _inode(self, path: Path, reason: str) -> os.stat_result | None:
        try:
            observed = path.stat()
        except FileNotFoundError:
            return None
        except OSError as error:
            message = "reference inode visibility"
            raise visibility_error(message, error, path=path) from error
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
            raise visibility_error(operation, error, path=path) from error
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
            raise visibility_error(operation, error, path=path) from error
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
