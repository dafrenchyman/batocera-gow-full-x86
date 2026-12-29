"""Test transport gate."""

import dataclasses
import json
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.input.transport_fixtures import (
    NativeTransportWorld,
    damage_transport_evidence,
)
from tests.integration.local.native.observations.transport_consumer_fixtures import (
    transport_consumers_fixture,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    transport_root_fixture,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "single-creator",
        "missing-closure-observation",
        "unclosed-copy",
        "missing-phase",
        "phase-order",
        "stale-build-id",
        "wrong-peer",
        "extra-final-fd",
        "retained-creator",
        "retained-node",
        "missing-enodev",
        "late-removal",
        "repeat",
        "stuck",
        "leak",
        "bad-gpu",
        "bad-uid",
        "early-reap",
        "timestamp",
        "malformed-root",
        "receipt-mismatch",
        "incomplete-peer",
        "initial-fds",
        "kernel-path",
        "replay-sequence",
        "malformed-app",
        "reference-bytes",
        "late-focus-acquire",
        "late-focus-loss",
        "late-focus-return",
        "missing-focus",
        "reordered-focus",
        "stale-focus",
        "wrong-focus",
        "wrong-focus-window",
        "focus-repeat",
        "unready-focus",
        "wrong-focus-schema",
        "missing-complete-proof",
        "early-complete-proof",
        "late-complete-proof",
        "exact-complete-bound",
        "render-error",
        "frame-zero",
        "frame-bool",
        "frame-history",
        "readback",
        "color",
        "color-float",
        "geometry",
        "drawable",
        "geometry-bool",
        "producer-bool",
        "software",
    ],
)
def test_public_native_gate_reduces_independent_eight_kernel_and_consumer_observations(
    tmp_path: Path,
    fault: str,
) -> None:
    """Five captures never mask bad focus, hold, destruction, identity or raw proof."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    world = NativeTransportWorld(fault)
    _, report = execute(tmp_path, world, native_config=settings)
    expected_root = transport_root_fixture(world.transport_binding, world.final_source)
    expected_consumers = transport_consumers_fixture(expected_root)
    damage_transport_evidence(expected_root, expected_consumers, fault)
    passed = fault in ("none", "exact-complete-bound", "single-creator")
    assert report["status"] == ("visual review pending" if passed else "failed")
    assert report["cleanup_complete"] is True
    assert report["full_frontend_receiver_gate"] is passed
    rows = [record(value) for value in sequence(report["cases"])]
    receiver = rows[1]
    assert len(sequence(record(receiver["report"])["cases"])) == 5
    retained = record(receiver["captures"])
    roots = [
        name for name in retained if name.startswith("receivers-native-transport-root-")
    ]
    assert len(roots) == 1
    raw = (
        tmp_path
        / "output"
        / ("1" * 32)
        / str(receiver["artifact_directory"])
        / roots[0]
    ).read_bytes()
    assert retained[roots[0]] == roots[0]
    assert roots[0] == "receivers-native-transport-root-0-raw.json"
    assert raw == (
        b"not-json" if fault == "malformed-root" else json.dumps(expected_root).encode()
    )
    if fault in ("stale-build-id", "malformed-root", "receipt-mismatch"):
        assert record(receiver["native_transport"])["root"] is None
    if passed:
        assert [
            record(value)["status"]
            for value in sequence(report["native_transport_checks"])
        ] == ["passed"] * 8
        assert report["acceptance_complete"] is False
    elif fault == "malformed-root":
        assert raw == b"not-json"
    consumer_key = "receivers-native-transport-consumers-raw.json"
    consumer_raw = (
        tmp_path
        / "output"
        / ("1" * 32)
        / str(receiver["artifact_directory"])
        / consumer_key
    ).read_bytes()
    assert retained[consumer_key] == consumer_key
    assert consumer_raw == (
        b"not-json"
        if fault == "malformed-app"
        else json.dumps(expected_consumers).encode()
    )
    if fault == "malformed-app":
        assert consumer_raw == b"not-json"
