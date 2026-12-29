"""Require independent terminal shutdown, bounded observation and cleanup."""

import copy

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


@pytest.mark.parametrize(
    "fault",
    [
        "missing-shutdown",
        "live-worker-namespace",
        "foreign-required-process",
        "missing-held-release",
        "invented-release",
        "continued-command",
        "retained-metadata",
        "foreign-kernel",
    ],
)
def test_legacy_terminal_fault_joins_actual_shutdown_without_waiving_release(
    fault: str,
) -> None:
    """Intent, daemon absence and a zero held-state alone cannot prove delivery."""
    evidence, expected = legacy_transport_receipts()
    observation = fixture_record(evidence["root"])
    receipt = fixture_record(observation["receipt"])
    app = fixture_record(evidence["consumers"])
    last = fixture_rows(app["cases"])[-1]
    if fault == "missing-shutdown":
        observation.pop("terminal_lifecycle")
    elif fault == "live-worker-namespace":
        observation["terminal_lifecycle"] = {
            "container": "present",
            "state": {"running": True},
        }
    elif fault == "foreign-required-process":
        fixture_record(expected["required_hotkeys"])["creator_role"] = (
            "runtime-frontend"
        )
    elif fault == "missing-held-release":
        last["held_release"] = "missing"
    elif fault == "invented-release":
        foreground = fixture_record(fixture_record(last["consumers"])["foreground"])
        foreground["events"] = []
    elif fault == "continued-command":
        app["not_run_cases"] = []
        receipt["status"] = "passed"
    elif fault == "retained-metadata":
        fixture_record(observation["terminal_kernel"])["metadata_absent"] = False
    else:
        fixture_record(observation["terminal_kernel"])["sysname"] = "input999"
    with pytest.raises(NativeError):
        validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "unexplained",
        "missing",
        "truncated",
        "foreign-display",
        "foreign-child",
        "forced",
        "late-exit",
        "authority",
        "cover",
    ],
)
def test_legacy_terminal_display_loss_requires_independent_pinned_cleanup(
    fault: str,
) -> None:
    """A typed child loss never waives the independent terminal/root joins."""
    evidence, expected = legacy_transport_receipts()
    app = fixture_record(evidence["consumers"])
    last = fixture_rows(app["cases"])[-1]
    exits = fixture_record(app["exits"])
    child = fixture_record(exits["foreground"])
    timing = fixture_record(last["terminal_observation"])
    stopped = int(str(timing["parent_stopped_ns"]))
    child.update(
        returncode=1,
        forced_kill=False,
        begin_ns=stopped + 1,
        end_ns=stopped + 2,
        lifecycle="required-daemon-terminal-display-loss",
        stderr={
            "source": "owned-child-stderr",
            "kind": "xlib-fatal-io",
            "pid": child["pid"],
            "start": child["start"],
            "display": ":0",
            "complete": True,
            "eof": True,
            "overflow": False,
            "read_failed": False,
            "cancelled": False,
            "draining": False,
            "retained_bytes": 120,
        },
    )
    stderr = fixture_record(child["stderr"])
    corruptions: dict[str, tuple[str, object]] = {
        "unexplained": ("kind", "unclassified"),
        "truncated": ("complete", False),
        "foreign-display": ("display", ":9"),
        "foreign-child": ("start", int(str(child["start"])) + 1),
    }
    if fault in corruptions:
        key, value = corruptions[fault]
        stderr[key] = value
    elif fault == "missing":
        child.pop("stderr")
    elif fault == "forced":
        child["forced_kill"] = True
    elif fault == "late-exit":
        child["end_ns"] = stopped + 3_000_000_002
    elif fault == "authority":
        root = fixture_record(evidence["root"])
        fixture_record(root["terminal_kernel"])["metadata_absent"] = False
    elif fault == "cover":
        fixture_record(exits["cover"])["returncode"] = 1
    if fault == "none":
        assert len(validate_native_transport(evidence, expected=expected)) == 8
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault",
    [
        "missing-terminal-budget",
        "extended-terminal-budget",
        "late-terminal-release",
        "late-terminal-stop",
        "terminal-sample-after-release",
        "terminal-budget-before-root",
        "missing-terminal-consumer",
        "unregistered-terminal-consumer",
    ],
)
def test_legacy_terminal_requires_original_budget_and_registered_consumers(
    fault: str,
) -> None:
    """Retained late or incomplete terminal observations cannot replay as green."""
    evidence, expected = legacy_transport_receipts()
    last = fixture_rows(fixture_record(evidence["consumers"])["cases"])[-1]
    if fault == "missing-terminal-budget":
        last.pop("terminal_observation")
    elif fault == "missing-terminal-consumer":
        last["consumers"] = {}
    elif fault == "unregistered-terminal-consumer":
        fixture_record(last["consumers"])["cover"] = copy.deepcopy(
            fixture_record(last["consumers"])["foreground"]
        )
    else:
        timing = fixture_record(last["terminal_observation"])
        if fault == "extended-terminal-budget":
            timing["deadline_ns"] = int(str(timing["deadline_ns"])) + 1
        elif fault == "late-terminal-release":
            timing["release_observed_ns"] = int(str(timing["deadline_ns"])) + 1
        elif fault == "late-terminal-stop":
            timing["parent_stopped_ns"] = int(str(timing["deadline_ns"])) + 1
        elif fault == "terminal-sample-after-release":
            state = fixture_record(fixture_record(last["consumers"])["foreground"])
            timing["release_observed_ns"] = int(str(state["sampled_ns"])) - 1
        else:
            timing["before_ns"] = 1
    with pytest.raises(NativeError):
        validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize("partial_reply", [False, True])
@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "missing-stop",
        "late-stop",
        "late-close",
        "forced-close",
        "foreign-child",
        "foreign-creator",
        "missing-death",
        "surviving-device",
        "metadata",
        "authority-cleanup",
        "missing-root",
        "invented-release",
        "late-sample",
    ],
)
def test_public_legacy_shutdown_requires_independent_root_and_bounded_owned_cleanup(
    damage: str,
    *,
    partial_reply: bool,
) -> None:
    """An unobserved release changes no creator, withdrawal or cleanup authority."""
    evidence, expected = legacy_transport_receipts()
    app = fixture_record(evidence["consumers"])
    last = fixture_rows(app["cases"])[-1]
    observation = fixture_record(evidence["root"])
    root = fixture_rows(fixture_record(observation["receipt"])["cases"])[-1]
    timing = fixture_record(last["terminal_observation"])
    last.update(held_release="unobserved", consumers={})
    timing["release_observed_ns"] = None
    if partial_reply:
        last.pop("root_phase")
        last["root_reply_error"] = "peer closed during ordinary shutdown"
    child = fixture_record(fixture_record(app["exits"])["foreground"])
    changes: dict[str, tuple[dict[str, object], str, object]] = {
        "late-stop": (timing, "parent_stopped_ns", int(str(timing["deadline_ns"])) + 1),
        "late-close": (child, "end_ns", int(str(child["begin_ns"])) + 3_000_000_001),
        "forced-close": (child, "forced_kill", True),
        "foreign-child": (child, "start", 123456),
        "foreign-creator": (fixture_record(root["removal"]), "creator", {}),
        "missing-death": (fixture_record(root["removal"]), "creator_absent", False),
        "surviving-device": (
            fixture_record(observation["terminal_kernel"]),
            "sysfs_absent",
            False,
        ),
        "metadata": (
            fixture_record(observation["terminal_kernel"]),
            "metadata_absent",
            False,
        ),
        "authority-cleanup": (fixture_record(app["cleanup"]), "status", "failed"),
        "invented-release": (
            timing,
            "release_observed_ns",
            timing["parent_stopped_ns"],
        ),
    }
    if damage in changes:
        target, key, value = changes[damage]
        target[key] = value
    elif damage == "missing-stop":
        timing["parent_stopped_ns"] = None
    elif damage == "missing-root":
        fixture_record(observation["receipt"])["cases"] = []
    elif damage == "late-sample":
        original, _unused = legacy_transport_receipts()
        state = fixture_record(
            fixture_record(
                fixture_rows(fixture_record(original["consumers"])["cases"])[-1][
                    "consumers"
                ]
            )["foreground"]
        )
        state["sampled_ns"] = int(str(timing["parent_stopped_ns"])) + 1
        last["consumers"] = {"foreground": state}
    if not partial_reply:
        last["root_phase"] = copy.deepcopy(root)
    if damage == "none":
        checked = validate_native_transport(evidence, expected=expected)
        assert [item.get("held_release") for item in checked[-2:]] == [
            "unobserved",
            "unobserved",
        ]
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)
