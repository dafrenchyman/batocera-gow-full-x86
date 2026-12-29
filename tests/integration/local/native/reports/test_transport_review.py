"""Test transport review."""

import copy
import dataclasses
from pathlib import Path

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.reports.regression import aggregate_regression
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.input.transport_fixtures import NativeTransportWorld
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)


def test_native_matrix_reduces_retained_eight_not_five_or_carried_pass_flags(
    tmp_path: Path,
) -> None:
    """Later matrix/visual review cannot bypass raw root and consumer joins."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=selection,
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(tmp_path, NativeTransportWorld("none"), native_config=settings)
    assert report["status"] == "visual review pending"
    for fault in (
        "none",
        "missing",
        "carried-pass",
        "raw-path",
        "consumer-raw",
        "consumer-path",
        "consumer-binding",
        "owner",
    ):
        rows = [record(value) for value in sequence(copy.deepcopy(report["cases"]))]
        receiver = rows[1]
        evidence = record(receiver["native_transport"])
        if fault == "missing":
            receiver["native_transport"] = None
        elif fault == "carried-pass":
            root = record(evidence["root"])
            receipt = record(root["receipt"])
            receipt["cases"] = []
            root["receipt"] = receipt
            evidence["root"] = root
            receiver["native_transport"] = evidence
        elif fault == "raw-path":
            captures = record(receiver["captures"])
            captures.pop(text(record(evidence["root"])["raw_path"]))
            receiver["captures"] = captures
        elif fault == "consumer-raw":
            captures = record(receiver["captures"])
            captures.pop("receivers-native-transport-consumers-raw.json")
            receiver["captures"] = captures
        elif fault in ("consumer-path", "consumer-binding"):
            probe = record(receiver["report"])
            reference = record(probe["native_transport"])
            if fault == "consumer-path":
                reference["path"] = "unrelated-consumers.json"
            else:
                reference["binding"] = {}
            probe["native_transport"] = reference
            receiver["report"] = probe
        elif fault == "owner":
            receiver["ownership"] = dict(
                record(receiver["ownership"]), container_id="f" * 64
            )
        reduced = aggregate_regression(
            rows,
            [record(value) for value in sequence(report["receiver_checks"])],
            evidence_complete=True,
            cleanup_complete=True,
            selection=selection,
        )
        diagnostic_error = "Eight independent native input diagnostics incomplete"
        assert (diagnostic_error in sequence(reduced["aggregation_errors"])) is (
            fault != "none"
        ), fault
