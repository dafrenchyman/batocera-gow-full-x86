"""Provider fixtures."""

import base64
import copy
import errno
import json
import sys
from pathlib import Path
from typing import override

from batocera_gow.common.records import record, sequence, text
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)
from tests.integration.local.native.validation.session_world import World
from tests.integration.local.runtime.diagnostics.emulators.renderer.retained_fixtures import (  # noqa: E501 - import the existing structured bracket producer.
    structured_bracket,
)


def missing_provider_fixture() -> dict[str, object]:
    """Model the private-safe response for an absent declared render node."""
    return {
        "status": "unavailable",
        "reason": "render-device-missing",
        "failure": {
            "operation": "provider-prerequisites",
            "class": "FileNotFoundError",
            "errno": errno.ENOENT,
            "filename": "/dev/dri/fixture-missing",
        },
    }


class MatrixProviderTransport(FixtureTransport):
    """Carry modeled DuckStation brackets through both real transport children."""

    def __init__(self, world: World, directory: Path) -> None:
        """Use local files only to model original renderer observations."""
        super().__init__(world)
        directory.mkdir(parents=True)
        self.directory = directory
        self.bracket, _ = structured_bracket(directory)

    @override
    def observation_command(self) -> list[str]:
        """Give the observer a finite wire producer, never a native GPU claim."""
        return [
            sys.executable,
            "-S",
            str(Path(__file__).with_name("provider_exchange_fixture.py")),
            str(self.directory),
        ]

    @override
    def response(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Supply modeled prerequisites and original actor receipts on the wire."""
        result = super().response(value, timeout)
        if value["action"] == "provider-preflight":
            major, minor = sequence(self.bracket["selected_device"])
            return {
                "status": "available",
                "device": {"major": major, "minor": minor},
                "sources": self.bracket["source_roots"],
            }
        if value["action"] == "collect" and value["canonical_id"] in (
            "duckstation/opengl",
            "duckstation/vulkan",
        ):
            files = record(result["files"])
            if "emulator-probe.json" in files:
                self.publish_bracket(value, files)
                result["files"] = files
        return result

    def publish_bracket(
        self, value: dict[str, object], files: dict[str, object]
    ) -> None:
        """Join the fixture's earlier actor/boundary to the selected lease owner."""
        probe = record(json.loads(base64.b64decode(text(files["emulator-probe.json"]))))
        selected = record(json.loads(base64.b64decode(text(files["selection.json"]))))
        proof = copy.deepcopy(self.bracket)
        receipt = record(proof["receipt"])
        actor = record(receipt["actor"])
        launcher = record(receipt["launcher"])
        supervisor = record(record(probe["source_log_supervision"])["supervisor"])
        stock_launcher = record(record(probe["termination_observation"])["launcher"])
        pinned = record(record(probe["transition"])["emulator"])
        actor.update(pinned, parent=stock_launcher["pid"])
        launcher.update(
            pid=stock_launcher["pid"],
            start=stock_launcher["start"],
            parent=supervisor["pid"],
        )
        renderer = record(probe["renderer"])
        media = "/userdata/roms/" + text(selected["entry"])
        visual = renderer["visual_argument"]
        receipt.update(
            actor=actor,
            launcher=launcher,
            renderer=renderer["selected"],
            media=media,
            media_identity=selected["identity"],
            argv=[
                "/usr/bin/duckstation-qt",
                *(["-visual", visual] if visual is not None else []),
                "-batch",
                "-nogui",
                "--",
                media,
            ],
            launcher_argv=[*sequence(receipt["launcher_argv"])[:-1], media],
        )
        boundary = record(proof["boundary"])
        boundary.update(
            case=probe["case"],
            emulator={**pinned, "live": True},
            launcher={**stock_launcher, "code": None},
        )
        proof.update(
            receipt=receipt,
            boundary=boundary,
            context={
                key: value[key]
                for key in ("case_id", "token", "container_id", "image", "build_id")
            },
        )
        for name in ("before", "after"):
            proof[name] = {**record(proof[name]), "actor": actor}
        for name, observation in (
            ("duckstation-provider-actor.json", receipt),
            ("emulator-before-chord.json", boundary),
        ):
            files[name] = base64.b64encode(json.dumps(observation).encode()).decode()
        response = self.directory / (text(value["case_id"]) + ".json")
        temporary = response.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({"ok": True, "result": proof}), encoding="utf-8"
        )
        temporary.replace(response)
