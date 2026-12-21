"""Exact owned image retirement with retained selection and recovery protection."""

import json
import os
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Protocol

from batocera_gow.host.cleanup_errors import public_failure
from batocera_gow.host.cleanup_target import (
    image_identity,
    object_record,
    read_record,
    rows,
)
from batocera_gow.host.integration_recovery import (
    preview_settled_staging,
    reconciliation_operation,
)
from batocera_gow.host.integration_results import failure_record
from batocera_gow.host.native_artifacts import (
    Artifacts,
    read_private_artifact,
    retention_registration,
)
from batocera_gow.host.native_remote import open_directory
from batocera_gow.host.output_retention import (
    OutputRetention,
    atomic_record,
    evidence_directory,
)
from batocera_gow.host.remote_payload.contracts import SOURCE_URL
from batocera_gow.host.remote_payload.publication import (
    validate_base_receipt,
    validate_receipt,
)

_BASE_FORMAT = 2
_INVENTORY_SCHEMA = 2
_BUILD_SCHEMA = 2
_MAX_RECORDS = 4096


class ImageEndpoint(Protocol):
    """Fresh complete target observations and ordinary exact nonforce removal."""

    def observe(self) -> dict[str, object]:
        """Observe all container, image and effective/on-disk configuration refs."""
        ...

    def remove(self, expected: Mapping[str, object]) -> dict[str, object]:
        """Revalidate and attempt ordinary removal without manufacturing non-use."""
        ...


class NativeImages:
    """Use the checked target exchange for observations and exact image removal."""

    def __init__(
        self,
        *,
        exchange: Callable[[dict[str, object], float], dict[str, object]],
        request: Mapping[str, object],
    ) -> None:
        """Borrow one configured target and explicit effect-authority envelope."""
        self.exchange = exchange
        self.request = dict(request)

    def observe(self) -> dict[str, object]:
        """Inspect actual target references without creating target state."""
        return self.exchange(
            {**self.request, "action": "image_cleanup_observe", "timeout": 14.0}, 15.0
        )

    def remove(self, expected: Mapping[str, object]) -> dict[str, object]:
        """Request exact ordinary retirement after host policy and durable intent."""
        return self.exchange(
            {
                **self.request,
                "action": "image_cleanup_remove",
                "expected_image": dict(expected),
                "cleanup_target_binding": expected.get("target_binding"),
                "timeout": 14.0,
            },
            15.0,
        )


def _owned_path(root: Path, raw: object) -> Path:
    if not isinstance(raw, str):
        message = "Required retained image path is unavailable"
        raise TypeError(message)
    relative = Path(raw)
    path = root / relative
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not path.is_relative_to(root / "output/gow-full-x86")
        or path.resolve() != path
    ):
        message = "Retained image path escapes owned output"
        raise ValueError(message)
    return path


def _expected_base(root: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    """Admit original complete base configuration without rehashing stock bytes."""
    proof_path = _owned_path(root, manifest.get("verification"))
    proof = read_record(proof_path)
    configuration = read_record(proof_path.parent / "image-config.json")
    config = object_record(configuration.get("config"))
    labels = object_record(config.get("Labels"))
    selection = object_record(manifest.get("selection"))
    layers = manifest.get("layers")
    if (
        manifest.get("schema") != 1
        or manifest.get("assembly_format") != _BASE_FORMAT
        or manifest.get("inventory_schema") != _INVENTORY_SCHEMA
        or not isinstance(layers, list)
        or not layers
        or proof.get("image") != manifest.get("image_id")
        or proof.get("layers") != layers
        or proof.get("share_verified") is not True
        or object_record(configuration.get("rootfs")).get("diff_ids") != layers
        or proof_path.parent.parent.name != "build-" + str(manifest.get("build_id"))
        or read_record(proof_path.parent.parent / "base-verification.json") != manifest
    ):
        message = "Original verified stock base binding is unavailable"
        raise ValueError(message)
    # Earlier format2 producers have no project revision or source-kind labels.
    expected_labels = {
        "org.opencontainers.image.source": SOURCE_URL,
        "org.opencontainers.image.version": selection.get("release"),
        "io.gow.full-x86.role": "stock-base",
        "io.gow.full-x86.base-format": "2",
        "io.gow.full-x86.build-id": manifest.get("build_id"),
        "io.gow.full-x86.input.sha256": manifest.get("input_sha256"),
        "io.gow.full-x86.input.md5": manifest.get("input_md5"),
    }
    if any(
        not isinstance(value, str) or labels.get(key) != value
        for key, value in expected_labels.items()
    ):
        message = "Stock base source/build labels disagree"
        raise ValueError(message)
    return image_identity(
        {
            "Id": manifest.get("image_id"),
            "Config": config,
            "RootFS": {"Type": "layers", "Layers": manifest.get("layers")},
            "Architecture": configuration.get("architecture"),
            "Os": configuration.get("os"),
        }
    )


def _expected(root: Path, manifest: Mapping[str, object]) -> dict[str, object]:
    """Join the build, original preservation and full saved configuration."""
    if manifest.get("role") == "stock-base":
        return _expected_base(root, manifest)
    image = manifest.get("image_id")
    build_id = manifest.get("build_id")
    if (
        manifest.get("schema") != _BUILD_SCHEMA
        or manifest.get("status") != "success"
        or manifest.get("inventory_verified") is not True
        or not isinstance(build_id, str)
        or re.fullmatch(r"[a-f0-9]{32}", build_id) is None
    ):
        message = "Unsupported image ownership/build record"
        raise ValueError(message)
    selected = (
        root
        / "output/gow-full-x86/images"
        / (str(image).removeprefix("sha256:") + ".json")
    )
    directory = evidence_directory(root, selected)
    if read_record(directory / "build-manifest.json") != manifest:
        message = "Retained build index and original evidence disagree"
        raise ValueError(message)
    preservation = object_record(manifest.get("preservation"))
    report_name = preservation.get("report")
    if (
        not isinstance(report_name, str)
        or Path(report_name).is_absolute()
        or ".." in Path(report_name).parts
    ):
        message = "Required preservation origin is unavailable"
        raise ValueError(message)
    report_path = directory / report_name
    proof = read_record(report_path)
    original = object_record(preservation.get("result"))
    if (
        proof != original
        or proof.get("configuration_verified") is not True
        or proof.get("protected_content_preserved") is not True
        or proof.get("image") != image
        or preservation.get("image") != image
        or preservation.get("build_id") != build_id
    ):
        message = "Original exact image preservation binding is unavailable"
        raise ValueError(message)
    configuration = read_record(report_path.parent / "image-config.json")
    rootfs = object_record(configuration.get("rootfs"))
    layers = rootfs.get("diff_ids")
    composition = object_record(manifest.get("composition"))
    base = object_record(manifest.get("base"))
    base_layers = base.get("layers")
    if (
        layers != proof.get("layers")
        or layers != composition.get("layers")
        or not isinstance(layers, list)
        or not layers
        or not isinstance(base_layers, list)
        or not base_layers
        or layers[: len(base_layers)] != base_layers
        or proof.get("base_image") != base.get("image_id")
    ):
        message = "Ordered composition and original base records disagree"
        raise ValueError(message)
    config = object_record(configuration.get("config"))
    labels = object_record(config.get("Labels"))
    expected_labels = {
        "org.opencontainers.image.source": SOURCE_URL,
        "org.opencontainers.image.revision": manifest.get("adapter_revision"),
        "org.opencontainers.image.version": manifest.get("release"),
        "io.gow.full-x86.experimental": "true",
        "io.gow.full-x86.build-id": build_id,
        "io.gow.full-x86.source.kind": manifest.get("source_kind"),
        "io.gow.full-x86.cpu-variant": manifest.get("cpu_variant"),
        "io.gow.full-x86.display-backend": manifest.get("display_backend"),
        "io.gow.full-x86.input.sha256": manifest.get("input_sha256"),
        "io.gow.full-x86.input.md5": manifest.get("input_md5"),
    }
    if any(
        not isinstance(value, str) or labels.get(key) != value
        for key, value in expected_labels.items()
    ):
        message = "Source/build/selection labels do not establish ownership"
        raise ValueError(message)
    return image_identity(
        {
            "Id": image,
            "Config": config,
            "RootFS": {"Type": "layers", "Layers": layers},
            "Architecture": configuration.get("architecture"),
            "Os": configuration.get("os"),
        }
    )


class ImageCleanup:
    """Keep present working roles and release records, not tag/age heuristics."""

    def __init__(
        self,
        *,
        output: OutputRetention,
        endpoint: ImageEndpoint,
        history_root: Path | None = None,
        upload_image_id: str | None = None,
        active_artifacts: Artifacts | None = None,
    ) -> None:
        """Borrow the build owner and checked target.

        An upload ID narrows retirement to obsolete test images and pins that ID.
        During apply, its active publisher can supply exact owned reference handles.
        """
        self.output = output
        self.endpoint = endpoint
        if (
            upload_image_id is not None
            and re.fullmatch(r"sha256:[0-9a-f]{64}", upload_image_id) is None
        ):
            message = "Expected an exact upload image ID"
            raise ValueError(message)
        if active_artifacts is not None and upload_image_id is None:
            message = "An active upload publisher requires a selected exact image"
            raise ValueError(message)
        self.upload_image_id = upload_image_id
        self.active_artifacts = active_artifacts
        original_history = output.root / "output/diagnostics/integration"
        self.history_roots = (
            (original_history,)
            if history_root is None or history_root == original_history
            else (original_history, history_root)
        )

    def _records(self) -> dict[str, dict[str, object]]:
        directory = self.output.output / "images"
        records: dict[str, dict[str, object]] = {}
        if directory.is_symlink():
            message = "Retained image indexes are redirected"
            raise ValueError(message)
        if directory.exists():
            paths = sorted(directory.glob("*.json"))
            if len(paths) > _MAX_RECORDS:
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
            if len(paths) > _MAX_RECORDS:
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
            if visited > _MAX_RECORDS:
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

    @staticmethod
    def _commit_intent(path: Path, intent: Mapping[str, object]) -> None:
        if (path.exists() or path.is_symlink()) and read_record(path) != intent:
            message = "Existing incomplete image intent differs"
            raise ValueError(message)
        # An earlier replacement may be visible despite a failed fsync.
        atomic_record(path, intent)
        # Also persist the parent entry if this retirement directory was new.
        descriptor = open_directory(path.parent.parent)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _selection_roles(
        self, records: Mapping[str, dict[str, object]], observed: Mapping[str, object]
    ) -> dict[str, str]:
        """Keep actual working profiles and their exact base/compiler/recovery."""
        roles: dict[str, str] = {}
        selections = self.output.retained_selections()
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
                    _owned_path(self.output.root, path).is_file() for path in archives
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

    def _roles(
        self,
        *,
        records: Mapping[str, dict[str, object]],
        observed: Mapping[str, object],
        active: Artifacts | None,
    ) -> dict[str, str]:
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

    @staticmethod
    def _publication_metadata(manifest: Mapping[str, object], directory: Path) -> None:
        """Validate retained operation metadata without inventing a working role."""
        base = manifest.get("role") == "stock-base"
        name = "base-publication-manifest.json" if base else "publication-manifest.json"
        path = directory / name
        if not path.exists() and not path.is_symlink():
            return
        receipt = read_record(path)
        selection = object_record(manifest.get("selection")) if base else manifest
        expected = {
            key: selection.get(key)
            for key in ("release", "cpu_variant", "display_backend")
        }
        expected.update(
            {
                key: manifest.get(key)
                for key in ("image_id", "build_id", "input_sha256", "input_md5")
            }
        )
        if not base:
            expected.update(
                {key: manifest.get(key) for key in ("adapter_revision", "source_kind")}
            )
        if (
            type(receipt.get("schema")) is not int
            or receipt.get("schema") != (1 if base else _BUILD_SCHEMA)
            or receipt.get("status") not in ("success", "failed", "in-progress")
            or any(receipt.get(key) != value for key, value in expected.items())
        ):
            message = "Retained publication metadata disagrees with its original build"
            raise ValueError(message)
        if receipt["status"] == "success":
            if base:
                validate_base_receipt(receipt)
            else:
                validate_receipt(receipt)

    def _evidence_roles(
        self, records: Mapping[str, dict[str, object]]
    ) -> dict[str, str]:
        """Keep publication metadata and protect actual current evidence consumers."""
        roles: dict[str, str] = {}
        evidence_paths: list[Path] = []
        for identifier, manifest in records.items():
            directory = (
                _owned_path(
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
            self._publication_metadata(manifest, directory)
        protected = self.output.references.protected(evidence_paths)
        for identifier, path in zip(records, evidence_paths, strict=True):
            if path in protected:
                roles[identifier] = protected[path]
        return roles

    def _upload_protection(
        self, identifier: str, manifest: Mapping[str, object] | None
    ) -> str | None:
        if self.upload_image_id is None:
            return None
        if identifier == self.upload_image_id:
            return "selected-upload-image"
        if manifest is not None and manifest.get("role") == "stock-base":
            return "outside-upload-scope"
        return None

    @staticmethod
    def _recorded_retirement(
        path: Path, *, identifier: str, identity: dict[str, object]
    ) -> bool:
        if not path.exists() and not path.is_symlink():
            return False
        outcome = read_record(path)
        if (
            outcome.get("schema") != 1
            or outcome.get("image") != identifier
            or outcome.get("identity") != identity
        ):
            message = "Image retirement outcome lost its exact original binding"
            raise ValueError(message)
        return (
            outcome.get("status") in ("retired", "absent")
            and outcome.get("available") is False
        )

    def _pending(
        self,
        *,
        records: Mapping[str, dict[str, object]],
        observation: Mapping[str, object],
        present: set[str],
    ) -> list[dict[str, object]]:
        """Read interrupted exact intents; absence alone is never completion."""
        directory = self.output.output / "image-retirement"
        if directory.is_symlink():
            message = "Image retirement records are redirected"
            raise ValueError(message)
        if not directory.exists():
            return []
        paths = sorted(directory.glob("*.intent.json"))
        if len(paths) > _MAX_RECORDS:
            message = "Image retirement inventory exceeds its bound"
            raise ValueError(message)
        result: list[dict[str, object]] = []
        for path in paths:
            intent = read_record(path)
            identifier = str(intent.get("image"))
            if (
                path.name != identifier.removeprefix("sha256:") + ".intent.json"
                or intent.get("schema") != 1
            ):
                message = "Image retirement intent identity differs"
                raise ValueError(message)
            if identifier in present:
                continue
            manifest = records.get(identifier)
            if self._upload_protection(identifier, manifest) is not None:
                continue
            identity = object_record(intent.get("identity"))
            if (
                manifest is None
                or intent.get("build") != manifest
                or image_identity(identity) != _expected(self.output.root, manifest)
            ):
                message = "Incomplete image retirement lost its exact build origin"
                raise ValueError(message)
            expected_binding = object_record(identity.get("target_binding"))
            actual_binding = object_record(observation.get("target_binding"))
            if not expected_binding or expected_binding != actual_binding:
                message = "Incomplete image intent belongs to another target lifetime"
                raise ValueError(message)
            outcome_path = path.with_name(
                identifier.removeprefix("sha256:") + ".outcome.json"
            )
            completed = self._recorded_retirement(
                path=outcome_path, identifier=identifier, identity=identity
            )
            result.append(
                {
                    "image": identifier,
                    "status": "absent" if completed else "incomplete-retirement",
                    "reason": "recorded-retirement"
                    if completed
                    else "intent-without-complete-outcome",
                    "identity": identity,
                }
            )
        return result

    def _plan(self, *, active: Artifacts | None = None) -> dict[str, object]:
        """Read fresh records and references; only apply can borrow an active owner."""
        observation = self.endpoint.observe()
        if observation.get("complete") is not True:
            message = "Image reference visibility is incomplete"
            raise ValueError(message)
        records = self._records()
        selected_profiles = {
            (selection.get("release"), selection.get("cpu_variant"))
            for selection in self.output.retained_selections()
        }
        roles = self._roles(records=records, observed=observation, active=active)
        resources: list[dict[str, object]] = []
        for image in rows(observation.get("images")):
            identifier = str(image.get("Id"))
            manifest = records.get(identifier)
            reason = self._upload_protection(identifier, manifest) or roles.get(
                identifier
            )
            if (
                reason is None
                and manifest is not None
                and manifest.get("role") != "stock-base"
                and (manifest.get("release"), manifest.get("cpu_variant"))
                not in selected_profiles
            ):
                reason = "unknown-current-selection-role"
            if reason is None:
                if manifest is None:
                    reason = "foreign-or-unproven-ownership"
                else:
                    try:
                        expected = _expected(self.output.root, manifest)
                        tags = image.get("RepoTags")
                        if image_identity(image) != expected:
                            reason = "configuration-or-ordered-layers-differ"
                        elif not isinstance(tags, list) or not all(
                            isinstance(tag, str) for tag in tags
                        ):
                            reason = "unknown-image-references"
                        elif image.get("RepoDigests") or any(
                            tag != manifest.get("local_image") for tag in tags
                        ):
                            reason = "foreign-or-recovery-reference"
                    except (OSError, ValueError, TypeError):
                        reason = "unknown-original-build-or-recovery"
            resources.append(
                {
                    "image": identifier,
                    "status": "protected" if reason else "eligible",
                    "reason": reason,
                    "logical_size": image.get("logical_size"),
                    "allocated_bytes_reclaimed": None,
                    "identity": {
                        **image,
                        "target_binding": observation.get("target_binding"),
                    },
                }
            )
        resources.extend(
            self._pending(
                records=records,
                observation=observation,
                present={str(row["image"]) for row in resources},
            )
        )
        return {
            "status": "preview",
            "resources": resources,
            "allocated_bytes_reclaimed": None,
        }

    def preview(self) -> dict[str, object]:
        """Report decisions without exposing full image environments/configuration."""
        plan = self._plan()
        return {
            **plan,
            "resources": [
                {key: value for key, value in row.items() if key != "identity"}
                for row in rows(plan["resources"])
            ],
        }

    def apply(self) -> dict[str, object]:
        """Acquire the build lock, rediscover roles, commit intent and revalidate."""
        with self.output.locked():
            return self._apply()

    def _apply(self) -> dict[str, object]:
        plan = self._plan(active=self.active_artifacts)
        results: list[dict[str, object]] = []
        for candidate in rows(plan["resources"]):
            if candidate["status"] == "incomplete-retirement":
                identifier = str(candidate["image"])
                fresh = self._plan(active=self.active_artifacts)
                matching = [
                    row
                    for row in rows(fresh["resources"])
                    if row.get("image") == identifier
                ]
                if len(matching) != 1 or matching[0] != candidate:
                    results.append(
                        {
                            "image": identifier,
                            "status": "deferred",
                            "reason": "incomplete-intent-observation-changed",
                        }
                    )
                    continue
                result = {
                    "schema": 1,
                    "image": identifier,
                    "identity": candidate["identity"],
                    "status": "absent",
                    "available": False,
                    "reconciled": True,
                    "allocated_bytes_reclaimed": None,
                }
                atomic_record(
                    self.output.output
                    / "image-retirement"
                    / (identifier.removeprefix("sha256:") + ".outcome.json"),
                    result,
                )
                results.append(result)
                continue
            if candidate["status"] != "eligible":
                results.append(candidate)
                continue
            identifier = str(candidate["image"])
            # Fresh host roles and target references for each destructive step.
            fresh = self._plan(active=self.active_artifacts)
            matching = [
                row
                for row in rows(fresh["resources"])
                if row.get("image") == identifier
            ]
            if (
                len(matching) != 1
                or matching[0].get("status") != "eligible"
                or matching[0].get("identity") != candidate.get("identity")
            ):
                results.append(
                    {
                        "image": identifier,
                        "status": "deferred",
                        "reason": "identity-or-use-changed",
                    }
                )
                continue
            directory = self.output.output / "image-retirement"
            if directory.is_symlink():
                message = "Image retirement records are redirected"
                raise ValueError(message)
            directory.mkdir(mode=0o700, exist_ok=True)
            intent_path = directory / (
                identifier.removeprefix("sha256:") + ".intent.json"
            )
            intent = {
                "schema": 1,
                "image": identifier,
                "identity": candidate["identity"],
                "build": self._records()[identifier],
            }
            self._commit_intent(intent_path, intent)
            public_outcome: dict[str, object] = {}
            try:
                outcome = self.endpoint.remove(object_record(candidate["identity"]))
            except (OSError, ValueError, RuntimeError) as error:
                private_failure = failure_record("cleanup:images:remove", error)
                outcome = {
                    "status": "deletion-failed",
                    "available": None,
                    "failure": private_failure,
                }
                public_outcome = {
                    "failure": public_failure(private_failure, error),
                    "artifact_directory": str(directory),
                }
            result = {
                "schema": 1,
                "image": identifier,
                "identity": candidate["identity"],
                **outcome,
                "allocated_bytes_reclaimed": None,
            }
            atomic_record(
                directory / (identifier.removeprefix("sha256:") + ".outcome.json"),
                result,
            )
            results.append({**result, **public_outcome})
        complete = all(
            row.get("status") in ("retired", "absent", "protected")
            and not str(row.get("reason", "")).startswith(
                ("unknown", "missing-required", "unsettled")
            )
            for row in results
        )
        return {
            "status": "complete" if complete else "deferred",
            "resources": [
                {key: value for key, value in row.items() if key != "identity"}
                for row in results
            ],
            "allocated_bytes_reclaimed": None,
        }
