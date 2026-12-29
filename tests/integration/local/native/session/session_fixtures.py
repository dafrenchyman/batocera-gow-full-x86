"""Independent session reservations and canonical modeled receiver evidence."""

import base64
import json
from dataclasses import replace
from pathlib import Path
from typing import override

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.delivery.preparation_fixtures import Target
from tests.integration.local.native.emulators.matrix_fixtures import MatrixWorld
from tests.integration.local.native.frontend.receiver_fixtures import (
    NativeReceiversWithoutDiagnosticsWorld,
)
from tests.integration.local.native.input.transport_fixtures import NativeTransportWorld
from tests.integration.local.native.validation.coordination_fixtures import (
    config as native_config,
)
from tests.integration.local.native.validation.coordination_fixtures import execute


class SourceBoundNativeTransportWorld(NativeTransportWorld):
    """Observe constructor-declared image provenance, never requested expectations."""

    def __init__(self, build_id: str) -> None:
        """Keep independent native facts while selecting the fixture build."""
        super().__init__("none")
        self.build_id: str = build_id

    @override
    def inspection(self, request: dict[str, object]) -> dict[str, object]:
        """Retain fixed image/device facts while reporting this fixture's provenance."""
        result = super().inspection(request)
        container = record(result["container"])
        observed = record(container["Config"])
        environment = sequence(observed["Env"])
        for index, item in enumerate(environment):
            value = text(item)
            if value.startswith(
                ("GOW_NATIVE_TRANSPORT_BUILD_ID=", "GOW_NATIVE_KEYBOARD_BUILD_ID=")
            ):
                environment[index] = value.split("=", 1)[0] + "=" + self.build_id
        observed["Env"] = environment
        container["Config"] = observed
        result["container"] = container
        return result


def native_receiver_config() -> NativeConfig:
    """Reuse the native44 coordinator's successful independent-observation setup."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    return replace(
        native_config(),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )


def completed_native_receivers(
    directory: Path, config: NativeConfig
) -> tuple[dict[str, object], Path]:
    """Retain real coordinator reductions and raw bytes around external models."""
    directory.mkdir(mode=0o700)
    _, report = execute(
        tmp_path=directory,
        world=SourceBoundNativeTransportWorld(build_id=config.build_id),
        native_config=replace(config, selectors=("transport/lifecycle",)),
    )
    return report, directory / "output" / ("1" * 32) / "report.json"


class SessionWorld(MatrixWorld):
    """Keep session reservation independent from modeled per-case remote resources."""

    def __init__(
        self,
        *,
        mismatch: bool = False,
        native: bool = False,
        diagnostics: bool = True,
        build_id: str = "e" * 32,
    ) -> None:
        """Choose stock observations, including deliberately missing proof."""
        super().__init__()
        self.reservation_target: Target = Target(present=True)
        self.psx_cases: set[str] = set()
        self.receiver: str | None = None
        self.mismatch: bool = mismatch
        self.native: bool = native
        self.diagnostics: bool = diagnostics
        self.build_id = build_id

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch real session/coordinator requests at the external transport seam."""
        if (
            value["action"] in ("image_status", "image_capacity")
            or value.get("case_id") == "native-session-reservation"
        ):
            return self.reservation_target.request(value, timeout)
        if value["action"] == "allocate":
            self.receiver = None
            if "-psx-" in text(value["case_id"]):
                self.psx_cases.add(text(value["case_id"]))
        if value["action"] == "create":
            environment = sequence(record(record(value["payload"])["runner"])["env"])
            self.receiver = next(
                (
                    item.removeprefix("GOW_INPUT_TRIAL_CASE=")
                    for item in environment
                    if isinstance(item, str)
                    and item.startswith("GOW_INPUT_TRIAL_CASE=")
                ),
                None,
            )
        # Native stock observations must not inherit the legacy matrix inventory.
        result = (
            self.current.request(value, timeout)
            if value["action"] == "integrity"
            and isinstance(self.current, NativeReceiversWithoutDiagnosticsWorld)
            else super().request(value, timeout)
        )
        if value["action"] == "collect" and self.receiver is not None:
            self._receiver_evidence(result)
        if value["action"] == "collect" and "-psx-" in text(value["case_id"]):
            contents = record(result["files"])
            if (
                "selection.json" in contents
                and self.mismatch
                and len(self.psx_cases) > 1
            ):
                selected = record(
                    json.loads(base64.b64decode(text(contents["selection.json"])))
                )
                selected["entry"] = "psx/different-private-disc.cue"
                contents["selection.json"] = base64.b64encode(
                    json.dumps(selected).encode()
                ).decode()
                result["files"] = contents
        return result

    def _receiver_evidence(self, result: dict[str, object]) -> None:
        """Model a receiver's selected assertion and explicitly unexecuted siblings."""
        contents = record(result["files"])
        if "transport-probe.json" not in contents:
            return
        probe = record(
            json.loads(base64.b64decode(text(contents["transport-probe.json"])))
        )
        probe["cases"] = [
            row
            for row in sequence(probe["cases"])
            if record(row)["name"] == self.receiver
        ]
        probe["not_run_cases"] = [
            name for name in RECEIVER_CASES if name != self.receiver
        ]
        contents["transport-probe.json"] = base64.b64encode(
            json.dumps(probe).encode()
        ).decode()
        result["files"] = contents

    @override
    def _allocate_case(self, value: dict[str, object]) -> None:
        """Reuse independent native root/app observations for each owned display."""
        super()._allocate_case(value)
        if self.native and self.allocations[-1] in ("frontend", "receivers"):
            self.current = (
                SourceBoundNativeTransportWorld(build_id=self.build_id)
                if self.allocations[-1] == "frontend"
                or (self.diagnostics and value.get("transport_full") is True)
                else NativeReceiversWithoutDiagnosticsWorld()
            )
            self.current.clock = self.clock
            self.current.effects = self.effects
            self.current.requests = self.requests
