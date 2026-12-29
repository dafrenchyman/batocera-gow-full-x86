"""Test keyboard protocol."""

import base64
import dataclasses
import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import record, sequence, text
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.input.keyboard_fixtures import (
    damage_keyboard_root,
    damage_keyboard_ui,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.frontend_fixtures import (
    NativeDisplayWorld,
)


@pytest.mark.parametrize(
    "fault",
    [
        "missing-root",
        "missing-app",
        "wrong-root-binding",
        "still-live",
        "extra-creator",
        "held-final",
        "repeated-edge",
        "wrong-context",
        "mapping-remains",
        "different-final",
        "stale-after",
        "automatic-visual-pass",
    ],
)
def test_keyboard_protocol_rejects_unbound_or_incomplete_proof_and_keeps_cleanup(
    tmp_path: Path, fault: str
) -> None:
    """Protocol refusals do not claim kernel delivery or bypass owned teardown."""

    class DamagedKeyboardWorld(NativeDisplayWorld):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            result = super().evidence(request)
            if "keyboard_source" not in result:
                return result
            root = record(result["keyboard_source"])
            files = record(result["files"])
            report = record(
                json.loads(base64.b64decode(text(files["frontend-probe.json"])))
            )
            if fault == "missing-root":
                result.pop("keyboard_source")
            elif fault == "missing-app":
                report.pop("keyboard_source")
            elif fault in ("stale-after", "automatic-visual-pass"):
                damage_keyboard_ui(report, fault)
            else:
                damage_keyboard_root(root, fault)
            if fault != "missing-root":
                result["keyboard_source"] = root
            files["frontend-probe.json"] = base64.b64encode(
                json.dumps(report).encode()
            ).decode()
            result["files"] = files
            return result

    world = DamagedKeyboardWorld()
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/full",)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(tmp_path, world, native_config=settings)
    assert report["status"] == "failed"
    case = record(sequence(report["cases"])[0])
    assert case["status"] == "failed"
    assert record(case["cleanup"])["status"] == "passed"
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert world.effects.index("remove_container") < world.effects.index("remove_state")
    assert "frontend-frontend-keyboard-before.png" in record(case["captures"])
