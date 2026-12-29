"""Receiver fixtures."""

import base64
import json
from typing import override

from batocera_gow.common.records import record, sequence, text
from tests.integration.local.native.validation.frontend_fixtures import (
    NativeDisplayWorld,
)


class NativeReceiversWithoutDiagnosticsWorld(NativeDisplayWorld):
    """Deliver all five native receiver rows without the missing eight-case proof."""

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        result = super().evidence(request)
        files = record(result["files"])
        if "transport-probe.json" not in files:
            return result
        probe = record(
            json.loads(base64.b64decode(text(files["transport-probe.json"])))
        )
        rows = [record(value) for value in sequence(probe["cases"])]
        for row in rows:
            capture = record(row["capture"])
            capture.update(
                mechanism="stock grim/wlr-screencopy",
                width=1280,
                height=720,
                producer_refresh=60,
                native_refresh=0,
            )
            row["capture"] = capture
        probe["cases"] = rows
        files["transport-probe.json"] = base64.b64encode(
            json.dumps(probe).encode()
        ).decode()
        result["files"] = files
        return result
