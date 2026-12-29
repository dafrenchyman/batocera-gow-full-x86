"""Keyboard fixtures."""

from batocera_gow.common.records import record, sequence


def damage_keyboard_root(root: dict[str, object], fault: str) -> None:
    """Corrupt one independently authenticated transport field, not kernel behavior."""
    receipt = record(root["receipt"])
    observations = record(receipt["observations"])
    if fault == "wrong-root-binding":
        root["binding"] = {"image": "sha256:" + "f" * 64}
    elif fault == "still-live":
        root["source_live"] = True
    elif fault == "extra-creator":
        history = [record(item) for item in sequence(receipt["root_phases"])]
        history[1]["creators"] = [
            *sequence(history[1]["creators"]),
            {"pid": 1, "fd": 99},
        ]
        receipt["root_phases"] = history
    elif fault == "held-final":
        receipt["cleanup"] = dict(record(receipt["cleanup"]), final_neutral=False)
    elif fault == "repeated-edge":
        observations["raw"] = [[100, 139, 1], [200, 139, 1], [300, 139, 0]]
    elif fault == "wrong-context":
        details = record(observations["details_admitted"])
        details["context"] = ["emulationstation", {"menu": 58}]
        observations["details_admitted"] = details
    elif fault == "mapping-remains":
        observations["details_withdrawn"] = observations["details_admitted"]
    elif fault == "different-final":
        root["final"] = dict(record(root["final"]), node="/dev/input/event79")
    receipt["observations"] = observations
    root["receipt"] = receipt


def damage_keyboard_ui(report: dict[str, object], fault: str) -> None:
    """Distinguish stale matching capture receipts from a forbidden semantic pass."""
    challenge = record(report["keyboard_source"])
    if fault == "stale-after":
        after = [record(item) for item in sequence(challenge["after"])]
        after[0]["captured_monotonic_ns"] = 5
        challenge["after"] = after
        captures = [record(item) for item in sequence(report["captures"])]
        for capture in captures:
            if capture.get("path") == after[0].get("path"):
                capture["captured_monotonic_ns"] = 5
        report["captures"] = captures
    else:
        challenge["visual_review"] = "accepted"
        challenge["shortcut_transition"] = "passed"
    report["keyboard_source"] = challenge
