"""Durable build selection and conservative retirement of owned output payloads."""

import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.host.output_references import ReferenceScanner
from batocera_gow.provenance import project_mounts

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
PACKAGE_PAYLOADS = (
    "final-root.tar",
    "dependency.tar",
    "compiled.tar",
    "project.tar",
    "root",
    "tmp",
    "staging",
)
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
_WORKING_PROFILES = (("43.1", "generic"), ("44", "v3"))
_PIN_PARTS = 5
_RETIREMENT_INTENT = "payload-retirement-intent.json"
_RETIREMENT_OUTCOME = "payload-retirement-outcome.json"
_PUBLIC_GENERATION = re.compile(
    r"assembly-[0-9a-f]{32}|verification-[a-z0-9_]{8}|"
    r"packaging-batocera-v(?:43\.1-generic|44-v3)-build-[0-9a-f]{32}"
)


def public_payload_name(value: object) -> str | None:
    """Name only canonical generated relative paths in a public cleanup report."""
    if not isinstance(value, str):
        return None
    parts = value.split("/")
    has_attempt = re.fullmatch(r"attempt-[0-9a-f]{32}", parts[0]) is not None
    if has_attempt:
        parts = parts[1:]
    if len(parts) == 1 and has_attempt and _standalone_mode(parts[0]) is not None:
        return value
    if len(parts) not in (1, 2) or not _PUBLIC_GENERATION.fullmatch(parts[0]):
        return None
    if len(parts) == 1 or any(
        parts[0].startswith(prefix) and parts[1] in names
        for prefix, names, _record, _key in PAYLOAD_CONTRACTS
    ):
        return value
    return None


class CommittedPromotionError(OSError):
    """Canonical promotion is durable, but the per-profile update did not settle."""


def _profile(manifest: Mapping[str, object]) -> str | None:
    release, variant = manifest.get("release"), manifest.get("cpu_variant")
    if (release, variant) not in _WORKING_PROFILES:
        return None
    return "batocera-v" + str(release) + "-" + str(variant)


def _standalone_mode(name: str) -> int | None:
    if name == "bridge.tar":
        return stat.S_IFREG
    if re.fullmatch(r"(?:windows-support|parent-support)-[0-9a-f]{32}", name):
        return stat.S_IFDIR
    return None


def _standalone_disposition(path: Path) -> str:
    try:
        mode = stat.S_IFMT(path.lstat().st_mode)
    except FileNotFoundError:
        return "absent"
    if mode == stat.S_IFLNK:
        return "symlink-preserved"
    return "intermediate" if mode == _standalone_mode(path.name) else "unexpected-type"


def _available(path: Path) -> bool:
    """Count dangling symlinks as present; only a missing entry is absent."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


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

    def _check_boundary(self) -> None:
        """Apply the same read-only path boundary before preview and locked work."""
        if self.output.is_symlink() or (self.root / "output").is_symlink():
            message = "Build output must not traverse symlinks"
            raise ValueError(message)
        for name in (
            "build-manifest.json",
            "images",
            "selections",
            "dependencies",
            "retention-report.json",
        ):
            if (self.output / name).is_symlink():
                message = "Build selection/evidence must not be symlinked"
                raise ValueError(message)

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Refuse competing builds instead of overwriting another attempt's work."""
        self._check_boundary()
        self.output.mkdir(parents=True, exist_ok=True)
        lock = self.output / ".build.lock"
        if lock.is_symlink():
            message = "Build lock must be a real owned file"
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

    def _selection_origin(
        self, value: object, profile: str, *, rolled_back: bool = False
    ) -> dict[str, object]:
        if not isinstance(value, dict) or "status" not in value:
            message = "Invalid per-selection working origin"
            raise ValueError(message)
        selected = {str(key): item for key, item in value.items()}
        if selected.get("status") != "success" or _profile(selected) != profile:
            message = "Per-selection working image identity disagrees"
            raise ValueError(message)
        relative = Path(str(selected.get("evidence_root")))
        directory = self.root / relative
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or not directory.is_relative_to(self.output)
            or directory.resolve() != directory
        ):
            message = "Per-selection working evidence is unsafe"
            raise ValueError(message)
        original = directory / "build-manifest.json"
        if original.is_symlink():
            message = "Per-selection working origin is redirected"
            raise ValueError(message)
        origin = read_record(original)
        # A failed Build can mark its own verified candidate unselectable.
        # Admit that exact origin only for a canonically proven rollback.
        if rolled_back and origin.get("status") == "not-promoted":
            origin["status"] = "success"
        if origin != selected:
            message = "Per-selection working origin disagrees"
            raise ValueError(message)
        return selected

    def _pending_promotion(
        self,
        *,
        path: Path,
        profile: str,
        canonical: dict[str, object] | None,
        selected: dict[str, object] | None,
    ) -> tuple[dict[str, object], dict[str, object] | None, object]:
        pending = read_record(path)
        if (
            pending.get("schema") != 1
            or not {"canonical_before", "previous", "candidate"} <= pending.keys()
        ):
            message = "Incomplete per-selection promotion lost its canonical origin"
            raise ValueError(message)
        before = pending["canonical_before"]
        previous = (
            None
            if pending["previous"] is None
            else self._selection_origin(pending["previous"], profile)
        )
        candidate = self._selection_origin(
            pending["candidate"],
            profile,
            rolled_back=canonical == before and selected == previous,
        )
        return candidate, previous, before

    def _reconcile_promotions(self) -> None:
        """Finish only original promotions whose actual canonical proves the result."""
        canonical_path = self.output / "build-manifest.json"
        canonical = read_record(canonical_path) if canonical_path.exists() else None
        for release, variant in _WORKING_PROFILES:
            profile = "batocera-v" + release + "-" + variant
            selected_path = self.output / "selections" / (profile + ".json")
            pending_path = selected_path.with_suffix(".pending.json")
            if selected_path.is_symlink() or pending_path.is_symlink():
                message = "Per-selection promotion records are redirected"
                raise ValueError(message)
            if not pending_path.exists():
                continue
            selected = read_record(selected_path) if selected_path.exists() else None
            candidate, previous, before = self._pending_promotion(
                path=pending_path,
                profile=profile,
                canonical=canonical,
                selected=selected,
            )
            if selected not in (previous, candidate):
                message = "Incomplete per-selection promotion has contradictory roles"
                raise ValueError(message)
            if canonical == candidate:
                atomic_record(selected_path, candidate)
            elif canonical == before and selected == previous:
                # Re-establish directory durability after any earlier failed fsync.
                _sync_directory(self.output)
            else:
                message = (
                    "Incomplete per-selection promotion has ambiguous canonical state"
                )
                raise ValueError(message)
            pending_path.unlink()
            _sync_directory(pending_path.parent)

    def _preserve_canonical_role(self, previous: dict[str, object]) -> None:
        """Preserve the actual canonical role before a cross-profile upgrade."""
        profile = _profile(previous)
        if profile is None:
            return
        self.preserve_previous()
        retained = (
            self.output
            / "images"
            / (str(previous.get("image_id")).removeprefix("sha256:") + ".json")
        )
        selected = self._selection_origin(read_record(retained), profile)
        if selected != {**previous, "evidence_root": selected["evidence_root"]}:
            message = "Previous canonical role disagrees with its preserved original"
            raise ValueError(message)
        directory = self.output / "selections"
        directory.mkdir(mode=0o700, exist_ok=True)
        _sync_directory(self.output)
        selected_path = directory / (profile + ".json")
        if selected_path.is_symlink():
            message = "Previous canonical role is redirected"
            raise ValueError(message)
        if selected_path.exists():
            if read_record(selected_path) != selected:
                message = "Previous canonical conflicts with its working role"
                raise ValueError(message)
        else:
            atomic_record(selected_path, selected)
        _sync_directory(directory)

    def promote(self, directory: Path, manifest: dict[str, object]) -> None:
        """Commit complete per-image evidence before atomically selecting the image."""
        self._check_boundary()
        self._reconcile_promotions()
        canonical = self.output / "build-manifest.json"
        previous = read_record(canonical) if canonical.exists() else None
        if previous is not None:
            self._preserve_canonical_role(previous)
        # Flush the final archive and compact evidence before publishing a durable
        # selection. No image-save copy is needed to make the layer recoverable.
        _sync_tree(directory)
        manifest["evidence_root"] = directory.relative_to(self.root).as_posix()
        atomic_record(directory / "build-manifest.json", manifest)
        profile = _profile(manifest)
        selected_path: Path | None = None
        pending_path: Path | None = None
        if profile is not None:
            selections = self.output / "selections"
            if selections.is_symlink():
                message = "Per-selection working records are redirected"
                raise ValueError(message)
            selections.mkdir(mode=0o700, exist_ok=True)
            selected_path = selections / (profile + ".json")
            pending_path = selected_path.with_suffix(".pending.json")
            if selected_path.is_symlink() or pending_path.is_symlink():
                message = "Per-selection promotion records are redirected"
                raise ValueError(message)
            _sync_directory(self.output)
            pending = {
                "schema": 1,
                "previous": read_record(selected_path)
                if selected_path.exists()
                else None,
                "candidate": manifest,
                "canonical_before": previous,
            }
            if pending_path.exists() and read_record(pending_path) != pending:
                message = "An incomplete per-selection promotion needs reconciliation"
                raise ValueError(message)
            atomic_record(pending_path, pending)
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
        if selected_path is not None and pending_path is not None:
            self._commit_profile_selection(
                selected_path=selected_path,
                pending_path=pending_path,
                manifest=manifest,
            )

    @staticmethod
    def _commit_profile_selection(
        *, selected_path: Path, pending_path: Path, manifest: dict[str, object]
    ) -> None:
        try:
            atomic_record(selected_path, manifest)
            pending_path.unlink()
            _sync_directory(selected_path.parent)
        except (OSError, ValueError, KeyboardInterrupt) as error:
            # Canonical was already fsynced. Preserve its verified origin
            # even if the secondary role or pending record did not settle.
            raise CommittedPromotionError(*error.args) from error

    def _attempt_boundary(self, directory: Path) -> bool:
        return directory.parent == self.output and directory.name.startswith("attempt-")

    def _owned_attempt(self, directory: Path) -> bool:
        """Admit only original attempt markers, never name-only ownership."""
        if (
            not self._attempt_boundary(directory)
            or directory.is_symlink()
            or not directory.is_dir()
        ):
            return False
        marker_path = directory / ".build-owner.json"
        if marker_path.is_symlink() or not marker_path.is_file():
            return False
        try:
            marker = read_record(marker_path)
        except (OSError, ValueError):
            return False
        return type(marker.get("schema")) is int and marker == {
            "schema": 1,
            "owner": "batocera-gow-build",
            "attempt": directory.name,
        }

    def _payloads(self) -> tuple[dict[Path, str], dict[Path, str]]:
        """Identify exact generated names using ownership markers or old manifests."""
        candidates: dict[Path, str] = {}
        refused: dict[Path, str] = {}
        directories = [
            (self.output, False),
            *(
                (path, True)
                for path in self.output.iterdir()
                if self._owned_attempt(path)
            ),
        ]
        for base, owned in directories:
            standalone = (
                {
                    self.output / name
                    for name in self._retirement_payloads(
                        base / _RETIREMENT_INTENT, outcomes=False
                    )
                }
                if owned
                else set()
            )
            for child in base.iterdir():
                if owned and _standalone_mode(child.name) is not None:
                    standalone.add(child)
                else:
                    found, protected = self._generation_payloads(child, owned=owned)
                    candidates.update(found)
                    refused.update(protected)
            for path in sorted(standalone):
                disposition = _standalone_disposition(path)
                if disposition in ("absent", "intermediate"):
                    candidates[path] = disposition
                else:
                    refused[path] = disposition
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
                if recognized:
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
                    "final"
                    if name in ("final-root.tar", "project.tar")
                    else "intermediate"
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
                    *project_mounts(self.root),
                    "--env",
                    "PYTHONPATH=/project/src",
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

    def _archive_path(self, raw: object) -> Path:
        if not isinstance(raw, str) or not raw:
            message = "Selected recovery archive is unspecified"
            raise ValueError(message)
        relative = Path(raw)
        path = self.root / relative
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or not path.is_relative_to(self.output)
            or path.is_symlink()
            or path.resolve() != path
        ):
            message = "Selected recovery archive escapes owned output"
            raise ValueError(message)
        return path

    def _selected_artifact(self, selected: Mapping[str, object]) -> Path | None:
        artifact = selected.get("artifact")
        if isinstance(artifact, dict):
            return self._archive_path(artifact.get("path"))
        # Legacy records omit archive availability. Preserve matching bytes,
        # without inventing an archive to stand in for retired payloads.
        tag = str(selected.get("local_image", "")).rsplit(":", 1)[-1]
        legacy = self.output / ("packaging-" + tag) / "final-root.tar"
        return (
            self._archive_path(legacy.relative_to(self.root).as_posix())
            if legacy.is_file() and not legacy.is_symlink()
            else None
        )

    def _current_artifact(self) -> Path | None:
        canonical = self.output / "build-manifest.json"
        return (
            self._selected_artifact(read_record(canonical))
            if canonical.exists()
            else None
        )

    def _legacy_recovery(
        self, known_profiles: set[str | None]
    ) -> Iterator[dict[str, object]]:
        """Keep original unknown-role recovery without asserting working use."""
        for path in sorted((self.output / "images").glob("*.json")):
            if path.is_symlink():
                message = "Retained working evidence is redirected"
                raise ValueError(message)
            value = read_record(path)
            profile = _profile(value)
            if profile is not None and profile not in known_profiles:
                yield self._selection_origin(value, profile)

    def _dependency_records(self) -> Iterator[dict[str, object]]:
        directory = self.output / "dependencies"
        for release, variant in _WORKING_PROFILES:
            path = directory / ("batocera-v" + release + "-" + variant + ".json")
            if path.is_symlink():
                message = "Dependency selection must be a regular record"
                raise ValueError(message)
            if path.exists():
                record = read_record(path)
                if record.get("schema") != 1:
                    message = "Unknown dependency selection schema"
                    raise ValueError(message)
                yield record

    def _record_artifacts(self, record: Mapping[str, object]) -> set[Path]:
        protected = {
            self._archive_path(record.get(field))
            for field in ("dependency_layer", "compiled_layer")
        }
        archives = record.get("archives", [])
        if not isinstance(archives, list) or any(
            not isinstance(raw, str) for raw in archives
        ):
            message = "Selected recovery archive inventory is invalid"
            raise ValueError(message)
        protected.update(self._archive_path(raw) for raw in archives)
        return protected

    def _selection_artifacts(self, manifest: Mapping[str, object]) -> set[Path]:
        artifact = self._selected_artifact(manifest)
        protected = set() if artifact is None else {artifact}
        composition = manifest.get("composition")
        if isinstance(composition, dict):
            protected.update(self._record_artifacts(composition))
        return protected

    def _stable_artifacts(self) -> set[Path]:
        """Protect dependency outputs and proven selected or legacy recovery."""
        selections = self.retained_selections()
        known_profiles = {_profile(value) for value in selections}
        protected: set[Path] = set()
        for manifest in (*selections, *self._legacy_recovery(known_profiles)):
            protected.update(self._selection_artifacts(manifest))
        for record in self._dependency_records():
            protected.update(self._record_artifacts(record))
        return protected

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

    def _profile_selections(
        self, profile: str, canonical: dict[str, object] | None
    ) -> list[dict[str, object]]:
        selected_path = self.output / "selections" / (profile + ".json")
        pending_path = selected_path.with_suffix(".pending.json")
        if selected_path.is_symlink() or pending_path.is_symlink():
            message = "Per-selection promotion records are redirected"
            raise ValueError(message)
        result: list[dict[str, object]] = []
        selected = (
            self._selection_origin(read_record(selected_path), profile)
            if selected_path.exists()
            else None
        )
        if pending_path.exists():
            candidate, previous, _before = self._pending_promotion(
                path=pending_path,
                profile=profile,
                canonical=canonical,
                selected=selected,
            )
            result.append(candidate)
            if previous is not None:
                result.append(previous)
        if selected is not None:
            result.append(selected)
        return result

    def retained_selections(self) -> list[dict[str, object]]:
        """Read canonical, durable working roles and exact pending facts only.

        This read-only view never adopts a staged runtime or an image index as
        working use. Interrupted promotions keep previous and candidate roles.
        """
        self._check_boundary()
        path = self.output / "build-manifest.json"
        canonical = read_record(path) if path.exists() else None
        result = [] if canonical is None else [canonical]
        for release, variant in _WORKING_PROFILES:
            profile = "batocera-v" + release + "-" + variant
            for selected in self._profile_selections(profile, canonical):
                if selected not in result:
                    result.append(selected)
        return result

    def preview(
        self,
        *,
        current: Path | None = None,
        failed_attempt: Path | None = None,
        selected_build: Mapping[str, object] | None = None,
        protected_paths: Sequence[Path] = (),
    ) -> dict[str, object]:
        """Discover the existing payload policy without creating locks or records."""
        self._check_boundary()
        if not self.output.exists():
            return {
                "schema": 1,
                "status": "preview",
                "payloads": {},
                "current": None,
                "current_available": False,
            }
        candidates, refused = self._payloads()
        self._availability_targets(candidates, refused)
        if current is None:
            current = self._current_artifact()
        for parent in {path.parent for path in candidates}:
            self._retirement_payloads(parent / _RETIREMENT_INTENT, outcomes=False)
            self._retirement_payloads(parent / _RETIREMENT_OUTCOME, outcomes=True)
        stable = self._stable_artifacts()
        if selected_build is not None:
            stable.update(self._selection_artifacts(selected_build))
        for pin in protected_paths:
            local = self.root / pin
            stable.update((local, local.resolve()))
        present = [path for path in candidates if path.exists()]
        protected = self.references.protected(present) if present else {}
        outcomes: dict[str, dict[str, object]] = {}
        for path, kind in candidates.items():
            reason = (
                self._absence(path)
                if kind == "absent"
                else "current"
                if path == current
                else "selected-dependency"
                if any(
                    path.is_relative_to(pin) or pin.is_relative_to(path)
                    for pin in stable
                )
                else protected.get(path)
            )
            if (
                reason in (None, "incomplete-retirement")
                and failed_attempt is not None
                and failed_attempt not in path.parents
            ):
                reason = "not-owned-by-failed-attempt"
            outcomes[path.relative_to(self.output).as_posix()] = {
                "kind": kind,
                "available": path.exists(),
                "disposition": reason or "eligible",
            }
        for path, reason in refused.items():
            outcomes[path.relative_to(self.output).as_posix()] = {
                "available": path.exists() or path.is_symlink(),
                "disposition": reason,
            }
        return {
            "schema": 1,
            "status": "preview",
            "payloads": outcomes,
            "current": current.relative_to(self.output).as_posix()
            if current is not None
            else None,
            "current_available": current is not None and current.is_file(),
        }

    @staticmethod
    def _intent_entry(value: object, *, mode: int | None = None) -> dict[str, object]:
        if not isinstance(value, dict) or set(value) != {"kind", "pin"}:
            message = "Invalid original payload retirement binding"
            raise ValueError(message)
        pin = value.get("pin")
        if (
            value.get("kind") not in ("final", "intermediate")
            or not isinstance(pin, list)
            or len(pin) != _PIN_PARTS
            or any(type(part) is not int or part < 0 for part in pin)
            or (
                mode is not None
                and (
                    value.get("kind") != "intermediate"
                    or not mode <= pin[2] <= (mode | 0o7777)
                )
            )
        ):
            message = "Invalid original payload retirement binding"
            raise ValueError(message)
        return {str(key): item for key, item in value.items()}

    def _retirement_mode(self, parent: Path, name: object) -> int | None:
        if not isinstance(name, str):
            message = "Invalid payload retirement path"
            raise TypeError(message)
        relative = Path(name)
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or relative.as_posix() != name
            or (self.output / relative).parent != parent
        ):
            message = "Invalid payload retirement path"
            raise ValueError(message)
        if not self._attempt_boundary(parent):
            return None
        mode = _standalone_mode(relative.name)
        if mode is None:
            message = "Unknown standalone payload retirement path"
            raise ValueError(message)
        return mode

    def _retirement_payloads(self, path: Path, *, outcomes: bool) -> dict[str, object]:
        """Refuse corrupt retirement evidence before deleting any associated bytes."""
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            return {}
        if not stat.S_ISREG(mode):
            message = "Payload retirement record must be a regular file"
            raise ValueError(message)
        record = read_record(path)
        payloads = record.get("payloads")
        if (
            type(record.get("schema")) is not int
            or record["schema"] != 1
            or not isinstance(payloads, dict)
        ):
            message = "Unsupported payload retirement record"
            raise ValueError(message)
        result: dict[str, object] = {}
        for name, value in payloads.items():
            expected_mode = self._retirement_mode(path.parent, name)
            if outcomes:
                if (
                    not isinstance(value, dict)
                    or type(value.get("available")) is not bool
                    or value.get("disposition")
                    not in ("retired", "deletion-failed", "identity-or-use-changed")
                ):
                    message = "Invalid payload retirement outcome"
                    raise ValueError(message)
                self._intent_entry(value.get("intent"), mode=expected_mode)
            else:
                self._intent_entry(value, mode=expected_mode)
            result[str(name)] = value
        return result

    def _intent(self, path: Path, kind: str) -> dict[str, object]:
        """Commit exact allowlisted payload authority before any associated unlink."""
        info = path.lstat()
        pin = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]
        relative = path.relative_to(self.output).as_posix()
        target = path.parent / _RETIREMENT_INTENT
        payloads = self._retirement_payloads(target, outcomes=False)
        self._retirement_payloads(path.parent / _RETIREMENT_OUTCOME, outcomes=True)
        entry = self._intent_entry(
            {"kind": kind, "pin": pin},
            mode=self._retirement_mode(path.parent, relative),
        )
        if relative in payloads and payloads[relative] != entry:
            message = "Payload identity changed after its durable intent"
            raise ValueError(message)
        payloads[relative] = entry
        # Recommit even an unchanged binding: an earlier replacement may have
        # succeeded while its directory fsync failed.
        atomic_record(target, {"schema": 1, "payloads": payloads})
        return entry

    def _absence(self, path: Path) -> str:
        """Distinguish an observed absence from interrupted planned retirement."""
        payloads = self._retirement_payloads(
            path.parent / _RETIREMENT_INTENT, outcomes=False
        )
        relative = path.relative_to(self.output).as_posix()
        entry = payloads.get(relative)
        if entry is None:
            return "absent"
        outcomes = self._retirement_payloads(
            path.parent / _RETIREMENT_OUTCOME, outcomes=True
        )
        outcome = outcomes.get(relative)
        return (
            "absent"
            if isinstance(outcome, dict)
            and outcome.get("intent") == entry
            and outcome.get("available") is False
            and outcome.get("disposition") == "retired"
            else "incomplete-retirement"
        )

    def _outcome(
        self, path: Path, *, intent: dict[str, object], disposition: str
    ) -> tuple[bool, str]:
        target = path.parent / _RETIREMENT_OUTCOME
        payloads = self._retirement_payloads(target, outcomes=True)
        available = _available(path)
        if available and disposition == "retired":
            disposition = "identity-or-use-changed"
        payloads[path.relative_to(self.output).as_posix()] = {
            "intent": intent,
            "available": available,
            "disposition": disposition,
        }
        atomic_record(target, {"schema": 1, "payloads": payloads})
        return available, disposition

    def _reconcile_absence(self, path: Path, outcome: dict[str, object]) -> None:
        """Confirm absence against fresh references before settling old intent."""
        if self.references.protected([path]):
            outcome["available"] = _available(path)
            return
        self._check_boundary()
        parent = path.parent
        if parent.is_symlink() or (
            self._attempt_boundary(parent) and not self._owned_attempt(parent)
        ):
            return
        planned = self._retirement_payloads(parent / _RETIREMENT_INTENT, outcomes=False)
        entry = self._intent_entry(
            planned.get(path.relative_to(self.output).as_posix())
        )
        available, _ = self._outcome(path=path, intent=entry, disposition="retired")
        outcome["available"] = available
        if not available:
            outcome["disposition"] = "absent"

    def settle(
        self,
        *,
        current: Path | None = None,
        failed_attempt: Path | None = None,
        selected_build: Mapping[str, object] | None = None,
        protected_paths: Sequence[Path] = (),
    ) -> dict[str, object]:
        """Retire proven unused payloads and record remaining availability truthfully.

        Call under the build lock. A failed scan or deletion preserves bytes and
        reports a deferral, independently of whether the build succeeded.

        Args:
            current: Optional explicit current archive; otherwise use canonical.
            failed_attempt: Restrict retirement and reconciliation to this attempt.
            selected_build: An already validated exact build selection whose
                artifact and composition inputs must survive this pass.
            protected_paths: Other active inputs, relative to the project root
                or absolute. Protect overlapping payloads in either direction.

        Returns:
            The observed payload dispositions and availability after the pass.
        """
        report = self.preview(
            current=current,
            failed_attempt=failed_attempt,
            selected_build=selected_build,
            protected_paths=protected_paths,
        )
        candidates, refused = self._payloads()
        availability_targets = self._availability_targets(candidates, refused)
        raw = report["payloads"]
        if not isinstance(raw, dict) or report.get("schema") != 1:
            message = "Invalid payload decision report"
            raise ValueError(message)
        outcomes: dict[str, dict[str, object]] = {
            str(name): dict(value)
            for name, value in raw.items()
            if isinstance(value, dict)
        }
        for relative, outcome in outcomes.items():
            path = self.output / relative
            if outcome.get("disposition") == "incomplete-retirement":
                self._reconcile_absence(path, outcome)
                continue
            if outcome.get("disposition") != "eligible":
                continue
            intent: dict[str, object] | None = None
            try:
                intent = self._intent(path, str(outcome["kind"]))
                # Selection is serialized by the build lock; actual users are
                # observed again immediately before this exact unlink.
                protected = self.references.protected([path])
                info = path.lstat()
                pin = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]
                if protected or intent.get("pin") != pin:
                    outcome["disposition"] = "identity-or-use-changed"
                else:
                    self._remove(path)
                    outcome["disposition"] = (
                        "retired" if not path.exists() else "deletion-failed"
                    )
            except (OSError, ValueError, subprocess.SubprocessError):
                outcome["disposition"] = "deletion-failed"
            if intent is not None:
                outcome["available"], outcome["disposition"] = self._outcome(
                    path=path, intent=intent, disposition=str(outcome["disposition"])
                )
            else:
                outcome["available"] = path.exists() or path.is_symlink()
        deferred = any(
            value["disposition"]
            not in ("current", "selected-dependency", "retired", "absent")
            for value in outcomes.values()
        )
        report.update(
            status="deferred" if deferred else "complete",
            one_current_output=not deferred,
            payloads=outcomes,
        )
        for target in availability_targets:
            availability = {
                name: value
                for name, value in outcomes.items()
                if (self.output / name).parent == target.parent
            }
            atomic_record(target, {"schema": 1, "artifacts": availability})
        atomic_record(self.output / "retention-report.json", report)
        return report
