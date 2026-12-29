"""Lifetime fixtures."""

import base64
import dataclasses
import json
from pathlib import Path
from typing import TYPE_CHECKING, override

import pytest

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.frontend_fixtures import (
    NativeDisplayWorld,
)
from tests.integration.local.runtime.input.inspection.native_fixtures import (
    prepare_native_runtime,
)
from tests.integration.local.runtime.input.inspection.proc_fixtures import RuntimeFiles

if TYPE_CHECKING:
    import subprocess


class FrontendLifetimeWorld(NativeDisplayWorld):
    """Create a real owned child only after the initial independent inspection.

    Docker, stock rendering, proc metadata and input devices are modeled.
    The child creation/exit, inspector execution, pidfds and artifact writes
    are real. Approval comes from the inspector, never the producer's PID.
    """

    def __init__(self, runtime: RuntimeFiles, fault: str = "none") -> None:
        """Keep initial/current observations separate from producer evidence."""
        super().__init__()
        self.runtime: RuntimeFiles = runtime
        self.fault: str = fault
        self.frontend: subprocess.Popen[bytes] | None = None
        self.inspections: list[dict[str, object]] = []
        self.native_input = dict(runtime.status)
        self.final_source = record(sequence(runtime.status["sources"])[0])
        self.lifetime: dict[str, object] = {}
        self.changed: bool = False
        if fault.startswith("early-"):
            self.frontend = runtime.child(71)
        if fault == "initial-credentials":
            runtime.process(
                pid=22,
                parent=1,
                groups=[1000],
                command="/opt/gow-full-x86/startup.py",
                fields={"CapBnd": "0000000000000001"},
            )

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Use the actual packaged inspector and launch only at the input gate."""
        if value.get("action") == "integrity":
            try:
                observed = self.runtime.inspect()
            except DiagnosticError as error:
                raise NativeError(str(error)) from error
            self.inspections.append(observed)
            return observed
        if value.get("action") == "lease":
            self.lifetime["initial_approved"] = self.inspections[0][
                "approved_process_ids"
            ]
        result = super().request(value, timeout)
        if value.get("action") == "lease" and self.frontend is None:
            self.frontend = self.runtime.child(71)
            self.lifetime.update(
                {
                    "kernel_pid": self.frontend.pid,
                    "kernel_stat": Path(f"/proc/{self.frontend.pid}/stat").read_text(
                        encoding="utf-8"
                    ),
                    "created_after_initial_inspection": bool(self.inspections),
                }
            )
        return result

    @override
    def _keyboard_root(
        self,
        source: dict[str, object],
        configuration: dict[str, object],
        history: list[dict[str, object]],
    ) -> dict[str, object]:
        result = super()._keyboard_root(
            source=source, configuration=configuration, history=history
        )
        receipt = record(result["receipt"])
        observations = record(receipt["observations"])
        for name in ("details_admitted", "details_withdrawn"):
            observations[name] = dict(
                record(observations[name]), pid=self.final_source["source_pid"]
            )
        receipt["observations"] = observations
        result["receipt"] = receipt
        return result

    @override
    def _consumer_evidence(
        self, files: dict[str, object], capture: dict[str, object]
    ) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
        consumers, captures = super()._consumer_evidence(files, capture)
        for consumer in consumers:
            consumer["process"] = dict(record(consumer["process"]), ancestor=23)
            if consumer["display_protocol"] == "x11":
                window = record(consumer["x11_window"])
                window["listener"] = dict(
                    record(window["listener"]), pid=23, start=2300
                )
                consumer["x11_window"] = window
        return consumers, captures

    def _change_lifetime(self) -> None:
        """Withdraw/replace one real process or damage independent proc facts."""
        if self.changed:
            return
        self.changed = True
        if self.fault.removeprefix("early-") in ("missing", "replaced"):
            assert self.frontend is not None
            self.frontend.terminate()
            self.frontend.wait(timeout=5)
            self.lifetime["original_reaped"] = True
            if self.fault.removeprefix("early-") == "replaced":
                self.runtime.child(72)
        elif self.fault == "foreign":
            self.runtime.process(
                pid=71,
                parent=99999,
                groups=[1000],
                command="/usr/bin/owned-native-child",
            )
        elif self.fault == "credentials":
            self.runtime.process(
                pid=71,
                parent=23,
                groups=[1000],
                command="/usr/bin/owned-native-child",
                fields={"CapBnd": "0000000000000001"},
            )
        elif self.fault == "late-isolation":
            self.bad_isolation = True

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Publish the producer's original identity, even after its child is lost."""
        result = super().evidence(request)
        files = record(result["files"])
        if "frontend-probe.json" not in files:
            return result
        report = record(
            json.loads(base64.b64decode(text(files["frontend-probe.json"])))
        )
        for name in ("frontend", "returned_frontend"):
            report[name] = dict(record(report[name]), pid=71, start=7100, ancestor=23)
        files["frontend-probe.json"] = base64.b64encode(
            json.dumps(report).encode()
        ).decode()
        result["files"] = files
        self._change_lifetime()
        return result


def frontend_lifetime_run(
    root: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> dict[str, object]:
    """Exercise public coordinator acceptance and preserve actual process cleanup."""
    descriptors = {path.name for path in Path("/proc/self/fd").iterdir()}
    runtime = RuntimeFiles(root / "inspection", monkeypatch)
    try:
        prepare_native_runtime(runtime, monkeypatch)
        world = FrontendLifetimeWorld(runtime, fault)
        selection = ImageSelection(
            release="44", cpu_variant="v3", display_backend="stock-labwc"
        )
        settings = dataclasses.replace(
            config(("frontend/full",)),
            inventory=runtime.inventory,
            image_selection=selection,
            catalog=load_catalog(
                Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
            ),
            requested_mode=ProducerMode(width=1280, height=720, refresh=60),
        )
        _, report = execute(root, world, native_config=settings)
    finally:
        runtime.close()
    return {
        "report": report,
        "inspections": world.inspections,
        "lifetime": world.lifetime,
        "children_reaped": not runtime.children,
        "descriptors_restored": descriptors
        == {path.name for path in Path("/proc/self/fd").iterdir()},
        "boundary": "Modeled Docker/stock/GPU/proc/input; real child/pidfd/files",
    }
