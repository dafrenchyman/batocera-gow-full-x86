"""Actor-root alias resolution and inspected injected-source mount joins."""

import os
import re
import stat
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .actor import file_identity, read_proc
from .contract import ProviderError, provider_failure

_MAX_SOURCE_ENTRIES = 16384
_MAX_LINKS = 40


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


def process_mounts(pid: int) -> list[Mount]:
    """Read the selected actor's kernel mount provenance."""
    result: list[Mount] = []
    for line in read_proc(Path(f"/proc/{pid}/mountinfo")).decode("utf-8").splitlines():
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


def mount_for(path: str, mounts: Sequence[Mount]) -> Mount:
    """Require the most specific observed mount containing the object."""
    candidates = [
        mount for mount in mounts if PurePosixPath(path).is_relative_to(mount.point)
    ]
    if not candidates:
        message = "Mapped provider has no kernel mount provenance"
        raise ProviderError(message)
    return max(candidates, key=lambda mount: len(mount.point))


def _walk_error(error: OSError) -> None:
    raise error


def source_index(
    views: Sequence[SourceView], root: Path
) -> tuple[dict[tuple[int, int], dict[str, object]], list[dict[str, object]]]:
    """Index bounded inspected source identities and optional namespace aliases."""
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
                        "root_identity": file_identity(source_info),
                    }
                elif stat.S_ISLNK(info.st_mode):
                    alias: dict[str, object] = {
                        "path": target,
                        "target": str(source.readlink()),
                    }
                    try:
                        alias["resolved_identity"] = file_identity(
                            namespace_path(root, target).stat()
                        )
                    except (OSError, ProviderError) as error:
                        alias["status"] = "unresolved-optional-alias"
                        alias["failure"] = provider_failure(
                            "resolve-optional-source-alias", error
                        )
                    aliases.append(alias)
    return index, aliases
