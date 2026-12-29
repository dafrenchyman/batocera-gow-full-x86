"""Environment fixtures."""

import base64
import json

from batocera_gow.common.records import record, text
from tests.integration.local.native.emulators.matrix_fixtures import MatrixWorld


class SelectedEnvironmentWorld(MatrixWorld):
    """Supply required selected consumer fields beside nonsecret privacy controls."""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Add privacy controls beside the selected standalone input environment."""
        result = super().request(value, timeout)
        if value["action"] == "collect":
            files = record(result["files"])
            if "emulator-probe.json" in files:
                probe = record(
                    json.loads(base64.b64decode(text(files["emulator-probe.json"])))
                )
                consumption = record(probe["native_device_consumption"])
                environment = record(consumption["environment"])
                environment["UNSELECTED_PRIVATE_VALUE"] = (
                    "synthetic-replay-private-marker"
                )
                consumption["environment"] = environment
                probe["native_device_consumption"] = consumption
                probe["argv"] = ["synthetic-replay-private-marker"]
                probe["wrapper"] = {"data": "synthetic-replay-private-marker"}
                probe["authorization"] = "synthetic-replay-private-marker"
                files["emulator-probe.json"] = base64.b64encode(
                    json.dumps(probe).encode()
                ).decode()
                result["files"] = files
        return result
