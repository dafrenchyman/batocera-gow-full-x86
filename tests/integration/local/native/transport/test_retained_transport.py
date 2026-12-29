"""Replay selected transport identity and original private receipt bytes."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.preparation.retained_transport import (
    validate_retained_transport,
)
from batocera_gow.host.native.reports.projection import sanitize
from batocera_gow.host.native.reports.regression import native_transport_complete
from batocera_gow.host.native.validation.transport_proof import (
    validate_native_transport,
)
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.native.observations.legacy_transport_fixtures import (
    legacy_receiver_row,
    legacy_transport_receipts,
)
from tests.integration.local.native.observations.transport_consumer_fixtures import (
    transport_consumers_fixture,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
    transport_pin,
    transport_root_fixture,
)


@pytest.mark.parametrize(
    ("release", "backend"),
    [("44", "wayland"), ("45", "wayland"), ("44", "x11"), (None, "wayland")],
)
def test_transport_reducer_requires_supported_release_backend_pair(
    release: str | None,
    backend: str,
) -> None:
    """Native-looking receipts cannot authorize an unknown selected release."""
    legacy, expected = legacy_transport_receipts(
        producer={"width": 1280, "height": 720, "refresh": 60}
    )
    binding = fixture_record(legacy["binding"])
    root = transport_root_fixture(binding, fixture_record(expected["final_source"]))
    evidence = {
        "binding": binding,
        "root": {
            "binding": binding,
            "receipt": root,
            "observation": {
                "source": "root-owned-durable-control",
                "control": binding["control"],
            },
        },
        "consumers": transport_consumers_fixture(root),
    }
    expected.update(
        release=release,
        backend=backend,
        compositor=transport_pin(24, 2400),
    )
    if (release, backend) == ("44", "wayland"):
        assert len(validate_native_transport(evidence, expected=expected)) == 8
    else:
        with pytest.raises(NativeError, match="backend discriminator"):
            validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault", ["none", "wrong-release", "wrong-owner", "missing-raw"]
)
def test_legacy_transport_aggregate_replays_selected_private_identity(
    fault: str,
) -> None:
    """A complete eight-phase receipt still needs same-case private captures."""
    evidence, expected = legacy_transport_receipts()
    binding = fixture_record(evidence["binding"])
    root = fixture_record(evidence["root"])
    root["raw_path"] = "receivers-native-transport-root-0.json"
    evidence["expected"] = expected
    evidence["checks"] = validate_native_transport(evidence, expected=expected)
    root_capture = "receivers-native-transport-root-0.json"
    consumer_capture = "receivers-native-transport-consumers-raw.json"
    row: dict[str, object] = {
        "name": "receivers",
        "native_transport": evidence,
        "report": {
            "native_transport": {
                "path": "native-transport-consumers.json",
                "status": "terminal-fault",
                "binding": binding,
            }
        },
        "captures": {
            root_capture: root_capture,
            consumer_capture: consumer_capture,
        },
        "ownership": {
            "case_id": binding["run_id"],
            "container_id": binding["container_id"],
        },
    }
    selection = profile_selection(
        "batocera-v44-v3" if fault == "wrong-release" else "batocera-v43.1-generic"
    )
    if fault == "wrong-owner":
        fixture_record(row["ownership"])["case_id"] = "another-owner"
    elif fault == "missing-raw":
        fixture_record(row["captures"]).pop(
            "receivers-native-transport-consumers-raw.json"
        )
    assert native_transport_complete(row, selection=selection) is (fault == "none")


@pytest.mark.parametrize(
    "fault",
    ["none", "changed-root", "changed-consumer", "missing-consumer", "public-consumer"],
)
def test_legacy_transport_replay_reads_exact_private_root_and_consumer_bytes(
    tmp_path: Path,
    fault: str,
) -> None:
    """Replayed green summaries cannot hide replacement or absent private receipts."""
    row = legacy_receiver_row()
    evidence = fixture_record(row["native_transport"])
    root = fixture_record(evidence["root"])
    root_path = tmp_path / str(root["raw_path"])
    consumer_path = tmp_path / "receivers-native-transport-consumers-raw.json"
    root_path.write_bytes(json.dumps(root["receipt"]).encode())
    consumer_path.write_bytes(json.dumps(evidence["consumers"]).encode())
    root_path.chmod(0o600)
    consumer_path.chmod(0o600)
    if fault == "changed-root":
        root_path.write_bytes(b"{}")
    elif fault == "changed-consumer":
        consumer_path.write_bytes(b"{}")
    elif fault == "missing-consumer":
        consumer_path.unlink()
    elif fault == "public-consumer":
        consumer_path.chmod(0o644)
    report: dict[str, object] = {
        **profile_selection("batocera-v43.1-generic").record(),
        "cases": [sanitize(row)],
    }
    if fault == "none":
        validate_retained_transport(tmp_path / "report.json", report)
    else:
        with pytest.raises((NativeError, OSError)):
            validate_retained_transport(tmp_path / "report.json", report)
