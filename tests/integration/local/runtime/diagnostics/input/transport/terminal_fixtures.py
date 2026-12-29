"""Actual terminal consumers, producer actions and shutdown assertions."""

import json
import os
import signal
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    consumer_process,
    consumers,
    evidence,
)
from batocera_gow.runtime.input.process_pins import process_stat
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
)


def register_terminal_consumers(
    *, driver: consumers.ConsumerDiagnostic, marker: Path, fault: str
) -> consumer_process.ConsumerProcess:
    """Register real children, including the extra unfocused-consumer controls."""
    child = driver.new_consumer("foreground")
    driver.consumers["foreground"] = child
    if fault.startswith("unfocused-") or fault == "registered-unfocused":
        driver.consumers["cover"] = driver.new_consumer("cover")
        if fault != "unfocused-focus":
            marker.with_name("cover-unfocus-while").write_text(
                json.dumps({"pid": os.getpid(), "start": process_stat(os.getpid())[1]}),
                encoding="ascii",
            )
    return child


def terminal_fixture_actions(
    *, marker: Path, fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Drive only the external producer, lease and signal failure boundaries."""
    if fault == "early-stop":
        os.kill(os.getpid(), signal.SIGTERM)
    if fault == "foreign-signal":
        raise InterruptedError
    if fault == "unfocused-held":
        marker.with_name("fault").write_text("stuck", encoding="ascii")
    if fault == "revoked-lease":
        monkeypatch.setenv("GOW_NATIVE_LEASE", str(marker.with_name("revoked")))
    marker.write_text(
        json.dumps(
            {
                "phase": "remove-final",
                "actions": {
                    "foreground": [] if fault == "missing-release" else ["release"],
                    "cover": ["release"] if fault == "unfocused-release" else [],
                },
            }
        ),
        encoding="ascii",
    )


def assert_terminal_consumers(
    driver: consumers.ConsumerDiagnostic,
    *,
    release: str = "observed",
) -> None:
    """Distinguish complete release proof from an honestly interrupted observation."""
    assert driver.consumer_cases[-1]["held_release"] == release
    if release == "unobserved":
        timing = fixture_record(driver.consumer_cases[-1]["terminal_observation"])
        assert timing["release_observed_ns"] is None
        assert isinstance(timing["parent_stopped_ns"], int)
        return
    assert driver.consumer_result["status"] == "terminal-fault"
    states = evidence.object_record(driver.consumer_cases[-1]["consumers"])
    assert set(states) == set(driver.consumers)
    for role, value in states.items():
        state = evidence.object_record(value)
        assert state["focused"] is (role == "foreground")
        assert state["space_held"] is False
        if role != "foreground":
            assert state["events"] == []


def assert_terminal_publication(
    driver: consumers.ConsumerDiagnostic, *, status: str, cleanup_status: str | None
) -> None:
    """Require real consumer and main publication after independent finalization."""
    driver.finish_consumers()
    assert driver.owner.publish()
    output = driver.output
    assert output is not None
    path = output.parent / "native-transport-consumers.json"
    report = evidence.object_record(json.loads(path.read_text()))
    assert report["status"] == status
    if cleanup_status is not None:
        assert evidence.object_record(report["cleanup"])["status"] == cleanup_status
    main = evidence.object_record(json.loads(output.read_text()))
    assert evidence.object_record(main["native_transport"])["status"] == status


def assert_terminal_stderr(
    *,
    driver: consumers.ConsumerDiagnostic,
    marker: Path,
    creator: Mapping[str, object],
    fault: str,
) -> None:
    """Assert exact private output without obscuring the terminal lifecycle test."""
    if fault in ("terminal-truncated", "terminal-ambiguous"):
        stderr = fixture_record(fixture_record(driver.exits["foreground"])["stderr"])
        private = marker.parent / str(stderr["private_path"])
        expected_bytes = (
            b'XIO:  fatal IO error 0 (Success) on X server ":0"\n'
            b"      after 8 requests (8 known processed) with 0 events remaining.\n"
        )
        expected_bytes = (
            expected_bytes[:-1]
            if fault == "terminal-truncated"
            else expected_bytes + b"unrelated consumer exception\n"
        )
        assert private.read_bytes() == expected_bytes
        assert private.stat().st_mode & 0o777 == 0o600
        assert stderr["pid"] == creator["pid"]
        assert stderr["start"] == creator["start"]
        assert stderr["expected_display"] == ":0"
        assert stderr["kind"] == "unclassified"
        assert stderr["complete"] is True
        assert stderr["overflow"] is False
    if fault == "terminal-bounded":
        stderr = fixture_record(fixture_record(driver.exits["foreground"])["stderr"])
        private = marker.parent / str(stderr["private_path"])
        assert private.read_bytes() == b"x" * consumer_process.MAX_CONSUMER_STDERR_BYTES
        assert private.stat().st_mode & 0o777 == 0o600
        assert stderr["private_bytes"] == 65536
        assert stderr["private_truncated"] is True
        assert stderr["complete"] is True
        assert stderr["kind"] == "unclassified"


def terminal_shutdown_controls(
    *,
    driver: consumers.ConsumerDiagnostic,
    marker: Path,
    fault: str,
    monkeypatch: pytest.MonkeyPatch,
    finished: threading.Event,
) -> tuple[threading.Thread, Callable[[Mapping[str, object]], dict[str, object]]]:
    """Arm the same bounded parent stop and root response around a real child."""
    prepared = fixture_record(driver.consumer_result["prepare"])
    final = fixture_record(prepared["final"])
    worker = fixture_record(prepared["worker"])
    creator = fixture_record(final["creator"])

    def stop_parent() -> None:
        deadline = time.monotonic() + 2
        while not finished.wait(0.001) and time.monotonic() < deadline:
            if driver.consumer_cases and (
                driver.consumer_cases[-1].get("held_release") == "observed"
                or fault == "missing-release"
            ):
                os.kill(os.getpid(), signal.SIGTERM)
                return

    stopper = threading.Thread(target=stop_parent)

    def terminal_root(_request: Mapping[str, object]) -> dict[str, object]:
        began = time.monotonic_ns()
        terminal_fixture_actions(marker=marker, fault=fault, monkeypatch=monkeypatch)
        stopper.start()
        return {
            "status": "refused" if fault == "refused-root" else "terminal-fault",
            "record": {
                "name": "remove-final",
                "final": final,
                "worker": worker,
                "removal": {
                    "creator": creator,
                    "signal": signal.SIGKILL,
                    "lifecycle": "required-daemon-terminal-fault",
                },
                "status": "terminal-fault",
                "begin_monotonic_ns": began,
                "end_monotonic_ns": time.monotonic_ns(),
            },
        }

    return stopper, terminal_root
