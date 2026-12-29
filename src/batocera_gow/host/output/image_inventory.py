"""Discover retained image ownership, current roles and actual evidence users."""

import json
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.artifacts.registration import retention_registration
from batocera_gow.host.native.recovery.records import reconciliation_operation
from batocera_gow.host.native.recovery.staging import preview_settled_staging
from batocera_gow.host.output.image_origins import (
    owned_image_path,
    publication_metadata,
)
from batocera_gow.host.output.image_target import object_record, read_record, rows
from batocera_gow.host.output.records import evidence_directory
from batocera_gow.host.output.retention import OutputRetention

MAX_IMAGE_RECORDS = 4096


class ImageInventory:
    """Borrow one output owner and its complete native history union."""

    def __init__(
        self, *, output: OutputRetention, history_roots: tuple[Path, ...]
    ) -> None:
        """Keep discovery inputs without owning mutation or an endpoint lifetime."""
        self.output = output
        self.history_roots = history_roots

    def records(self) -> dict[str, dict[str, object]]:
        """Read bounded original image indexes without admitting redirected records."""
        directory = self.output.output / "images"
        records: dict[str, dict[str, object]] = {}
        if directory.is_symlink():
            message = "Retained image indexes are redirected"
            raise ValueError(message)
        if directory.exists():
            paths = sorted(directory.glob("*.json"))
            if len(paths) > MAX_IMAGE_RECORDS:
                message = "Retained build inventory exceeds its bound"
                raise ValueError(message)
            for path in paths:
                value = read_record(path)
                identifier = str(value.get("image_id"))
                if path.name != identifier.removeprefix("sha256:") + ".json":
                    message = "Retained image index identity disagrees"
                    raise ValueError(message)
                records[identifier] = value
        canonical = self.output.output / "build-manifest.json"
        if canonical.exists():
            value = read_record(canonical)
            identifier = str(value.get("image_id"))
            if identifier in records and records[identifier] != value:
                message = "Canonical and retained image records disagree"
                raise ValueError(message)
            records[identifier] = value
        self._base_records(records)
        return records

    def _base_records(self, records: dict[str, dict[str, object]]) -> None:
        """Merge original base records without interpreting indexes as current."""
        bases = self.output.output / "stock-bases"
        if bases.is_symlink():
            message = "Stock base records are redirected"
            raise ValueError(message)
        if bases.exists():
            paths = sorted(bases.glob("*/build-*/base-verification.json"))
            if len(paths) > MAX_IMAGE_RECORDS:
                message = "Stock base inventory exceeds its bound"
                raise ValueError(message)
            for path in paths:
                value = read_record(path)
                identifier = str(value.get("image_id"))
                if value.get("role") != "stock-base" or (
                    identifier in records and records[identifier] != value
                ):
                    message = "Stock base ownership records disagree"
                    raise ValueError(message)
                records[identifier] = value

    def _active_images(self, active: Artifacts | None) -> dict[str, str]:
        """Inspect original foreground contexts and actual evidence users."""
        pending = list(self.history_roots)
        for history in pending:
            if history.is_symlink():
                message = "Active native history is redirected"
                raise ValueError(message)
        pending = [history for history in pending if history.exists()]
        roles: dict[str, str] = {}
        visited = 0
        while pending:
            directory = pending.pop()
            entries = list(directory.iterdir())
            visited += len(entries)
            if visited > MAX_IMAGE_RECORDS:
                message = "Active native inventory exceeds its bound"
                raise ValueError(message)
            for child in entries:
                self._inspect_history_entry(
                    child=child, pending=pending, roles=roles, active=active
                )
        return roles

    def _inspect_history_entry(
        self,
        *,
        child: Path,
        pending: list[Path],
        roles: dict[str, str],
        active: Artifacts | None,
    ) -> None:
        """Separate maintained reconciliation operations from original run contexts."""
        if child.is_symlink():
            message = "Active native history entry is redirected"
            raise ValueError(message)
        if not child.is_dir():
            return
        operation = reconciliation_operation(child)
        if operation is not None:
            self._protect_history(
                paths=(child, operation.original),
                images=operation.images,
                settled=operation.completed
                and (operation.operation == "cleanup" or operation.originals_settled),
                roles=roles,
                active=active,
            )
            return
        context_path = child / "run-context.json"
        if not (child / "artifact-owner.json").exists():
            if child.parent in self.history_roots or context_path.exists():
                message = "Active native history ownership is unavailable"
                raise ValueError(message)
            return
        retention_registration(child)
        context = object_record(json.loads(read_private_artifact(context_path)))
        self._protect_history(
            paths=(child,),
            images=(context.get("image"),),
            settled=preview_settled_staging(child)["status"] == "eligible",
            roles=roles,
            active=active,
        )
        pending.append(child)

    def _protect_history(
        self,
        *,
        paths: tuple[Path, ...],
        images: tuple[object, ...],
        settled: bool,
        roles: dict[str, str],
        active: Artifacts | None,
    ) -> None:
        reason = None
        if not settled:
            reason = "unsettled-native-operation"
        elif self._history_referenced(paths, active):
            reason = "actual-or-unknown-native-consumer"
        for identifier in images:
            if not isinstance(identifier, str):
                message = "Active native image identity is unavailable"
                raise TypeError(message)
            if reason is not None:
                roles[identifier] = reason

    def _history_referenced(
        self, paths: tuple[Path, ...], active: Artifacts | None
    ) -> bool:
        references = self.output.references
        if active is None or any(
            active.path.is_relative_to(path) or path.is_relative_to(active.path)
            for path in paths
        ):
            return bool(references.protected(paths))
        with active.retention_transaction():
            handles = active.retention_handles()
            protected = references.protected(
                (*paths, active.path), retention_descriptors=handles
            )
        return any(path in protected for path in paths)

    def _selection_roles(
        self, records: Mapping[str, dict[str, object]], observed: Mapping[str, object]
    ) -> dict[str, str]:
        """Keep actual working profiles and their exact base/compiler/recovery."""
        roles: dict[str, str] = {}
        selections = self.output.selections.retained_selections()
        for manifest in selections:
            roles[str(manifest.get("image_id"))] = "current-selection"
            base = manifest.get("base")
            if isinstance(base, dict):
                roles[str(base.get("image_id"))] = "required-base"
            builder = manifest.get("builder_base")
            if isinstance(builder, str):
                roles[builder] = "required-compiler"
            identifier = str(manifest.get("image_id"))
            available = any(
                item.get("Id") == identifier for item in rows(observed.get("images"))
            )
            composition = manifest.get("composition")
            archives = (
                composition.get("archives") if isinstance(composition, dict) else None
            )
            if not available and (
                not isinstance(archives, list)
                or not archives
                or not all(
                    owned_image_path(self.output.root, path).is_file()
                    for path in archives
                )
            ):
                for candidate in records:
                    roles[candidate] = "missing-required-exact-recovery"
        bases = self.output.output / "stock-bases"
        if bases.exists():
            for path in sorted(bases.glob("*/base-selection.json")):
                base = read_record(path)
                roles[str(base.get("image_id"))] = "required-selected-base"
                if isinstance(base.get("builder"), str):
                    roles[str(base["builder"])] = "required-base-compiler"
        return roles

    def roles(
        self,
        *,
        records: Mapping[str, dict[str, object]],
        observed: Mapping[str, object],
        active: Artifacts | None,
    ) -> dict[str, str]:
        """Join observed working, recovery and active-use image roles."""
        roles = self._selection_roles(records, observed)
        for identifier, reason in object_record(
            observed.get("protected_images", {})
        ).items():
            roles[identifier] = str(reason)
        for item in rows(observed.get("containers")):
            roles[str(item.get("Image"))] = "running-or-stopped-container"
        for configured in object_record(observed.get("configured_images")).values():
            roles[str(configured)] = "configuration-or-recovery"
        roles.update(self._evidence_roles(records))
        roles.update(self._active_images(active))
        return roles

    def _evidence_roles(
        self, records: Mapping[str, dict[str, object]]
    ) -> dict[str, str]:
        """Keep publication metadata and protect actual current evidence consumers."""
        roles: dict[str, str] = {}
        evidence_paths: list[Path] = []
        for identifier, manifest in records.items():
            directory = (
                owned_image_path(
                    self.output.root, manifest.get("verification")
                ).parent.parent
                if manifest.get("role") == "stock-base"
                else evidence_directory(
                    self.output.root,
                    self.output.output
                    / "images"
                    / (identifier.removeprefix("sha256:") + ".json"),
                )
            )
            evidence_paths.append(directory)
            publication_metadata(manifest, directory)
        protected = self.output.references.protected(evidence_paths)
        for identifier, path in zip(records, evidence_paths, strict=True):
            if path in protected:
                roles[identifier] = protected[path]
        return roles
