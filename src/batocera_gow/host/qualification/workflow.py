"""Qualify one normal immutable image without building or changing deployment."""

import json
import uuid
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, ExitStack
from pathlib import Path
from typing import Protocol

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.reports.session_review import (
    ReviewBuild,
    apply_session_reviews,
)
from batocera_gow.host.native.retention.protection import (
    hold_publisher,
    protect_evidence,
)
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.output.records import evidence_directory
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.provenance import PRESERVATION_SCHEMA
from batocera_gow.runtime.integration_cases import get_case, resolve_selectors
from batocera_gow.runtime.selection import ImageSelection

QUALIFICATION_SCHEMA = 2
PRESERVATION_REFERENCE_PARTS = 2


class CheckPhase(Protocol):
    """A bounded check returning only sanitized evidence and actual outcomes."""

    def run(self, artifacts: Artifacts) -> dict[str, object]:
        """Retain evidence in the borrowed private directory, never delete history."""
        ...


def preservation_evidence(
    snapshot: BuildSnapshot, manifest: Path, stock: Path
) -> dict[str, object]:
    """Validate retained schema2 preservation results for the selected build."""
    build = record(json.loads(manifest.read_text(encoding="utf-8")))
    preservation = record(build.get("preservation"))
    relative = Path(str(preservation.get("report", "")))
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        message = "Normal build preservation reference is invalid"
        raise NativeError(message)
    directory = evidence_directory(snapshot.root, manifest)
    report = directory / relative
    if report.is_symlink() or not report.resolve().is_relative_to(directory.resolve()):
        message = "Normal build preservation reference escapes its output"
        raise NativeError(message)
    if (
        preservation.get("stock") != "stock-manifest.json"
        or stock.name != preservation["stock"]
        or stock.is_symlink()
        or stock.resolve() != (directory / "stock-manifest.json").resolve()
        or relative.name != "inventory-verification.json"
        or len(relative.parts) != PRESERVATION_REFERENCE_PARTS
        or not relative.parts[0].startswith("verification-")
    ):
        message = "Normal build preservation paths are invalid"
        raise NativeError(message)
    record(json.loads(stock.read_text(encoding="utf-8")))
    result = record(json.loads(report.read_text(encoding="utf-8")))
    count = result.get("verified_stock_paths")
    additions = result.get("added_paths")
    if (
        preservation.get("schema") != PRESERVATION_SCHEMA
        or preservation.get("image") != snapshot.image
        or preservation.get("build_id") != snapshot.build_id
        or preservation.get("result") != result
        or type(count) is not int
        or count <= 0
        or type(additions) is not int
        or additions < 0
        or build.get("diagnostic_only", False) is not False
    ):
        message = "Complete normal image-bound preservation evidence required"
        raise NativeError(message)
    return {
        "status": "passed",
        "reused": True,
        "inventory_executed": False,
        "image": snapshot.image,
        "build_id": snapshot.build_id,
        "stock": preservation["stock"],
        "report": preservation["report"],
        "result": result,
    }


def _review_phase_evidence(
    report_path: Path,
    report: dict[str, object],
    preservation: dict[str, object],
) -> dict[str, object]:
    """Compare retained parsed phase outcomes without replaying measurements."""
    phases = dict(record(report.get("phases")))
    retained_preservation = dict(record(phases.get("preservation")))
    retained_preservation.pop("evidence", None)
    if retained_preservation != preservation:
        message = "Qualification preservation evidence changed"
        raise NativeError(message)
    local = record(phases.get("local"))
    if local.get("status") == "passed" and (
        local.get("cleanup_complete") is not True
        or record(local.get("pytest")) != {"status": "passed", "exit_code": 0}
    ):
        message = "Qualification behavioral result is invalid"
        raise NativeError(message)
    packaged = record(phases.get("packaged"))
    if (
        packaged.get("status") == "passed"
        and record(
            json.loads(
                read_private_artifact(report_path.parent / "packaged-check.json")
            )
        )
        != packaged
    ):
        message = "Original packaged qualification evidence changed"
        raise NativeError(message)
    return phases


class Qualification:
    """Sequence failure barriers and retain one image-bound private aggregate."""

    def __init__(  # noqa: PLR0913 - independent borrowed phase and native boundaries.
        self,
        snapshot: BuildSnapshot,
        preservation: Callable[[], dict[str, object]],
        local: CheckPhase,
        packaged: CheckPhase,
        native: Callable[[], AbstractContextManager[NativeSession]],
        *,
        artifacts: Artifacts,
        saved_runs: Sequence[Path] = (),
    ) -> None:
        """Borrow verified inputs/checks; native factory must have no eager effects."""
        self.snapshot: BuildSnapshot = snapshot
        self.verify_preservation: Callable[[], dict[str, object]] = preservation
        self.preservation: dict[str, object] = preservation()
        self.local: CheckPhase = local
        self.packaged: CheckPhase = packaged
        self.native: Callable[[], AbstractContextManager[NativeSession]] = native
        self.artifacts: Artifacts = artifacts
        self.saved_runs: tuple[Path, ...] = tuple(saved_runs)

    def _check_preservation(self) -> None:
        """Recheck retained preservation results between phases."""
        if self.verify_preservation() != self.preservation:
            message = "Image preservation evidence changed"
            raise NativeError(message)

    def run(self) -> dict[str, object]:
        """Stop on failure, unwind owned native resources and retain outcomes."""
        with ExitStack() as consumers:
            consumers.enter_context(protect_evidence(self.saved_runs))
            return self._run(consumers)

    def _run(self, consumers: ExitStack) -> dict[str, object]:
        """Keep borrowed original evidence pinned through final publication."""
        phases: dict[str, object] = {
            "preservation": self.preservation,
            "local": {"status": "not-run"},
            "packaged": {"status": "not-run"},
            "native": {"status": "not-run"},
        }
        report: dict[str, object] = {
            "schema": QUALIFICATION_SCHEMA,
            "status": "failed",
            "full_qualification": False,
            "image": self.snapshot.image,
            "build_id": self.snapshot.build_id,
            "phases": phases,
            "cleanup_complete": True,
            "limits": [
                "Server-side only; client video/audio and physical input unobserved",
                "Only eligible mounted media; no all-catalog or gameplay qualification",
                "No deployment, registration, configuration change or service restart",
            ],
        }
        active = "local"
        session: NativeSession | None = None
        try:
            self._check_preservation()
            self.artifacts.put(
                "preservation-reuse.json",
                json.dumps(self.preservation, sort_keys=True).encode() + b"\n",
            )
            phases["preservation"] = {
                **self.preservation,
                "evidence": "preservation-reuse.json",
            }
            for name, check in (("local", self.local), ("packaged", self.packaged)):
                active = name
                phases[name] = {"status": "running"}
                if name == "packaged":
                    report["cleanup_complete"] = False
                result = check.run(self.artifacts)
                phases[name] = result
                report["cleanup_complete"] = result.get("cleanup_complete") is True
                if result.get("status") != "passed" or not report["cleanup_complete"]:
                    return report
                self._check_preservation()
            active = "native"
            phases["native"] = {"status": "running"}
            report["cleanup_complete"] = False
            if not self.saved_runs:
                with self.native() as session:
                    consumers.enter_context(hold_publisher(session.artifacts))
                    session.run("all")
            aggregate = self._native_phase(session)
            phases["native"] = aggregate
            report["cleanup_complete"] = aggregate.get("cleanup_complete") is True
            self._check_preservation()
            if (
                aggregate.get("full_regression_gate") is True
                and aggregate.get("evidence_complete") is True
                and report["cleanup_complete"] is True
            ):
                report.update(status="passed", full_qualification=True)
            elif aggregate.get("status") in (
                "visual review pending",
                "incomplete",
                "interrupted",
            ):
                report["status"] = aggregate["status"]
        except (
            NativeError,
            OSError,
            ValueError,
            InterruptedError,
            KeyboardInterrupt,
        ) as error:
            # Never persist arbitrary exception messages, argv, paths or settings.
            if active == "native":
                phases[active] = self._native_phase(session)
                report["cleanup_complete"] = (
                    record(phases[active]).get("cleanup_complete") is True
                )
            else:
                previous = record(phases[active])
                phases[active] = {
                    **previous,
                    "status": previous["status"]
                    if previous.get("status") == "passed"
                    else "failed",
                    "barrier_failure": type(error).__name__,
                }
            report["failure"] = type(error).__name__
        finally:
            try:
                self._check_preservation()
            except (NativeError, OSError, ValueError):
                report.update(status="failed", full_qualification=False)
                report["failure"] = "preservation-changed"
            self.artifacts.put(
                "qualification-report.json",
                json.dumps(report, indent=2, sort_keys=True).encode() + b"\n",
            )
        return report

    def _native_phase(self, session: NativeSession | None) -> dict[str, object]:
        """Record live owned cleanup separately from saved acceptance admission."""
        phase = self._native_evidence()
        if session is not None and (settled := session.final_report) is not None:
            phase["cleanup_complete"] = settled.get("cleanup_complete") is True
        return phase

    def _native_evidence(self) -> dict[str, object]:
        """Read the maintained session's published result, including setup failure."""
        if self.saved_runs:
            try:
                aggregate = compose_saved_runs(self.saved_runs, require=("all",))
                path = self._publish_saved_composition(aggregate)
                return self._admit_native_evidence(aggregate=aggregate, path=path)
            except (NativeError, OSError, ValueError) as error:
                return {
                    "status": "failed",
                    "cleanup_complete": False,
                    "failure": "invalid-explicit-saved-native",
                    "failure_class": type(error).__name__,
                }
        reports = list((self.artifacts.path / "native").glob("*/session-report.json"))
        if len(reports) != 1:
            return {
                "status": "failed",
                "cleanup_complete": False,
                "failure": "missing-native-aggregate",
            }
        path = reports[0]
        try:
            return self._read_native_evidence(path)
        except (NativeError, OSError, ValueError) as error:
            name = "native-evidence-failure-" + uuid.uuid4().hex + ".json"
            try:
                self.artifacts.put(
                    name,
                    json.dumps(failure_record("read-native-evidence", error)).encode()
                    + b"\n",
                )
            except (NativeError, OSError, ValueError) as secondary:
                error.add_note(
                    "Native failure publication also failed: " + str(secondary)
                )
            return {
                "status": "failed",
                "cleanup_complete": False,
                "full_regression_gate": False,
                "acceptance_complete": False,
                "evidence_complete": False,
                "failure": "invalid-native-aggregate",
                "evidence": path.relative_to(self.artifacts.path).as_posix(),
                "failure_evidence": name,
            }

    def _publish_saved_composition(self, aggregate: dict[str, object]) -> Path:
        """Publish one unchanged explicit saved-case composition exactly once."""
        path = self.artifacts.path / "saved-native-composition.json"
        payload = json.dumps(aggregate, sort_keys=True).encode() + b"\n"
        if not path.exists():
            self.artifacts.put(path.name, payload)
        elif read_private_artifact(path) != payload:
            message = "Explicit saved native origins changed during qualification"
            raise NativeError(message)
        return path

    def _read_native_evidence(self, path: Path) -> dict[str, object]:
        """Bind one published native result to the selected immutable build."""
        aggregate = validate_saved_run(path)
        return self._admit_native_evidence(aggregate=aggregate, path=path)

    def _admit_native_evidence(
        self, *, aggregate: dict[str, object], path: Path
    ) -> dict[str, object]:
        """Apply exact-image/full-inventory admission to fresh and saved cases."""
        selection = ImageSelection.from_record(aggregate)
        rows = [record(value) for value in sequence(aggregate.get("cases"))]
        required = {
            case.id
            for case in resolve_selectors(("all",))
            if case.applicable(selection)
        }
        selected = {
            str(row.get("case_id"))
            for row in rows
            if get_case(str(row.get("case_id"))).applicable(selection)
        }
        if (
            selected != required
            or aggregate.get("image") != self.snapshot.image
            or aggregate.get("build_id") != self.snapshot.build_id
        ):
            message = "Current native inventory differs from selected immutable build"
            raise NativeError(message)
        retained = {
            key: value
            for key, value in aggregate.items()
            if key
            in (
                "status",
                "evidence_complete",
                "cleanup_complete",
                "acceptance_complete",
                "manifest_version",
                "full_frontend_receiver_gate",
                "counts",
                "preparation",
            )
        }
        retained.update(
            full_regression_gate=aggregate.get("status") == "passed"
            and aggregate.get("acceptance_complete") is True
            and aggregate.get("evidence_complete") is True
            and aggregate.get("cleanup_complete") is True,
            evidence=path.relative_to(self.artifacts.path).as_posix(),
        )
        return retained

    @staticmethod
    def resume_review(  # noqa: PLR0913 - bind independent phase, review, preservation and current-image authorities.
        *,
        snapshot: BuildSnapshot,
        report_path: Path,
        reviewed_paths: Sequence[Path],
        stock_manifest: Path,
        preservation: dict[str, object],
        build_id: str,
        selection: ImageSelection,
        artifacts: Artifacts,
    ) -> dict[str, object]:
        """Recompute qualification locally from immutable phase and visual evidence.

        No check phase, Docker operation, native preparation or target connection
        occurs here. Failed phases and original nonvisual failures stay blocking.
        """
        with protect_evidence((report_path, *reviewed_paths)):
            return Qualification._resume_review(
                snapshot=snapshot,
                report_path=report_path,
                reviewed_paths=reviewed_paths,
                stock_manifest=stock_manifest,
                preservation=preservation,
                build_id=build_id,
                selection=selection,
                artifacts=artifacts,
            )

    @staticmethod
    def _resume_review(  # noqa: PLR0913 - lifetime wrapper retains the public independent authorities.
        *,
        snapshot: BuildSnapshot,
        report_path: Path,
        reviewed_paths: Sequence[Path],
        stock_manifest: Path,
        preservation: dict[str, object],
        build_id: str,
        selection: ImageSelection,
        artifacts: Artifacts,
    ) -> dict[str, object]:
        """Publish only after admission while every original owner remains held."""
        original = read_private_artifact(report_path)
        report = record(json.loads(original))
        if report.get("review_resumption") is not None:
            message = "Review resumption requires the immutable original qualification"
            raise NativeError(message)
        if (
            report.get("schema") != QUALIFICATION_SCHEMA
            or report.get("image") != snapshot.image
            or report.get("build_id") != snapshot.build_id
        ):
            message = "Qualification review does not match selected build"
            raise NativeError(message)
        phases = _review_phase_evidence(
            report_path=report_path,
            report=report,
            preservation=preservation,
        )
        native = record(phases.get("native"))
        relative = Path(str(native.get("evidence", "")))
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            message = "Qualification native evidence reference is invalid"
            raise NativeError(message)
        session_path = report_path.parent / relative
        if session_path.is_symlink() or not session_path.resolve().is_relative_to(
            report_path.parent.resolve()
        ):
            message = "Qualification native evidence escapes its output"
            raise NativeError(message)
        session = record(json.loads(read_private_artifact(session_path)))
        if any(native[key] != session.get(key) for key in native if key != "evidence"):
            message = "Original native session outcomes changed"
            raise NativeError(message)
        aggregate = apply_session_reviews(
            build=ReviewBuild(
                snapshot=snapshot, build_id=build_id, selection=selection
            ),
            session_path=session_path,
            reviewed_paths=reviewed_paths,
            stock_manifest=stock_manifest,
            artifacts=artifacts,
        )
        phases["native"] = {
            **native,
            **{key: aggregate[key] for key in native if key in aggregate},
            "evidence": "session-report.json",
        }
        passed = (
            all(
                record(phases[name]).get("status") == "passed"
                for name in ("preservation", "local", "packaged", "native")
            )
            and aggregate.get("full_regression_gate") is True
            and aggregate.get("evidence_complete") is True
            and aggregate.get("cleanup_complete") is True
            and not report.get("failure")
        )
        derived = {
            **report,
            "phases": phases,
            "status": "passed" if passed else "failed",
            "full_qualification": passed,
            "original_qualification_path": str(report_path.resolve()),
            "phase_evidence_origins": {
                name: str(report_path.parent.resolve())
                for name in ("preservation", "local", "packaged")
            }
            | {"native": str(artifacts.path.resolve())},
            "review_resumption": "local-only-no-phase-replay",
        }
        artifacts.put("original-qualification-report.json", original)
        artifacts.put(
            "qualification-report.json",
            json.dumps(derived, indent=2, sort_keys=True).encode() + b"\n",
        )
        return derived
