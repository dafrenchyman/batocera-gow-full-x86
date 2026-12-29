"""Receiver fixtures."""

import base64
import json
from typing import override

from batocera_gow.common.records import text
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
    fixture_rows,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


class LegacyReceiverGroupsWorld(World):
    """Keep inspected receiver credentials independent of Worker and SDL claims."""

    def __init__(self, groups: list[int], fault: str) -> None:
        """Select external credential evidence without changing host validation."""
        super().__init__(FakeClock())
        self.groups = groups
        self.fault = fault

    @override
    def _prerequisites(self, action: str) -> dict[str, object]:
        result = super()._prerequisites(action)
        if "legacy_input" not in result:
            return result
        credentials = fixture_rows(result["credentials"])
        receiver = credentials[0]
        receiver["Groups"] = " ".join(map(str, self.groups))
        if self.fault == "missing-credential":
            credentials.pop(0)
        elif self.fault == "malformed-groups":
            receiver["Groups"] = "not-a-group"
        elif self.fault == "empty-groups":
            receiver["Groups"] = ""
        elif self.fault == "ambiguous-credential":
            credentials.append(dict(receiver))
        elif self.fault in ("missing-actor", "actor-start", "ambiguous-actor"):
            actors = fixture_rows(result["uinput_actors"])
            actor = next(row for row in actors if row["pid"] == 22)
            if self.fault == "missing-actor":
                actors.remove(actor)
            elif self.fault == "actor-start":
                actor["start_time_ticks"] = 2201
            else:
                actors.append(dict(actor))
            result["uinput_actors"] = actors
        elif self.fault == "credential-mismatch":
            receiver["Groups"] = "1000"
        result["credentials"] = credentials
        return result

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        result = super().evidence(request)
        files = fixture_record(result["files"])
        if "native-transport-consumers.json" not in files:
            return result
        app = fixture_record(
            json.loads(base64.b64decode(text(files["native-transport-consumers.json"])))
        )
        observed = fixture_record(result["transport_root"])
        root = fixture_record(observed["receipt"])
        peer = fixture_record(root["peer"])
        if self.fault == "missing-association":
            root.pop("peer")
        elif self.fault == "malformed-association":
            peer["pid"] = "22"
        elif self.fault == "worker-association":
            peer["pid"] = 25
        elif self.fault == "unrelated-association":
            peer["pid"] = 999
        elif self.fault == "peer-start":
            peer["start"] = 2201
        elif self.fault == "consumer-start":
            fixture_record(app["receiver"])["start"] = 2201
        observed["bytes_base64"] = base64.b64encode(json.dumps(root).encode()).decode()
        fixture_record(app["receiver"])["groups"] = self.groups
        for phase in fixture_rows(app["cases"]):
            states = list(fixture_record(phase["consumers"]).values())
            states.extend(stage["snapshot"] for stage in fixture_rows(phase["focus"]))
            for value in states:
                state = fixture_record(value)
                fixture_record(state["credentials"])["groups"] = self.groups
                fixture_record(state["process"])["groups"] = self.groups
        data = json.dumps(app).encode()
        files["native-transport-consumers.json"] = base64.b64encode(data).decode()
        report = fixture_record(
            json.loads(base64.b64decode(text(files["transport-probe.json"])))
        )
        fixture_record(report["native_transport"])["bytes"] = len(data)
        files["transport-probe.json"] = base64.b64encode(
            json.dumps(report).encode()
        ).decode()
        return result
