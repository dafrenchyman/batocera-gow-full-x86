"""Admit reached evidence and reduce one retained case without live execution."""

import json
import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, text, text_number
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.retired import admit_retired_case
from batocera_gow.host.native.reports.review_judgments import (
    validate_case_judgments,
    validate_xemu_judgments,
    validate_xenia_judgments,
)
from batocera_gow.host.native.validation.captures import png_identity
from batocera_gow.host.native.validation.partial_source_logs import (
    admit_partial_source_containment,
    admit_partial_source_sample,
    duckstation_refusal_actor,
    pre_chord_refusal_actor,
)
from batocera_gow.host.native.validation.source_logs import (
    admit_source_log_containment,
    admit_source_log_receipts,
)
from batocera_gow.host.native.validation.structured_preservation import (
    assess_preservation,
)
from batocera_gow.runtime.diagnostics.system.resolution.validation import (
    validate_resolution_contract,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.integration_cases import CaseDefinition, admit_manifest_case
from batocera_gow.runtime.selection import ImageSelection

MAX_REVIEWER_LENGTH = 512
CANONICAL_REVIEW_SCHEMA = 2


class _CaseAdmission:
    """Admit one retained lifecycle without mixing original evidence ownership."""

    def __init__(
        self,
        definition: CaseDefinition,
        row: Mapping[str, object],
        *,
        selection: ImageSelection,
        directory: Path,
        result: dict[str, object],
    ) -> None:
        self.definition = definition
        self.row = row
        self.selection = selection
        self.directory = directory
        self.result = result
        self.image = row.get("image")
        self.build_id = row.get("build_id")
        previous = row.get("diagnostic_failures", [])
        if not isinstance(previous, list) or any(
            not isinstance(value, dict) for value in previous
        ):
            message = "Invalid original diagnostic failures"
            raise NativeError(message)
        self.failures: list[dict[str, object]] = list(previous)
        self.behavior = row.get("behavior", row.get("status", "failed"))
        self.reached: list[object] = []
        self.files: dict[str, object] = {}
        self.probe: dict[str, object] | None = None

    def reduce(self) -> dict[str, object]:
        self.admit_origin()
        self.admit_required_evidence()
        self.admit_probe()
        self.admit_settlement()
        self.admit_review()
        return self.finish()

    def admit_origin(self) -> None:
        reached = self.row.get("reached_stages")
        if not isinstance(reached, list) or any(
            not isinstance(stage, str) for stage in reached
        ):
            self.failures.append(
                {"operation": "admit-case-stages", "reason": "missing-or-invalid"}
            )
            reached = []
        self.reached = reached
        if self.behavior == "passed":
            missing_stages = [
                stage
                for stage in self.definition.successful_stages()
                if stage not in self.reached
            ]
            if missing_stages:
                self.failures.append(
                    {
                        "operation": "admit-case-stages",
                        "missing": missing_stages,
                    }
                )
        if (
            self.row.get("case_id") != self.definition.id
            or not isinstance(self.image, str)
            or re.fullmatch(r"sha256:[a-f0-9]{64}", self.image) is None
            or not isinstance(self.build_id, str)
            or re.fullmatch(r"[a-f0-9]{32}", self.build_id) is None
            or type(self.row.get("contract_version")) is not int
            or self.row.get("contract_version") != self.definition.contract_version
            or assess_preservation(
                {
                    "selection": self.row.get("selection"),
                    "declaration": self.row.get("declaration"),
                },
                {
                    "selection": self.selection.record(),
                    "declaration": self.definition.record(self.selection),
                },
            ).get("equivalent")
            is not True
        ):
            self.failures.append(
                {
                    "operation": "admit-case-contract",
                    "reason": "incompatible-origin-or-declaration",
                }
            )

    def admit_required_evidence(self) -> None:
        evidence = self.row.get("evidence", {})
        if not isinstance(evidence, dict) or not isinstance(
            evidence.get("files", {}), dict
        ):
            message = "Invalid integration artifact references"
            raise NativeError(message)
        self.files = record(evidence.get("files", {}))
        for requirement in self.definition.evidence(self.selection):
            if requirement.stage not in self.reached:
                continue
            reference = self.files.get(requirement.name)
            if not isinstance(reference, str):
                self.failures.append(
                    {
                        "operation": "admit-required-evidence",
                        "evidence": requirement.name,
                        "reason": "reference-not-published",
                    }
                )
                continue
            try:
                value = self.read_required_evidence(requirement.name, reference)
                if requirement.name in (
                    "emulator-probe.json",
                    "transport-probe.json",
                    "frontend-probe.json",
                    "parent-input-report.json",
                    "system-probe.json",
                ):
                    self.probe = value
            except (NativeError, OSError, ValueError, TypeError) as error:
                self.failures.append(
                    {
                        **failure_record("admit-required-evidence", error),
                        "evidence": requirement.name,
                    }
                )

    def read_required_evidence(self, name: str, reference: str) -> dict[str, object]:
        data = read_private_artifact(retained_artifact_path(self.directory, reference))
        value = record(json.loads(data)) if name.endswith(".json") else {}
        if name == "case-context.json":
            self.validate_context(value)
        if name == "integration-manifest.json":
            self.validate_manifest(value)
        if name == "resolution-contract.json":
            validate_resolution_contract(
                observed=value,
                producer=ProducerMode(
                    width=self.definition.width,
                    height=self.definition.height,
                    refresh=self.definition.refresh,
                ),
                selection=self.selection,
            )
        if name == "source-log-containment.json":
            admit_source_log_containment(value, self.definition)
        if name.endswith(".png") and png_identity(data) != (
            self.definition.width,
            self.definition.height,
        ):
            message = "Retained capture geometry differs"
            raise NativeError(message)
        return value

    def validate_context(self, value: dict[str, object]) -> None:
        if (
            value.get("case_id") != self.definition.id
            or type(value.get("contract_version")) is not int
            or value.get("contract_version") != self.definition.contract_version
            or assess_preservation(
                {
                    "selection": value.get("selection"),
                    "declaration": value.get("declaration"),
                },
                {
                    "selection": self.selection.record(),
                    "declaration": self.definition.record(self.selection),
                },
            ).get("equivalent")
            is not True
            or value.get("image") != self.image
            or value.get("build_id") != self.build_id
            or value.get("debug") not in ("0", "1")
            or value.get("debug") != self.row.get("debug")
        ):
            message = "Captured case context differs"
            raise NativeError(message)

    def validate_manifest(self, value: dict[str, object]) -> None:
        admit_manifest_case(value, self.definition, self.selection)
        declared = value.get("cases")
        selected = (
            [
                item
                for item in declared
                if isinstance(item, dict) and item.get("id") == self.definition.id
            ]
            if isinstance(declared, list)
            else []
        )
        if (
            type(value.get("version")) is not int
            or assess_preservation(
                {"selection": value.get("selection"), "cases": selected},
                {
                    "selection": self.selection.record(),
                    "cases": [self.definition.record(self.selection)],
                },
            ).get("equivalent")
            is not True
        ):
            message = "Retained installed manifest scalar types or declaration differ"
            raise NativeError(message)

    def admit_probe(self) -> None:
        if self.probe is None:
            return
        try:
            self.validate_probe(self.probe)
        except (NativeError, OSError, ValueError, TypeError) as error:
            self.failures.append(failure_record("admit-typed-probe", error))

    def validate_probe(self, probe: dict[str, object]) -> None:
        # Load the retained native consumer only when reducing typed probe evidence.
        from batocera_gow.host.native.reports.probe import validate_retained_probe  # noqa: PLC0415

        validate_retained_probe(
            definition=self.definition,
            row=self.row,
            probe=probe,
            directory=self.directory,
        )
        if self.definition.source_log_directories and self.behavior == "passed":
            if self.definition.control != "none":
                self.validate_partial_source_log(probe)
                return
            log = record(probe.get("source_log_settlement"))
            if (
                log.get("status") != "passed"
                or log.get("writer_settled") is not True
                or log.get("read_eof") is not True
                or text_number(log.get("available_bytes")) <= 0
                or log.get("writer_directory")
                not in self.definition.source_log_directories
                or log.get("resolved_directory")
                != "/home/retro/.native-source-logs/duckstation"
            ):
                message = "Source-log writer did not settle in its bounded filesystem"
                raise NativeError(message)
            self.validate_source_log_receipts(probe)

    def validate_partial_source_log(self, probe: dict[str, object]) -> None:
        """Admit this refusal's reached proof without ordinary terminal facts."""
        cleanup = record(self.row.get("cleanup"))
        if (
            "rendered" in self.reached
            or probe.get("backend") != "duckstation"
            or probe.get("case") != self.definition.legacy_name
            or probe.get("image_selection") != self.selection.record()
            or cleanup.get("status") != "passed"
            or cleanup.get("errors") != []
            or any(
                cleanup.get(key) is not True
                for key in (
                    "state_removed",
                    "container_absent",
                    "lobby_absent",
                    "startup_resolved",
                )
            )
            or self.files.get("emulator-launcher-exit.json") is not None
            or (
                self.definition.control == "pre-chord-death"
                and self.files.get("emulator-before-chord.json") is not None
            )
        ):
            message = "DuckStation pre-chord source log has invalid origin or cleanup"
            raise NativeError(message)
        actor = (
            pre_chord_refusal_actor(probe)
            if self.definition.control == "pre-chord-death"
            else duckstation_refusal_actor(probe, self.definition.control)
        )
        source, startup, provider = (
            self.read_required_evidence(name, text(self.files.get(name)))
            for name in (
                "duckstation-source-log-private.json",
                "source-log-containment.json",
                "duckstation-provider-actor.json",
            )
        )
        pinned = record(provider.get("actor"))
        if not all(
            type(pinned.get(key)) is int and pinned[key] == actor[key] for key in actor
        ):
            message = "DuckStation source-log writer differs from the provider actor"
            raise NativeError(message)
        admit_partial_source_containment(
            definition=self.definition, startup=startup, probe=probe, source=source
        )
        admit_partial_source_sample(source, actor)

    def validate_source_log_receipts(self, probe: dict[str, object]) -> None:
        """Read both originals from their owned saved paths."""
        boundary, source = (
            record(
                json.loads(
                    read_private_artifact(
                        retained_artifact_path(self.directory, self.files.get(name))
                    )
                )
            )
            for name in (
                "emulator-launcher-exit.json",
                "duckstation-source-log-private.json",
            )
        )
        admit_source_log_receipts(probe=probe, boundary=boundary, source=source)

    def admit_settlement(self) -> None:
        attempted = (
            self.row.get("child_action_attempted") is True
            or self.behavior == "passed"
            or any(
                stage in self.reached
                for stage in ("startup", "scenario", "launcher", "rendered", "cleanup")
            )
        )
        settlement = self.row.get("process_settlement")
        required_settlement = (
            "payload_received",
            "exit_observed",
            "stdout_eof",
            "stderr_eof",
            "settled",
        )
        if attempted and (
            not isinstance(settlement, dict)
            or any(settlement.get(key) is not True for key in required_settlement)
        ):
            self.failures.append(
                {
                    "operation": "admit-process-settlement",
                    "missing": [
                        key
                        for key in required_settlement
                        if not isinstance(settlement, dict)
                        or settlement.get(key) is not True
                    ],
                }
            )

    def admit_review(self) -> None:
        if (
            self.definition.review(self.selection)
            and self.row.get("visual_acceptance") == "accepted"
        ):
            try:
                self.validate_review()
            except (NativeError, ValueError, TypeError) as error:
                self.failures.append(failure_record("admit-visual-review", error))

    def validate_review(self) -> None:
        review = record(self.row.get("visual_review"))
        captures = record(review.get("captures"))
        judgments = record(review.get("judgments"))
        required_captures = {
            requirement.name
            for requirement in self.definition.evidence(self.selection)
            if requirement.name.endswith(".png") and requirement.stage in self.reached
        }
        reviewer = review.get("reviewer")
        if (
            review.get("status") != "accepted"
            or review.get("case")
            not in (self.definition.id, self.definition.legacy_name)
            or not isinstance(reviewer, str)
            or not reviewer.strip()
            or len(reviewer) > MAX_REVIEWER_LENGTH
            or set(captures) != required_captures
            or any(captures[name] != self.files.get(name) for name in required_captures)
        ):
            message = "Missing or incompatible original review"
            raise NativeError(message)
        if "schema" in review:
            if (
                type(review.get("schema")) is not int
                or review.get("schema") != CANONICAL_REVIEW_SCHEMA
                or review.get("image") != self.row.get("image")
                or review.get("build_id") != self.row.get("build_id")
            ):
                message = "Unsupported canonical review origin"
                raise NativeError(message)
            validate_case_judgments(
                definition=self.definition,
                selection=self.selection,
                judgments=judgments,
                captures=required_captures,
            )
        elif self.definition.legacy_name == "xbox360-xenia-canary":
            validate_xenia_judgments(judgments)
        elif self.definition.legacy_name == "xbox-xemu":
            validate_xemu_judgments(judgments)
        elif self.definition.legacy_name == "mrboom-mrboom":
            if judgments != {
                "mrboom-title.png": "MrBoom title",
                "mrboom-menu-open-1.png": "RetroArch Quick Menu",
                "mrboom-menu-open-2.png": "RetroArch Quick Menu",
                "mrboom-menu-closed.png": "MrBoom title returned",
            }:
                message = "MrBoom review lacks required title/menu/return judgments"
                raise NativeError(message)
        else:
            message = "Frontend review requires explicit content attestation"
            raise NativeError(message)

    def finish(self) -> dict[str, object]:
        result = self.result
        cleanup = self.row.get("cleanup")
        cleanup_ok = isinstance(cleanup, dict) and cleanup.get("status") == "passed"
        review_required = self.definition.review(self.selection)
        reviewed = review_required and self.row.get("visual_acceptance") == "accepted"
        result.update(
            behavior=self.behavior,
            diagnostics="failed" if self.failures else "passed",
            diagnostic_failures=self.failures,
            visual_acceptance="accepted"
            if reviewed
            else "unreviewed"
            if review_required
            else "not-required",
        )
        if self.failures or not cleanup_ok or self.behavior == "failed":
            result["status"] = "failed"
        elif self.behavior in ("blocked", "skipped-no-media"):
            result["status"] = "blocked"
        elif self.behavior in ("interrupted", "not-run"):
            result["status"] = self.behavior
        elif review_required and not reviewed:
            result["status"] = "visual review pending"
        elif self.behavior == "passed":
            result["status"] = "passed"
        else:
            result["status"] = "failed"
        return result


def reduce_case(
    definition: CaseDefinition,
    row: Mapping[str, object],
    *,
    selection: ImageSelection,
    directory: Path,
) -> dict[str, object]:
    """Require a compatible origin, real reached boundaries and independent I/O."""
    result = dict(row)
    if not definition.applicable(selection):
        result.update(status="inapplicable", behavior="not-run", diagnostics="not-due")
        return result
    retired = admit_retired_case(
        directory=directory,
        row=row,
        definition=definition,
        selection=selection,
    )
    if retired is not None:
        return retired
    return _CaseAdmission(
        definition=definition,
        row=row,
        selection=selection,
        directory=directory,
        result=result,
    ).reduce()
