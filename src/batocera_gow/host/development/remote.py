"""Stdlib-only pinned snapshot upload and retirement inside owned test state."""

import base64
import json
import os
import re
import shutil
import stat
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path, PurePosixPath

MAX_BYTES = 64 * 1024 * 1024
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_FILES = 4096
_MAX_PATH_PARTS = 16
_MAX_PATH_BYTES = 512
_MAX_MARKER_BYTES = 65536


def bind_sources(containers: Sequence[Mapping[str, object]]) -> list[Path]:
    """Resolve every observed bind, refusing incomplete or inaccessible paths."""
    result: list[Path] = []
    for container in containers:
        mounts = container.get("Mounts")
        if not isinstance(mounts, list):
            message = "Snapshot consumer visibility is incomplete"
            raise TypeError(message)
        for value in mounts:
            if not isinstance(value, dict) or value.get("Type") not in (
                "bind",
                "volume",
                "tmpfs",
            ):
                message = "Snapshot mount type is unavailable"
                raise TypeError(message)
            if value.get("Type") != "bind":
                continue
            source = value.get("Source")
            if not isinstance(source, str) or not Path(source).is_absolute():
                message = "Snapshot bind source is unavailable"
                raise TypeError(message)
            result.append(Path(source).resolve(strict=True))
    return result


class SnapshotUpload:
    """A fresh frozen source tree under an already authenticated run home.

    The native operation owner must revalidate its run-home/control pins before
    each call. This class accepts only relative regular files, not archives.
    """

    def __init__(self, home: Path, identifier: str) -> None:
        """Bind one upload to its authenticated run home and snapshot identity."""
        if re.fullmatch(r"[a-f0-9]{32}", identifier) is None:
            message = "Invalid development snapshot identity"
            raise ValueError(message)
        self.identifier = identifier
        self.path = home / ".native-control" / ("development-" + identifier)
        self.receipt = home / ".native-control" / "development-state.json"
        self.pending: Path = self.path / "upload-entered"

    def checked(self) -> dict[str, object]:
        """Read the receipt only after verifying original upload ownership/pins."""
        info = self.path.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o077
        ):
            message = "Snapshot upload ownership changed"
            raise ValueError(message)
        if self.receipt.is_symlink():
            message = "Unsafe snapshot upload receipt"
            raise ValueError(message)
        value = json.loads(self.receipt.read_text(encoding="utf-8"))
        if (
            not isinstance(value, dict)
            or value.get("snapshot") != self.identifier
            or value.get("directory") != [info.st_dev, info.st_ino]
        ):
            message = "Snapshot upload pin changed"
            raise ValueError(message)
        return value

    def _save(self, value: Mapping[str, object]) -> None:
        temporary = self.receipt.with_suffix(".new")
        descriptor = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(self.receipt)
        self._sync(self.receipt.parent)

    def begin(self) -> dict[str, object]:
        """Allocate exclusively before upload or any Docker creation."""
        if self.receipt.exists() or self.receipt.is_symlink():
            message = "Snapshot upload already exists"
            raise ValueError(message)
        self.path.mkdir(mode=0o700)
        (self.path / "runtime").mkdir(mode=0o700)
        info = self.path.stat()
        value: dict[str, object] = {
            "snapshot": self.identifier,
            "directory": [info.st_dev, info.st_ino],
            "files": [],
            "bytes": 0,
            "frozen": False,
        }
        self._save(value)
        return {"path": str(self.path / "runtime"), "snapshot": self.identifier}

    def _idle(self) -> None:
        if self.pending.exists() or self.pending.is_symlink():
            message = "Previous snapshot upload batch is unsettled"
            raise ValueError(message)

    @staticmethod
    def _sync(directory: Path) -> None:
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _prepare_files(
        self, files: Sequence[Mapping[str, object]], value: Mapping[str, object]
    ) -> tuple[list[tuple[str, bytes, bool]], list[str], int]:
        names_value, total = value.get("files"), value.get("bytes")
        if (
            value.get("frozen") is not False
            or not isinstance(names_value, list)
            or not all(isinstance(name, str) for name in names_value)
            or type(total) is not int
        ):
            message = "Snapshot upload is frozen or malformed"
            raise ValueError(message)
        names = [str(name) for name in names_value]
        known = set(names)
        prepared: list[tuple[str, bytes, bool]] = []
        for entry in files:
            name, encoded = entry.get("name"), entry.get("content")
            if not isinstance(name, str) or not isinstance(encoded, str):
                message = "Invalid snapshot upload file"
                raise TypeError(message)
            relative = PurePosixPath(name)
            if (
                relative.is_absolute()
                or str(relative) != name
                or ".." in relative.parts
                or not relative.parts
                or len(relative.parts) > _MAX_PATH_PARTS
                or len(name.encode()) > _MAX_PATH_BYTES
                or name in known
                or len(known) >= MAX_FILES
            ):
                message = "Unsafe, duplicate or oversized snapshot upload path"
                raise ValueError(message)
            if len(encoded) > (MAX_FILE_BYTES + 2) // 3 * 4:
                message = "Snapshot upload file exceeds allowance"
                raise ValueError(message)
            data = base64.b64decode(encoded, validate=True)
            total += len(data)
            if len(data) > MAX_FILE_BYTES or total > MAX_BYTES:
                message = "Snapshot upload exceeds allowance"
                raise ValueError(message)
            known.add(name)
            names.append(name)
            prepared.append((name, data, entry.get("executable") is True))
        return prepared, names, total

    def put(self, files: Sequence[Mapping[str, object]]) -> dict[str, object]:
        """Prevalidate a whole bounded batch; incomplete writes poison its stage."""
        value = self.checked()
        self._idle()
        prepared, names, total = self._prepare_files(files, value)
        descriptor = os.open(
            self.pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
        )
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(b"snapshot-upload-entered\n")
            stream.flush()
            os.fsync(stream.fileno())
        self._sync(self.path)
        # This checkpoint stays after any write/publication failure or process
        # death. No later put/freeze can reuse that uncertain partial batch.
        for name, data, executable in prepared:
            target = self.path / "runtime" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(
                target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
            )
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            target.chmod(0o555 if executable else 0o444)
        value.update(files=names, bytes=total)
        self._save(value)
        self.pending.unlink()
        self._sync(self.path)
        return {"files": len(names), "bytes": total, "frozen": False}

    def freeze(self, expected: Sequence[str]) -> dict[str, object]:
        """Publish readonly completion only for the full settled uploaded set."""
        value = self.checked()
        self._idle()
        uploaded = value.get("files")
        if not isinstance(uploaded, list):
            message = "Snapshot upload file inventory is unavailable"
            raise TypeError(message)
        if (
            value.get("frozen") is not False
            or len(set(expected)) != len(expected)
            or set(uploaded) != set(expected)
        ):
            message = "Snapshot upload is incomplete or already frozen"
            raise ValueError(message)
        runtime = self.path / "runtime"
        actual: list[str] = []
        total = 0
        for path in runtime.rglob("*"):
            info = path.lstat()
            if (
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.geteuid()
                and not info.st_mode & 0o222
            ):
                actual.append(path.relative_to(runtime).as_posix())
                total += info.st_size
            elif not stat.S_ISDIR(info.st_mode):
                message = "Snapshot upload has an unsafe or unsettled member"
                raise ValueError(message)
        if set(actual) != set(expected) or total != value.get("bytes"):
            message = "Snapshot upload filesystem differs from its settled inventory"
            raise ValueError(message)
        marker: object = json.loads(
            (runtime / ".development-snapshot.json").read_text(encoding="utf-8")
        )
        if (
            not isinstance(marker, dict)
            or marker.get("snapshot") != self.identifier
            or marker.get("mode") != "development"
        ):
            message = "Snapshot upload marker differs"
            raise ValueError(message)
        for child in sorted(runtime.rglob("*"), reverse=True):
            if child.is_dir():
                child.chmod(0o555)
        runtime.chmod(0o555)
        value["frozen"] = True
        self._save(value)
        return {
            "snapshot": self.identifier,
            "path": str(runtime),
            "frozen": True,
            "files": len(expected),
        }

    def retire(
        self,
        containers: Sequence[Mapping[str, object]],
        *,
        check_nonuse: Callable[[], None] | None = None,
    ) -> dict[str, object]:
        """Remove after fresh complete non-use, repeated immediately before unlink.

        A fixed native owner may supply its full kernel/process/Docker observer.
        Without that observer, unresolved bind paths remain protective.
        """
        self.checked()
        pin = self.path.stat()
        if check_nonuse is None:
            for path in bind_sources(containers):
                if (
                    path == self.path
                    or path.is_relative_to(self.path)
                    or self.path.is_relative_to(path)
                ):
                    message = "Container still references development snapshot"
                    raise ValueError(message)
        else:
            check_nonuse()
        for child in self.path.rglob("*"):
            if child.is_dir():
                child.chmod(0o700)
        self.checked()
        current = self.path.stat()
        if (current.st_dev, current.st_ino) != (pin.st_dev, pin.st_ino):
            message = "Original development snapshot changed before retirement"
            raise ValueError(message)
        if check_nonuse is not None:
            check_nonuse()
        shutil.rmtree(self.path)
        self.receipt.unlink()
        return {"snapshot": self.identifier, "removed": True, "non_use_verified": True}


def _mount_source(
    mount: object, host_root: Path
) -> tuple[str, str, Path, PurePosixPath]:
    if (
        not isinstance(mount, dict)
        or set(mount) != {"source", "destination", "mode"}
        or mount.get("mode") != "ro"
    ):
        message = "Development bind is not a generated readonly mount"
        raise ValueError(message)
    source, destination = mount.get("source"), mount.get("destination")
    if (
        not isinstance(source, str)
        or not isinstance(destination, str)
        or any(
            character in source + destination for character in (":", ",", "\n", "\x00")
        )
    ):
        message = "Unsafe development mount path"
        raise ValueError(message)
    path, target = Path(source), PurePosixPath(destination)
    if (
        path.resolve(strict=True) != path
        or not path.is_relative_to(host_root / "test-runs")
        or target.parent != PurePosixPath("/opt/gow-full-x86")
    ):
        message = "Development mount is outside its precise owned layout"
        raise ValueError(message)
    return source, destination, path, target


def _admit_frozen_snapshot(
    runtime: Path | None, identifier: str, admitted: Sequence[Mapping[str, str]]
) -> None:
    if (
        runtime is None
        or runtime.name != "runtime"
        or runtime.parent.name != "development-" + identifier
        or runtime.parent.parent.name != ".native-control"
    ):
        message = "Development snapshot layout differs"
        raise ValueError(message)
    upload = SnapshotUpload(runtime.parents[2], identifier)
    if upload.checked().get("frozen") is not True:
        message = "Development snapshot upload is not frozen"
        raise ValueError(message)
    marker_path = runtime / ".development-snapshot.json"
    if marker_path.stat().st_size > _MAX_MARKER_BYTES:
        message = "Development snapshot marker exceeds allowance"
        raise ValueError(message)
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    expected = marker.get("mounts")
    destinations = [mount["destination"] for mount in admitted]
    if (
        marker.get("snapshot") != identifier
        or not isinstance(expected, list)
        or len(destinations) != len(set(destinations))
        or set(expected) != set(destinations)
    ):
        message = "Development binds do not match the complete frozen snapshot"
        raise ValueError(message)
    preserved = {
        "stock-share.tar",
        "bridge.env",
        "image-selection.json",
        "native-parent-input",
        "parent-input",
        "windows-support",
        ".build-inputs",
        "runtime-inputs.json",
    }
    if any(
        PurePosixPath(destination).name in preserved for destination in destinations
    ):
        message = "Development binds hide generated or compiled image support"
        raise ValueError(message)


def admit_snapshot_mounts(
    *, host_root: Path, mode: object, identifier: object, mounts: object
) -> list[dict[str, str]]:
    """Admit only a complete frozen upload in the configured owned test root."""
    if mode == "packaged":
        if identifier is not None or mounts not in (None, [], ()):
            message = "Packaged execution refuses development mounts"
            raise ValueError(message)
        return []
    if (
        mode != "development"
        or not isinstance(identifier, str)
        or not isinstance(mounts, list)
        or not mounts
    ):
        message = "Development execution requires an admitted snapshot"
        raise ValueError(message)
    admitted: list[dict[str, str]] = []
    runtime: Path | None = None
    for mount in mounts:
        source, destination, path, target = _mount_source(mount, host_root)
        if runtime is None:
            runtime = path.parent
        if path.parent != runtime or path.name != target.name:
            message = "Development mounts mix source snapshots"
            raise ValueError(message)
        info = path.lstat()
        if (
            info.st_uid != os.geteuid()
            or info.st_mode & 0o222
            or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode))
        ):
            message = "Development mount is not frozen regular project content"
            raise ValueError(message)
        admitted.append({"source": source, "destination": destination, "mode": "ro"})
    _admit_frozen_snapshot(runtime=runtime, identifier=identifier, admitted=admitted)
    return admitted
