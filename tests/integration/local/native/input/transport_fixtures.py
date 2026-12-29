"""Transport fixtures."""

import base64
import copy
import json
import os
from typing import override

from batocera_gow.common.records import record, sequence, text
from tests.integration.local.native.frontend.receiver_fixtures import (
    NativeReceiversWithoutDiagnosticsWorld,
)
from tests.integration.local.native.input.transport_consumer_faults import (
    damage_transport_consumer,
    damage_transport_focus,
    damage_transport_render,
)
from tests.integration.local.native.input.transport_kernel_faults import (
    damage_transport_kernel,
)
from tests.integration.local.native.observations.transport_consumer_fixtures import (
    transport_consumers_fixture,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    transport_integer,
    transport_root_fixture,
)


def damage_transport_evidence(
    root: dict[str, object],
    consumer: dict[str, object],
    fault: str,
) -> None:
    """Damage independent external facts, not production validators or methods."""
    rows = [record(value) for value in sequence(root["cases"])]
    app_rows = [record(value) for value in sequence(consumer["cases"])]
    damage_transport_kernel(rows, app_rows, fault)
    damage_transport_consumer(app_rows, fault)
    damage_transport_focus(app_rows, fault)
    damage_transport_render(app_rows, fault)
    if fault == "missing-phase":
        rows.pop()
    elif fault == "phase-order":
        rows[1], rows[2] = rows[2], rows[1]
    elif fault == "stale-build-id":
        root["binding"] = dict(
            record(root["binding"]),
            build_id="f" * 32,
        )
    elif fault == "wrong-peer":
        root["peer"] = dict(record(root["peer"]), start=9999)
    elif fault == "incomplete-peer":
        root["peer"] = {
            key: value for key, value in record(root["peer"]).items() if key != "start"
        }
        consumer["receiver"] = {
            key: value
            for key, value in record(consumer["receiver"]).items()
            if key != "start"
        }
    elif fault == "initial-fds":
        prepared = record(root["preparation"])
        admission = sequence(prepared["admission"])
        admission.append({"fd": 88, "node_identity": [1, 88, os.makedev(13, 88)]})
        prepared["admission"] = admission
        root["preparation"] = prepared
        consumer["prepare"] = copy.deepcopy(prepared)
        for index, row in enumerate(rows):
            row["admission"] = admission
            app_rows[index]["root_phase"] = copy.deepcopy(row)
    elif fault == "early-reap":
        exits = record(consumer["exits"])
        exits["wayland"] = dict(record(exits["wayland"]), returncode=-15)
        consumer["exits"] = exits
    elif fault == "timestamp":
        begin = transport_integer(rows[0]["begin_monotonic_ns"])
        app_rows[0]["phase_boundary"] = {
            "before_ns": begin + 100_000_000,
            "after_ns": begin + 200_000_000,
        }
    root["cases"] = rows
    consumer["cases"] = app_rows


class NativeTransportWorld(NativeReceiversWithoutDiagnosticsWorld):
    """Model root/kernel and app/SDL planes independently for public reduction."""

    def __init__(self, fault: str) -> None:
        """Choose one external evidence fault without modifying source behavior."""
        super().__init__()
        self.fault = fault
        self.native_input["final_source_start"] = 2300
        self.native_input["input_fds"] = [7]

    @override
    def _start(self, value: dict[str, object]) -> dict[str, object]:
        result = super()._start(value)
        if value["action"] == "allocate":
            result["pin"] = dict(record(result["pin"]), control=[1, 3, 16384, 0, 0])
        return result

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        result = super().request(value, timeout)
        if value["action"] == "seed_transport":
            self.transport_binding["init"] = {
                "start_time_ticks": 100,
                "pid_namespace_device": 17,
                "pid_namespace_inode": 18,
                "executable_device": 19,
                "executable_inode": 20,
            }
        return result

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        result = super().evidence(request)
        files = record(result["files"])
        if "transport-probe.json" not in files:
            return result
        root = transport_root_fixture(self.transport_binding, self.final_source)
        consumers = transport_consumers_fixture(root)
        damage_transport_evidence(root, consumers, self.fault)
        data = (
            b"not-json"
            if self.fault == "malformed-app"
            else json.dumps(consumers).encode()
        )
        probe = record(
            json.loads(base64.b64decode(text(files["transport-probe.json"])))
        )
        probe["native_transport"] = {
            "path": "native-transport-consumers.json",
            "bytes": len(data) + (1 if self.fault == "reference-bytes" else 0),
            "binding": self.transport_binding,
            "status": "passed",
        }
        files["transport-probe.json"] = base64.b64encode(
            json.dumps(probe).encode()
        ).decode()
        files["native-transport-consumers.json"] = base64.b64encode(data).decode()
        raw = (
            b"not-json" if self.fault == "malformed-root" else json.dumps(root).encode()
        )
        receipt = copy.deepcopy(root)
        if self.fault == "receipt-mismatch":
            receipt["binding"] = dict(self.transport_binding, build_id="f" * 32)
        result["transport_root"] = {
            "binding": self.transport_binding,
            "receipt": None if self.fault == "malformed-root" else receipt,
            "bytes_base64": base64.b64encode(raw).decode(),
            "observation": {
                "source": "root-owned-durable-control",
                "control": [1, 3, 16384, 0, 0],
                "current_compositor": "unobserved",
            },
        }
        result["files"] = files
        return result
