"""Read-only current, interrupted and legacy output recovery selections."""

from collections.abc import Iterator, Mapping
from pathlib import Path

from batocera_gow.host.output.payload_contracts import WORKING_PROFILES
from batocera_gow.host.output.records import read_record


def selection_profile(manifest: Mapping[str, object]) -> str | None:
    """Name only a supported release and CPU selection."""
    release, variant = manifest.get("release"), manifest.get("cpu_variant")
    if (release, variant) not in WORKING_PROFILES:
        return None
    return "batocera-v" + str(release) + "-" + str(variant)


class OutputSelections:
    """Observe only actual canonical roles and their original recovery evidence."""

    def __init__(self, root: Path) -> None:
        """Borrow one immutable project root without creating output."""
        self.root = root
        self.output = root / "output/gow-full-x86"

    def check_boundary(self) -> None:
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

    def origin(
        self, value: object, profile: str, *, rolled_back: bool = False
    ) -> dict[str, object]:
        """Bind a saved working role to its unchanged original evidence record."""
        if not isinstance(value, dict) or "status" not in value:
            message = "Invalid per-selection working origin"
            raise ValueError(message)
        selected = {str(key): item for key, item in value.items()}
        if (
            selected.get("status") != "success"
            or selection_profile(selected) != profile
        ):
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

    def pending_promotion(
        self,
        *,
        path: Path,
        profile: str,
        canonical: dict[str, object] | None,
        selected: dict[str, object] | None,
    ) -> tuple[dict[str, object], dict[str, object] | None, object]:
        """Admit interrupted roles and their original canonical-before record."""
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
            else self.origin(pending["previous"], profile)
        )
        candidate = self.origin(
            pending["candidate"],
            profile,
            rolled_back=canonical == before and selected == previous,
        )
        return candidate, previous, before

    def archive_path(self, raw: object) -> Path:
        """Resolve a nonredirected recovery archive strictly beneath owned output."""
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

    def selected_artifact(self, selected: Mapping[str, object]) -> Path | None:
        """Read the explicit recovery archive or the existing legacy final archive."""
        artifact = selected.get("artifact")
        if isinstance(artifact, dict):
            return self.archive_path(artifact.get("path"))
        # Legacy records omit archive availability. Preserve matching bytes,
        # without inventing an archive to stand in for retired payloads.
        tag = str(selected.get("local_image", "")).rsplit(":", 1)[-1]
        legacy = self.output / ("packaging-" + tag) / "final-root.tar"
        return (
            self.archive_path(legacy.relative_to(self.root).as_posix())
            if legacy.is_file() and not legacy.is_symlink()
            else None
        )

    def current_artifact(self) -> Path | None:
        """Observe the canonical recovery archive without selecting another image."""
        canonical = self.output / "build-manifest.json"
        return (
            self.selected_artifact(read_record(canonical))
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
            profile = selection_profile(value)
            if profile is not None and profile not in known_profiles:
                yield self.origin(value, profile)

    def _dependency_records(self) -> Iterator[dict[str, object]]:
        directory = self.output / "dependencies"
        for release, variant in WORKING_PROFILES:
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
            self.archive_path(record.get(field))
            for field in ("dependency_layer", "compiled_layer")
        }
        archives = record.get("archives", [])
        if not isinstance(archives, list) or any(
            not isinstance(raw, str) for raw in archives
        ):
            message = "Selected recovery archive inventory is invalid"
            raise ValueError(message)
        protected.update(self.archive_path(raw) for raw in archives)
        return protected

    def selection_artifacts(self, manifest: Mapping[str, object]) -> set[Path]:
        """Collect this original selection's recovery and composition archives."""
        artifact = self.selected_artifact(manifest)
        protected = set() if artifact is None else {artifact}
        composition = manifest.get("composition")
        if isinstance(composition, dict):
            protected.update(self._record_artifacts(composition))
        return protected

    def stable_artifacts(self) -> set[Path]:
        """Protect dependency outputs and proven selected or legacy recovery."""
        selections = self.retained_selections()
        known_profiles = {selection_profile(value) for value in selections}
        protected: set[Path] = set()
        for manifest in (*selections, *self._legacy_recovery(known_profiles)):
            protected.update(self.selection_artifacts(manifest))
        for record in self._dependency_records():
            protected.update(self._record_artifacts(record))
        return protected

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
            self.origin(read_record(selected_path), profile)
            if selected_path.exists()
            else None
        )
        if pending_path.exists():
            candidate, previous, _before = self.pending_promotion(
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
        self.check_boundary()
        path = self.output / "build-manifest.json"
        canonical = read_record(path) if path.exists() else None
        result = [] if canonical is None else [canonical]
        for release, variant in WORKING_PROFILES:
            profile = "batocera-v" + release + "-" + variant
            for selected in self._profile_selections(profile, canonical):
                if selected not in result:
                    result.append(selected)
        return result
