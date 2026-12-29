"""Fresh authorized visibility of original resources, never removal authority."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.reports.retirement_records import (
    MAX_NESTED_RETIREMENT_OWNERS,
    read_retention_record,
    retention_equivalent,
    retention_member_path,
)
from batocera_gow.host.output.references import ReferenceScanner

_MAX_PROTECTION_REASONS = 128
_MAX_PROTECTION_REASON_LENGTH = 512
_SNAPSHOT_PIN_FIELDS = 5


@dataclass(frozen=True)
class UseObservation:
    """Fresh actual resource visibility supplied by the authorized workflow."""

    complete: bool
    protected: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Reject truthy nonboolean visibility and unbounded protection facts."""
        if (
            type(self.complete) is not bool
            or len(self.protected) > _MAX_PROTECTION_REASONS
            or any(
                not isinstance(reason, str)
                or not reason
                or len(reason) > _MAX_PROTECTION_REASON_LENGTH
                for reason in self.protected
            )
        ):
            message = "Invalid actual diagnostic resource observation"
            raise NativeError(message)


@dataclass
class _OriginalResources:
    """Accumulate the original allocation and separate upload epochs unchanged."""

    originals: dict[str, dict[str, object]] = field(default_factory=dict)
    uploads: dict[str, dict[str, object]] = field(default_factory=dict)
    local_paths: list[Path] = field(default_factory=list)
    parent_roots: list[object] = field(default_factory=list)


class AuthorizedUseObserver:
    """Inspect original resources only through the current authorized transport.

    Saved requests identify what to inspect, never grant authority. Review-only
    invocations with no fresh target grant defer instead of replaying old grants.
    """

    def __init__(
        self,
        *,
        references: ReferenceScanner,
        request: Callable[[dict[str, object], float], dict[str, object]] | None,
        target: str | None,
        target_kind: str | None,
        host_root: str | None,
    ) -> None:
        """Borrow the current transport and its separately granted target scope."""
        self.references = references
        self.request = request
        self.target = target
        self.target_kind = target_kind
        self.host_root = host_root

    def _admit_rows(
        self,
        *,
        saved: Mapping[str, object],
        rows: Sequence[object],
        resources: _OriginalResources,
    ) -> UseObservation | None:
        for value in rows:
            original = record(value)
            if (
                original.get("target") != self.target
                or original.get("target_kind") != self.target_kind
                or original.get("host_root") != self.host_root
            ):
                return UseObservation(
                    complete=False,
                    protected=("original-resource-request-authority-differs",),
                )
            case_id = text(original.get("case_id"))
            previous = resources.originals.get(case_id)
            if previous is not None and not retention_equivalent(previous, original):
                return UseObservation(
                    complete=False, protected=("contradictory-original-resource-pins",)
                )
            resources.originals[case_id] = original
            owners = [
                record(item)
                for item in record(saved.get("owned_requests")).values()
                if record(item).get("case_id") == case_id
            ]
            if len(owners) > 1:
                return UseObservation(
                    complete=False, protected=("ambiguous-original-upload-authority",)
                )
            snapshot = saved.get("retention_snapshot")
            if owners and isinstance(snapshot, dict):
                upload: dict[str, object] = {
                    "request": owners[0],
                    "snapshot": snapshot,
                }
                if case_id in resources.uploads and not retention_equivalent(
                    resources.uploads[case_id], upload
                ):
                    return UseObservation(
                        complete=False,
                        protected=("contradictory-original-upload-pins",),
                    )
                resources.uploads[case_id] = upload
        return None

    @staticmethod
    def _collect_local(
        saved: Mapping[str, object], resources: _OriginalResources
    ) -> UseObservation | None:
        for name in ("development", "development_workspace"):
            value = saved.get(name)
            if not isinstance(value, dict):
                continue
            pin = value.get("pin")
            path = Path(text(value.get("path")))
            if (
                not path.is_absolute()
                or ".." in path.parts
                or not isinstance(pin, list)
                or len(pin) != _SNAPSHOT_PIN_FIELDS
                or any(type(item) is not int for item in pin)
            ):
                return UseObservation(
                    complete=False,
                    protected=("original-local-snapshot-pins-unavailable",),
                )
            resources.local_paths.append(path)
            try:
                path.lstat()
            except FileNotFoundError:
                pass
            else:
                return UseObservation(
                    complete=True, protected=("original-local-snapshot-present",)
                )
        return None

    def _admit_context(
        self, saved: Mapping[str, object], resources: _OriginalResources
    ) -> UseObservation | None:
        if (
            saved.get("target") != self.target
            or saved.get("target_kind") != self.target_kind
            or saved.get("host_root") != self.host_root
        ):
            return UseObservation(
                complete=False,
                protected=("original-resource-origin-authority-differs",),
            )
        rows = saved.get("retention_originals")
        if not isinstance(rows, list):
            return UseObservation(
                complete=False, protected=("original-resource-pins-unavailable",)
            )
        roots = saved.get("retention_parent_roots", [])
        if not isinstance(roots, list) or len(roots) != len(
            sequence(saved.get("parent_case_directories", []))
        ):
            return UseObservation(
                complete=False, protected=("original-parent-resource-pins-unavailable",)
            )
        resources.parent_roots.extend(roots)
        refused = self._admit_rows(saved=saved, rows=rows, resources=resources)
        if refused is not None:
            return refused
        return None

    @staticmethod
    def _enqueue_origins(
        root: Path,
        saved: Mapping[str, object],
        pending: list[tuple[Path, Mapping[str, object]]],
    ) -> UseObservation | None:
        for key in ("review_source_report", "original_session_path"):
            origin = saved.get(key)
            if isinstance(origin, str):
                source = Path(origin)
                if not source.is_absolute() or ".." in source.parts:
                    return UseObservation(
                        complete=False, protected=("invalid-original-resource-origin",)
                    )
                pending.append(
                    (
                        source.parent,
                        read_retention_record(source.parent / "run-context.json"),
                    )
                )
        for name in sequence(saved.get("case_directories", [])):
            child = retention_member_path(root, name)
            pending.append((child, read_retention_record(child / "run-context.json")))
        return None

    def _collect_originals(
        self,
        directory: Path,
        context: Mapping[str, object],
        resources: _OriginalResources,
    ) -> UseObservation | None:
        pending = [(directory, context)]
        seen: set[Path] = set()
        while pending:
            root, saved = pending.pop()
            if root in seen:
                continue
            if len(seen) >= MAX_NESTED_RETIREMENT_OWNERS:
                return UseObservation(
                    complete=False, protected=("invalid-original-resource-context",)
                )
            seen.add(root)
            refused = self._admit_context(saved, resources)
            if refused is not None:
                return refused
            refused = self._enqueue_origins(root=root, saved=saved, pending=pending)
            if refused is not None:
                return refused
            refused = self._collect_local(saved, resources)
            if refused is not None:
                return refused
        return None

    @staticmethod
    def _observed_use(observed: Mapping[str, object]) -> tuple[bool, list[str]]:
        if type(observed.get("complete")) is not bool or not isinstance(
            observed.get("protected"), list
        ):
            message = "Malformed original-resource observation"
            raise NativeError(message)
        return observed["complete"] is True, [
            text(item) for item in sequence(observed["protected"])
        ]

    def _inspect_originals(self, resources: _OriginalResources) -> UseObservation:
        if self.request is None:
            return UseObservation(
                complete=False,
                protected=("fresh-original-target-authority-unavailable",),
            )
        reasons: set[str] = set()
        complete = True
        for original in resources.originals.values():
            request = dict(original)
            request.update(
                action="retention_inspect", run_id=original["case_id"], timeout=14.0
            )
            request["retention_parent_roots"] = resources.parent_roots
            current_upload = resources.uploads.get(text(original["case_id"]))
            if current_upload is not None:
                captured = record(
                    record(current_upload["request"]).get("configuration")
                )
                request.update(
                    retention_original=original,
                    retention_upload=current_upload,
                    development_snapshot=captured.get("development_snapshot"),
                    development_mounts=captured.get("development_mounts"),
                    retention_snapshot=current_upload["snapshot"],
                    retention_resources={
                        **record(original.get("retention_resources")),
                        "development_snapshot": captured.get("development_snapshot"),
                    },
                )
            try:
                observed = self.request(request, 15.0)
                current_complete, current_reasons = self._observed_use(observed)
                complete = complete and current_complete
                reasons.update(current_reasons)
            except (OSError, NativeError, ValueError, TypeError):
                complete = False
                reasons.add("original-resource-visibility-unavailable")
        return UseObservation(complete=complete, protected=tuple(sorted(reasons)))

    def __call__(
        self, directory: Path, context: Mapping[str, object]
    ) -> UseObservation:
        """Reconcile bounded original identities without trusting cleanup flags."""
        if (
            self.request is None
            or context.get("target") != self.target
            or context.get("target_kind") != self.target_kind
            or context.get("host_root") != self.host_root
        ):
            return UseObservation(
                complete=False,
                protected=("fresh-original-target-authority-unavailable",),
            )
        resources = _OriginalResources()
        refused = self._collect_originals(
            directory=directory, context=context, resources=resources
        )
        if refused is not None:
            return refused
        if not resources.originals:
            return UseObservation(
                complete=False, protected=("original-resource-observation-unavailable",)
            )
        if resources.local_paths:
            protected = self.references.protected(resources.local_paths)
            if protected:
                return UseObservation(
                    complete=False, protected=tuple(sorted(set(protected.values())))
                )
        return self._inspect_originals(resources)
