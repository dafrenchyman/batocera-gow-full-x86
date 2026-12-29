"""Independent legacy kernel, consumer and stale-node proof faults."""

import copy
import os

from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
    fixture_rows,
    transport_pin,
)


def corrupt_shortcut_metadata(*, fault: str, removal: dict[str, object]) -> None:
    """Alter only the source-removal shortcut metadata's independent before/after."""
    before = fixture_record(fixture_record(removal["kernel_before"])["metadata"])
    after = fixture_record(fixture_record(removal["kernel_after"])["metadata"])
    if fault == "missing-shortcut-metadata":
        before["identity"] = None
    elif fault == "retained-shortcut-metadata":
        after["identity"] = copy.deepcopy(before["identity"])
    else:
        before["path"] = after["path"] = "/run/udev/data/c13:99"


def corrupt_legacy_kernel(
    *, fault: str, root: dict[str, object], rows: list[dict[str, object]]
) -> None:
    """Corrupt one independently checked kernel/process obligation at a time."""
    if fault == "kernel-held":
        fixture_record(rows[4]["active_keys"])["final"] = [57]
    elif fault == "wrong-worker":
        fixture_record(rows[3]["worker"])["start"] = 2501
    elif fault == "copied-native":
        rows[6]["compositor"] = transport_pin(24, 2400)
    elif fault == "missing-enodev":
        fixture_record(rows[6]["removal"])["enodev"] = False
    elif fault == "missing-phase":
        root["cases"] = rows[:-1]
    elif fault == "retained-final-fd":
        removal = fixture_record(rows[6]["removal"])
        removal["input_fds_after"] = [
            {"fd": 7, "node_identity": [1, 77, os.makedev(13, 77)]}
        ]
    elif fault == "helper-identity":
        fixture_record(rows[5]["api"])["helper_source"] = {}
    elif fault in {"helper-executable-inode", "helper-executable-device"}:
        process = fixture_record(fixture_record(rows[5]["api"])["process"])
        key = fault.removeprefix("helper-").replace("-", "_")
        process[key] = int(str(process[key])) + 1
    elif fault in {
        "missing-shortcut-metadata",
        "retained-shortcut-metadata",
        "wrong-shortcut-metadata",
    }:
        corrupt_shortcut_metadata(
            fault=fault, removal=fixture_record(rows[4]["removal"])
        )


def corrupt_legacy_consumer(*, fault: str, apps: list[dict[str, object]]) -> None:
    """Keep consumer corruption separate from the independent root observations."""
    initial = fixture_record(fixture_record(apps[0]["consumers"])["foreground"])
    if fault == "wrong-backend":
        initial["backend_actual"] = "wayland"
    elif fault == "repeat":
        fixture_rows(initial["events"])[0]["repeat"] = True
    elif fault == "duplicate":
        initial["events"] = [
            *fixture_rows(initial["events"]),
            copy.deepcopy(fixture_rows(initial["events"])[0]),
        ]
    elif fault == "background":
        background = fixture_record(fixture_record(apps[1]["consumers"])["foreground"])
        background["events"] = copy.deepcopy(initial["events"])
    elif fault == "action":
        fixture_rows(initial["events"])[0]["action"] = "release"
    elif fault == "focus-return":
        stage = fixture_rows(apps[2]["focus"])[0]
        fixture_record(stage["snapshot"])["focused"] = False


def corrupt_stale_node(
    *, fault: str, node: dict[str, object], identity: list[object]
) -> None:
    """Keep path/identity faults separate from independently observed kernel death."""
    if fault == "absent":
        node["identity"] = None
    elif fault.startswith("field-"):
        index = int(fault.removeprefix("field-"))
        identity[index] = int(str(identity[index])) + 1
    elif fault == "truncated":
        node["identity"] = identity[:-1]
    elif fault == "boolean":
        identity[0] = bool(identity[0])
    elif fault == "missing":
        node.pop("identity")
    elif fault == "path":
        node["path"] = "/dev/input/event999"
