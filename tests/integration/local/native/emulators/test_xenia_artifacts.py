"""Test xenia artifacts."""

import base64
import dataclasses
import json
import stat
from contextlib import closing
from pathlib import Path
from typing import override
from uuid import uuid4

import pytest

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.acquisition.collection import collect
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.remote_payload.native.observations.evidence import (
    SELECTED_EVIDENCE,
)
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.evidence_fixtures import fixture_png
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize("legacy", [True, False])
def test_xenia_failure_pair_collection_is_private_and_legacy_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, legacy: bool
) -> None:
    """Collect partial diagnostic artifacts without upgrading a failed case."""
    settings = config()
    if not legacy:
        selection = ImageSelection("44", "v3", "stock-labwc")
        settings = dataclasses.replace(
            settings,
            image_selection=selection,
            catalog=load_catalog(
                Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
            ),
        )
    clock = FakeClock()
    world = World(clock)
    requested: list[str] = []
    metadata = {
        "status": "partial",
        "stage": "selected",
        "guards": [{"live": False, "valid": False}],
        "environment": {"PRIVATE": "discard"},
    }
    names = (
        "emulator-failure-selected.png",
        "xenia-failure-captures.json",
        "xenia-failure-log-private.json",
        "xenia-failure-setup-leaf-private.json",
    )
    private_payload = b"private-title.iso\n!> unknown private failure\n"
    private_log = {
        "schema": 1,
        "metadata": {"status": "partial-head-tail", "read_bytes": len(private_payload)},
        "segments": [
            {
                "offset": 0,
                "bytes": len(private_payload),
                "content_base64": base64.b64encode(private_payload).decode(),
            }
        ],
    }
    payloads = {
        names[0]: fixture_png(),
        names[1]: json.dumps(metadata).encode(),
        names[2]: json.dumps(private_log).encode(),
        names[3]: json.dumps(
            {
                "schema": 1,
                "argv_nul_base64": base64.b64encode(private_payload + b"\0").decode(),
                "executable_base64": base64.b64encode(b"/private/executable").decode(),
            }
        ).encode(),
    }
    assert all(name in SELECTED_EVIDENCE for name in names)
    with closing(Artifacts(tmp_path / "artifacts", "2" * 32)) as artifacts:
        coordinator = Coordinator(settings, world, clock, artifacts, "2" * 32)
        case = NativeCase("xbox360-xenia-canary", "3" * 32, "owner", {}, {})

        def collect_response(
            _action: str, _deadline: float, _case: NativeCase, **values: object
        ) -> dict[str, object]:
            requested.extend(text(value) for value in sequence(values["files"]))
            return {
                "files": {
                    name: base64.b64encode(payloads[name]).decode()
                    for name in names
                    if name in requested
                }
            }

        monkeypatch.setattr(coordinator, "call", collect_response)
        assert not collect(coordinator=coordinator, case=case, deadline=10)
        assert all((name in requested) is legacy for name in names)
        if legacy:
            prefix = artifacts.path / "xbox360-xenia-canary-"
            sidecar = Path(str(prefix) + names[1])
            # Non-primary sidecars retain the original bytes in private storage.
            assert sidecar.read_bytes() == payloads[names[1]]
            assert sidecar.stat().st_mode & 0o777 == 0o600
            assert Path(str(prefix) + names[0]).read_bytes() == fixture_png()
            private = Path(str(prefix) + names[2])
            saved = record(json.loads(private.read_bytes()))
            segment = record(sequence(saved["segments"])[0])
            assert base64.b64decode(text(segment["content_base64"])) == private_payload
            assert private.stat().st_mode & 0o777 == 0o600
            leaf = Path(str(prefix) + names[3])
            assert json.loads(leaf.read_bytes()) == json.loads(payloads[names[3]])
            assert leaf.stat().st_mode & 0o777 == 0o600


def test_xenia_canary_retains_required_original_winebus_receipts(
    tmp_path: Path,
) -> None:
    """The host requests and keeps the three declared reached-stage objects."""
    clock = FakeClock()
    originals = {
        f"winebus-{phase}-private.json": json.dumps({"phase": phase}).encode() + b"\n"
        for phase in ("fresh-warm", "cold-warm", "settled-cold")
    }

    class WinebusWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            return {
                "files": {
                    name: base64.b64encode(data).decode()
                    for name, data in originals.items()
                    if name in sequence(request["files"])
                }
            }

    with closing(Artifacts(tmp_path / "artifacts", "2" * 32)) as artifacts:
        coordinator = Coordinator(
            config=config(),
            transport=WinebusWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id="2" * 32,
        )
        case = NativeCase(
            name="xbox360-xenia-canary",
            case_id="3" * 32,
            token=uuid4().hex,
            payload={},
            runner={},
            canonical_id="xenia/canary",
        )
        assert not collect(coordinator=coordinator, case=case, deadline=10)
        for name, data in originals.items():
            key = case.name + "-" + name
            assert case.captures[key] == key
            artifact = artifacts.path / key
            assert artifact.read_bytes() == data
            assert stat.S_IMODE(artifact.stat().st_mode) == 0o600
