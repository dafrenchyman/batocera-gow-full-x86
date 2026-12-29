"""Independent judgment, retained-byte and modeled-session corruption controls."""

import base64
import copy
import json
from pathlib import Path

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.native.reports.mrboom.model_fixtures import mutable_receipt
from tests.integration.local.native.reports.xenia.windows_observation_fixtures import (
    encode,
    samples,
)
from tests.integration.local.native.validation.xenia_review_fixtures import CASE


def apply_judgment_fault(fault: str, decisions: dict[str, object]) -> None:
    """Corrupt only the independently supplied cold-session visual judgment."""
    if fault == "missing-cold":
        decisions.pop("cold")
    elif fault in (
        "render-false",
        "response-false",
        "truthy-response",
        "empty-response",
    ):
        cold = record(decisions["cold"])
        if fault == "render-false":
            cold["rendered_content"] = False
        elif fault == "response-false":
            cold["controller_response"] = False
        elif fault == "truthy-response":
            cold["controller_response"] = 1
        else:
            cold["response"] = " "
        decisions["cold"] = cold


def apply_session_fault(fault: str, probe: dict[str, object]) -> None:
    """Corrupt one retained cold-session assertion without changing its summary."""
    sessions = sequence(probe["xenia_sessions"])
    session = record(sessions[1])
    if fault == "same-prefix":
        session["prefix_identity"] = [1, 100]
    elif fault == "same-process":
        fresh = record(sessions[0])
        session["transition"] = {
            **record(session["transition"]),
            "emulator": copy.deepcopy(record(fresh["transition"])["emulator"]),
        }
        session["termination_observation"] = {
            **record(session["termination_observation"]),
            "launcher": copy.deepcopy(
                record(fresh["termination_observation"])["launcher"]
            ),
        }
    elif fault == "missing-cold":
        probe["xenia_sessions"] = sessions[:1]
        return
    elif fault == "discovery-only":
        session["windows_observer"] = {
            **record(session["windows_observer"]),
            "sampled_press_axis_release": False,
        }
    elif fault == "warm":
        session["prefix_readiness"] = {
            **record(session["prefix_readiness"]),
            "warm": "pending",
        }
    elif fault == "gpu":
        session["gpu_libraries"] = {**record(session["gpu_libraries"]), "pid": 999}
    elif fault == "process-open":
        session["process_observers_closed"] = False
    elif fault == "neutral":
        chord = record(session["chord"])
        chord["ordinary_forwarding"] = {
            **record(chord["ordinary_forwarding"]),
            "neutral": False,
        }
        session["chord"] = chord
    sessions[1] = session
    probe["xenia_sessions"] = sessions


def apply_artifact_fault(fault: str, root: Path) -> None:
    """Change one captured file without altering the case's claimed outcome."""
    if fault == "missing-frame":
        (root / (CASE + "-xenia-cold-after-input.png")).unlink()
    elif fault == "callback":
        path = root / (CASE + "-stock-game-stop-receipt.json")
        receipts = json.loads(path.read_bytes())
        receipts["cold"]["independent"] = False
        path.write_bytes(json.dumps(receipts).encode())
    elif fault.startswith("observer-"):
        path = root / (CASE + "-xenia-cold-windows-observer.json")
        observer = json.loads(path.read_bytes())
        state = observer["output_state"]
        if fault == "observer-copy":
            payload = encode(samples()[:2] + samples()[-1:])
            observer.update(
                stdout_base64=base64.b64encode(payload).decode(), bytes=len(payload)
            )
            state.update(
                retained_bytes=len(payload),
                snapshot_bytes=len(payload),
                observed_bytes=len(payload),
            )
        elif fault == "observer-missing-count":
            del state["retained_bytes"]
        elif fault == "observer-count-mismatch":
            state["snapshot_bytes"] -= 1
        elif fault == "observer-open-stream":
            state["eof"] = False
        else:
            state["draining"] = True
        path.write_bytes(json.dumps(observer).encode())


def damage_legacy_xenia_argv(
    *, sessions: list[dict[str, object]], selection: ImageSelection, fault: str
) -> None:
    """Retain the argv-padding positive and every malformed argv negative control."""
    record = mutable_receipt
    if fault == "argv-padding":
        for session in sessions:
            process = record(record(session["backend_identity"])["process"])
            process["argv"] = [
                StockContract(selection).wine,
                *sequence(process["argv"]),
                *([""] * 44),
            ]
    elif fault.startswith("argv-"):
        process = record(record(sessions[1]["backend_identity"])["process"])
        argv = [StockContract(selection).wine, *sequence(process["argv"])]
        if fault == "argv-interior-empty":
            process["argv"] = [*argv[:2], "", argv[2], ""]
        elif fault == "argv-nontext":
            process["argv"] = [*argv, None, ""]
        elif fault == "argv-all-empty":
            process["argv"] = ["", "", ""]
        elif fault == "argv-missing":
            process["argv"] = []
        elif fault == "argv-extra-tail":
            process["argv"] = [*argv, "--unexpected", ""]
        elif fault == "argv-control":
            process["argv"] = [*argv[:2], str(argv[2]) + "\n", ""]
