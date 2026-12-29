"""Guarded durable retirement, original intent reconciliation and truthful outcomes."""

import json
import os
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.artifacts.allocation import check_artifact_path
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.registration import RETENTION_OWNER_SCHEMA
from batocera_gow.host.native.reports.retirement_records import (
    MAX_RECEIPT_BYTES,
    MAX_RETIREMENT_ORIGIN_DEPTH,
    RETIREMENT_OWNER_TOKEN_LENGTH,
    RETIREMENT_SCHEMA,
    RetirementIncompleteError,
    read_retention_record,
    read_retirement_receipt,
    require_retention_publication,
    retention_equivalent,
)
from batocera_gow.host.native.retention.discovery import MAX_HISTORY_OWNERS
from batocera_gow.host.native.retention.inventory import (
    retirement_inventory,
    unlink_retirement_member,
)
from batocera_gow.host.native.retention.observation import UseObservation
from batocera_gow.host.native.retention.originals import (
    admit_original_report,
    reviewed_original,
)
from batocera_gow.host.native.retention.policy import RetentionPolicy
from batocera_gow.host.native.retention.preview import preview_retention
from batocera_gow.host.native.retention.protection import guard_publishers
from batocera_gow.host.output.references import ReferenceScanner
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION


class DiagnosticRetention:
    """Retire registered owned evidence under existing publication/quota locks."""

    def __init__(
        self,
        *,
        policy: RetentionPolicy,
        references: ReferenceScanner,
        observe: Callable[[Path, Mapping[str, object]], UseObservation],
        now: Callable[[], float] = time.time,
        active_artifacts: Artifacts | None = None,
    ) -> None:
        """Borrow actual reference/resource inspectors, with an injectable clock."""
        self.policy = policy
        self.references = references
        self.observe = observe
        self.now = now
        self.active_artifacts = active_artifacts

    def workflow_pass(self, history_root: Path) -> list[dict[str, object]]:
        """Settle registered history at an explicitly authorized lifecycle hook.

        Call at start/finalization, between cases, and effectful review/cleanup.
        This never runs on a timer. Unknown/historical roots are not adopted.
        Resource visibility is obtained independently for every original owner.
        """
        history_root = history_root.absolute()
        root = open_directory(history_root)
        try:
            metadata = os.fstat(root)
            if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
                message = "Unsafe diagnostic retention history root"
                raise NativeError(message)
            with os.scandir(root) as entries:
                names = [entry.name for entry in entries]
            if len(names) > MAX_HISTORY_OWNERS:
                message = "Diagnostic history inventory exceeds its finite bound"
                raise NativeError(message)
            candidates = [
                history_root / name
                for name in sorted(names)
                if len(name) == RETIREMENT_OWNER_TOKEN_LENGTH
                and all(character in "0123456789abcdef" for character in name)
            ]
        finally:
            os.close(root)
        results: list[dict[str, object]] = []
        visited: set[Path] = set()

        def visit(directory: Path, depth: int) -> None:
            if (
                directory in visited
                or depth >= MAX_RETIREMENT_ORIGIN_DEPTH
                or len(visited) >= MAX_HISTORY_OWNERS
            ):
                message = "Cyclic or excessive owned diagnostic history"
                raise NativeError(message)
            visited.add(directory)
            if self.active_artifacts is not None and (
                self.active_artifacts.path.is_relative_to(directory)
                or directory.is_relative_to(self.active_artifacts.path)
            ):
                results.append(
                    {
                        "directory": str(directory),
                        "status": "deferred",
                        "reason": "active-publisher",
                    }
                )
                return
            try:
                for child in self._history_children(directory, history_root):
                    visit(child, depth + 1)
                result = self._retire_history_owner(directory)
            except (OSError, NativeError, ValueError, TypeError) as error:
                result = {
                    "status": "deferred",
                    "reason": "unsafe-or-unavailable-owner",
                    "error": type(error).__name__,
                }
            results.append({"directory": str(directory), **result})

        for directory in candidates:
            visit(directory, 0)
        return results

    @staticmethod
    def _history_children(directory: Path, history_root: Path) -> tuple[Path, ...]:
        owner = read_retention_record(directory / "artifact-owner.json")
        pin = directory.lstat()
        registered_history = Path(text(owner.get("history_root")))
        if (
            type(owner.get("schema")) is not int
            or owner.get("schema") != RETENTION_OWNER_SCHEMA
            or owner.get("directory") != str(directory)
            or owner.get("pin") != [pin.st_dev, pin.st_ino]
            or not registered_history.is_relative_to(history_root)
            or not directory.is_relative_to(registered_history)
        ):
            message = "Diagnostic owner belongs to another history"
            raise NativeError(message)
        return tuple(
            child
            for child in sorted(directory.iterdir())
            if len(child.name) == RETIREMENT_OWNER_TOKEN_LENGTH
            and all(character in "0123456789abcdef" for character in child.name)
            and (child / "artifact-owner.json").exists()
        )

    def _retire_history_owner(self, directory: Path) -> dict[str, object]:
        context = read_retention_record(directory / "run-context.json")
        report_path: Path | None = None
        if context.get("status") == "passed":
            reports = [
                directory / name
                for name in ("session-report.json", "report.json")
                if (directory / name).exists()
            ]
            if len(reports) != 1:
                message = "Successful diagnostic owner has ambiguous original reports"
                raise NativeError(message)
            report_path = reports[0]
        return self.retire(directory, report_path=report_path)

    def preview(self, directory: Path) -> dict[str, object]:
        """Read eligibility and typed retirement state without effects or queries."""
        return preview_retention(directory, policy=self.policy, now=self.now())

    def _retire_inactive(
        self,
        *,
        artifacts: Artifacts,
        context: Mapping[str, object],
        owner: Mapping[str, object],
        guards: Sequence[tuple[Artifacts, int]],
        report_path: Path | None,
    ) -> dict[str, object]:
        directory = artifacts.path
        observation = self._observe(guards)
        if not observation.complete or observation.protected:
            return {
                "status": "deferred",
                "reason": "unknown-or-active-resource",
                "protected": list(observation.protected),
            }
        with artifacts.retention_transaction():
            protected = self._references(guards)
        if protected:
            return {
                "status": "deferred",
                "reason": "actual-reference",
                "references": list(protected.values()),
            }
        existing = directory / "retention-completion.json"
        if existing.exists() or existing.is_symlink():
            return self._reconcile_intent(
                artifacts=artifacts,
                context=context,
                guards=guards,
            )
        report_path, report, assessments, cases = admit_original_report(
            directory, context=context, report_path=report_path
        )
        reviewed = reviewed_original(report)
        reason = self.policy.eligibility(
            context=context, now=self.now(), reviewed=reviewed, reconciled=True
        )
        if reason not in ("reviewed-success", "expired"):
            return {"status": "deferred", "reason": reason}
        with artifacts.retention_transaction():
            files, children = retirement_inventory(directory)
            operation = uuid.uuid4().hex
            completion = {
                "schema": RETIREMENT_SCHEMA,
                "manifest_version": MANIFEST_VERSION,
                "operation": operation,
                "directory": str(directory),
                "owner": owner,
                "reason": reason,
                "ended_utc": context.get("ended_utc"),
                "last_activity_utc": context.get("last_activity_utc"),
                "report_name": report_path.name if report_path is not None else None,
                "report": report if reviewed else None,
                "context": context,
                "cases": cases,
                "files": files,
                "preservation_assessments": assessments,
                "children": list(children),
            }
            self._publish(artifacts, "retention-completion.json", completion)
            self._publish(
                artifacts,
                "retention-intent.json",
                {
                    "schema": RETIREMENT_SCHEMA,
                    "operation": operation,
                    "files": files,
                    "children": list(children),
                },
            )
            return self._delete_recorded(
                artifacts,
                completion=completion,
                guards=guards,
            )

    def retire(
        self, directory: Path, *, report_path: Path | None = None
    ) -> dict[str, object]:
        """Apply only after fresh owner, actual resources and consumer checks.

        The caller must hold fresh workflow authorization for the saved target.
        This method grants none and never queries a target to fabricate proof.
        Failed publication blocks deletion. Partial outcomes remain partial.
        """
        directory = directory.absolute()
        try:
            completed = read_retirement_receipt(directory)
        except RetirementIncompleteError:
            completed = None
        if completed is not None:
            return read_retention_record(directory / "retention-outcome.json")
        with ExitStack() as stack:
            artifacts = stack.enter_context(Artifacts.reopen_retention(directory))
            context = read_retention_record(directory / "run-context.json")
            owner = read_retention_record(directory / "artifact-owner.json")
            guards, refused = guard_publishers(
                stack=stack,
                artifacts=artifacts,
                owner=owner,
                policy=self.policy,
                now=self.now,
            )
            if refused is not None:
                return {"status": "deferred", "reason": refused}
            return self._retire_inactive(
                artifacts=artifacts,
                context=context,
                owner=owner,
                guards=guards,
                report_path=report_path,
            )

    def _reconcile_intent(
        self,
        artifacts: Artifacts,
        *,
        context: Mapping[str, object],
        guards: Sequence[tuple[Artifacts, int]],
    ) -> dict[str, object]:
        """Reconcile only an original durable intent after fresh actual non-use."""
        completion = read_retention_record(artifacts.path / "retention-completion.json")
        require_retention_publication(artifacts.path, "retention-completion.json")
        if (
            type(completion.get("schema")) is not int
            or completion.get("schema") != RETIREMENT_SCHEMA
            or completion.get("directory") != str(artifacts.path)
            or not retention_equivalent(
                completion.get("owner"),
                read_retention_record(artifacts.path / "artifact-owner.json"),
            )
            or not retention_equivalent(completion.get("context"), dict(context))
            or completion.get("reason") not in ("expired", "reviewed-success")
        ):
            message = "Unsupported interrupted diagnostic retirement"
            raise NativeError(message)
        outcome = artifacts.path / "retention-outcome.json"
        if outcome.exists() or outcome.is_symlink():
            require_retention_publication(artifacts.path, "retention-outcome.json")
            observed = read_retention_record(outcome)
            if (
                type(observed.get("schema")) is not int
                or observed.get("schema") != RETIREMENT_SCHEMA
                or observed.get("operation") != completion.get("operation")
                or observed.get("status") not in ("retired", "partial")
            ):
                message = "Unsupported observed diagnostic retirement outcome"
                raise NativeError(message)
            if observed.get("status") == "retired":
                read_retirement_receipt(artifacts.path)
                return observed
        intent_path = artifacts.path / "retention-intent.json"
        expected = {
            "schema": RETIREMENT_SCHEMA,
            "operation": completion.get("operation"),
            "files": completion.get("files"),
            "children": completion.get("children"),
        }
        with artifacts.retention_transaction():
            if intent_path.exists() or intent_path.is_symlink():
                require_retention_publication(artifacts.path, "retention-intent.json")
                if not retention_equivalent(
                    read_retention_record(intent_path), expected
                ):
                    message = "Interrupted diagnostic intent differs"
                    raise NativeError(message)
            else:
                # Completion alone never authorized unlinking. Before creating
                # the first intent, every planned original must still exist.
                files, children = retirement_inventory(artifacts.path)
                if not retention_equivalent(
                    files, completion.get("files")
                ) or not retention_equivalent(
                    list(children), completion.get("children")
                ):
                    message = "Original diagnostic inventory changed before intent"
                    raise NativeError(message)
                self._publish(artifacts, "retention-intent.json", expected)
            return self._delete_recorded(
                artifacts,
                completion=completion,
                guards=guards,
            )

    def _delete_recorded(
        self,
        artifacts: Artifacts,
        *,
        completion: Mapping[str, object],
        guards: Sequence[tuple[Artifacts, int]],
    ) -> dict[str, object]:
        """Reinspect actual references under locks, then unlink only pinned files."""
        directory = artifacts.path
        retirement_inventory(
            directory, missing_allowed=frozenset(record(completion.get("files")))
        )
        observation = self._observe(guards)
        protected = self._references(guards)
        if protected or not observation.complete or observation.protected:
            return {
                "status": "deferred",
                "reason": "fresh-non-use-not-established",
                "references": list(protected.values()),
                "protected": list(observation.protected),
            }
        removed: list[str] = []
        failures: list[dict[str, object]] = []
        for name, pin in record(completion.get("files")).items():
            try:
                check_artifact_path(artifacts)
                unlink_retirement_member(directory, name, pin)
            except FileNotFoundError:
                # Only a durable original intent permits reconciliation of an
                # already absent member. No new acceptance is inferred here.
                removed.append(name)
            except (OSError, NativeError) as error:
                failures.append(
                    {
                        "file": name,
                        "error": type(error).__name__,
                        "errno": getattr(error, "errno", None),
                        "message": str(error)[:512],
                    }
                )
            else:
                removed.append(name)
        previous_path = directory / "retention-outcome.json"
        previous = (
            read_retention_record(previous_path) if previous_path.exists() else {}
        )
        attempt = previous.get("attempt", 0)
        if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 0:
            message = "Invalid diagnostic retirement attempt counter"
            raise NativeError(message)
        original_failure = directory / "retention-original-failure.json"
        if failures and not original_failure.exists():
            self._publish(
                artifacts,
                "retention-original-failure.json",
                {
                    "schema": RETIREMENT_SCHEMA,
                    "operation": completion.get("operation"),
                    "failures": failures,
                    "observed_utc": self.now(),
                },
            )
        if original_failure.exists():
            require_retention_publication(directory, original_failure.name)
        outcome = {
            "schema": RETIREMENT_SCHEMA,
            "operation": completion.get("operation"),
            "status": "partial" if failures else "retired",
            "removed": removed,
            "failures": failures,
            "observed_utc": self.now(),
            "attempt": attempt + 1,
            "original_failure": original_failure.name
            if original_failure.exists()
            else None,
        }
        artifacts.refresh_retention_usage()
        self._publish(
            artifacts=artifacts,
            name="retention-outcome.json",
            value=outcome,
            update=previous_path.exists(),
        )
        return outcome

    def _observe(self, guards: Sequence[tuple[Artifacts, int]]) -> UseObservation:
        """Reconcile every original scope, not an inferred empty leaf claim."""
        observations = [
            self.observe(
                publisher.path,
                read_retention_record(publisher.path / "run-context.json"),
            )
            for publisher, _foreground in guards
        ]
        return UseObservation(
            complete=all(observation.complete for observation in observations),
            protected=tuple(
                sorted(
                    {
                        reason
                        for observation in observations
                        for reason in observation.protected
                    }
                )
            ),
        )

    def _references(self, guards: Sequence[tuple[Artifacts, int]]) -> dict[Path, str]:
        """Exempt exact locked descriptors; include the original shared run."""
        candidates = tuple(publisher.path for publisher, _foreground in guards)
        descriptors: tuple[int, ...] = tuple(
            descriptor
            for publisher, foreground in guards
            for descriptor in (
                publisher.descriptor,
                publisher.history_descriptor,
                publisher.quota_descriptor,
                foreground,
            )
        )
        if self.active_artifacts is not None and not any(
            self.active_artifacts.path.is_relative_to(path) for path in candidates
        ):
            try:
                active = self.active_artifacts.retention_handles()
            except NativeError:
                return self.references.protected(
                    candidates, retention_descriptors=descriptors
                )
            held = guards[0][0].quota_descriptor
            active_quota = os.fstat(active[2])
            held_quota = os.fstat(held)
            if (active_quota.st_dev, active_quota.st_ino) == (
                held_quota.st_dev,
                held_quota.st_ino,
            ):
                descriptors += (active[0], active[1], held, active[3])
        return self.references.protected(candidates, retention_descriptors=descriptors)

    @staticmethod
    def _publish(
        artifacts: Artifacts,
        name: str,
        value: Mapping[str, object],
        *,
        update: bool = False,
    ) -> None:
        data = json.dumps(value, sort_keys=True).encode() + b"\n"
        if len(data) > MAX_RECEIPT_BYTES:
            message = "Compact diagnostic retention receipt exceeds its bound"
            raise NativeError(message)
        if update:
            if name != "retention-outcome.json":
                message = "Only observed diagnostic availability may be updated"
                raise NativeError(message)
            require_retention_publication(artifacts.path, name)
            artifacts.replace_retention_outcome(data)
        else:
            artifacts.put(name, data)
