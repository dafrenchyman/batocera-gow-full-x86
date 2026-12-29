"""Transport kernel faults."""

import copy
import os

from batocera_gow.common.records import record, sequence
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    transport_integer,
)


def damage_transport_creator(
    rows: list[dict[str, object]],
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Model actual single-creator ownership independently of kernel removal."""
    removal = record(rows[4]["removal"])
    if fault != "unclosed-copy":
        removal["creator_descriptors_before"] = [
            item
            for item in sequence(removal["creator_descriptors_before"])
            if record(item)["pid"] != 1
        ]
    if fault == "missing-closure-observation":
        removal.pop("creator_duplicates_closed")
    else:
        removal["creator_duplicates_closed"] = []
    rows[4]["removal"] = removal
    app_rows[4]["root_phase"] = copy.deepcopy(rows[4])


def damage_transport_kernel_paths(removal: dict[str, object]) -> None:
    """Keep both kernel path observations consistently bound to a foreign node."""
    for key in ("kernel_before", "kernel_after"):
        paths = record(removal[key])
        paths["node"] = dict(record(paths["node"]), path="/dev/input/event999")
        removal[key] = paths


def damage_transport_completion(
    *,
    row: dict[str, object],
    app_row: dict[str, object],
    removal: dict[str, object],
    fault: str,
) -> None:
    """Mutate only completion timing while retaining independent root/app joins."""
    if fault == "missing-complete-proof":
        removal.pop("observation_completed_monotonic_ns")
    elif fault == "early-complete-proof":
        removal["observation_completed_monotonic_ns"] = (
            transport_integer(removal["disappeared_monotonic_ns"]) - 1
        )
    else:
        begin = transport_integer(row["begin_monotonic_ns"])
        end = begin + 3_000_000_000
        removal["observation_completed_monotonic_ns"] = (
            begin + 2_000_000_000 + (1 if fault == "late-complete-proof" else 0)
        )
        row["end_monotonic_ns"] = end
        app_row["phase_boundary"] = dict(
            record(app_row["phase_boundary"]), after_ns=end + 20_000_000
        )
        states = record(app_row["consumers"])
        states["wayland"] = dict(record(states["wayland"]), sampled_ns=end + 10_000_000)
        app_row["consumers"] = states


def damage_transport_kernel(
    rows: list[dict[str, object]],
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Keep destructive kernel faults independent from application snapshots."""
    if fault in ("single-creator", "missing-closure-observation", "unclosed-copy"):
        damage_transport_creator(rows=rows, app_rows=app_rows, fault=fault)
        return
    if fault not in (
        "extra-final-fd",
        "retained-creator",
        "retained-node",
        "missing-enodev",
        "late-removal",
        "kernel-path",
        "missing-complete-proof",
        "early-complete-proof",
        "late-complete-proof",
        "exact-complete-bound",
    ):
        return
    index = 4 if fault == "missing-enodev" else 6
    removal = record(rows[index]["removal"])
    if fault == "extra-final-fd":
        removal["input_fds_after"] = [
            {"fd": 99, "node_identity": [1, 99, os.makedev(13, 99)]},
        ]
    elif fault == "retained-creator":
        removal["creator_descriptors_after"] = [{"pid": 1, "fd": 100}]
    elif fault == "retained-node":
        after = record(removal["kernel_after"])
        after["node"] = copy.deepcopy(record(removal["kernel_before"])["node"])
        removal["kernel_after"] = after
    elif fault == "missing-enodev":
        removal["reader_result"] = {"descriptor": 90, "errno": 11, "name": "EAGAIN"}
    elif fault == "late-removal":
        removal["disappeared_monotonic_ns"] = (
            transport_integer(rows[index]["begin_monotonic_ns"]) + 3_000_000_000
        )
    elif fault in (
        "missing-complete-proof",
        "early-complete-proof",
        "late-complete-proof",
        "exact-complete-bound",
    ):
        damage_transport_completion(
            row=rows[index], app_row=app_rows[index], removal=removal, fault=fault
        )
    else:
        damage_transport_kernel_paths(removal)
    rows[index]["removal"] = removal
    app_rows[index]["root_phase"] = copy.deepcopy(rows[index])
