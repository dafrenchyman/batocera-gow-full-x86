"""Sequence explicit cleanup categories under their existing owners' lifetimes."""

import json
import uuid
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.registration import retention_registration
from batocera_gow.host.native.contracts import Transport
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.recovery.staging import (
    StagingTarget,
    preview_settled_staging,
    sweep_settled_staging,
)
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.output.errors import (
    build_output_summary,
    cleanup_summary,
    private_cleanup_failure,
)
from batocera_gow.host.output.images import ImageCleanup
from batocera_gow.host.output.retention import OutputRetention

CATEGORIES = ("diagnostics", "staging", "build-outputs", "images")
_MAX_HISTORY_DEPTH = 32
_MAX_HISTORY_ENTRIES = 4096


@dataclass(frozen=True)
class CleanupRequest:
    """An explicit category union, never authority supplied by a saved preview."""

    categories: tuple[str, ...] = CATEGORIES
    apply: bool = False

    def __post_init__(self) -> None:
        """Normalize selections in stable order and reject unknown categories."""
        requested = set(self.categories or CATEGORIES)
        if not requested.issubset(CATEGORIES):
            message = "Unknown cleanup category"
            raise ValueError(message)
        object.__setattr__(
            self,
            "categories",
            tuple(category for category in CATEGORIES if category in requested),
        )


def registered_directories(history_root: Path) -> list[Path]:
    """Discover only genuine original registrations, without adopting old names."""
    if history_root.is_symlink():
        message = "Diagnostic history root is redirected"
        raise ValueError(message)
    if not history_root.exists():
        return []
    directories: list[Path] = []
    pending = [(history_root, 0)]
    while pending:
        parent, depth = pending.pop()
        names = sorted(parent.iterdir())
        if (
            depth > _MAX_HISTORY_DEPTH
            or len(names) > _MAX_HISTORY_ENTRIES
            or len(directories) > _MAX_HISTORY_ENTRIES
        ):
            message = "Owned history discovery exceeds its finite bound"
            raise ValueError(message)
        for child in names:
            if (
                child.is_symlink()
                or not child.is_dir()
                or not (child / "artifact-owner.json").exists()
            ):
                continue
            retention_registration(child)
            directories.append(child)
            pending.append((child, depth + 1))
    return sorted(directories, key=lambda path: (-len(path.parts), str(path)))


class StagingOwner(Protocol):
    """Original settled-run staging, separate from container-stopping recovery."""

    def run(self, directory: Path, *, apply: bool) -> dict[str, object]:
        """Preview or sweep one registered run with fresh authority."""
        ...


class SettledStaging:
    """Assemble the existing recovery owner's non-stopping settled sweep."""

    def __init__(
        self,
        *,
        transport: Transport | None,
        target: str,
        host_root: str | None,
        output: OutputRetention,
    ) -> None:
        """Borrow current target authority; never replay saved grants."""
        self.transport = transport
        self.target = target
        self.host_root = host_root
        self.output = output

    def run(self, directory: Path, *, apply: bool) -> dict[str, object]:
        """Require explicit interrupted-run recovery before any sweep mutation."""
        if not apply:
            return preview_settled_staging(directory)
        if self.transport is None or self.host_root is None:
            return {
                "directory": str(directory),
                "status": "deferred",
                "reason": "fresh-target-root-authority-required",
            }
        return sweep_settled_staging(
            directory,
            target=StagingTarget(
                transport=self.transport, target=self.target, host_root=self.host_root
            ),
            references=self.output.references,
            output_root=self.output.root / "output/diagnostics/cleanup",
        )


class Cleanup:
    """Sequence selected maintained owners; preview performs no mutation."""

    def __init__(
        self,
        *,
        output: OutputRetention,
        diagnostics: DiagnosticRetention | None,
        staging: StagingOwner | None,
        images: ImageCleanup | None,
        history_root: Path | None = None,
    ) -> None:
        """Borrow category owners assembled at the command boundary."""
        self.output = output
        self.diagnostics = diagnostics
        self.staging = staging
        self.images = images
        self.history_root = (
            history_root or output.root / "output/diagnostics/integration"
        )

    def _diagnostics(self, *, apply: bool) -> dict[str, object]:
        if self.diagnostics is None:
            return {"status": "deferred", "reason": "diagnostic-owner-unavailable"}
        if apply and self.history_root.exists():
            resources = self.diagnostics.workflow_pass(self.history_root)
        else:
            resources = [
                self.diagnostics.preview(directory)
                for directory in registered_directories(self.history_root)
            ]
        return {
            "status": "preview"
            if not apply
            else "complete"
            if all(row.get("status") == "retired" for row in resources)
            else "deferred",
            "resources": resources,
        }

    def _staging(self, *, apply: bool) -> dict[str, object]:
        if self.staging is None:
            return {"status": "deferred", "reason": "staging-owner-unavailable"}
        resources = []
        directories = registered_directories(self.history_root)
        # Each outer run owns and validates its complete declared child set.
        for directory in directories:
            if any(parent in directories for parent in directory.parents):
                continue
            try:
                resources.append(self.staging.run(directory, apply=apply))
            except (OSError, NativeError, ValueError, TypeError) as error:
                resources.append(
                    {
                        "directory": str(directory),
                        "status": "deferred",
                        "reason": "unsafe-or-unavailable-original-staging",
                        "failure": private_cleanup_failure(
                            failure_record("cleanup:staging", error), error
                        ),
                    }
                )
        return {
            "status": "preview"
            if not apply
            else "complete"
            if all(row.get("status") == "complete" for row in resources)
            else "deferred",
            "resources": resources,
        }

    def _category(self, category: str, *, apply: bool) -> dict[str, object]:
        if category == "diagnostics":
            return self._diagnostics(apply=apply)
        if category == "staging":
            return self._staging(apply=apply)
        if category == "build-outputs":
            if not apply:
                return self.output.preview()
            with self.output.locked():
                return self.output.settle()
        if self.images is None:
            return {
                "status": "deferred",
                "reason": "image-target-authority-unavailable",
            }
        return self.images.apply() if apply else self.images.preview()

    def run(self, request: CleanupRequest) -> dict[str, object]:
        """Rediscover each category and publish only allowlisted console decisions."""
        results: dict[str, dict[str, object]] = {}
        publisher = (
            Artifacts(self.output.root / "output/diagnostics/cleanup", uuid.uuid4().hex)
            if request.apply
            else nullcontext()
        )
        with publisher as artifacts:
            for category in request.categories:
                try:
                    results[category] = self._category(category, apply=request.apply)
                except (OSError, ValueError, TypeError, RuntimeError) as error:
                    results[category] = {
                        "status": "deferred",
                        "reason": "unsafe-or-incomplete-observation",
                        "failure": private_cleanup_failure(
                            failure_record("cleanup:" + category, error), error
                        ),
                    }
            report: dict[str, object] = {
                "schema": 1,
                "mode": "apply" if request.apply else "preview",
                "allocated_bytes_reclaimed": None,
            }
            if artifacts is not None:
                name = "cleanup-private.json"
                parts = json.JSONEncoder(sort_keys=True).iterencode(
                    {**report, "categories": results}
                )
                artifacts.put_stream(name, (part.encode() for part in parts))
                report["private_receipt"] = str(artifacts.path / name)
        report["categories"] = {
            category: (
                build_output_summary(result)
                if category == "build-outputs"
                else cleanup_summary(result)
            )
            for category, result in results.items()
        }
        return report
