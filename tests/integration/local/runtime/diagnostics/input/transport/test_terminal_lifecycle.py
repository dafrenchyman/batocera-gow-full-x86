"""Preserve terminal release, typed display loss and owned finalization."""

import json
import os
import signal
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    consumer_process,
    consumer_terminal,
    consumers,
    control,
    evidence,
    probe,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
)

from .terminal_fixtures import (
    assert_terminal_consumers,
    assert_terminal_publication,
    assert_terminal_stderr,
    register_terminal_consumers,
    terminal_shutdown_controls,
)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "terminal-xio",
        "terminal-retained-crlf",
        "terminal-unexplained",
        "terminal-truncated",
        "terminal-ambiguous",
        "terminal-foreign-display",
        "terminal-overflow",
        "terminal-bounded",
        "terminal-forced",
        "revoked-lease",
        "early-stop",
        "missing-release",
        "refused-root",
        "foreign-signal",
        "registered-unfocused",
        "unfocused-release",
        "unfocused-held",
        "unfocused-focus",
    ],
)
def test_legacy_terminal_consumer_retains_release_or_truthful_shutdown(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Real child-channel events and SIGTERM exercise the armed shutdown seam."""
    unused, marker = external_consumer
    unused.close()
    if fault.startswith("terminal-"):
        marker.with_name("terminal-exit").write_text(
            fault.removeprefix("terminal-"), encoding="ascii"
        )
        monkeypatch.setenv("DISPLAY", ":0")
    owner = probe.Probe()
    owner.output = marker.parent / "transport-probe.json"
    driver = consumers.ConsumerDiagnostic(
        owner=owner,
        mode=unused.mode,
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    child = register_terminal_consumers(driver=driver, marker=marker, fault=fault)
    child.snapshot()
    assert child.pin is not None
    creator = {"pid": child.pin.pid, "start": child.pin.start}
    final = {"creator": creator}
    worker = dict(creator)
    driver.consumer_result["prepare"] = {"final": final, "worker": worker}
    old_handler = signal.getsignal(signal.SIGTERM)
    finished = threading.Event()

    stopper, terminal_root = terminal_shutdown_controls(
        driver=driver,
        marker=marker,
        fault=fault,
        monkeypatch=monkeypatch,
        finished=finished,
    )

    monkeypatch.setattr(control, "request", terminal_root)
    try:
        positive = fault in (
            "none",
            "terminal-xio",
            "terminal-retained-crlf",
            "revoked-lease",
            "registered-unfocused",
            "early-stop",
            "missing-release",
        )
        if positive or fault.startswith("terminal-"):
            driver.legacy_terminal_phase()
            assert_terminal_consumers(
                driver,
                release=(
                    "unobserved"
                    if fault in ("early-stop", "missing-release")
                    else "observed"
                ),
            )
            assert_terminal_publication(
                driver,
                status="terminal-fault" if positive else "failed",
                cleanup_status="passed" if positive else "failed",
            )
            assert_terminal_stderr(
                driver=driver, marker=marker, creator=creator, fault=fault
            )
        else:
            if fault == "foreign-signal":
                with pytest.raises(InterruptedError):
                    driver.legacy_terminal_phase()
            else:
                try:
                    driver.legacy_terminal_phase()
                except (OSError, RuntimeError):
                    pass
                else:
                    pytest.fail("Invalid terminal consumer transcript was accepted")
            assert driver.consumer_cases[-1]["status"] == "failed"
            assert_terminal_publication(
                driver, status="failed", cleanup_status="passed"
            )
            assert driver.consumer_cases[-1]["held_release"] == "unobserved"
            assert all(
                fixture_record(exit_record)["forced_kill"] is False
                and fixture_record(exit_record)["returncode"] == 0
                for exit_record in driver.exits.values()
            )
        assert signal.getsignal(signal.SIGTERM) is old_handler
        assert driver.diagnostic_finished is True
    finally:
        finished.set()
        if stopper.ident is not None:
            stopper.join(2)
        for child in driver.consumers.values():
            child.close()


@pytest.mark.parametrize(("backend", "role"), [("wayland", None), ("x11", "cover")])
def test_normal_consumer_rejects_typed_xio_outside_legacy_terminal(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    backend: str,
    role: str | None,
) -> None:
    """Typed display loss does not relax native or normal cover exit-zero."""
    unused, marker = external_consumer
    unused.close()
    marker.with_name("terminal-exit").write_text("all-xio", encoding="ascii")
    monkeypatch.setenv("DISPLAY", ":0")
    driver = consumers.ConsumerDiagnostic(
        owner=probe.Probe(),
        mode=unused.mode,
        backend=backend,
        selection=profile_selection(
            "batocera-v43.1-generic" if backend == "x11" else "batocera-v44-v3"
        ),
    )
    child = consumer_process.ConsumerProcess(
        backend=backend, mode=unused.mode, selection=driver.selection, role=role
    )
    key = role or backend
    driver.consumers[key] = child
    try:
        child.snapshot()
        with pytest.raises(evidence.ProbeError, match="exit/reap"):
            driver.stop_consumer(key)
        assert evidence.object_record(driver.exits[key])["returncode"] == 1
    finally:
        child.close()


def test_consumer_finalization_publishes_authority_cleanup_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failed authority release remains durable even after child teardown."""
    owner = probe.Probe()
    owner.output = tmp_path / "transport-probe.json"
    driver = consumers.ConsumerDiagnostic(
        owner=owner,
        mode=ProducerMode(width=320, height=240, refresh=60),
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    driver.diagnostic_prepared = True
    driver.consumer_result["status"] = "terminal-fault"

    def refused(_request: Mapping[str, object]) -> dict[str, object]:
        message = "owned authority cleanup failed"
        raise OSError(message)

    monkeypatch.setattr(control, "request", refused)
    driver.finish_consumers()
    assert owner.publish()
    report = json.loads((tmp_path / "native-transport-consumers.json").read_text())
    assert report["status"] == "failed"
    assert report["cleanup"]["errors"] == ["owned authority cleanup failed"]


@pytest.mark.parametrize("fault", ["none", "late-release", "late-parent-stop"])
def test_legacy_terminal_deadline_rejects_late_positive_and_late_parent_stop(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Control elapsed IPC time while retaining real child bytes and SIGTERM."""
    unused, marker = external_consumer
    unused.close()
    driver = consumers.ConsumerDiagnostic(
        owner=probe.Probe(),
        mode=unused.mode,
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    child = driver.new_consumer("foreground")
    driver.consumers["foreground"] = child
    assert child.pin is not None
    creator = {"pid": child.pin.pid, "start": child.pin.start}
    final = {"creator": creator}
    driver.consumer_result["prepare"] = {"final": final, "worker": creator}
    started = time.monotonic_ns()
    elapsed = 0
    sent = False
    snapshot = child.snapshot
    timeouts: list[float] = []

    def now() -> int:
        nonlocal sent, elapsed
        if (
            driver.consumer_cases
            and driver.consumer_cases[-1].get("held_release") == "observed"
            and not sent
        ):
            sent = True
            elapsed = 1_950_000_000 if fault == "none" else 2_000_000_001
            os.kill(os.getpid(), signal.SIGTERM)
        return started + elapsed

    def observe(
        *, timeout: float = 1, deadline_ns: int | None = None
    ) -> dict[str, object]:
        nonlocal elapsed
        timeouts.append(timeout)
        state = snapshot(timeout=timeout, deadline_ns=deadline_ns)
        elapsed = 2_000_000_001 if fault == "late-release" else 1_900_000_000
        return state

    def root_phase(_request: Mapping[str, object]) -> dict[str, object]:
        marker.write_text(
            json.dumps(
                {"phase": "remove-final", "actions": {"foreground": ["release"]}}
            ),
            encoding="ascii",
        )
        return {
            "status": "terminal-fault",
            "record": {
                "name": "remove-final",
                "final": final,
                "worker": creator,
                "removal": {
                    "creator": creator,
                    "signal": signal.SIGKILL,
                    "lifecycle": "required-daemon-terminal-fault",
                },
                "status": "terminal-fault",
                "begin_monotonic_ns": started,
                "end_monotonic_ns": started,
            },
        }

    old_handler = signal.getsignal(signal.SIGTERM)
    monkeypatch.setattr(control, "request", root_phase)
    monkeypatch.setattr(child, "snapshot", observe)
    monkeypatch.setattr(
        consumer_terminal,
        "time",
        SimpleNamespace(
            monotonic_ns=now,
            monotonic=lambda: now() / 1_000_000_000,
            sleep=time.sleep,
        ),
    )
    try:
        if fault == "none":
            driver.legacy_terminal_phase()
            assert driver.consumer_result["status"] == "terminal-fault"
        else:
            with pytest.raises(evidence.ProbeError, match="deadline"):
                driver.legacy_terminal_phase()
            assert driver.consumer_result["status"] == "failed"
            assert driver.consumer_cases[-1]["status"] == "failed"
        row = driver.consumer_cases[-1]
        assert row["held_release"] == (
            "unobserved" if fault == "late-release" else "observed"
        )
        assert timeouts
        assert all(0 < value <= 2 for value in timeouts)
        assert signal.getsignal(signal.SIGTERM) is old_handler
    finally:
        child.close()
