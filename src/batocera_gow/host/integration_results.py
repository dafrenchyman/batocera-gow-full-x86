# pyright: reportImportCycles=false
# Native PNG/probe consumers load only during reduction; retention constructs
# RunContext and admits saved reports only on invocation. These deferred edges
# cannot execute during initialization of this reducer or its collaborators.
"""Durable foreground checkpoints and reached-stage acceptance reduction."""

import base64
import binascii
import copy
import json
import math
import os
import re
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.host.audio_health import assess_preservation
from batocera_gow.host.integration_evidence import retained_artifact_path
from batocera_gow.host.integration_retention import admit_retired_case, register_owner
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_remote import (
    NativeError,
    number,
    record,
    text,
    text_number,
)
from batocera_gow.host.native_review_judgments import (
    validate_case_judgments,
    validate_xemu_judgments,
    validate_xenia_judgments,
)
from batocera_gow.runtime.emulator_lifecycle import ExitBudgets
from batocera_gow.runtime.integration_cases import (
    MANIFEST_VERSION,
    CaseDefinition,
    admit_manifest_case,
    get_case,
)
from batocera_gow.runtime.integration_logs import source_log_exit_admitted
from batocera_gow.runtime.media_catalog import EmulatorCase
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.resolution_contract import validate_resolution_contract
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import (
    STOCK_LOOKUP_MAX_BYTES,
    STOCK_LOOKUP_REFUSAL,
    STOCK_UNKNOWN_EMULATOR,
    StockContract,
)

MAX_OPERATIONS = 128
MAX_FACT_MAPPING_ITEMS = 64
MAX_ERROR_PATH = 4096
MAX_CAUSES = 8
MAX_SYSTEM_OPERATIONS = 8
MAX_ERROR_NOTES = 8
MAX_REVIEWER_LENGTH = 512
CANONICAL_REVIEW_SCHEMA = 2
_SOURCE_LOG_ACTOR_ROLES = 3
_SOURCE_LOG_SAMPLE_BYTES = 64 * 1024
SESSION_SCHEMA = 1
PARENT_CASE_REPORT = "parent-case-report.json"
_SESSION_OUTCOMES = {
    "accepted",
    "blocked",
    "failed",
    "inapplicable",
    "incomplete",
    "interrupted",
    "not-due",
    "not-required",
    "not-run",
    "not-started",
    "passed",
    "running",
    "skipped-no-media",
    "unreviewed",
    "visual review pending",
}
_SESSION_STAGES = {
    "preparation",
    "startup",
    "launcher",
    "rendered",
    "scenario",
    "cleanup",
}


class _FactBounds:
    """Track one recursive fact budget and only its currently active containers."""

    def __init__(self, *, system_receipts: bool) -> None:
        self.remaining = 2 * 1024**2 if system_receipts else 65536
        self.maximum_depth = 20 if system_receipts else 8
        self.maximum_string = 128 * 1024 if system_receipts else 8192
        self.maximum_items = 128 if system_receipts else 64
        self.truncated = False
        self.active: set[int] = set()

    def visit(self, item: object, depth: int) -> object:
        self.remaining -= 1
        if self.remaining <= 0 or depth >= self.maximum_depth:
            self.truncated = True
            return {"unavailable": "fact-bound"}
        if item is None or isinstance(item, (bool, int, float)):
            return item
        if isinstance(item, str):
            return self.string(item)
        if isinstance(item, bytes):
            return self.binary(item)
        return self.container(item, depth)

    def string(self, item: str) -> object:
        limit = min(self.maximum_string, self.remaining)
        self.remaining -= min(len(item), limit)
        if len(item) > limit:
            self.truncated = True
            return {"value": item[:limit], "truncated": True, "characters": len(item)}
        return item

    def binary(self, item: bytes) -> dict[str, object]:
        limit = min(65536, max(0, self.remaining * 3 // 4))
        encoded = base64.b64encode(item[:limit]).decode("ascii")
        self.remaining -= len(encoded)
        self.truncated = self.truncated or len(item) > limit
        return {
            "encoding": "base64",
            "value": encoded,
            "bytes": len(item),
            "truncated": len(item) > limit,
        }

    def container(self, item: object, depth: int) -> object:
        if id(item) in self.active:
            self.truncated = True
            return {"unavailable": "cyclic-facts"}
        if isinstance(item, Mapping):
            return self.mapping(item, depth + 1)
        if isinstance(item, (list, tuple)):
            self.active.add(id(item))
            try:
                result = [
                    self.visit(child, depth + 1)
                    for child in item[: self.maximum_items]
                    if self.remaining > 0
                ]
                if len(result) != len(item):
                    self.truncated = True
                return result
            finally:
                self.active.remove(id(item))
        self.truncated = True
        return {"unavailable": type(item).__name__}

    def mapping(self, items: Mapping[str, object], depth: int) -> dict[str, object]:
        self.active.add(id(items))
        result: dict[str, object] = {}
        try:
            for ordinal, (key, item) in enumerate(items.items()):
                if ordinal >= MAX_FACT_MAPPING_ITEMS or self.remaining <= 0:
                    self.truncated = True
                    result["_truncated"] = True
                    break
                if not isinstance(key, str):
                    self.truncated = True
                    continue
                name = key[:128]
                self.remaining -= max(1, len(name))
                if name != key:
                    self.truncated = True
                result[name] = self.visit(item, depth)
            return result
        finally:
            self.active.remove(id(items))


def _bounded_facts(
    value: Mapping[str, object],
    *,
    system_receipts: bool = False,
) -> tuple[dict[str, object], bool]:
    """Bound generic operands or the finite system dispatch's original receipts."""
    bounds = _FactBounds(system_receipts=system_receipts)
    result = bounds.mapping(value, 0)
    return result, bounds.truncated


def failure_record(
    operation: str, error: BaseException, operands: Mapping[str, object] | None = None
) -> dict[str, object]:
    """Preserve a bounded cycle-safe private chain, including implicit OS causes."""

    def describe(value: BaseException, maximum: int) -> dict[str, object]:
        message = str(value)
        observed: dict[str, object] = {
            "class": type(value).__name__,
            "message": message[:maximum],
            "message_truncated": len(message) > maximum,
            "errno": value.errno if isinstance(value, OSError) else None,
        }
        actual_operands: dict[str, object] = {}
        if isinstance(value, OSError):
            for name, path in (
                ("filename", value.filename),
                ("filename2", value.filename2),
            ):
                if path is not None:
                    actual_operands[name] = os.fsdecode(path)[:4096]
                    actual_operands[name + "_truncated"] = (
                        len(os.fsdecode(path)) > MAX_ERROR_PATH
                    )
        observed["operands"] = actual_operands
        details = getattr(value, "facts", None)
        if isinstance(details, Mapping):
            original = details.get("original_failure")
            operations = (
                original.get("operations") if isinstance(original, Mapping) else None
            )
            receipts = (
                isinstance(operations, list)
                and len(operations) <= MAX_SYSTEM_OPERATIONS
                and all(isinstance(item, Mapping) for item in operations)
            )
            observed["details"], observed["details_truncated"] = _bounded_facts(
                details, system_receipts=receipts
            )
        notes = getattr(value, "__notes__", ())
        if notes:
            observed["notes"] = [str(note)[:8192] for note in notes[:8]]
            observed["notes_truncated"] = len(notes) > MAX_ERROR_NOTES
        return observed

    result = describe(error, 65536)
    result["operation"] = operation
    observed_operands, clipped = _bounded_facts(operands or {})
    observed_operands.update(record(result["operands"]))
    result.update(operands=observed_operands, operands_truncated=clipped)
    seen = {id(error)}
    chain: list[dict[str, object]] = []
    current = error.__cause__ or (
        error.__context__ if not error.__suppress_context__ else None
    )
    while current is not None and len(chain) < MAX_CAUSES and id(current) not in seen:
        seen.add(id(current))
        chain.append(describe(current, 8192))
        current = current.__cause__ or (
            current.__context__ if not current.__suppress_context__ else None
        )
    result.update(
        causes=chain,
        cause_chain_truncated=current is not None,
        cause_chain_cycle=current is not None and id(current) in seen,
    )
    return result


class RunContext:
    """Current bounded state, not an event service or resumable job.

    Context is committed before effects. Checkpoint publication failure prevents
    new effects; cleanup callers may explicitly record it and continue cleanup.
    """

    def __init__(self, artifacts: Artifacts, context: Mapping[str, object]) -> None:
        """Commit immutable selection and mutable owner context before allocation."""
        self.artifacts = artifacts
        register_owner(artifacts)
        artifacts.claim_foreground()
        self.state: dict[str, object] = {
            **context,
            "schema": 2,
            "manifest_version": MANIFEST_VERSION,
            "history_root": str(artifacts.history_root),
            "status": "running",
            "owner_pid": os.getpid(),
            "clock_domain": "host-monotonic",
            "operations": [],
            "original_failure": None,
            "secondary_failures": [],
            "retention_originals": [],
        }
        self.operations: list[dict[str, object]] = []
        self.failures: list[dict[str, object]] = []
        self._authority_fields = (
            "target_kind",
            "target",
            "target_identity",
            "image",
            "build_id",
            "selection",
            "host_root",
        )
        self._target_binding = copy.deepcopy(
            {key: context[key] for key in self._authority_fields if key in context}
        )
        self._namespace_binding = copy.deepcopy(context.get("local_namespace"))
        if (
            artifacts.parent is not None
            and artifacts.parent.case_id is None
            and "shared_run_report" not in context
        ):
            self.state["shared_run_report"] = str(
                artifacts.parent.path / "session-report.json"
            )
        self.commit()

    def commit(self) -> None:
        """Atomically publish readable state without overwriting original evidence."""
        if (
            assess_preservation(
                self._target_binding,
                {
                    key: self.state[key]
                    for key in self._authority_fields
                    if key in self.state
                },
            ).get("equivalent")
            is not True
        ):
            message = "Immutable foreground target binding changed"
            raise NativeError(message)
        namespace = self.state.get("local_namespace")
        if self._namespace_binding is None:
            if namespace is not None:
                message = (
                    "Foreground namespace plan was not committed before allocation"
                )
                raise NativeError(message)
        else:
            original = record(self._namespace_binding)
            current = record(namespace)
            if (
                "pin" not in original
                or "pin" not in current
                or assess_preservation(
                    {key: value for key, value in original.items() if key != "pin"},
                    {key: value for key, value in current.items() if key != "pin"},
                ).get("equivalent")
                is not True
                or (
                    original["pin"] is not None
                    and assess_preservation(
                        {"pin": original["pin"]},
                        {"pin": current["pin"]},
                    ).get("equivalent")
                    is not True
                )
                or (current["pin"] is not None and not isinstance(current["pin"], dict))
            ):
                message = "Immutable foreground namespace ownership changed"
                raise NativeError(message)
            if original["pin"] is None and current["pin"] is not None:
                self._namespace_binding = copy.deepcopy(current)
        self.state["last_activity_utc"] = time.time()
        self.state["operations"] = self.operations
        self.state["secondary_failures"] = self.failures
        self.artifacts.replace(
            "run-context.json", json.dumps(self.state, sort_keys=True).encode() + b"\n"
        )
        self.artifacts.replace(
            "progress.json",
            json.dumps(
                {
                    key: self.state.get(key)
                    for key in (
                        "schema",
                        "status",
                        "stage",
                        "case_id",
                        "last_entered",
                        "last_completed",
                        "last_activity_utc",
                    )
                },
                sort_keys=True,
            ).encode()
            + b"\n",
        )

    def entered(
        self,
        operation: str,
        *,
        stage: str,
        case_id: str | None,
        facts: Mapping[str, object],
    ) -> None:
        """Checkpoint acquired pins/deadline before a fallible suboperation."""
        self.state.update(stage=stage, case_id=case_id, last_entered=operation)
        self.operations.append(
            {
                "operation": operation,
                "stage": stage,
                "case_id": case_id,
                "status": "entered",
                **facts,
            }
        )
        if len(self.operations) > MAX_OPERATIONS:
            del self.operations[0]
            self.state["operations_truncated"] = True
        self.commit()

    def completed(
        self, operation: str, facts: Mapping[str, object] | None = None
    ) -> None:
        """Retain completion separately from merely entering an operation."""
        self.state["last_completed"] = operation
        if self.operations and self.operations[-1]["operation"] == operation:
            self.operations[-1].update(status="completed", observed=dict(facts or {}))
        self.commit()

    def failed(
        self,
        operation: str,
        error: BaseException,
        operands: Mapping[str, object] | None = None,
    ) -> None:
        """Keep the first cause when collection/cleanup/publication also fails."""
        failure = failure_record(operation, error, operands)
        if self.state["original_failure"] is None:
            self.state["original_failure"] = failure
        elif len(self.failures) < MAX_OPERATIONS:
            self.failures.append(failure)
        self.commit()

    def settled(
        self,
        status: str,
        *,
        cleanup_complete: bool,
        keep_foreground: bool = False,
    ) -> None:
        """Publish terminal facts and release ownership unless final work remains."""
        if status not in (
            "passed",
            "failed",
            "blocked",
            "interrupted",
            "visual review pending",
            "incomplete",
        ):
            message = "Invalid foreground terminal status"
            raise NativeError(message)
        self.state.update(
            status=status, cleanup_complete=cleanup_complete, ended_utc=time.time()
        )
        self.commit()
        if not keep_foreground:
            self.close()

    def close(self) -> None:
        """End foreground ownership, leaving unfinished progress explicitly unknown."""
        self.artifacts.release_foreground()


def admit_source_log_containment(
    value: Mapping[str, object], definition: CaseDefinition
) -> None:
    """Require the same finite writer mount before input and at saved admission."""
    if (
        value.get("filesystem") != "tmpfs"
        or type(value.get("capacity_bytes")) is not int
        or not 0 < text_number(value.get("capacity_bytes")) <= 64 * 1024**2
        or value.get("writer_directory") not in definition.source_log_directories
        or value.get("resolved_directory")
        != "/home/retro/.native-source-logs/duckstation"
        or value.get("rotated_logs") != "same-filesystem"
    ):
        message = "Source-log writer containment differs"
        raise NativeError(message)


def admit_source_log_settlement(
    probe: Mapping[str, object], *, legacy: bool = False
) -> None:
    """Join the timely kernel wait receipt to the original stock launcher."""
    log = record(probe.get("source_log_settlement"))
    mount = record(probe.get("source_log_containment"))
    proof = record(log.get("supervision"))
    operation = record(probe.get("launcher_operation"))
    termination = record(probe.get("termination_observation"))
    launcher = record(termination.get("launcher"))
    first = record(log.get("initial_supervision", {}))
    first_supervisor = record(first.get("supervisor", {}))
    supervisor = record(proof.get("supervisor"))
    supervised_launcher = record(proof.get("launcher"))
    transition = record(probe.get("transition"))
    emulator = record(transition.get("emulator"))
    first_sample = first.get("observed_monotonic")
    first_exit = termination.get("observed_monotonic")
    observed = proof.get("observed_monotonic")
    completed = log.get("completed_monotonic")
    deadline = log.get("exit_deadline")
    mapper_exit = _retained_mapper_exit(probe) if legacy else None
    if (
        log.get("status") != "passed"
        or log.get("writer_settled") is not True
        or log.get("read_eof") is not True
        or log.get("coverage") != "observed"
        or log.get("truncated") is not False
        or log.get("stream_kind") != "regular-file"
        or log.get("rotated_logs") != "same-filesystem"
        or not isinstance(log.get("mount_id"), str)
        or log.get("mount_id") != mount.get("mount_id")
        or log.get("capacity_bytes") != mount.get("capacity_bytes")
        or type(log.get("available_bytes")) is not int
        or text_number(log.get("available_bytes")) <= 0
        or first != probe.get("source_log_supervision")
        or first != termination.get("source_log_supervision")
        or first.get("mechanism") != proof.get("mechanism")
        or first.get("launcher") != launcher
        or first.get("errno", False) is not None
        or type(first_supervisor.get("pid")) is not int
        or first_supervisor["pid"] != supervisor.get("pid")
        or type(first_supervisor.get("start")) is not int
        or first_supervisor["start"] != supervisor.get("start")
        or termination.get("emulator") != {**emulator, "live": False}
        or proof.get("mechanism") != "linux-child-subreaper-waitid-echild"
        or not source_log_exit_admitted(
            proof, mapper_exit=mapper_exit, emulator_pid=emulator.get("pid")
        )
        or proof.get("report_eof") is not True
        or proof.get("kernel_empty") is not True
        or "errno" not in proof
        or proof["errno"] is not None
        or not all(
            type(value) is int and text_number(value) > 0
            for item in (launcher, supervisor, emulator)
            for value in (item.get("pid"), item.get("start"))
        )
        or len({launcher.get("pid"), supervisor.get("pid"), emulator.get("pid")})
        != _SOURCE_LOG_ACTOR_ROLES
        or text_number(supervisor.get("start")) > text_number(launcher.get("start"))
        or text_number(launcher.get("start")) > text_number(emulator.get("start"))
        or type(supervisor.get("code")) is not int
        or supervisor["code"] != 0
        or type(launcher.get("code")) is not int
        or launcher["code"] != 0
        or any(
            type(supervised_launcher.get(key)) is not int
            for key in ("pid", "start", "code")
        )
        or supervised_launcher != launcher
        or operation.get("status") != "returned"
        or operation.get("process_coverage") != "observed"
        or type(operation.get("pid")) is not int
        or operation["pid"] != launcher["pid"]
        or type(operation.get("start")) is not int
        or operation["start"] != launcher["start"]
        or operation.get("supervisor")
        != {"pid": supervisor["pid"], "start": supervisor["start"]}
        or type(first_sample) is not float
        or type(first_exit) is not float
        or type(observed) is not float
        or type(completed) is not float
        or type(deadline) is not float
        or type(transition.get("exit_deadline")) is not float
        or deadline != transition["exit_deadline"]
        or not math.isfinite(deadline)
        or not 0 < first_sample <= first_exit <= completed < deadline
        or not 0 < observed <= completed
        or not (
            (
                proof == first
                and first.get("kernel_empty") is True
                and first.get("report_eof") is True
                and type(first_supervisor.get("code")) is int
            )
            or (
                first.get("status")
                in ("unsettled", "terminal-pending", "abnormal-descendant")
                and first.get("kernel_empty") is (first["status"] != "unsettled")
                and type(first.get("report_eof")) is bool
                and (first["status"] != "unsettled" or first["report_eof"] is False)
                and (
                    first["status"] != "abnormal-descendant"
                    or proof.get("status") == "abnormal-descendant"
                )
                and (
                    first_supervisor.get("code") is None
                    or (
                        type(first_supervisor["code"]) is int
                        and first_supervisor["code"] == 0
                    )
                )
                and first_exit < observed
            )
        )
    ):
        message = "Source-log settlement lacks timely proof from the owned stock launch"
        raise NativeError(message)


def _retained_mapper_exit(probe: Mapping[str, object]) -> object:
    evidence = probe.get("source_log_exit_evidence")
    chord, transition = probe.get("chord"), probe.get("transition")
    if (
        isinstance(evidence, dict)
        and isinstance(chord, dict)
        and isinstance(transition, dict)
        and transition.get("forced_teardown") is False
        and transition.get("native_guide_start") is True
        and transition.get("same_emulator_exited") is True
        and chord.get("pressed") is True
        and chord.get("released") is True
        and type(chord.get("started_ns")) is int
        and chord["started_ns"] == evidence.get("chord_started_ns")
    ):
        return evidence
    return None


def admit_source_log_receipts(
    probe: Mapping[str, object],
    *,
    boundary: Mapping[str, object],
    source: Mapping[str, object],
) -> None:
    """Refuse a saved timeline that differs from either original private receipt."""
    first = record(record(boundary.get("observations")).get("termination_observation"))
    termination = record(probe["termination_observation"])
    emulator = record(termination.get("emulator"))
    if (
        boundary.get("schema") != 1
        or boundary.get("case") != probe.get("case")
        or boundary.get("boundary") != "launcher-exit"
        or any(
            first.get(key) != termination.get(key)
            for key in (
                "emulator",
                "launcher",
                "observed_monotonic",
                "source_log_supervision",
            )
        )
        or source.get("schema") != 1
        or source.get("pid") != emulator.get("pid")
        or source.get("start") != emulator.get("start")
        or source.get("settlement") != probe.get("source_log_settlement")
    ):
        message = "Saved DuckStation exit timeline differs from the original receipts"
        raise NativeError(message)
    proof = record(record(probe["source_log_settlement"]).get("supervision"))
    if proof.get("status") == "abnormal-descendant":
        evidence = record(probe.get("source_log_exit_evidence"))
        observations = record(boundary.get("observations"))
        if (
            source.get("source_log_exit_evidence") != evidence
            or observations.get("legacy_mapper_before_chord")
            != evidence.get("legacy_mapper_before_chord")
            or observations.get("chord") != probe.get("chord")
        ):
            message = "Saved stock mapper wait differs from the original receipts"
            raise NativeError(message)


def _admit_partial_source_sample(
    source: Mapping[str, object], actor: Mapping[str, object]
) -> None:
    """Check the private byte sample without classifying it as complete output."""
    message = "DuckStation pre-chord source-log sample lacks bounded actor output"
    encoded = source.get("stdout_base64")
    size = source.get("sample_bytes")
    truncated = source.get("sample_truncated")
    if (
        type(source.get("schema")) is not int
        or source["schema"] != 1
        or not all(
            type(source.get(key)) is int and source[key] == actor[key] for key in actor
        )
        or type(size) is not int
        or not 0 < size <= _SOURCE_LOG_SAMPLE_BYTES
        or type(truncated) is not bool
        or (truncated and size != _SOURCE_LOG_SAMPLE_BYTES)
        or not isinstance(encoded, str)
        or len(encoded) != ((size + 2) // 3) * 4
    ):
        raise NativeError(message)
    try:
        if len(base64.b64decode(encoded, validate=True)) != size:
            raise NativeError(message)
    except (binascii.Error, ValueError) as error:
        raise NativeError(message) from error


def _admit_partial_source_containment(
    definition: CaseDefinition,
    startup: Mapping[str, object],
    probe: Mapping[str, object],
    source: Mapping[str, object],
) -> None:
    """Join the pre-input mount and the recheck of the pinned writer descriptor."""
    log = record(probe.get("source_log_settlement"))
    rechecked = record(log.get("partial_containment"))
    mount_id = startup.get("mount_id")
    admit_source_log_containment(startup, definition)
    admit_source_log_containment(rechecked, definition)
    if (
        log.get("status") != "failed"
        or log.get("writer_settled") is not False
        or log.get("read_eof") is not False
        or any(
            log.get(key, False) is not None
            for key in ("exit_deadline", "initial_supervision")
        )
        or any(
            key in log
            for key in ("supervision", "completed_monotonic", "partial_failure")
        )
        or assess_preservation(log, record(source.get("settlement"))).get("equivalent")
        is not True
        or assess_preservation(
            startup, record(probe.get("source_log_containment"))
        ).get("equivalent")
        is not True
        or not isinstance(mount_id, str)
        or re.fullmatch(r"[1-9][0-9]*", mount_id) is None
        or any(type(startup.get(key)) is not int for key in ("uid", "gid"))
        or any(
            type(value.get("available_bytes")) is not int
            or not (
                0
                < text_number(value["available_bytes"])
                <= text_number(value["capacity_bytes"])
            )
            for value in (startup, rechecked)
        )
        or assess_preservation(
            {key: item for key, item in startup.items() if key != "available_bytes"},
            {key: item for key, item in rechecked.items() if key != "available_bytes"},
        ).get("equivalent")
        is not True
    ):
        message = "DuckStation pre-chord source log lacks its containment recheck"
        raise NativeError(message)


def _duckstation_refusal_actor(
    probe: Mapping[str, object], control: str
) -> dict[str, object]:
    """Identify the bounded writer at the observed refusal, not at teardown."""
    boundaries = {
        "withhold-readiness": "readiness",
        "wrong-window": "active-window",
        "withhold-chord": "native-chord",
        "early-native-exit": "before-no-exit-barrier",
    }
    boundary = boundaries.get(control)
    refusal = record(probe.get("expected_refusal"))
    fault = record(probe.get("intentional_fault"))
    original = record(probe.get("original_failure"))
    readiness = record(probe.get("readiness_observation"))
    actor = record(readiness.get("emulator"))
    if (
        boundary is None
        or probe.get("negative_control") != control
        or probe.get("status") != "failed"
        or refusal.get("status") != "observed"
        or refusal.get("boundary") != boundary
        or fault.get("boundary") != boundary
        or refusal.get("condition") != original.get("message")
        or record(probe.get("cleanup")).get("errors") != []
        or set(actor) != {"pid", "start"}
        or not all(type(value) is int and value > 0 for value in actor.values())
        or (
            control != "withhold-chord"
            and any(
                type(fault.get(key)) is not int or fault[key] != actor[key]
                for key in actor
            )
        )
        or any(
            key in probe
            for key in (
                "transition",
                "termination_observation",
                "stock_completion",
                "renderer",
            )
        )
    ):
        message = "DuckStation source log lacks its observed refusal actor"
        raise NativeError(message)
    return actor


def _pre_chord_refusal_actor(probe: Mapping[str, object]) -> dict[str, object]:
    """A partial sample is due only for the original observed pre-chord fault."""
    refusal = record(probe.get("expected_refusal"))
    fault = record(probe.get("intentional_fault"))
    original = record(probe.get("original_failure"))
    readiness = record(probe.get("readiness_observation"))
    actor = {key: fault.get(key) for key in ("pid", "start")}
    condition = refusal.get("condition")
    cleanup = record(probe.get("cleanup"))
    if (
        probe.get("status") != "failed"
        or probe.get("negative_control") != "pre-chord-death"
        or refusal.get("status") != "observed"
        or fault.get("applied") is not True
        or any(
            value.get("control") != "pre-chord-death"
            or value.get("boundary") != "before-chord"
            for value in (refusal, fault)
        )
        or condition
        not in (
            "Launcher exited before native chord",
            "Pinned emulator changed or died before chord",
        )
        or original.get("class") != "TransitionError"
        or original.get("message") != condition
        or original.get("operation") != "emulator-startup"
        or readiness.get("core_loaded") is not True
        or readiness.get("forced_teardown") is not True
        or not all(type(value) is int and value > 0 for value in actor.values())
        or assess_preservation(actor, record(readiness.get("emulator"))).get(
            "equivalent"
        )
        is not True
        or any(
            key in probe
            for key in (
                "chord",
                "transition",
                "termination_observation",
                "stock_completion",
                "renderer",
            )
        )
        or cleanup.get("forced_emulator_teardown") is not True
        or cleanup.get("status") != "passed"
        or cleanup.get("errors") != []
    ):
        message = "DuckStation pre-chord source log lacks its observed refusal boundary"
        raise NativeError(message)
    return actor


def _launcher_lookup_attempt(
    probe: Mapping[str, object],
    selected: EmulatorCase,
    stock: StockContract,
    entered: Mapping[str, object],
    media: Mapping[str, object],
) -> dict[str, object]:
    """Bind the entered stock request and the returned creator-owned child role."""
    operation = record(probe.get("launcher_operation"))
    fault = record(probe.get("intentional_fault"))
    original = record(probe.get("original_failure"))
    identity = {key: operation.get(key) for key in ("pid", "start")}
    refusal = record(probe.get("expected_refusal"))
    msg = "Stock launcher refusal lacks the original selected launch"
    if (
        probe.get("case") != selected.identifier
        or probe.get("system") != selected.system
        or probe.get("backend") != "libretro"
        or selected.backend != "libretro"
        or probe.get("core") != selected.core
        or probe.get("negative_control") != "launcher-error"
        or probe.get("image_selection") != stock.selection.record()
        or original.get("operation") != "launcher-exit"
        or original.get("message") != STOCK_LOOKUP_REFUSAL
        or refusal.get("condition") != STOCK_LOOKUP_REFUSAL
        or refusal.get("boundary") != "stock-launcher"
        or any(key in probe for key in ("transition", "chord", "readiness_observation"))
        or record(probe.get("cleanup")).get("forced_emulator_teardown") is not False
    ):
        raise NativeError(msg)
    if (
        any(type(value) is not int or value <= 0 for value in identity.values())
        or fault
        != {
            "control": "launcher-error",
            "boundary": "stock-launcher",
            "applied": True,
            "emulator": STOCK_UNKNOWN_EMULATOR,
            "core": selected.core,
            "launcher": identity,
        }
        or entered.get("status") != "entered"
        or any(key in entered for key in ("pid", "start", "process_coverage"))
        or operation
        != {
            **entered,
            **identity,
            "status": "returned",
            "process_coverage": "observed",
        }
        or entered.get("role") != "stock-launcher"
        or entered.get("output_observation") != "ready-before-creation"
        or media.get("system") != selected.system
        or re.fullmatch(r"[a-f0-9]{32}", str(media.get("identity"))) is None
        or record(probe.get("media")).get("identity") != media["identity"]
        or entered.get("request")
        != {
            "path": stock.launcher,
            "system": selected.system,
            "emulator": STOCK_UNKNOWN_EMULATOR,
            "core": selected.core,
            "selection_identity": media["identity"],
        }
    ):
        raise NativeError(msg)
    return identity


def _launcher_lookup_output(
    output: Mapping[str, object], stock: StockContract
) -> tuple[object, dict[str, object]]:
    """Decode the bounded original merged stream, not the later settlement."""
    encoded = output.get("stdout_base64")
    message = "Stock launcher refusal lacks complete original output"
    if (
        not isinstance(encoded, str)
        or len(encoded) > ((STOCK_LOOKUP_MAX_BYTES + 2) // 3) * 4
    ):
        raise NativeError(message)
    try:
        payload = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise NativeError(message) from error
    size = len(payload)
    state = record(output.get("output_state"))
    code = record(output.get("launcher")).get("returncode")
    if (
        output.get("schema") != 1
        or output.get("settlement_observation") is not False
        or output.get("truncated") is not False
        or any(
            output.get(field) is not True
            for field in ("exit_observed", "stdout_eof", "stderr_eof", "stderr_merged")
        )
        or type(output.get("bytes")) is not int
        or output["bytes"] != size
        or any(
            type(state.get(field)) is not int or state[field] != size
            for field in ("retained_bytes", "observed_bytes", "snapshot_bytes")
        )
        or state.get("eof") is not True
        or type(state.get("omitted_bytes")) is not int
        or state["omitted_bytes"] != 0
        or any(
            state.get(field) is not False
            for field in (
                "overflow",
                "read_failed",
                "cancelled",
                "draining",
                "truncated",
                "original_total_unknown",
            )
        )
        or not stock.rejects_unknown_emulator(payload, code)
    ):
        raise NativeError(message)
    return code, state


def admit_launcher_refusal(
    *,
    probe: Mapping[str, object],
    selected: EmulatorCase,
    selection: ImageSelection,
    directory: Path,
    files: Mapping[str, str],
) -> None:
    """Reopen the original stock request, wait identity and pre-cleanup bytes."""

    def read(name: str) -> dict[str, object]:
        path = retained_artifact_path(
            directory, files.get(selected.identifier + "-" + name)
        )
        return record(json.loads(read_private_artifact(path)))

    stock = StockContract(selection)
    entered = read("stock-launcher-operation.json")
    output = read("launcher-output-private.json")
    ended = read("emulator-launcher-exit.json")
    cleanup = read("emulator-cleanup-start.json")
    identity = _launcher_lookup_attempt(
        probe=probe,
        selected=selected,
        stock=stock,
        entered=entered,
        media=read("selection.json"),
    )
    code, state = _launcher_lookup_output(output, stock)
    ended_state = record(ended.get("private_output"))
    shared_state = {
        key: state.get(key)
        for key in (
            "retained_bytes",
            "observed_bytes",
            "reader_started_monotonic",
            "overflow",
            "eof",
            "read_failed",
            "cancelled",
            "draining",
        )
    }
    clock = record(entered.get("clock"))
    started = number(entered.get("started_monotonic"))
    observed = number(ended.get("observed"))
    if (
        output.get("launcher") != {**identity, "returncode": code}
        or ended.get("launcher") != {**identity, "code": code}
        or cleanup.get("launcher") != ended["launcher"]
        or any(type(record(output["launcher"]).get(key)) is not int for key in identity)
        or ended.get("emulator", False) is not None
        or cleanup.get("emulator", False) is not None
        or ended.get("boundary") != "launcher-exit"
        or ended.get("previous_boundary") != "stock-launcher"
        or cleanup.get("boundary") != "cleanup-start"
        or cleanup.get("previous_boundary") != "failure"
        or ended.get("case") != selected.identifier
        or cleanup.get("case") != selected.identifier
        or not isinstance(ended.get("probe"), dict)
        or ended.get("probe") != cleanup.get("probe")
        or clock.get("name") != "CLOCK_MONOTONIC"
        or ended.get("clock") != clock
        or cleanup.get("clock") != clock
        or ended_state != shared_state
        or not number(ended_state.get("reader_started_monotonic"))
        <= started
        <= observed
        < started + ExitBudgets().startup
        or observed >= number(cleanup.get("observed"))
    ):
        message = "Stock launcher refusal lacks an original pre-cleanup exit"
        raise NativeError(message)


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
        if name.endswith(".png"):
            # existing native image consumer.
            from batocera_gow.host.native_integration import png_identity  # noqa: PLC0415

            if png_identity(data) != (self.definition.width, self.definition.height):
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
        # read-only native consumer depends on the coordinator.
        from batocera_gow.host.integration_evidence import validate_retained_probe  # noqa: PLC0415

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
            _pre_chord_refusal_actor(probe)
            if self.definition.control == "pre-chord-death"
            else _duckstation_refusal_actor(probe, self.definition.control)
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
        _admit_partial_source_containment(self.definition, startup, probe, source)
        _admit_partial_source_sample(source, actor)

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


def session_case_summary(row: Mapping[str, object]) -> dict[str, object]:
    """Index one lifecycle without copying its observations or original errors."""
    result: dict[str, object] = {"case_id": get_case(text(row.get("case_id"))).id}
    for key in ("status", "behavior", "diagnostics", "visual_acceptance"):
        value = row.get(key)
        if isinstance(value, str) and value in _SESSION_OUTCOMES:
            result[key] = value
    reached = row.get("reached_stages")
    if isinstance(reached, list):
        result["reached_stages"] = list(
            dict.fromkeys(
                stage
                for stage in reached
                if isinstance(stage, str) and stage in _SESSION_STAGES
            )
        )
    cleanup = row.get("cleanup")
    if isinstance(cleanup, dict) and cleanup.get("status") in ("passed", "incomplete"):
        result["cleanup"] = {"status": cleanup["status"]}
    return result


def aggregate_status(rows: Sequence[Mapping[str, object]]) -> str:
    """Failure outranks incomplete execution, which outranks pending review."""
    statuses = [
        row.get("status") for row in rows if row.get("status") != "inapplicable"
    ]
    if "failed" in statuses:
        return "failed"
    if not statuses:
        return "incomplete"
    if any(
        status in ("blocked", "interrupted", "not-run", "incomplete", "running")
        for status in statuses
    ):
        return "interrupted" if "interrupted" in statuses else "incomplete"
    if "visual review pending" in statuses:
        return "visual review pending"
    return "passed" if all(status == "passed" for status in statuses) else "failed"
