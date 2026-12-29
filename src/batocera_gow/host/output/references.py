"""Find read-only Docker and local-use references before retiring owned output.

This is a visibility check, not an ownership or deletion API. A successful scan is
only a snapshot: callers still own serialization with their build lifecycle.
"""

import json
import math
import os
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.host.output.descriptor_pins import (
    MAX_RETENTION_DESCRIPTORS,
    RETENTION_BUNDLE_SIZE,
    RETENTION_PROTOCOL_VERSION,
    fd_pin,
    validate_descriptor_pins,
    validate_retention_bundle,
)
from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.output_references import PROTOCOL_VERSION
from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.output.visibility import (
    ReferenceVisibilityError,
    safe_visibility_operation,
)

_COMMAND_TIMEOUT = 15.0
_MAX_TIMEOUT = 60.0
_INSPECT_BATCH = 128
_CONTAINER_ID = re.compile(r"[0-9a-f]{12,64}")
_REASON = re.compile(
    r"(?:process [0-9]+ (?:open file|cwd|exe|root|mapping|argument)"
    r"|mount namespace [0-9]+|loop device loop[0-9]+)"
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


class ReferenceScanner:
    """Find live references without changing processes, containers or payloads.

    Permission failures alone permit one bounded, read-only ``sudo -n`` helper
    using this interpreter and the source-adjacent protocol entry point. Other
    visibility errors, Docker errors and unsuccessful escalation protect every
    candidate as unknown-use.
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
        protocol = RETENTION_PROTOCOL_VERSION if retention_pins else PROTOCOL_VERSION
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
                str(Path(__file__).resolve().with_name("output_references.py")),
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
            safe_operation = safe_visibility_operation(unknown)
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
        if len(retention_descriptors) > MAX_RETENTION_DESCRIPTORS:
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        pins = [fd_pin(os.getpid(), descriptor) for descriptor in retention_descriptors]
        validate_descriptor_pins(pins)
        if pins and Path(str(pins[0].get("reference"))) not in {
            path.absolute() for path in candidates
        }:
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        validate_retention_bundle(pins)
        for start in range(RETENTION_BUNDLE_SIZE, len(pins), RETENTION_BUNDLE_SIZE):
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
            validate_descriptor_pins(pins)
            validate_retention_bundle(pins)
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
