"""One locked intent, removal and truthful outcome lifetime for owned images."""

import os
import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.files import open_directory
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.output.errors import public_failure
from batocera_gow.host.output.image_endpoints import ImageEndpoint
from batocera_gow.host.output.image_inventory import MAX_IMAGE_RECORDS, ImageInventory
from batocera_gow.host.output.image_origins import expected_image
from batocera_gow.host.output.image_target import (
    image_identity,
    object_record,
    read_record,
    rows,
)
from batocera_gow.host.output.records import atomic_record
from batocera_gow.host.output.retention import OutputRetention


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
        self.inventory = ImageInventory(
            output=output,
            history_roots=(
                (original_history,)
                if history_root is None or history_root == original_history
                else (original_history, history_root)
            ),
        )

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
        if len(paths) > MAX_IMAGE_RECORDS:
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
                or image_identity(identity)
                != expected_image(self.output.root, manifest)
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
        records = self.inventory.records()
        selected_profiles = {
            (selection.get("release"), selection.get("cpu_variant"))
            for selection in self.output.selections.retained_selections()
        }
        roles = self.inventory.roles(
            records=records, observed=observation, active=active
        )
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
                        expected = expected_image(self.output.root, manifest)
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
                "build": self.inventory.records()[identifier],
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
