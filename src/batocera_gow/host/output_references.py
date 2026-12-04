"""Read-only local-use discovery before retiring owned output payloads.

This is a visibility check, not an ownership or deletion API. A successful scan is
only a snapshot: callers still own serialization with their build lifecycle.
"""

import errno
import json
import math
import os
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

_PROTOCOL_VERSION = 1
_COMMAND_TIMEOUT = 15.0
_MAX_TIMEOUT = 60.0
_MOUNTINFO_MIN_FIELDS = 6
_MOUNTINFO_TAIL_FIELDS = 3
_MAPPING_HEADER_FIELDS = 5
_INSPECT_BATCH = 128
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
    }
)

type _Mount = tuple[str, str, str, list[str]]


class _VisibilityError(Exception):
    """Describe an incomplete scan without retaining private input text."""

    def __init__(self, operation: str, *, permission_denied: bool = False) -> None:
        super().__init__(operation)
        self.operation = operation
        self.permission_denied = permission_denied


def _visibility(operation: str, error: OSError) -> _VisibilityError:
    if error.errno is not None:
        operation = f"{operation} (errno {error.errno})"
    return _VisibilityError(
        operation, permission_denied=error.errno in {errno.EACCES, errno.EPERM}
    )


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


class _Matches:
    """Resolve reference aliases without changing deletion candidate identities."""

    def __init__(self, root: Path, candidates: Sequence[Path]) -> None:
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


def _read_text(path: Path, operation: str) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="surrogateescape")
    except OSError as error:
        raise _visibility(operation, error) from error


def _mount_rows(text: str) -> list[_Mount]:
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
            raise _VisibilityError(operation)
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
            raise _VisibilityError(operation)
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
        raise _VisibilityError(operation, permission_denied=True)


def _scan_mounts(
    matches: _Matches,
    text: str,
    pid: str,
    host_mounts: Mapping[str, list[_Mount]],
) -> None:
    reason = f"mount namespace {pid}"
    for device, root, mountpoint, options in _mount_rows(text):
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
        raise _visibility(operation, error) from error


def _scan_arguments(matches: _Matches, process: Path, cwd: str | None) -> None:
    try:
        arguments = (process / "cmdline").read_bytes().split(b"\0")
    except OSError as error:
        operation = "process argument visibility"
        raise _visibility(operation, error) from error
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
    matches: _Matches, process: Path, *, mappings: bool = True
) -> None:
    pid = process.name
    try:
        # Materializing closes scandir before inspecting this process's fds.
        descriptors = tuple((process / "fd").iterdir())
    except OSError as error:
        operation = "process descriptor visibility"
        raise _visibility(operation, error) from error
    for descriptor in descriptors:
        reference = _read_link(descriptor, "process descriptor visibility")
        if reference is not None:
            matches.add(reference, f"process {pid} open file", canonical=True)
    if not mappings:
        return
    text = _read_text(process / "maps", "process mapping visibility")
    for line in text.splitlines():
        fields = line.split(maxsplit=_MAPPING_HEADER_FIELDS)
        if len(fields) < _MAPPING_HEADER_FIELDS:
            operation = "invalid process mapping visibility"
            raise _VisibilityError(operation)
        if len(fields) > _MAPPING_HEADER_FIELDS:
            matches.add(
                _decode_path(fields[_MAPPING_HEADER_FIELDS]),
                f"process {pid} mapping",
                canonical=True,
            )


def _scan_process(
    matches: _Matches,
    process: Path,
    host_mounts: Mapping[str, list[_Mount]],
    seen_namespaces: set[tuple[str, str | None]],
    *,
    thread: bool = False,
) -> None:
    pid = process.name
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


def _process_disappeared(process: Path, error: _VisibilityError) -> bool:
    cause = error.__cause__
    if isinstance(cause, FileNotFoundError) and not process.exists():
        return True
    if (
        not isinstance(cause, OSError)
        or cause.errno != errno.EINVAL
        or not error.operation.startswith("mount visibility")
    ):
        return False
    # Linux returns EINVAL after an exited task has released its nsproxy. Its
    # zombie entry remains visible until reaped, but owns no filesystem handles.
    text = _read_text(process / "stat", "process state visibility")
    _, closer, fields = text.rpartition(")")
    state = fields.split()
    if not closer or not state:
        operation = "process state visibility"
        raise _VisibilityError(operation)
    return state[0] in {"Z", "X", "x"}


def _scan_process_family(
    matches: _Matches,
    process: Path,
    host_mounts: Mapping[str, list[_Mount]],
    seen_namespaces: set[tuple[str, str | None]],
) -> None:
    _scan_process(matches, process, host_mounts, seen_namespaces)
    try:
        tasks = tuple((process / "task").iterdir())
    except OSError as error:
        operation = "thread inventory visibility"
        raise _visibility(operation, error) from error
    # A thread may unshare its filesystem or mount namespace. Its references
    # are not necessarily represented by the process leader.
    for task in tasks:
        if not task.name.isdecimal() or task.name == process.name:
            continue
        try:
            _scan_process(matches, task, host_mounts, seen_namespaces, thread=True)
        except _VisibilityError as error:
            if _process_disappeared(task, error):
                continue
            raise


def _scan_loops(matches: _Matches, sys_root: Path) -> None:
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
        raise _VisibilityError(operation)
    sources: list[str] = []
    for bind in binds:
        if not isinstance(bind, str) or ":" not in bind:
            operation = "invalid container bind visibility"
            raise _VisibilityError(operation)
        source = bind.split(":", 1)[0]
        if source.startswith("/"):
            sources.append(source)
    return sources


def _container_bind_sources(record: Mapping[str, object]) -> list[str]:
    mounts = record.get("Mounts")
    host = record.get("HostConfig")
    if not isinstance(mounts, list) or not isinstance(host, dict):
        operation = "incomplete container bind visibility"
        raise _VisibilityError(operation)
    sources: list[str] = []
    for mount in mounts:
        if not isinstance(mount, dict) or not isinstance(mount.get("Type"), str):
            operation = "invalid container mount visibility"
            raise _VisibilityError(operation)
        if mount["Type"] == "bind":
            source = mount.get("Source")
            if not isinstance(source, str) or not Path(source).is_absolute():
                operation = "invalid container bind visibility"
                raise _VisibilityError(operation)
            sources.append(source)
    if "Binds" not in host:
        operation = "incomplete container bind visibility"
        raise _VisibilityError(operation)
    sources.extend(_legacy_bind_sources(host["Binds"]))
    return sources


def _scan_local(matches: _Matches, proc_root: Path, sys_root: Path) -> None:
    host_mounts: dict[str, list[_Mount]] = {}
    host_rows = _mount_rows(
        _read_text(proc_root / "self/mountinfo", "host mount visibility")
    )
    _check_proc_inventory(proc_root, host_rows)
    for mount in host_rows:
        host_mounts.setdefault(mount[0], []).append(mount)
    if not host_mounts:
        operation = "empty host mount visibility"
        raise _VisibilityError(operation)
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
        raise _VisibilityError(operation)
    seen_namespaces: set[tuple[str, str | None]] = set()
    for process in processes:
        try:
            _scan_process_family(matches, process, host_mounts, seen_namespaces)
        except _VisibilityError as error:
            # Missing/dead tasks can release their namespace before their proc
            # entry is reaped. Access errors never mean unused.
            if _process_disappeared(process, error):
                continue
            raise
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
            raise _VisibilityError(operation) from error
        if result.returncode != 0:
            operation = "read-only subprocess failed"
            raise _VisibilityError(operation)
        return result.stdout

    def _scan_docker(self, matches: _Matches) -> None:
        if not self.docker:
            operation = "Docker command unavailable"
            raise _VisibilityError(operation)
        identifiers = self._run(
            [*self.docker, "container", "ls", "--all", "--quiet", "--no-trunc"]
        ).split()
        if any(
            _CONTAINER_ID.fullmatch(identifier) is None for identifier in identifiers
        ):
            operation = "invalid container inventory"
            raise _VisibilityError(operation)
        for start in range(0, len(identifiers), _INSPECT_BATCH):
            batch = identifiers[start : start + _INSPECT_BATCH]
            try:
                records: object = json.loads(
                    self._run([*self.docker, "container", "inspect", *batch])
                )
            except ValueError as error:
                operation = "invalid container inspection"
                raise _VisibilityError(operation) from error
            if not isinstance(records, list) or len(records) != len(batch):
                operation = "incomplete container inspection"
                raise _VisibilityError(operation)
            seen: set[str] = set()
            for record in records:
                if not isinstance(record, dict):
                    operation = "invalid container inspection"
                    raise _VisibilityError(operation)
                identifier = record.get("Id")
                if (
                    not isinstance(identifier, str)
                    or identifier not in batch
                    or identifier in seen
                ):
                    operation = "incomplete container inspection"
                    raise _VisibilityError(operation)
                seen.add(identifier)
                for source in _container_bind_sources(record):
                    matches.add(source, "container bind", broad=True)

    def _privileged_scan(self, candidates: Sequence[Path]) -> dict[Path, str]:
        request = json.dumps(
            {
                "version": _PROTOCOL_VERSION,
                "root": str(self.root.resolve()),
                "candidates": [str(path) for path in candidates],
                "proc_root": str(self.proc_root.resolve()),
                "sys_root": str(self.sys_root.resolve()),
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
            raise _VisibilityError(operation) from error
        if (
            not isinstance(response, dict)
            or set(response) != {"version", "protected", "unknown"}
            or type(response["version"]) is not int
            or response["version"] != _PROTOCOL_VERSION
        ):
            operation = "invalid privileged visibility response"
            raise _VisibilityError(operation)
        unknown = response["unknown"]
        if unknown is not None:
            operation = "privileged process/mount/loop visibility incomplete"
            safe_operation = _safe_visibility_operation(unknown)
            if safe_operation is not None:
                operation = f"privileged {safe_operation}"
            raise _VisibilityError(operation)
        entries = response["protected"]
        if not isinstance(entries, list):
            operation = "invalid privileged visibility response"
            raise _VisibilityError(operation)
        protected: dict[Path, str] = {}
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {"index", "reason"}:
                operation = "invalid privileged visibility response"
                raise _VisibilityError(operation)
            index, reason = entry["index"], entry["reason"]
            if (
                type(index) is not int
                or not 0 <= index < len(candidates)
                or not isinstance(reason, str)
                or _REASON.fullmatch(reason) is None
            ):
                operation = "invalid privileged visibility response"
                raise _VisibilityError(operation)
            protected[candidates[index]] = reason
        return protected

    def protected(self, candidates: Sequence[Path]) -> dict[Path, str]:
        """Return candidate-keyed reasons; incomplete visibility defers all.

        Matching resolves symlinks but the returned keys remain the original
        paths. The caller must separately prove ownership and refuse symlink
        deletion escapes. Diagnostics never contain command lines or environment.
        """
        if not candidates:
            return {}
        try:
            matches = _Matches(self.root, candidates)
            self._scan_docker(matches)
            try:
                _scan_local(matches, self.proc_root, self.sys_root)
            except _VisibilityError as error:
                if not error.permission_denied:
                    raise
                matches.protected.update(self._privileged_scan(candidates))
        except _VisibilityError as error:
            return dict.fromkeys(candidates, f"unknown use: {error.operation}")
        except (OSError, RuntimeError, ValueError) as error:
            # Resolving aliases can itself fail through inaccessible directories
            # or symlink loops. No exception text or private path is reported.
            return dict.fromkeys(
                candidates, f"unknown use: path visibility ({type(error).__name__})"
            )
        return matches.protected


def _helper_request(request: object) -> tuple[Path, list[Path], Path, Path]:
    if (
        not isinstance(request, dict)
        or set(request) != {"version", "root", "candidates", "proc_root", "sys_root"}
        or type(request["version"]) is not int
        or request["version"] != _PROTOCOL_VERSION
    ):
        operation = "invalid visibility request"
        raise _VisibilityError(operation)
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
        raise _VisibilityError(operation)
    if not isinstance(candidates, list) or any(
        not isinstance(path, str) for path in candidates
    ):
        operation = "invalid visibility request"
        raise _VisibilityError(operation)
    paths = [Path(path) for path in candidates if isinstance(path, str)]
    return Path(root), paths, Path(proc), Path(system)


def _helper_main() -> int:
    """Serve one versioned JSON request, scanning proc/sys without Docker."""
    try:
        root, paths, proc, system = _helper_request(json.load(sys.stdin))
        matches = _Matches(root, paths)
        _scan_local(matches, proc, system)
        response: dict[str, object] = {
            "version": _PROTOCOL_VERSION,
            "protected": [
                {"index": index, "reason": matches.protected[path]}
                for index, path in enumerate(paths)
                if path in matches.protected
            ],
            "unknown": None,
        }
    except _VisibilityError as error:
        response = {
            "version": _PROTOCOL_VERSION,
            "protected": [],
            "unknown": error.operation,
        }
    except (ValueError, OSError, RuntimeError):
        response = {
            "version": _PROTOCOL_VERSION,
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
