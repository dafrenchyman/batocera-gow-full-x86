"""Durable build selection and conservative retirement of owned output payloads."""

import fcntl
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.host.output_references import ReferenceScanner

ASSEMBLY_PAYLOADS = (
    "stock-root.tar",
    "stock-share.tar",
    "release.img",
    "fat",
    "root",
    "batocera",
    "rufomaculata",
    "share-inventory-root",
    "guestfs-cache",
    "tmp",
)
PACKAGE_PAYLOADS = ("final-root.tar", "root", "tmp")
VERIFICATION_PAYLOADS = ("image-save.tar", "filesystem-layer.tar", "unpacked", "tmp")
PAYLOAD_CONTRACTS = (
    ("assembly-", ASSEMBLY_PAYLOADS, "assembly-manifest.json", "stock_paths"),
    ("packaging-", PACKAGE_PAYLOADS, "package-manifest.json", "verified_stock_paths"),
    (
        "verification-",
        VERIFICATION_PAYLOADS,
        "inventory-verification.json",
        "verified_stock_paths",
    ),
)


def read_record(path: Path) -> dict[str, object]:
    """Read a compact record without accepting a non-object JSON value."""
    value: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        message = "Build evidence must be a JSON object"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _sync_tree(directory: Path) -> None:
    for path in directory.rglob("*"):
        if path.is_symlink():
            continue
        if path.is_dir():
            _sync_directory(path)
        elif path.is_file():
            with path.open("rb") as stream:
                os.fsync(stream.fileno())
    _sync_directory(directory)


def atomic_record(path: Path, value: object) -> None:
    """Commit owner-only JSON with file and directory durability before returning."""
    if path.is_symlink():
        message = "Build evidence must not replace an existing symlink"
        raise ValueError(message)
    temporary = path.with_name(path.name + ".partial-" + uuid.uuid4().hex)
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            temporary.chmod(0o600)
            json.dump(value, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
        _sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def evidence_directory(root: Path, manifest: Path) -> Path:
    """Resolve a build's immutable evidence, retaining legacy explicit selections.

    The record contains a project-relative path, not an alternate source root.
    Symlinks and destinations outside this project's output are refused.
    """
    if not manifest.exists():
        return manifest.parent
    value = read_record(manifest).get("evidence_root")
    if value is None:
        return manifest.parent
    if not isinstance(value, str):
        message = "Invalid build evidence root"
        raise ValueError(message)  # noqa: TRY004 - malformed persisted evidence.
    relative = Path(value)
    directory = root / relative
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not directory.is_relative_to(root / "output/gow-full-x86")
    ):
        message = "Build evidence escapes owned output"
        raise ValueError(message)
    for path in (directory, *directory.parents):
        if path == root:
            break
        if path.is_symlink():
            message = "Build evidence root must not traverse symlinks"
            raise ValueError(message)
    return directory


class OutputRetention:
    """Own selection records, never Docker images or inputs outside build output."""

    def __init__(
        self, root: Path, docker: list[str], environment: Mapping[str, str]
    ) -> None:
        """Borrow invocation settings and restrict all mutation to normal output."""
        self.root: Path = root
        self.output: Path = root / "output/gow-full-x86"
        self.references: ReferenceScanner = ReferenceScanner(root, docker, environment)
        self.docker: list[str] = list(docker)
        self.environment: dict[str, str] = dict(environment)
        self.builder: str | None = None

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Refuse competing builds instead of overwriting another attempt's work."""
        if self.output.is_symlink() or (self.root / "output").is_symlink():
            message = "Build output must not traverse symlinks"
            raise ValueError(message)
        self.output.mkdir(parents=True, exist_ok=True)
        lock = self.output / ".build.lock"
        if lock.is_symlink():
            message = "Build lock must be a real owned file"
            raise ValueError(message)
        for name in ("build-manifest.json", "images", "retention-report.json"):
            if (self.output / name).is_symlink():
                message = "Build selection/evidence must not be symlinked"
                raise ValueError(message)
        with lock.open("a", encoding="utf-8") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                message = "Another build owns this output; no attempt started"
                raise RuntimeError(message) from error
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def attempt(self) -> Path:
        """Allocate fresh staging, so retired or corrupt historical caches are inert."""
        directory = self.output / ("attempt-" + uuid.uuid4().hex)
        directory.mkdir(mode=0o700)
        atomic_record(
            directory / ".build-owner.json",
            {"schema": 1, "owner": "batocera-gow-build", "attempt": directory.name},
        )
        return directory

    def preserve_previous(self) -> None:
        """Snapshot legacy evidence without inventing a retired last-good archive."""
        canonical = self.output / "build-manifest.json"
        if not canonical.exists():
            return
        manifest = read_record(canonical)
        image = manifest.get("image_id")
        if (
            manifest.get("status") != "success"
            or not isinstance(image, str)
            or re.fullmatch(r"sha256:[a-f0-9]{64}", image) is None
        ):
            message = "Existing build selection is invalid; preserve it for diagnosis"
            raise ValueError(message)
        images = self.output / "images"
        if images.is_symlink():
            message = "Retained image evidence must not traverse symlinks"
            raise ValueError(message)
        images.mkdir(mode=0o700, exist_ok=True)
        if "evidence_root" in manifest:
            directory = evidence_directory(self.root, canonical)
        else:
            directory = images / image.removeprefix("sha256:")
            if directory.is_symlink():
                message = "Retained image evidence must not traverse symlinks"
                raise ValueError(message)
            if not directory.exists():
                self._snapshot_legacy(directory, manifest)
            retained = read_record(directory / "build-manifest.json")
            expected = {
                **manifest,
                "evidence_root": directory.relative_to(self.root).as_posix(),
            }
            if retained != expected:
                message = "Retained image evidence does not match canonical selection"
                raise ValueError(message)
            manifest = retained
        publication = self.output / "publication-manifest.json"
        if publication.is_file() and not publication.is_symlink():
            value = read_record(publication)
            if value.get("image_id") == image:
                atomic_record(directory / "publication-manifest.json", value)
        atomic_record(images / (image.removeprefix("sha256:") + ".json"), manifest)

    def _snapshot_legacy(
        self,
        directory: Path,
        manifest: dict[str, object],
    ) -> None:
        """Install compact evidence only after a complete legacy snapshot."""
        with tempfile.TemporaryDirectory(
            prefix=".evidence-", dir=directory.parent
        ) as raw:
            temporary = Path(raw)
            self._copy_legacy(temporary, directory, manifest)
            _sync_tree(temporary)
            temporary.replace(directory)
            _sync_directory(directory.parent)

    def _copy_legacy(
        self,
        directory: Path,
        selected: Path,
        manifest: dict[str, object],
    ) -> None:
        """Copy compact inputs, never a retired root archive."""
        for name in (
            "stock-manifest.json",
            "builder-manifest.json",
            "bridge-manifest.json",
            "bridge.env",
        ):
            source = self.output / name
            if source.is_file() and not source.is_symlink():
                shutil.copyfile(source, directory / name)
        runtime = self.output / "runtime"
        if runtime.is_dir() and not runtime.is_symlink():
            shutil.copytree(runtime, directory / "runtime", symlinks=True)
        preservation = manifest.get("preservation")
        if isinstance(preservation, dict):
            report = preservation.get("report")
            if (
                isinstance(report, str)
                and not Path(report).is_absolute()
                and ".." not in Path(report).parts
            ):
                source = self.output / report
                if not source.resolve().is_relative_to(self.output):
                    message = "Legacy preservation evidence escapes owned output"
                    raise ValueError(message)
                if source.is_file() and not source.is_symlink():
                    target = directory / report
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
        manifest["evidence_root"] = selected.relative_to(self.root).as_posix()
        atomic_record(directory / "build-manifest.json", manifest)

    def promote(self, directory: Path, manifest: dict[str, object]) -> None:
        """Commit complete per-image evidence before atomically selecting the image."""
        # Flush the final archive and compact evidence before publishing a durable
        # selection. No image-save copy is needed to make the layer recoverable.
        _sync_tree(directory)
        manifest["evidence_root"] = directory.relative_to(self.root).as_posix()
        atomic_record(directory / "build-manifest.json", manifest)
        canonical = self.output / "build-manifest.json"
        previous = read_record(canonical) if canonical.exists() else None
        try:
            atomic_record(canonical, manifest)
        except OSError:
            # A failed directory fsync can occur after replacement. Restore the
            # old selection before allowing candidate cleanup.
            if canonical.exists() and read_record(canonical) == manifest:
                if previous is None:
                    canonical.unlink()
                else:
                    atomic_record(canonical, previous)
            raise

    def _payloads(self) -> tuple[dict[Path, str], dict[Path, str]]:
        """Identify exact generated names using ownership markers or old manifests."""
        candidates: dict[Path, str] = {}
        refused: dict[Path, str] = {}
        directories: list[tuple[Path, bool]] = [(self.output, False)]
        for child in self.output.iterdir():
            if (
                not child.name.startswith("attempt-")
                or child.is_symlink()
                or not child.is_dir()
            ):
                continue
            marker_path = child / ".build-owner.json"
            if marker_path.is_symlink():
                continue
            try:
                marker = read_record(marker_path)
                owned = marker == {
                    "schema": 1,
                    "owner": "batocera-gow-build",
                    "attempt": child.name,
                }
            except (OSError, ValueError):
                owned = False
            if owned:
                directories.append((child, True))
        for base, owned in directories:
            bridge = base / "bridge.tar"
            if owned and bridge.is_symlink():
                refused[bridge] = "symlink-preserved"
            elif owned and bridge.exists():
                candidates[bridge] = "intermediate"
            for child in base.iterdir():
                found, protected = self._generation_payloads(child, owned=owned)
                candidates.update(found)
                refused.update(protected)
        return candidates, refused

    @staticmethod
    def _legacy_owned(path: Path, key: str) -> bool:
        if path.is_symlink():
            return False
        try:
            value = read_record(path).get(key)
        except (OSError, ValueError):
            return False
        return type(value) is int and value >= 0

    @staticmethod
    def _generation_payloads(
        directory: Path,
        *,
        owned: bool,
    ) -> tuple[dict[Path, str], dict[Path, str]]:
        contract = next(
            (item for item in PAYLOAD_CONTRACTS if directory.name.startswith(item[0])),
            None,
        )
        if contract is None:
            return {}, {}
        if directory.is_symlink():
            return {}, {directory: "symlink-preserved"}
        if not directory.is_dir():
            return {}, {}
        _prefix, names, record, key = contract
        recognized = owned or OutputRetention._legacy_owned(directory / record, key)
        candidates: dict[Path, str] = {}
        refused: dict[Path, str] = {}
        for name in names:
            path = directory / name
            if not path.exists() and not path.is_symlink():
                if recognized and path.suffix == ".tar":
                    candidates[path] = "absent"
                continue
            if not recognized:
                refused[path] = "unproven-ownership"
            elif path.is_symlink():
                refused[path] = "symlink-preserved"
            elif path.is_dir() and not owned:
                refused[path] = "legacy-extraction-ownership-unknown"
            else:
                candidates[path] = (
                    "final" if name == "final-root.tar" else "intermediate"
                )
        return candidates, refused

    def _remove(self, path: Path) -> None:
        """Remove a proven-unused payload, delegating root-owned bytes narrowly."""
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            message = "Generated payload changed type before retirement"
            raise OSError(message)
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except PermissionError:
            if self.builder is None or path.is_symlink():
                raise
            if self.references.protected([path]):
                raise
            subprocess.run(  # noqa: S603 - trusted Docker argv and exact owned direct child.
                [
                    *self.docker,
                    "run",
                    "--rm",
                    "--network=none",
                    "--mount",
                    f"type=bind,src={path.parent},dst=/work",
                    self.builder,
                    "retire",
                    "--output",
                    "/work",
                    "--name",
                    path.name,
                    "--inside",
                ],
                cwd=self.root,
                env=self.environment,
                check=True,
                timeout=120,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def retire_intermediates(self, directory: Path) -> None:
        """Release this attempt's reference inputs after image verification."""
        candidates, _refused = self._payloads()
        paths = [
            path
            for path, kind in candidates.items()
            if directory in path.parents and kind == "intermediate"
        ]
        protected = self.references.protected(paths) if paths else {}
        outcomes: dict[str, str] = {}
        for path in paths:
            reason = protected.get(path)
            if reason is None:
                try:
                    self._remove(path)
                except (OSError, subprocess.SubprocessError):
                    reason = "deletion-failed"
            outcomes[path.relative_to(directory).as_posix()] = reason or "retired"
        atomic_record(directory / "intermediate-retention.json", outcomes)

    def _current_artifact(self) -> Path | None:
        canonical = self.output / "build-manifest.json"
        if not canonical.exists():
            return None
        selected = read_record(canonical)
        artifact = selected.get("artifact")
        if isinstance(artifact, dict) and isinstance(artifact.get("path"), str):
            relative = Path(artifact["path"])
            path = self.root / relative
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or not path.is_relative_to(self.output)
            ):
                message = "Selected archive escapes owned output"
                raise ValueError(message)
            return path
        # Legacy records omit archive availability. Preserve a matching existing
        # archive, but never manufacture one to stand in for retired bytes.
        tag = str(selected.get("local_image", "")).rsplit(":", 1)[-1]
        legacy = self.output / ("packaging-" + tag) / "final-root.tar"
        return legacy if legacy.is_file() and not legacy.is_symlink() else None

    def _availability_targets(
        self,
        candidates: Mapping[Path, str],
        refused: dict[Path, str],
    ) -> list[Path]:
        targets: list[Path] = []
        for parent in {path.parent for path in candidates}:
            if parent == self.output or parent.is_symlink() or not parent.is_dir():
                continue
            target = parent / "artifact-availability.json"
            if target.is_symlink():
                refused[target] = "symlink-preserved"
            elif target.exists() and not self._availability_record(target):
                refused[target] = "unproven-availability-record"
            else:
                targets.append(target)
        return targets

    @staticmethod
    def _availability_record(path: Path) -> bool:
        try:
            value = read_record(path)
        except (OSError, ValueError):
            return False
        return value.get("schema") == 1 and isinstance(value.get("artifacts"), dict)

    def settle(
        self,
        *,
        current: Path | None = None,
        failed_attempt: Path | None = None,
    ) -> dict[str, object]:
        """Retire proven unused payloads and record remaining availability truthfully.

        A successful build and complete retention are separate outcomes. A failed
        scan or deletion preserves bytes and reports a deferral, never a pass.
        """
        candidates, refused = self._payloads()
        availability_targets = self._availability_targets(candidates, refused)
        if current is None:
            current = self._current_artifact()
        present = [path for path in candidates if path.exists()]
        protected = self.references.protected(present) if present else {}
        outcomes: dict[str, dict[str, object]] = {}
        for path, kind in candidates.items():
            relative = path.relative_to(self.output).as_posix()
            if kind == "absent":
                outcomes[relative] = {
                    "kind": kind,
                    "available": False,
                    "disposition": "absent",
                }
                continue
            reason = "current" if path == current else protected.get(path)
            if (
                reason is None
                and failed_attempt is not None
                and failed_attempt not in path.parents
            ):
                reason = "not-owned-by-failed-attempt"
            if reason is None:
                try:
                    self._remove(path)
                except (OSError, subprocess.SubprocessError):
                    reason = "deletion-failed"
            outcomes[relative] = {
                "kind": kind,
                "available": path.exists(),
                "disposition": reason or "retired",
            }
        for path, reason in refused.items():
            outcomes[path.relative_to(self.output).as_posix()] = {
                "available": path.exists() or path.is_symlink(),
                "disposition": reason,
            }
        deferred = any(
            value["disposition"] not in ("current", "retired", "absent")
            for value in outcomes.values()
        )
        report: dict[str, object] = {
            "schema": 1,
            "status": "deferred" if deferred else "complete",
            "one_current_output": not deferred,
            "current": current.relative_to(self.output).as_posix()
            if current is not None
            else None,
            "current_available": current is not None and current.is_file(),
            "payloads": outcomes,
        }
        for target in availability_targets:
            availability = {
                name: value
                for name, value in outcomes.items()
                if (self.output / name).parent == target.parent
            }
            atomic_record(target, {"schema": 1, "artifacts": availability})
        atomic_record(self.output / "retention-report.json", report)
        return report
