"""Legacy transport fixtures."""

import copy
import json
import os

from batocera_gow.common.records import record
from batocera_gow.runtime.diagnostics.input.transport.contracts import TRANSPORT_CASES
from tests.integration.local.native.observations.transport_consumer_fixtures import (
    transport_consumers_fixture,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
    fixture_rows,
    transport_integer,
    transport_pin,
    transport_root_fixture,
)


def legacy_consumer_observations(
    *,
    application: dict[str, object],
    producer: dict[str, object],
    rename: dict[str, str],
) -> None:
    """Convert retained consumers and focus snapshots to Worker-owned X11 facts."""
    dimensions = [producer["width"], producer["height"]]
    states = fixture_record(application["consumers"])
    application["consumers"] = {rename[role]: state for role, state in states.items()}
    observations = list(states.items())
    for stage in fixture_rows(application["focus"]):
        role = str(stage["backend"])
        stage["role"] = rename[role]
        stage["backend"] = "x11"
        observations.append((role, stage["snapshot"]))
    for role, value in observations:
        state = fixture_record(value)
        state.update(
            backend_actual="x11",
            role=rename[role],
            producer_source="gamescope-environment",
            display=":0",
        )
        state.update(
            producer=producer,
            window_dimensions=dimensions,
            drawable_dimensions=dimensions,
        )


def legacy_terminal_model(
    *,
    phase: dict[str, object],
    application: dict[str, object],
    removal: dict[str, object],
) -> None:
    """Model the terminal branch, never a surviving Worker acknowledgment."""
    removal.pop("input_fds_after", None)
    removal["lifecycle"] = "required-daemon-terminal-fault"
    phase.update(
        lifecycle="required-daemon-terminal-fault",
        status="terminal-fault",
        release_origin="consumer-observation-required",
    )
    application.update(status="terminal-fault", held_release="observed")
    began = transport_integer(record(application["phase_boundary"])["before_ns"])
    application["terminal_observation"] = {
        "before_ns": began,
        "deadline_ns": began + 2_000_000_000,
        "release_observed_ns": max(
            transport_integer(record(state)["sampled_ns"])
            for state in record(application["consumers"]).values()
        ),
        "parent_stopped_ns": transport_integer(
            record(application["phase_boundary"])["after_ns"]
        ),
    }


def legacy_required_hotkeys_fixture() -> dict[str, object]:
    """Model independent live HOST command/namespace joins, not log inference."""
    return {
        "source": "root-host-proc-inspection",
        "init": {
            "start_time_ticks": 100,
            "pid_namespace_device": 17,
            "pid_namespace_inode": 18,
            "executable_device": 19,
            "executable_inode": 20,
        },
        "creator": {**transport_pin(23, 2300, parent=8), "host_pid": 1023},
        "session": {
            **transport_pin(8, 800),
            "host_pid": 1008,
            "executable_inode": 123,
        },
        "creator_role": "runtime-hotkeys",
        "session_role": "runtime-session",
        "required_relation": "LegacySession-required-hotkeys",
    }


def legacy_transport_planes(
    *, binding: dict[str, object], source: dict[str, object], ancestor: int
) -> tuple[dict[str, object], dict[str, object]]:
    """Keep the actual session, receiver and creator ancestry on both planes."""
    root = transport_root_fixture(binding, source)
    final = fixture_record(fixture_record(root["preparation"])["final"])
    fixture_record(final["creator"])["parent"] = 8
    fixture_record(root["peer"])["parent"] = 8
    withdrawal = fixture_record(fixture_rows(root["cases"])[6]["removal"])
    withdrawal["creator"] = copy.deepcopy(final["creator"])
    app = transport_consumers_fixture(root)
    fixture_record(app["receiver"])["ancestor"] = ancestor
    fixture_record(app["receiver"])["parent"] = 8
    return root, app


def legacy_transport_receipts(
    *,
    binding: dict[str, object] | None = None,
    source: dict[str, object] | None = None,
    producer: dict[str, object] | None = None,
    ancestor: int = 24,
) -> tuple[dict[str, object], dict[str, object]]:
    """Retain the same kernel observations with truthful X11/Worker ownership."""
    binding = (
        binding
        if binding is not None
        else {
            "run_id": "legacy-reducer",
            "image": "stock43",
            "build_id": "b",
            "container_id": "owned",
            "home": "/owned",
            "control": [1, 3, 16384, 0, 0],
            "init": {
                "start_time_ticks": 100,
                "pid_namespace_device": 17,
                "pid_namespace_inode": 18,
                "executable_device": 19,
                "executable_inode": 20,
            },
        }
    )
    source = (
        source
        if source is not None
        else {
            "source_pid": 23,
            "node": "/dev/input/event77",
            "sysname": "input103",
            "name": "batocera hotkeys",
            "role": "final",
        }
    )
    producer = (
        producer if producer is not None else {"width": 1, "height": 1, "refresh": 120}
    )
    dimensions = [producer["width"], producer["height"]]
    root, app = legacy_transport_planes(
        binding=binding, source=source, ancestor=ancestor
    )
    worker = transport_pin(25, 2500)
    facts: dict[str, object] = {
        "release": "43.1",
        "backend": "x11",
        "observer_kind": "worker-xtest",
        "admission_observation": "prepare-retained",
        "worker": worker,
        "native_subfacts": {
            "wayland": "not-applicable",
            "labwc_admission": "not-applicable",
            "labwc_removal_log": "not-applicable",
        },
    }
    prepared = fixture_record(root["preparation"])
    prepared.pop("compositor")
    prepared.update(copy.deepcopy(facts))
    prepared["context"] = ["default", {"menu": [57]}]
    prepared["readers"] = {"shortcut": 90, "final": 91, "broker_final": 92}
    app["producer_observation"] = {
        "source": "gamescope-environment",
        "producer": producer,
        "display": ":0",
        "dimensions": dimensions,
    }
    root.update(copy.deepcopy(facts))
    root["removals"] = {
        "helper": {
            "returncode": -15,
            "root_reaped": True,
            "creator_absent": True,
            "broker_reader_closed": True,
            "creator": {"pid": 31, "start": 3100},
            "sysname": "input105",
            "devt": os.makedev(13, 79),
        }
    }
    root_rows = fixture_rows(root["cases"])
    app_rows = fixture_rows(app["cases"])
    rename = {"wayland": "foreground", "x11": "cover"}
    for index, (phase, application) in enumerate(zip(root_rows, app_rows, strict=True)):
        phase.pop("compositor")
        phase.update(copy.deepcopy(facts))
        if index in (4, 6):
            removal = fixture_record(phase["removal"])
            fixture_record(removal["reader_result"])["descriptor"] = (
                90 if index == 4 else 91
            )
            removal.pop("returncode")
            removal.pop("log_lines", None)
            removal.update(
                worker=worker,
                creator_absent=True,
                root_wait="not-child",
                root_reaped=False,
            )
            if index == 4:
                removal["app_wait_required"] = True
                removal["admission_observation"] = "prepare-retained"
                for field in ("kernel_before", "kernel_after"):
                    fixture_record(removal[field])["publication"] = None
                application["source_wait"] = {
                    "pid": 30,
                    "start": 3000,
                    "returncode": -9,
                    "forced_kill": False,
                }
            else:
                legacy_terminal_model(
                    phase=phase, application=application, removal=removal
                )
        if index == 5:
            phase["api"] = {
                "injection_kind": "stock43-send-helper-source",
                "argv": ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
                "process": transport_pin(31, 3100),
                "helper_source": {
                    "sysname": "input105",
                    "node": "/dev/input/event79",
                    "devt": os.makedev(13, 79),
                    "node_identity": [1, 79, os.makedev(13, 79)],
                    "creator": transport_pin(31, 3100),
                },
            }
        application["root_phase"] = copy.deepcopy(phase)
        legacy_consumer_observations(
            application=application, producer=producer, rename=rename
        )
    root["cases"] = root_rows[:-1]
    app["cases"] = app_rows[:-1]
    root["status"] = "terminal-fault"
    app["status"] = "terminal-fault"
    app["not_run_cases"] = ["complete"]
    app["prepare"] = copy.deepcopy(prepared)
    app["exits"] = {
        rename[role]: value for role, value in fixture_record(app["exits"]).items()
    }
    expected: dict[str, object] = {
        **binding,
        "release": "43.1",
        "backend": "x11",
        "worker": worker,
        "required_hotkeys": legacy_required_hotkeys_fixture(),
        "receiver_ancestor": ancestor,
        "final_source": source,
        "final_creator_start": 2300,
        "initial_input_fds": [7],
        "uid": 1000,
        "gid": 1000,
        "groups": [1000],
        "producer": producer,
        "display": ":0",
        "render_node": "/dev/dri/renderD128",
    }
    evidence: dict[str, object] = {
        "binding": binding,
        "consumers": app,
        "root": {
            "binding": binding,
            "receipt": root,
            "terminal_lifecycle": {"container": "absent"},
            "terminal_kernel": {
                "sysname": source["sysname"],
                "devt": fixture_record(prepared["final"])["devt"],
                "sysfs_absent": True,
                "metadata_absent": True,
            },
            "observation": {
                "source": "root-owned-durable-control",
                "control": binding["control"],
            },
        },
    }
    return evidence, expected


def legacy_receiver_row() -> dict[str, object]:
    """Retain both modeled private planes at the public aggregate/replay seam."""
    evidence, expected = legacy_transport_receipts()
    binding = fixture_record(evidence["binding"])
    root = fixture_record(evidence["root"])
    raw_name = "receivers-native-transport-root-0.json"
    consumer_name = "receivers-native-transport-consumers-raw.json"
    root["raw_path"] = raw_name
    evidence["expected"] = expected
    evidence["checks"] = [
        {
            "name": name,
            "status": "passed",
            "lifecycle": "required-daemon-terminal-fault",
            **(
                {"held_release": "observed"}
                if name in ("remove-final", "complete")
                else {}
            ),
        }
        for name in TRANSPORT_CASES
    ]
    return {
        "name": "receivers",
        "status": "passed",
        "native_transport": evidence,
        "report": {
            "native_transport": {
                "path": "native-transport-consumers.json",
                "status": "terminal-fault",
                "binding": binding,
                "bytes": len(json.dumps(evidence["consumers"]).encode()),
            }
        },
        "captures": {raw_name: raw_name, consumer_name: consumer_name},
        "ownership": {
            "case_id": binding["run_id"],
            "container_id": binding["container_id"],
        },
    }
