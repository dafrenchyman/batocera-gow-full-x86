"""Test source exit."""

import json
import os
import select
import signal
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)
from batocera_gow.host.native.reports.projection import (
    selected_probe_evidence,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.clock import Clock
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import ExitBudgets
from batocera_gow.runtime.diagnostics.emulators.lifecycle.operations import (
    runtime_operations,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.transitions import (
    EmulatorLifecycle,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
)

from .source_exit_fixtures import (
    OwnedExitProbe,
    assert_direct_abnormal_exit,
    assert_natural_exit_receipts,
)
from .source_supervision_fixtures import supervised_source


@pytest.mark.parametrize(
    "mode", ["orphan", "forced", "late", "signaled", "nonzero", "cancelled"]
)
def test_duckstation_exit_joins_only_timely_natural_settlement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """The stock exit survives a later natural proof, timeout or writer failure."""
    source = tmp_path / "duckstation.log"
    source.write_bytes(
        b"[    0.0100] I/Host: Trying to create a OpenGL GPU device...\n"
        b"[    0.0200] I/OpenGLContext: Created an OpenGL context\n"
        b"[    0.0300] I/GPU_HW: Created HW framebuffer of 1024x512\n"
    )
    fixture = mode if mode in ("signaled", "nonzero") else "orphan"
    with supervised_source(source, fixture) as (launcher, actor, release, output):
        probe = OwnedExitProbe(tmp_path, release, mode=mode)
        probe.borrow_stock(launcher=launcher, actor=actor, monkeypatch=monkeypatch)
        lifecycle = EmulatorLifecycle(
            runtime=runtime_operations(probe),
            clock=Clock(),
            budgets=ExitBudgets(exit=0.5, before_chord=0.01, poll=0.01),
        )
        # Only the fixture owns the pipe and sends either release byte.
        try:
            if mode == "orphan":
                probe.run_emulator_lifecycle(lifecycle)
            elif mode == "cancelled":
                with pytest.raises(
                    InterruptedError, match="Fixture input lease revoked"
                ):
                    probe.run_emulator_lifecycle(lifecycle)
            else:
                with pytest.raises(
                    ProbeError, match="source-log writer did not settle"
                ):
                    probe.run_emulator_lifecycle(lifecycle)
            frozen_path = tmp_path / "emulator-launcher-exit.json"
            frozen_bytes = frozen_path.read_bytes()
            boundary = record(json.loads(frozen_bytes))
            first = record(record(boundary["observations"])["termination_observation"])
            log = record(probe.result["source_log_settlement"])
            private = record(
                json.loads(
                    (tmp_path / "duckstation-source-log-private.json").read_bytes()
                )
            )
            assert private["settlement"] == log
            assert first == probe.result["termination_observation"]
            assert record(first["launcher"])["code"] == 0
            assert record(log["initial_supervision"])["status"] == "unsettled"
            assert log["initial_supervision"] == first["source_log_supervision"]
            assert probe.result["stock_completion"] == {
                "event": "gameStop",
                "launcher": launcher.pid,
            }
            assert select.select([output], [], [], 0)[0]
            assert os.read(output, 128).startswith(b"orphan ")
            if mode == "orphan":
                assert_natural_exit_receipts(
                    probe=probe, boundary=boundary, private=private
                )
            else:
                assert "renderer" not in probe.result
                assert log["status"] == "failed"
                assert "supervision" not in log
                if mode in ("late", "cancelled"):
                    assert launcher.owner.returncode == 0
                    assert launcher.observation()["status"] == "natural"
                elif mode == "forced":
                    assert launcher.owner.poll() is None
                    assert launcher.stop()
                    assert launcher.observation()["status"] == "forced"
                else:
                    assert launcher.observation()["status"] == "abnormal-descendant"
                assert frozen_path.read_bytes() == frozen_bytes
        finally:
            probe.cleanup.close_process_observers([])


@pytest.mark.parametrize(
    ("mode", "code"), [("direct-signaled", -signal.SIGTERM), ("direct-nonzero", 17)]
)
def test_duckstation_direct_abnormal_exit_retains_wait_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, code: int
) -> None:
    """Keep the original descendant disposition when no unsettled exit was sent."""
    with supervised_source(tmp_path / "duckstation.log", mode) as (
        launcher,
        actor,
        release,
        output,
    ):
        probe = OwnedExitProbe(tmp_path, release, mode=mode)
        probe.borrow_stock(launcher=launcher, actor=actor, monkeypatch=monkeypatch)
        lifecycle = EmulatorLifecycle(
            runtime=runtime_operations(probe),
            clock=Clock(),
            budgets=ExitBudgets(exit=0.5, before_chord=0.01, poll=0.01),
        )
        try:
            with pytest.raises(ProbeError, match="source-log writer did not settle"):
                probe.run_emulator_lifecycle(lifecycle)
            frozen_path = tmp_path / "emulator-launcher-exit.json"
            frozen_bytes = frozen_path.read_bytes()
            boundary = record(json.loads(frozen_bytes))
            first = record(record(boundary["observations"])["termination_observation"])
            assert first == probe.result["termination_observation"]
            assert record(first["launcher"])["code"] == 0
            supervision = record(first["source_log_supervision"])
            assert supervision["status"] == "abnormal-descendant"
            private = record(
                json.loads(
                    (tmp_path / "duckstation-source-log-private.json").read_bytes()
                )
            )
            log = record(probe.result["source_log_settlement"])
            assert private["settlement"] == log
            assert log["initial_supervision"] == supervision
            assert "renderer" not in probe.result
            assert select.select([output], [], [], 0)[0]
            marker = os.read(output, 128)
            assert marker.startswith(b"orphan ")
            assert os.read(output, 128) == b""
            evidence = assert_direct_abnormal_exit(
                private=private, log=log, marker=marker, code=code
            )
        finally:
            probe.cleanup.close_process_observers([])
        assert frozen_path.read_bytes() == frozen_bytes
        assert probe.result["source_log_exit_evidence"] == evidence
        retained = selected_probe_evidence(probe.result)
        assert retained["source_log_exit_evidence"] == evidence
