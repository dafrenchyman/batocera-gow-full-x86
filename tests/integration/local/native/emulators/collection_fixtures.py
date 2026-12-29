"""Collection fixtures."""

import base64
from typing import override

from batocera_gow.common.records import record
from tests.integration.local.native.validation.emulator_fixtures import EmulatorWorld
from tests.integration.local.native.validation.session_inputs import FakeClock


class SlowEmulatorCollectionWorld(EmulatorWorld):
    """Model a live emulator with immutable evidence available before completion."""

    def __init__(self) -> None:
        """Use a controlled clock for a transfer slower than one grant."""
        super().__init__(FakeClock())
        self.grants: list[tuple[float, float]] = []
        self.capture = b'{"original":"' + b"x" * (512 * 1024) + b'"}\n'

    @override
    def scenario_finished(self) -> bool:
        """Finish after the first grant would have expired without a renewal."""
        return bool(self.grants) and self.clock.now() >= self.grants[0][0] + 12

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Refuse a grant gap independently of evidence collection."""
        started = self.clock.now()
        if value["action"] == "lease" and self.grants:
            assert started < self.grants[-1][1], "Input lease expired before renewal"
        result = super().request(value, timeout)
        if value["action"] == "lease" and result.get("confirmed") is True:
            seconds = float(str(value["lease_seconds"]))
            self.grants.append((started, started + seconds))
        return result

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Charge the legal bulk transfer time whenever the evidence is collected."""
        result = super().evidence(request)
        if self.leased:
            self.clock.sleep(10.25)
            files = record(result["files"])
            files["retroarch-metadata-private.json"] = base64.b64encode(
                self.capture
            ).decode()
            result["files"] = files
        return result
