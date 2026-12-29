"""Effect-free admission of bounded source-log containment and exit receipts."""

import math
from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, text_number
from batocera_gow.runtime.emulators.source_logs import source_log_exit_admitted
from batocera_gow.runtime.integration_cases import CaseDefinition

_SOURCE_LOG_ACTOR_ROLES = 3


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
