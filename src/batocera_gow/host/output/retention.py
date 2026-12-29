"""Single locked intent, mutation, reconciliation and availability lifetime."""

import fcntl
import shutil
import subprocess
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.host.output.payload_contracts import (
    RETIREMENT_INTENT,
    RETIREMENT_OUTCOME,
)
from batocera_gow.host.output.payload_contracts import available as payload_available
from batocera_gow.host.output.payload_records import (
    attempt_boundary,
    intent_entry,
    retirement_mode,
    retirement_payloads,
)
from batocera_gow.host.output.payloads import PayloadInventory
from batocera_gow.host.output.promotion import OutputPromotion
from batocera_gow.host.output.records import atomic_record
from batocera_gow.host.output.references import ReferenceScanner
from batocera_gow.host.output.selections import OutputSelections
from batocera_gow.provenance import project_mounts


class OutputRetention:
    """Own one output lock and guarded payload retirement pass."""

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
        self.selections = OutputSelections(root)
        self.promotion = OutputPromotion(self.selections)
        self.inventory = PayloadInventory(self.output)

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Refuse competing builds instead of overwriting another attempt's work."""
        self.selections.check_boundary()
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
                    "--entrypoint",
                    "/opt/batocera-gow/bin/python",
                    self.builder,
                    "-m",
                    "batocera_gow.builder.stock.commands",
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
        candidates, _refused = self.inventory.discover()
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

    def preview(
        self,
        *,
        current: Path | None = None,
        failed_attempt: Path | None = None,
        selected_build: Mapping[str, object] | None = None,
        protected_paths: Sequence[Path] = (),
    ) -> dict[str, object]:
        """Discover the existing payload policy without creating locks or records."""
        self.selections.check_boundary()
        if not self.output.exists():
            return {
                "schema": 1,
                "status": "preview",
                "payloads": {},
                "current": None,
                "current_available": False,
            }
        candidates, refused = self.inventory.discover()
        self.inventory.availability_targets(candidates, refused)
        if current is None:
            current = self.selections.current_artifact()
        for parent in {path.parent for path in candidates}:
            retirement_payloads(self.output, parent / RETIREMENT_INTENT, outcomes=False)
            retirement_payloads(self.output, parent / RETIREMENT_OUTCOME, outcomes=True)
        stable = self.selections.stable_artifacts()
        if selected_build is not None:
            stable.update(self.selections.selection_artifacts(selected_build))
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

    def _intent(self, path: Path, kind: str) -> dict[str, object]:
        """Commit exact allowlisted payload authority before any associated unlink."""
        info = path.lstat()
        pin = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]
        relative = path.relative_to(self.output).as_posix()
        target = path.parent / RETIREMENT_INTENT
        payloads = retirement_payloads(self.output, target, outcomes=False)
        retirement_payloads(
            self.output, path.parent / RETIREMENT_OUTCOME, outcomes=True
        )
        entry = intent_entry(
            {"kind": kind, "pin": pin},
            mode=retirement_mode(self.output, path.parent, relative),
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
        payloads = retirement_payloads(
            self.output, path.parent / RETIREMENT_INTENT, outcomes=False
        )
        relative = path.relative_to(self.output).as_posix()
        entry = payloads.get(relative)
        if entry is None:
            return "absent"
        outcomes = retirement_payloads(
            self.output, path.parent / RETIREMENT_OUTCOME, outcomes=True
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
        target = path.parent / RETIREMENT_OUTCOME
        payloads = retirement_payloads(self.output, target, outcomes=True)
        available = payload_available(path)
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
            outcome["available"] = payload_available(path)
            return
        self.selections.check_boundary()
        parent = path.parent
        if parent.is_symlink() or (
            attempt_boundary(self.output, parent)
            and not self.inventory.owned_attempt(parent)
        ):
            return
        planned = retirement_payloads(
            self.output, parent / RETIREMENT_INTENT, outcomes=False
        )
        entry = intent_entry(planned.get(path.relative_to(self.output).as_posix()))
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
        candidates, refused = self.inventory.discover()
        availability_targets = self.inventory.availability_targets(candidates, refused)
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
