"""Reject changed legacy kernel, helper and withdrawn-node proof."""

import copy
import os

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.validation.transport_proof import (
    validate_native_transport,
)
from tests.integration.local.native.observations.legacy_transport_fixtures import (
    legacy_transport_receipts,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
    fixture_rows,
)
from tests.integration.local.native.transport.legacy_corruption_fixtures import (
    corrupt_legacy_consumer,
    corrupt_legacy_kernel,
    corrupt_stale_node,
)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "kernel-held",
        "wrong-worker",
        "wrong-backend",
        "copied-native",
        "missing-enodev",
        "missing-phase",
        "retained-final-fd",
        "repeat",
        "duplicate",
        "background",
        "action",
        "focus-return",
        "helper-identity",
        "helper-executable-inode",
        "helper-executable-device",
        "missing-shortcut-metadata",
        "retained-shortcut-metadata",
        "wrong-shortcut-metadata",
    ],
)
def test_legacy_eight_receipts_require_kernel_worker_and_exact_window_truth(
    fault: str,
) -> None:
    """Receiver neutrality alone never replaces independent kernel/FD evidence."""
    evidence, expected = legacy_transport_receipts()
    app = fixture_record(evidence["consumers"])
    root = fixture_record(fixture_record(evidence["root"])["receipt"])
    rows = fixture_rows(root["cases"])
    apps = fixture_rows(app["cases"])
    corrupt_legacy_kernel(fault=fault, root=root, rows=rows)
    corrupt_legacy_consumer(fault=fault, apps=apps)
    for root_phase, app_phase in zip(rows, apps, strict=True):
        app_phase["root_phase"] = copy.deepcopy(root_phase)
    if fault == "none":
        checks = validate_native_transport(evidence, expected=expected)
        assert len(checks) == 8
        assert all(row["status"] == "passed" for row in checks)
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault", ["creator", "node", "missing-creator", "missing-node"]
)
def test_legacy_helper_cleanup_is_bound_to_original_send_source(fault: str) -> None:
    """An unrelated reaped helper cannot prove the held source was reclaimed."""
    evidence, expected = legacy_transport_receipts()
    root = fixture_record(fixture_record(evidence["root"])["receipt"])
    cleanup = fixture_record(fixture_record(root["removals"])["helper"])
    if fault == "creator":
        fixture_record(cleanup["creator"])["start"] = 3101
    elif fault == "node":
        cleanup["devt"] = os.makedev(13, 80)
    else:
        cleanup.pop("creator" if fault == "missing-creator" else "devt")
    with pytest.raises(NativeError, match="helper cleanup"):
        validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault",
    [
        "absent",
        "same",
        *(f"field-{index}" for index in range(6)),
        "truncated",
        "boolean",
        "missing",
        "path",
        "kernel",
        "session",
        "enodev",
        "creator",
        "descriptor",
        "cleanup",
        "late",
        "ordinary-source",
    ],
)
def test_legacy_terminal_stale_node_requires_exact_identity_and_independent_death(
    fault: str,
) -> None:
    """A stale private pathname is not surviving kernel input or unlink proof."""
    evidence, expected = legacy_transport_receipts()
    observation = fixture_record(evidence["root"])
    root = fixture_record(observation["receipt"])
    last = fixture_rows(root["cases"])[-1]
    removal = fixture_record(last["removal"])
    before = fixture_record(removal["kernel_before"])
    after = fixture_record(removal["kernel_after"])
    node = fixture_record(after["node"])
    original_identity = fixture_record(before["node"])["identity"]
    assert isinstance(original_identity, list)
    identity = list(original_identity)
    node["identity"] = identity
    corrupt_stale_node(fault=fault, node=node, identity=identity)
    if fault == "kernel":
        fixture_record(after["sysfs"])["identity"] = copy.deepcopy(
            fixture_record(before["sysfs"])["identity"]
        )
    elif fault == "session":
        observation["terminal_lifecycle"] = {
            "container": "present",
            "state": {"running": True},
        }
    elif fault == "enodev":
        removal["enodev"] = False
    elif fault == "creator":
        removal["creator_absent"] = False
    elif fault == "descriptor":
        removal["creator_descriptors_after"] = copy.deepcopy(
            removal["creator_descriptors_before"]
        )
    elif fault == "cleanup":
        cleanup = fixture_record(fixture_record(evidence["consumers"])["cleanup"])
        cleanup["status"] = "failed"
    elif fault == "late":
        removal["disappeared_monotonic_ns"] = (
            int(str(last["begin_monotonic_ns"])) + 2_000_000_001
        )
    elif fault == "ordinary-source":
        source = fixture_rows(root["cases"])[4]
        source_removal = fixture_record(source["removal"])
        fixture_record(source_removal["kernel_after"])["node"] = copy.deepcopy(
            fixture_record(source_removal["kernel_before"])["node"]
        )
        fixture_rows(fixture_record(evidence["consumers"])["cases"])[4][
            "root_phase"
        ] = copy.deepcopy(source)
    fixture_rows(fixture_record(evidence["consumers"])["cases"])[-1]["root_phase"] = (
        copy.deepcopy(last)
    )
    if fault in {"absent", "same"}:
        assert len(validate_native_transport(evidence, expected=expected)) == 8
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)
