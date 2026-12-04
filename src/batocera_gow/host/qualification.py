"""Qualify one normal immutable image without building or changing deployment."""

import json
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol

from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_freshness import BuildSnapshot
from batocera_gow.host.native_matrix import aggregate_regression
from batocera_gow.host.native_preparation import (
    NativeSession,
    retained_coordinator_bindings,
    validate_retained_transport,
)
from batocera_gow.host.native_remote import NativeError, record, sequence
from batocera_gow.host.output_retention import evidence_directory
from batocera_gow.host.qualification_checks import validate_parent_input_binding
from batocera_gow.provenance import PRESERVATION_SCHEMA
from batocera_gow.runtime.media_catalog import emulator_cases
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


def _continue_case(observed: dict[str, object], name: str) -> bool:
    """Continue only after complete cleanup and a pass or explicit media skip."""
    if (
        observed.get("evidence_complete") is not True
        or observed.get("cleanup_complete") is not True
        or observed.get("diagnostic_only") is True
        or observed.get("interruption")
    ):
        return False
    if observed.get("status") in ("passed", "skipped-no-media"):
        return True
    rows = observed.get("cases")
    return isinstance(rows, list) and any(
        record(row).get("name") == name
        and record(row).get("status") == "skipped-no-media"
        for row in rows
    )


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
    if local.get("status") == "passed":
        if local.get("evidence_directory") != "measurement":
            message = "Qualification measurement directory is invalid"
            raise NativeError(message)
        retained = record(local.get("evidence"))
        for name in ("coverage.json", "coverage-run.json"):
            observed = record(
                json.loads(
                    read_private_artifact(report_path.parent / "measurement" / name)
                )
            )
            if retained.get(name) != observed:
                message = "Original qualification measurement changed"
                raise NativeError(message)
        read_private_artifact(report_path.parent / "measurement" / ".coverage")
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
    ) -> None:
        """Borrow verified inputs/checks; native factory must have no eager effects."""
        self.snapshot: BuildSnapshot = snapshot
        self.verify_preservation: Callable[[], dict[str, object]] = preservation
        self.preservation: dict[str, object] = preservation()
        self.local: CheckPhase = local
        self.packaged: CheckPhase = packaged
        self.native: Callable[[], AbstractContextManager[NativeSession]] = native
        self.artifacts: Artifacts = artifacts

    def _check_preservation(self) -> None:
        """Recheck retained preservation results between phases."""
        if self.verify_preservation() != self.preservation:
            message = "Image preservation evidence changed"
            raise NativeError(message)

    def run(self) -> dict[str, object]:
        """Stop on failure, unwind owned native resources and retain outcomes."""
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
            with self.native() as session:
                for name in (
                    *(
                        ("parent-input",)
                        if session.config.image_selection.display_backend
                        == "stock-labwc"
                        else ()
                    ),
                    "frontend",
                    "receivers",
                    *(
                        case.identifier
                        for case in emulator_cases(session.config.image_selection)
                    ),
                ):
                    observed = session.run(name)
                    if not _continue_case(observed, name):
                        break
            aggregate = self._native_evidence()
            phases["native"] = aggregate
            report["cleanup_complete"] = aggregate.get("cleanup_complete") is True
            self._check_preservation()
            if (
                aggregate.get("full_regression_gate") is True
                and aggregate.get("evidence_complete") is True
                and report["cleanup_complete"] is True
            ):
                report.update(status="passed", full_qualification=True)
        except (
            NativeError,
            OSError,
            ValueError,
            InterruptedError,
            KeyboardInterrupt,
        ) as error:
            # Never persist arbitrary exception messages, argv, paths or settings.
            if active == "native":
                phases[active] = self._native_evidence()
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

    def _native_evidence(self) -> dict[str, object]:
        """Read the maintained session's published result, including setup failure."""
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
        except (NativeError, OSError, ValueError):
            return {
                "status": "failed",
                "cleanup_complete": False,
                "failure": "invalid-native-aggregate",
            }

    def _read_native_evidence(self, path: Path) -> dict[str, object]:
        """Bind one published native result to the selected immutable build."""
        aggregate = record(json.loads(path.read_text(encoding="utf-8")))
        retained: dict[str, object] = {
            key: aggregate[key]
            for key in (
                "status",
                "full_regression_gate",
                "full_frontend_receiver_gate",
                "parent_input_gate",
                "evidence_complete",
                "cleanup_complete",
                "regression_matrix",
                "counts",
                "backend_counts",
                "emulator_exit_coverage",
                "selected_cases",
                "preparation",
            )
            if key in aggregate
        }
        retained.update(
            evidence=path.relative_to(self.artifacts.path).as_posix(),
        )
        if ImageSelection.from_record(aggregate).display_backend == "stock-labwc":
            parent = validate_parent_input_binding(
                path,
                aggregate,
                image=self.snapshot.image,
                build_id=self.snapshot.build_id,
            )
            if parent.get("status") != "passed":
                retained.update(status="failed", full_regression_gate=False)
        reduced = aggregate_regression(
            cases=[record(row) for row in sequence(aggregate.get("cases"))],
            receivers=[
                record(row) for row in sequence(aggregate.get("receiver_checks"))
            ],
            evidence_complete=aggregate.get("evidence_complete") is True,
            cleanup_complete=aggregate.get("cleanup_complete") is True,
            interrupted=bool(aggregate.get("session_error")),
            selection=ImageSelection.from_record(aggregate),
            parent_input=(
                record(record(aggregate.get("reports"))["parent-input"])
                if "parent-input" in record(aggregate.get("reports"))
                else None
            ),
            image=self.snapshot.image,
            build_id=self.snapshot.build_id,
        )
        if reduced.get("full_regression_gate") is not True:
            retained.update(status="failed", full_regression_gate=False)
        if reduced.get("full_regression_gate") is True:
            reports = record(aggregate.get("reports"))
            _, receiver_path = retained_coordinator_bindings(
                session_path=path, session=aggregate, reports=reports
            )
            validate_retained_transport(receiver_path, record(reports.get("receivers")))
        if (
            aggregate.get("image") != self.snapshot.image
            or aggregate.get("build_id") != self.snapshot.build_id
            or aggregate.get("diagnostic_only") is True
            or aggregate.get("experimental_overlay")
            or any(
                record(value).get("diagnostic_only") is True
                or bool(record(value).get("experimental_overlay"))
                or record(value).get("qualification_eligible") is False
                for value in record(aggregate.get("reports")).values()
            )
        ):
            retained.update(status="failed", full_regression_gate=False)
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
        aggregate = NativeSession.resume_review(
            snapshot=snapshot,
            session_path=session_path,
            reviewed_paths=reviewed_paths,
            stock_manifest=stock_manifest,
            build_id=build_id,
            selection=selection,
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
