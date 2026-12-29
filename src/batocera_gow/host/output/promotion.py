"""One durable canonical promotion and interrupted-role reconciliation."""

import re
import shutil
import tempfile
from pathlib import Path

from batocera_gow.host.output.payload_contracts import WORKING_PROFILES
from batocera_gow.host.output.records import (
    atomic_record,
    evidence_directory,
    read_record,
    sync_directory,
    sync_tree,
)
from batocera_gow.host.output.selections import OutputSelections, selection_profile


class CommittedPromotionError(OSError):
    """Canonical promotion is durable, but the per-profile update did not settle."""


class OutputPromotion:
    """Commit verified evidence and both protected selection roles together."""

    def __init__(self, selections: OutputSelections) -> None:
        """Borrow the invocation's selection view and existing build lock."""
        self.selections = selections

    def preserve_previous(self) -> None:
        """Snapshot legacy evidence without inventing a retired last-good archive."""
        canonical = self.selections.output / "build-manifest.json"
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
        images = self.selections.output / "images"
        if images.is_symlink():
            message = "Retained image evidence must not traverse symlinks"
            raise ValueError(message)
        images.mkdir(mode=0o700, exist_ok=True)
        if "evidence_root" in manifest:
            directory = evidence_directory(self.selections.root, canonical)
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
                "evidence_root": directory.relative_to(self.selections.root).as_posix(),
            }
            if retained != expected:
                message = "Retained image evidence does not match canonical selection"
                raise ValueError(message)
            manifest = retained
        publication = self.selections.output / "publication-manifest.json"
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
            sync_tree(temporary)
            temporary.replace(directory)
            sync_directory(directory.parent)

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
            source = self.selections.output / name
            if source.is_file() and not source.is_symlink():
                shutil.copyfile(source, directory / name)
        runtime = self.selections.output / "runtime"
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
                source = self.selections.output / report
                if not source.resolve().is_relative_to(self.selections.output):
                    message = "Legacy preservation evidence escapes owned output"
                    raise ValueError(message)
                if source.is_file() and not source.is_symlink():
                    target = directory / report
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
        manifest["evidence_root"] = selected.relative_to(
            self.selections.root
        ).as_posix()
        atomic_record(directory / "build-manifest.json", manifest)

    def _reconcile_promotions(self) -> None:
        """Finish only original promotions whose actual canonical proves the result."""
        canonical_path = self.selections.output / "build-manifest.json"
        canonical = read_record(canonical_path) if canonical_path.exists() else None
        for release, variant in WORKING_PROFILES:
            profile = "batocera-v" + release + "-" + variant
            selected_path = self.selections.output / "selections" / (profile + ".json")
            pending_path = selected_path.with_suffix(".pending.json")
            if selected_path.is_symlink() or pending_path.is_symlink():
                message = "Per-selection promotion records are redirected"
                raise ValueError(message)
            if not pending_path.exists():
                continue
            selected = read_record(selected_path) if selected_path.exists() else None
            candidate, previous, before = self.selections.pending_promotion(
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
                sync_directory(self.selections.output)
            else:
                message = (
                    "Incomplete per-selection promotion has ambiguous canonical state"
                )
                raise ValueError(message)
            pending_path.unlink()
            sync_directory(pending_path.parent)

    def _preserve_canonical_role(self, previous: dict[str, object]) -> None:
        """Preserve the actual canonical role before a cross-profile upgrade."""
        profile = selection_profile(previous)
        if profile is None:
            return
        self.preserve_previous()
        retained = (
            self.selections.output
            / "images"
            / (str(previous.get("image_id")).removeprefix("sha256:") + ".json")
        )
        selected = self.selections.origin(read_record(retained), profile)
        if selected != {**previous, "evidence_root": selected["evidence_root"]}:
            message = "Previous canonical role disagrees with its preserved original"
            raise ValueError(message)
        directory = self.selections.output / "selections"
        directory.mkdir(mode=0o700, exist_ok=True)
        sync_directory(self.selections.output)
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
        sync_directory(directory)

    def promote(self, directory: Path, manifest: dict[str, object]) -> None:
        """Commit complete per-image evidence before atomically selecting the image."""
        self.selections.check_boundary()
        self._reconcile_promotions()
        canonical = self.selections.output / "build-manifest.json"
        previous = read_record(canonical) if canonical.exists() else None
        if previous is not None:
            self._preserve_canonical_role(previous)
        # Flush the final archive and compact evidence before publishing a durable
        # selection. No image-save copy is needed to make the layer recoverable.
        sync_tree(directory)
        manifest["evidence_root"] = directory.relative_to(
            self.selections.root
        ).as_posix()
        atomic_record(directory / "build-manifest.json", manifest)
        profile = selection_profile(manifest)
        selected_path: Path | None = None
        pending_path: Path | None = None
        if profile is not None:
            selections = self.selections.output / "selections"
            if selections.is_symlink():
                message = "Per-selection working records are redirected"
                raise ValueError(message)
            selections.mkdir(mode=0o700, exist_ok=True)
            selected_path = selections / (profile + ".json")
            pending_path = selected_path.with_suffix(".pending.json")
            if selected_path.is_symlink() or pending_path.is_symlink():
                message = "Per-selection promotion records are redirected"
                raise ValueError(message)
            sync_directory(self.selections.output)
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
            sync_directory(selected_path.parent)
        except (OSError, ValueError, KeyboardInterrupt) as error:
            # Canonical was already fsynced. Preserve its verified origin
            # even if the secondary role or pending record did not settle.
            raise CommittedPromotionError(*error.args) from error
